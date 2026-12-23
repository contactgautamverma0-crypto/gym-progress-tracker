"""Day streaks: how many days in a row you've kept training, with rest days allowed.

A streak is a run of workouts with no more than ``REST_DAYS`` rest days in a
row between them. Its length is the number of days from its first workout to
its latest one, rest days included, so training Monday, Wednesday and Friday
makes a 5-day streak. Rest days after the latest workout don't count yet:
they count once you train again, and the streak ends if you rest too long.

Plain functions over workout days, so they're easy to test.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable, List, Optional, Sequence, Tuple

REST_DAYS = 2  # rest days in a row that don't break a streak
MILESTONES: Tuple[int, ...] = (3, 7, 14, 30, 50, 100, 200, 365)
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


@dataclass(frozen=True)
class Run:
    """Workouts with no more than ``REST_DAYS`` rest days in a row between them."""

    start: date
    end: date  # the latest workout
    workouts: int

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


@dataclass(frozen=True)
class CalendarDay:
    day: date
    kind: str  # trained, rest (a rest day inside a streak), off, or future
    is_today: bool = False


@dataclass(frozen=True)
class Streak:
    today: date
    current: Optional[Run]  # the streak still going, if any
    best: Optional[Run]  # the longest ever, which may be the current one
    last_workout: Optional[date]
    runs: Tuple[Run, ...]  # every streak, oldest first

    @property
    def days(self) -> int:
        return self.current.days if self.current else 0

    @property
    def best_days(self) -> int:
        return self.best.days if self.best else 0

    @property
    def trained_today(self) -> bool:
        return self.last_workout == self.today

    @property
    def deadline(self) -> Optional[date]:
        """The last day you can train and keep the current streak going."""
        if self.current is None:
            return None
        return self.current.end + timedelta(days=REST_DAYS + 1)

    @property
    def rest_days_left(self) -> int:
        """Rest days you can still take, today included, without breaking the streak."""
        if self.current is None or self.trained_today:
            return REST_DAYS if self.current else 0
        return (self.deadline - self.today).days

    @property
    def state(self) -> str:
        """none (never trained), trained (today), resting, last_chance (train today or lose it), or ended."""
        if self.last_workout is None:
            return "none"
        if self.current is None:
            return "ended"
        if self.trained_today:
            return "trained"
        if self.today >= self.deadline:
            return "last_chance"
        return "resting"

    @property
    def is_best(self) -> bool:
        return bool(self.current) and self.current == self.best

    @property
    def next_milestone(self) -> Optional[int]:
        return next((milestone for milestone in MILESTONES if milestone > self.days), None)

    @property
    def previous_milestone(self) -> int:
        return max((milestone for milestone in MILESTONES if milestone <= self.days), default=0)

    @property
    def progress(self) -> float:
        """How far from the last milestone to the next one, from 0 to 1."""
        upcoming = self.next_milestone
        if upcoming is None:
            return 1.0
        start = self.previous_milestone
        return (self.days - start) / (upcoming - start)

    @property
    def headline(self) -> str:
        if self.state == "none":
            return "Start a streak"
        if self.state == "ended":
            return "No streak right now"
        return f"{self.days}-day streak"

    @property
    def message(self) -> str:
        """One sentence on where the streak stands and what to do next."""
        state = self.state
        if state == "none":
            return "Log a workout to start your first streak."
        if state == "ended":
            run = self.runs[-1]
            return f"Your {run.days}-day streak ended. Log a workout to start a new one."
        if state == "trained":
            if self.days == 1:
                return "Day one done. Train again in the next three days to keep it going."
            return "You've trained today. Nice work."
        if state == "last_chance":
            return f"Last chance: train today to keep your {self.days}-day streak."
        when = "tomorrow" if self.rest_days_left == 1 else f"by {WEEKDAYS[self.deadline.weekday()]}"
        return f"Rest day. Train {when} to keep it going."


def runs(days: Iterable[date]) -> List[Run]:
    """Every streak in these workout days, oldest first."""
    found: List[Run] = []
    start = previous = None
    count = 0
    for day in sorted(set(days)):
        if previous is not None and (day - previous).days > REST_DAYS + 1:
            found.append(Run(start, previous, count))
            start, count = None, 0
        if start is None:
            start = day
        previous = day
        count += 1
    if previous is not None:
        found.append(Run(start, previous, count))
    return found


def streak(days: Iterable[date], today: date) -> Streak:
    """Where your streak stands today. Workouts after today are ignored."""
    past = [day for day in days if day <= today]
    every = runs(past)
    last = every[-1] if every else None
    alive = last if last and (today - last.end).days <= REST_DAYS + 1 else None
    best = max(every, key=lambda run: (run.days, run.end), default=None)
    return Streak(
        today=today,
        current=alive,
        best=best,
        last_workout=last.end if last else None,
        runs=tuple(every),
    )


def reached(days: Iterable[date], length: int) -> Optional[date]:
    """The first day a streak reached ``length`` days: the workout that got it there."""
    trained = sorted(set(days))
    start = previous = None
    for day in trained:
        if previous is None or (day - previous).days > REST_DAYS + 1:
            start = day
        previous = day
        if (day - start).days + 1 >= length:
            return day
    return None


def calendar(days: Iterable[date], today: date, weeks: int = 18) -> List[List[CalendarDay]]:
    """The last few Monday-to-Sunday weeks, oldest first, marking workouts and the rest days inside streaks."""
    trained = {day for day in days if day <= today}
    rest = set()
    for run in runs(trained):
        rest.update(run.start + timedelta(days=offset) for offset in range(run.days))
    current = streak(trained, today).current
    if current is not None:  # rest days since the latest workout still count while the streak is alive
        rest.update(current.end + timedelta(days=offset) for offset in range((today - current.end).days + 1))
    first = today - timedelta(days=today.weekday()) - timedelta(weeks=weeks - 1)
    grid = []
    for week in range(weeks):
        row = []
        for offset in range(7):
            day = first + timedelta(weeks=week, days=offset)
            if day > today:
                kind = "future"
            elif day in trained:
                kind = "trained"
            elif day in rest:
                kind = "rest"
            else:
                kind = "off"
            row.append(CalendarDay(day, kind, day == today))
        grid.append(row)
    return grid


def this_week(days: Sequence[date], today: date) -> List[CalendarDay]:
    """Monday to Sunday of this week."""
    return calendar(days, today, weeks=1)[0]


def celebration(before: Streak, after: Streak) -> Optional[str]:
    """A message when logging made today's streak longer, or None."""
    if after.days <= before.days or not after.trained_today:
        return None
    days = after.days
    if days == 1:
        if before.state == "ended":
            return "New streak started. Train again in the next three days to keep it going."
        return "Streak started. Train again in the next three days to keep it going."
    if days in MILESTONES:
        return f"{days}-day streak! That's a new milestone."
    if after.is_best and before.best_days < days and len(after.runs) > 1:
        return f"{days}-day streak: your longest yet."
    return f"{days}-day streak. Keep it going."
