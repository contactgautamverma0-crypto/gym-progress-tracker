"""Ten weeks of example workouts, so the dashboard has something to show.

The plan is fixed (no randomness), so the sample always tells the same story:
squat and deadlift keep setting records, bench press stalls into a plateau,
and overhead press is still building.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Sequence, Tuple

from .db import Row

# Each session is (weight in kg, reps for each of three sets).
Plan = Sequence[Tuple[float, Tuple[int, int, int]]]

_FULL = (5, 5, 5)

PLANS: Dict[str, Plan] = {
    "Back squat": [
        (80, _FULL),
        (82.5, _FULL),
        (85, _FULL),
        (87.5, _FULL),
        (90, _FULL),
        (92.5, (5, 5, 4)),
        (95, _FULL),
        (97.5, _FULL),
        (100, _FULL),
        (102.5, _FULL),
        (105, (5, 5, 4)),
        (107.5, _FULL),
        (110, _FULL),
        (112.5, _FULL),
        (115, _FULL),
    ],
    "Bench press": [
        (60, _FULL),
        (60, (6, 6, 5)),
        (62.5, _FULL),
        (62.5, (6, 5, 5)),
        (65, _FULL),
        (65, (6, 6, 5)),
        (67.5, (5, 5, 4)),
        (67.5, (6, 5, 5)),
        (70, _FULL),
        (70, (6, 5, 5)),
        (72.5, (5, 5, 4)),
        (72.5, (5, 4, 4)),
        (72.5, (4, 4, 4)),
        (72.5, (5, 4, 4)),
        (72.5, (4, 4, 3)),
    ],
    "Deadlift": [
        (100, _FULL),
        (105, _FULL),
        (110, _FULL),
        (115, _FULL),
        (120, _FULL),
        (125, _FULL),
        (130, _FULL),
        (135, _FULL),
        (140, _FULL),
        (145, _FULL),
        (147.5, _FULL),
        (150, (5, 4, 4)),
        (152.5, _FULL),
        (155, _FULL),
        (157.5, _FULL),
    ],
    "Overhead press": [
        (40, _FULL),
        (40, (6, 6, 5)),
        (42.5, _FULL),
        (42.5, (6, 5, 5)),
        (45, (5, 5, 4)),
        (45, _FULL),
        (45, (6, 5, 5)),
        (47.5, (5, 4, 4)),
        (47.5, (5, 5, 4)),
        (47.5, (4, 4, 4)),
        (47.5, _FULL),
        (50, (3, 3, 3)),
        (47.5, (6, 5, 5)),
        (50, (4, 4, 3)),
        (47.5, (5, 5, 4)),
    ],
}

# Workouts alternate between two days: A (squat and bench) and B (deadlift and press).
WORKOUT_A = ("Back squat", "Bench press")
WORKOUT_B = ("Deadlift", "Overhead press")
WEEKS = 10
DAYS_IN_WEEK = (0, 2, 4)  # three workouts a week, two days apart


def workout_days(today: date) -> List[date]:
    """Thirty workout dates, oldest first, ending yesterday."""
    offsets = [7 * week + day for week in range(WEEKS) for day in DAYS_IN_WEEK]
    first = today - timedelta(days=1 + offsets[-1])
    return [first + timedelta(days=offset) for offset in offsets]


def sample_rows(today: date) -> List[Row]:
    """Every sample set as (exercise, date, weight, reps), in the order it was done."""
    rows: List[Row] = []
    progress = {name: 0 for name in PLANS}
    for index, day in enumerate(workout_days(today)):
        for name in WORKOUT_A if index % 2 == 0 else WORKOUT_B:
            weight, reps_per_set = PLANS[name][progress[name]]
            progress[name] += 1
            rows.extend((name, day, float(weight), reps) for reps in reps_per_set)
    return rows
