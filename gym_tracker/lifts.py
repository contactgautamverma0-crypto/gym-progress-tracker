"""An account's lifts with their stats, the totals shown above them, and their record history."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import Iterable, List, Optional, Sequence, Tuple

from . import db, exercise_library, streaks
from .analytics import ExerciseStats, SetRecord, summarize, weekly_streak, workouts_this_week


@dataclass(frozen=True)
class Lift:
    exercise: db.Exercise
    stats: ExerciseStats


@dataclass(frozen=True)
class Totals:
    workouts: int
    this_week: int
    streak: int  # weeks in a row
    volume: float
    records: int
    day_streak: int = 0
    best_day_streak: int = 0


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


def totals_for(lifts: List[Lift], today: date, cardio: Iterable[date] = ()) -> Totals:
    """Training totals. Days with only cardio count as workouts too."""
    days = [session.day for lift in lifts for session in lift.stats.sessions] + list(cardio)
    days_streak = streaks.streak(days, today)
    return Totals(
        workouts=len(set(days)),
        this_week=workouts_this_week(days, today),
        streak=weekly_streak(days, today),
        volume=sum(lift.stats.total_volume for lift in lifts),
        records=sum(lift.stats.record_count for lift in lifts),
        day_streak=days_streak.days,
        best_day_streak=days_streak.best_days,
    )


@dataclass(frozen=True)
class RecordEntry:
    """One step in a lift's record history: the first workout, or a workout that beat every earlier one."""

    day: date
    best_set: SetRecord
    e1rm: float
    gain: Optional[float]  # kg above the best before it; None for the first workout, which sets the baseline


@dataclass(frozen=True)
class LiftRecords:
    lift: Lift
    history: Tuple[RecordEntry, ...]  # newest first, ending with the first workout

    @property
    def best(self) -> RecordEntry:
        return self.history[0]

    @property
    def count(self) -> int:
        """How many records, not counting the first workout."""
        return len(self.history) - 1

    @property
    def gain(self) -> float:
        """Kilograms added to the estimated max since the first workout."""
        return self.best.e1rm - self.history[-1].e1rm

    @property
    def gain_days(self) -> int:
        return (self.best.day - self.history[-1].day).days

    @property
    def guide(self) -> Optional[exercise_library.Guide]:
        return exercise_library.find(self.lift.exercise.name)


def record_board(lifts: List[Lift]) -> List[LiftRecords]:
    """Every lift's personal records, newest first, with the most recent record at the top."""
    boards = []
    for lift in lifts:
        entries: List[RecordEntry] = []
        best: Optional[float] = None
        for session, is_record in zip(lift.stats.sessions, lift.stats.records):
            if best is None:
                entries.append(RecordEntry(session.day, session.best_set, session.best_e1rm, None))
            elif is_record:
                entries.append(RecordEntry(session.day, session.best_set, session.best_e1rm, session.best_e1rm - best))
            best = session.best_e1rm if best is None else max(best, session.best_e1rm)
        boards.append(LiftRecords(lift, tuple(reversed(entries))))
    boards.sort(key=lambda board: (-board.best.day.toordinal(), board.lift.exercise.name.lower()))
    return boards


def strongest(boards: Sequence[LiftRecords]) -> Optional[LiftRecords]:
    """The lift with the highest estimated max."""
    return max(boards, key=lambda board: board.best.e1rm, default=None)


def record_groups(boards: Sequence[LiftRecords]) -> List[Tuple[str, str]]:
    """The body parts to filter records by, as (key, name): only ones with a lift, in the library's order."""
    found = {board.guide.group if board.guide else "" for board in boards}
    groups = [(key, name) for key, name in exercise_library.GROUPS if key in found]
    return groups + ([("other", "Other")] if "" in found else [])
