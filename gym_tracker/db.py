"""SQLite storage for logged sets."""

import sqlite3
from datetime import date

from .analytics import SetRecord, estimated_1rm

SCHEMA = """
CREATE TABLE IF NOT EXISTS sets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    exercise TEXT NOT NULL,
    session_date TEXT NOT NULL,
    weight REAL NOT NULL,
    reps INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sets_exercise_date ON sets (exercise, session_date);
"""


def normalise_exercise(name: str) -> str:
    """Collapse whitespace and lowercase so 'Back  Squat' and 'back squat' match."""
    cleaned = " ".join((name or "").split()).lower()
    if not cleaned:
        raise ValueError("exercise name is required")
    return cleaned


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def add_set(
    conn: sqlite3.Connection,
    exercise: str,
    session_date: str,
    weight: str | float,
    reps: str | int,
) -> None:
    """Validate and store one set. Raises ValueError with a user-facing message."""
    name = normalise_exercise(exercise)
    try:
        day = date.fromisoformat(session_date).isoformat()
    except (TypeError, ValueError):
        raise ValueError("date must be in YYYY-MM-DD format") from None
    try:
        weight_kg = float(weight)
        rep_count = int(reps)
    except (TypeError, ValueError):
        raise ValueError("weight and reps must be numbers") from None
    estimated_1rm(weight_kg, rep_count)  # raises ValueError if values are invalid

    with conn:
        conn.execute(
            "INSERT INTO sets (exercise, session_date, weight, reps) VALUES (?, ?, ?, ?)",
            (name, day, weight_kg, rep_count),
        )


def get_sets(conn: sqlite3.Connection, exercise: str) -> list[SetRecord]:
    rows = conn.execute(
        "SELECT session_date, weight, reps FROM sets WHERE exercise = ? ORDER BY session_date, id",
        (normalise_exercise(exercise),),
    ).fetchall()
    return [SetRecord(row["session_date"], row["weight"], row["reps"]) for row in rows]


def list_exercises(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute("SELECT DISTINCT exercise FROM sets ORDER BY exercise").fetchall()
    return [row[0] for row in rows]
