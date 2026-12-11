"""Demo lifters, so you can try sharing, comparing and averages on your own.

They're made with ``python -m gym_tracker --add-demo-people`` and removed with
``--remove-demo-people``. Nobody can log in as them. Each one follows the
sample training plan, scaled to their strength, and shares their progress
with every account, including ones made later.
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from typing import List, Tuple

from . import db
from .sample_data import EQUIPMENT, sample_rows

# (username, bodyweight in kg, height in inches, strength compared with the sample plan)
DEMO_PEOPLE: Tuple[Tuple[str, float, int, float], ...] = (
    ("demo-alex", 82.5, 70, 1.05),
    ("demo-priya", 58.0, 63, 0.62),
    ("demo-sam", 77.0, 68, 0.93),
    ("demo-mia", 64.0, 66, 0.70),
    ("demo-leo", 91.0, 72, 1.18),
    ("demo-chloe", 70.5, 67, 0.80),
    ("demo-noah", 79.5, 69, 1.00),
    ("demo-aisha", 61.5, 64, 0.66),
    ("demo-tom", 86.0, 71, 1.10),
    ("demo-zara", 73.0, 68, 0.84),
    ("demo-ben", 101.0, 74, 1.30),
    ("demo-ivy", 67.5, 65, 0.74),
)


def loadable(weight: float, equipment: str) -> float:
    """Round to a weight you could actually pick up: 1 kg steps for light dumbbells, 2.5 kg otherwise."""
    if equipment == "dumbbell" and weight < 10:
        return float(max(2, round(weight)))
    smallest = 20.0 if equipment == "barbell" else 2.5
    return max(smallest, round(weight / 2.5) * 2.5)


def demo_rows(index: int, strength: float, today: date) -> List[db.Row]:
    """One demo lifter's workouts: the sample plan scaled to their strength.

    Some people skip a lift or two, and each trains on slightly different days.
    """
    skipped = set()
    if index % 4 == 3:
        skipped.add("Lat pulldown")
    if index % 4 == 1:
        skipped.add("Overhead press")
    rows = sample_rows(today - timedelta(days=index % 3))
    return [
        (name, day, loadable(weight * strength, EQUIPMENT.get(name, "barbell")), reps)
        for name, day, weight, reps in rows
        if name not in skipped
    ]


def add_demo_people(conn: sqlite3.Connection, today: date) -> Tuple[int, int]:
    """Add any missing demo lifters and share them with every account.

    Returns (lifters added, new shares). Running it again is harmless.
    """
    added = 0
    for index, (username, bodyweight, height, strength) in enumerate(DEMO_PEOPLE):
        if db.find_user(conn, username) is not None:
            continue  # already there, or someone real has the name
        user, _ = db.create_user(conn, username, db.NO_PASSWORD, today, is_demo=True)
        db.update_profile(conn, user.id, bodyweight, height, True)
        db.bulk_insert(conn, user.id, demo_rows(index, strength, today), equipment=EQUIPMENT)
        added += 1
    shares = sum(db.share_demo_people(conn, viewer_id, today) for viewer_id in db.real_user_ids(conn))
    return added, shares
