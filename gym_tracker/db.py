"""SQLite storage for exercises and sets."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

from .analytics import SetRecord, estimated_1rm
from .forms import EQUIPMENT, SetEntry, name_key

SCHEMA_VERSION = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS exercises (
    id INTEGER PRIMARY KEY,
    key TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    equipment TEXT NOT NULL DEFAULT 'barbell' CHECK (equipment IN ('barbell', 'dumbbell', 'other'))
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

# Version 1 had no equipment column. Exercises from then count as barbell lifts.
ADD_EQUIPMENT_COLUMN = (
    "ALTER TABLE exercises ADD COLUMN equipment TEXT NOT NULL DEFAULT 'barbell' "
    "CHECK (equipment IN ('barbell', 'dumbbell', 'other'))"
)

# (exercise name, date, weight in kg, reps)
Row = Tuple[str, date, float, int]


@dataclass(frozen=True)
class Exercise:
    id: int
    name: str
    equipment: str = "barbell"


@dataclass(frozen=True)
class AddResult:
    exercise: Exercise
    count: int
    e1rm: float
    is_record: bool
    equipment_changed: bool = False


def connect(path: str) -> sqlite3.Connection:
    """Open the database, creating the file and tables if they don't exist yet.

    Older databases are upgraded in place, keeping every set.
    """
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(exercises)")}
    if "equipment" not in columns:
        with conn:
            conn.execute(ADD_EQUIPMENT_COLUMN)
    if conn.execute("PRAGMA user_version").fetchone()[0] < SCHEMA_VERSION:
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    return conn


def _to_set(row: sqlite3.Row) -> SetRecord:
    return SetRecord(
        id=row["id"],
        day=date.fromisoformat(row["session_date"]),
        weight=row["weight"],
        reps=row["reps"],
    )


def _to_exercise(row: sqlite3.Row) -> Exercise:
    return Exercise(row["id"], row["name"], row["equipment"])


def _check_equipment(equipment: str) -> str:
    if equipment not in EQUIPMENT:
        raise ValueError(f"unknown equipment: {equipment!r}")
    return equipment


def _find_or_create_exercise(
    conn: sqlite3.Connection, name: str, equipment: Optional[str] = None
) -> Tuple[Exercise, bool]:
    """Find an exercise by name, or create it. Returns (exercise, created)."""
    row = conn.execute("SELECT id, name, equipment FROM exercises WHERE key = ?", (name_key(name),)).fetchone()
    if row is not None:
        return _to_exercise(row), False
    kind = _check_equipment(equipment or "barbell")
    cursor = conn.execute("INSERT INTO exercises (key, name, equipment) VALUES (?, ?, ?)", (name_key(name), name, kind))
    return Exercise(cursor.lastrowid, name, kind), True


def add_sets(conn: sqlite3.Connection, entry: SetEntry) -> AddResult:
    """Save ``entry.sets`` identical sets and report whether they set a new record.

    A record means the new set's estimated max beats every set logged before
    for that exercise. The very first set of an exercise is never a record.
    A new exercise takes the equipment from the form. An existing one only
    changes equipment when you picked a different option yourself.
    """
    with conn:
        exercise, created = _find_or_create_exercise(conn, entry.exercise, entry.equipment)
        prior_best = None
        equipment_changed = False
        if not created:
            rows = conn.execute("SELECT weight, reps FROM sets WHERE exercise_id = ?", (exercise.id,)).fetchall()
            prior_best = max((estimated_1rm(r["weight"], r["reps"]) for r in rows), default=None)
            if entry.equipment_chosen and entry.equipment and entry.equipment != exercise.equipment:
                conn.execute(
                    "UPDATE exercises SET equipment = ? WHERE id = ?",
                    (_check_equipment(entry.equipment), exercise.id),
                )
                exercise = Exercise(exercise.id, exercise.name, entry.equipment)
                equipment_changed = True
        conn.executemany(
            "INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (?, ?, ?, ?)",
            [(exercise.id, entry.day.isoformat(), entry.weight, entry.reps)] * entry.sets,
        )
    e1rm = estimated_1rm(entry.weight, entry.reps)
    is_record = prior_best is not None and e1rm > prior_best + 1e-9
    return AddResult(exercise, entry.sets, e1rm, is_record, equipment_changed)


def bulk_insert(
    conn: sqlite3.Connection,
    rows: Iterable[Row],
    *,
    sample: bool = False,
    equipment: Optional[Mapping[str, str]] = None,
) -> int:
    """Insert many sets in one transaction. Returns how many were added.

    ``equipment`` maps exercise names to their equipment; others are barbell lifts.
    """
    equipment = equipment or {}
    count = 0
    with conn:
        ids: Dict[str, int] = {}
        for name, day, weight, reps in rows:
            key = name_key(name)
            if key not in ids:
                ids[key] = _find_or_create_exercise(conn, name, equipment.get(name))[0].id
            conn.execute(
                "INSERT INTO sets (exercise_id, session_date, weight, reps, is_sample) VALUES (?, ?, ?, ?, ?)",
                (ids[key], day.isoformat(), weight, reps, int(sample)),
            )
            count += 1
    return count


def get_exercise(conn: sqlite3.Connection, exercise_id: int) -> Optional[Exercise]:
    row = conn.execute("SELECT id, name, equipment FROM exercises WHERE id = ?", (exercise_id,)).fetchone()
    return _to_exercise(row) if row else None


def list_exercises(conn: sqlite3.Connection) -> List[Exercise]:
    rows = conn.execute("SELECT id, name, equipment FROM exercises ORDER BY name COLLATE NOCASE").fetchall()
    return [_to_exercise(row) for row in rows]


def set_equipment(conn: sqlite3.Connection, exercise_id: int, equipment: str) -> Optional[Exercise]:
    """Change an exercise's equipment. Returns the updated exercise, or None if it doesn't exist."""
    with conn:
        conn.execute("UPDATE exercises SET equipment = ? WHERE id = ?", (_check_equipment(equipment), exercise_id))
    return get_exercise(conn, exercise_id)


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
            "SELECT e.id, e.name, e.equipment FROM sets s JOIN exercises e ON e.id = s.exercise_id WHERE s.id = ?",
            (set_id,),
        ).fetchone()
        if row is None:
            return None
        exercise = _to_exercise(row)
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


def export_rows(conn: sqlite3.Connection) -> List[Tuple[str, str, date, float, int]]:
    """Every set as (exercise, equipment, date, weight, reps), oldest first."""
    rows = conn.execute(
        "SELECT e.name, e.equipment, s.session_date, s.weight, s.reps FROM sets s "
        "JOIN exercises e ON e.id = s.exercise_id "
        "ORDER BY s.session_date, s.id"
    ).fetchall()
    return [
        (row["name"], row["equipment"], date.fromisoformat(row["session_date"]), row["weight"], row["reps"])
        for row in rows
    ]
