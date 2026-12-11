"""SQLite storage for exercises and sets."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from .analytics import SetRecord, estimated_1rm
from .forms import SetEntry, name_key

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS exercises (
    id INTEGER PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sets (
    id INTEGER PRIMARY KEY,
    exercise_id INTEGER NOT NULL REFERENCES exercises (id) ON DELETE CASCADE,
    session_date TEXT NOT NULL,
    weight REAL NOT NULL CHECK (weight > 0),
    reps INTEGER NOT NULL CHECK (reps > 0),
    is_sample INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_sets_exercise_day ON sets (exercise_id, session_date);
"""

# (exercise name, date, weight in kg, reps)
Row = Tuple[str, date, float, int]


@dataclass(frozen=True)
class Exercise:
    id: int
    name: str


@dataclass(frozen=True)
class AddResult:
    exercise: Exercise
    count: int
    e1rm: float
    is_record: bool


def connect(path: str) -> sqlite3.Connection:
    """Open the database, creating the file and tables if they don't exist yet."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    if conn.execute("PRAGMA user_version").fetchone()[0] == 0:
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    return conn


def _to_set(row: sqlite3.Row) -> SetRecord:
    return SetRecord(
        id=row["id"],
        day=date.fromisoformat(row["session_date"]),
        weight=row["weight"],
        reps=row["reps"],
    )


def _find_or_create_exercise(conn: sqlite3.Connection, name: str) -> Tuple[Exercise, bool]:
    """Find an exercise by name, or create it. Returns (exercise, created)."""
    row = conn.execute("SELECT id, name FROM exercises WHERE key = ?", (name_key(name),)).fetchone()
    if row is not None:
        return Exercise(row["id"], row["name"]), False
    cursor = conn.execute("INSERT INTO exercises (key, name) VALUES (?, ?)", (name_key(name), name))
    return Exercise(cursor.lastrowid, name), True


def add_sets(conn: sqlite3.Connection, entry: SetEntry) -> AddResult:
    """Save ``entry.sets`` identical sets and report whether they set a new record.

    A record means the new set's estimated max beats every set logged before
    for that exercise. The very first set of an exercise is never a record.
    """
    with conn:
        exercise, created = _find_or_create_exercise(conn, entry.exercise)
        prior_best = None
        if not created:
            rows = conn.execute("SELECT weight, reps FROM sets WHERE exercise_id = ?", (exercise.id,)).fetchall()
            prior_best = max((estimated_1rm(r["weight"], r["reps"]) for r in rows), default=None)
        conn.executemany(
            "INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (?, ?, ?, ?)",
            [(exercise.id, entry.day.isoformat(), entry.weight, entry.reps)] * entry.sets,
        )
    e1rm = estimated_1rm(entry.weight, entry.reps)
    is_record = prior_best is not None and e1rm > prior_best + 1e-9
    return AddResult(exercise=exercise, count=entry.sets, e1rm=e1rm, is_record=is_record)


def bulk_insert(conn: sqlite3.Connection, rows: Iterable[Row], *, sample: bool = False) -> int:
    """Insert many sets in one transaction. Returns how many were added."""
    count = 0
    with conn:
        ids: Dict[str, int] = {}
        for name, day, weight, reps in rows:
            key = name_key(name)
            if key not in ids:
                ids[key] = _find_or_create_exercise(conn, name)[0].id
            conn.execute(
                "INSERT INTO sets (exercise_id, session_date, weight, reps, is_sample) VALUES (?, ?, ?, ?, ?)",
                (ids[key], day.isoformat(), weight, reps, int(sample)),
            )
            count += 1
    return count


def get_exercise(conn: sqlite3.Connection, exercise_id: int) -> Optional[Exercise]:
    row = conn.execute("SELECT id, name FROM exercises WHERE id = ?", (exercise_id,)).fetchone()
    return Exercise(row["id"], row["name"]) if row else None


def list_exercises(conn: sqlite3.Connection) -> List[Exercise]:
    rows = conn.execute("SELECT id, name FROM exercises ORDER BY name COLLATE NOCASE").fetchall()
    return [Exercise(row["id"], row["name"]) for row in rows]


def sets_for_exercise(conn: sqlite3.Connection, exercise_id: int) -> List[SetRecord]:
    rows = conn.execute(
        "SELECT id, session_date, weight, reps FROM sets WHERE exercise_id = ? ORDER BY session_date, id",
        (exercise_id,),
    ).fetchall()
    return [_to_set(row) for row in rows]


def sets_by_exercise(conn: sqlite3.Connection) -> Dict[int, List[SetRecord]]:
    """Every set, grouped by exercise id."""
    grouped: Dict[int, List[SetRecord]] = {}
    rows = conn.execute(
        "SELECT id, exercise_id, session_date, weight, reps FROM sets ORDER BY session_date, id"
    ).fetchall()
    for row in rows:
        grouped.setdefault(row["exercise_id"], []).append(_to_set(row))
    return grouped


def delete_set(conn: sqlite3.Connection, set_id: int) -> Optional[Tuple[Exercise, bool]]:
    """Delete one set. Returns (its exercise, whether that exercise still has sets).

    An exercise left with no sets is removed too, so it drops off the
    dashboard. Returns None if there was no such set.
    """
    with conn:
        row = conn.execute(
            "SELECT e.id, e.name FROM sets s JOIN exercises e ON e.id = s.exercise_id WHERE s.id = ?",
            (set_id,),
        ).fetchone()
        if row is None:
            return None
        exercise = Exercise(row["id"], row["name"])
        conn.execute("DELETE FROM sets WHERE id = ?", (set_id,))
        remaining = conn.execute("SELECT COUNT(*) FROM sets WHERE exercise_id = ?", (exercise.id,)).fetchone()[0]
        if remaining == 0:
            conn.execute("DELETE FROM exercises WHERE id = ?", (exercise.id,))
    return exercise, remaining > 0


def has_data(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM sets)").fetchone()[0] == 1


def has_sample_data(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT EXISTS (SELECT 1 FROM sets WHERE is_sample = 1)").fetchone()[0] == 1


def remove_sample_data(conn: sqlite3.Connection) -> int:
    """Delete the sample sets, keeping anything you logged yourself. Returns how many went."""
    with conn:
        removed = conn.execute("DELETE FROM sets WHERE is_sample = 1").rowcount
        conn.execute("DELETE FROM exercises WHERE id NOT IN (SELECT DISTINCT exercise_id FROM sets)")
    return removed


def export_rows(conn: sqlite3.Connection) -> List[Row]:
    rows = conn.execute(
        "SELECT e.name, s.session_date, s.weight, s.reps FROM sets s "
        "JOIN exercises e ON e.id = s.exercise_id "
        "ORDER BY s.session_date, s.id"
    ).fetchall()
    return [(row["name"], date.fromisoformat(row["session_date"]), row["weight"], row["reps"]) for row in rows]
