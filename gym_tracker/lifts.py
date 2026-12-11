"""An account's lifts with their stats, and the totals shown above them."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import List

from . import db
from .analytics import ExerciseStats, summarize, weekly_streak, workouts_this_week


@dataclass(frozen=True)
class Lift:
    exercise: db.Exercise
    stats: ExerciseStats


@dataclass(frozen=True)
class Totals:
    workouts: int
    this_week: int
    streak: int
    volume: float
    records: int


def load_lifts(conn: sqlite3.Connection, user_id: int, *, include_sample: bool = True) -> List[Lift]:
    """Every exercise of an account with its stats, most recently trained first."""
    exercises = {exercise.id: exercise for exercise in db.list_exercises(conn, user_id)}
    lifts = []
    for exercise_id, sets in db.sets_by_exercise(conn, user_id, include_sample=include_sample).items():
        exercise = exercises.get(exercise_id)
        stats = summarize(sets, exercise.equipment) if exercise else None
        if exercise is not None and stats is not None:
            lifts.append(Lift(exercise, stats))
    lifts.sort(key=lambda lift: (-lift.stats.latest.day.toordinal(), lift.exercise.name.lower()))
    return lifts


def totals_for(lifts: List[Lift], today: date) -> Totals:
    days = [session.day for lift in lifts for session in lift.stats.sessions]
    return Totals(
        workouts=len(set(days)),
        this_week=workouts_this_week(days, today),
        streak=weekly_streak(days, today),
        volume=sum(lift.stats.total_volume for lift in lifts),
        records=sum(lift.stats.record_count for lift in lifts),
    )
