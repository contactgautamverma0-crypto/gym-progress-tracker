"""Strength analytics for logged sets.

Everything here is a pure function of the data passed in (no database, no
Flask), which keeps the maths easy to test.

Estimated one-rep max uses the Epley formula, weight x (1 + reps / 30). It puts
sets done at different weights and rep counts on one scale, so 100 kg x 5 and
110 kg x 2 can be compared.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

EPLEY_DIVISOR = 30
PLATEAU_WINDOW = 3  # recent sessions checked for a plateau
PLATEAU_MIN_GAIN_PCT = 1.0  # gain over the earlier best that counts as progress
TREND_SESSIONS = 8  # sessions used for the kg-per-week trend
TREND_MIN_SESSIONS = 3
TREND_MIN_DAYS = 14
DELOAD_FACTOR = 0.9
SMALL_WEIGHT_LIMIT = 20.0  # below this, suggest 1 kg jumps instead of 2.5 kg
SMALL_DUMBBELL_LIMIT = 10.0  # dumbbells go up in 1 kg steps below this, 2.5 kg above
MAX_REPS = 100
SPARKLINE_SESSIONS = 12
_EPSILON = 1e-9


def estimated_1rm(weight: float, reps: int) -> float:
    """Estimate the one-rep max for ``weight`` kg lifted for ``reps`` reps."""
    if isinstance(weight, bool) or not isinstance(weight, (int, float)):
        raise ValueError("weight must be a number")
    if not math.isfinite(weight) or weight <= 0:
        raise ValueError("weight must be a positive number")
    if isinstance(reps, bool) or not isinstance(reps, int) or reps < 1:
        raise ValueError("reps must be a whole number of at least 1")
    if reps == 1:
        return float(weight)
    return weight * (1 + reps / EPLEY_DIVISOR)


@dataclass(frozen=True)
class SetRecord:
    id: int
    day: date
    weight: float
    reps: int
    rest: Optional[int] = None  # seconds of rest before it, if you timed it
    drop: bool = False  # done straight after the set before it, with less weight
    warmup: bool = False  # kept in your history, but not counted anywhere
    superset: Optional[int] = None  # the same number for every set in one superset

    @property
    def e1rm(self) -> float:
        return estimated_1rm(self.weight, self.reps)

    @property
    def volume(self) -> float:
        return self.weight * self.reps


@dataclass(frozen=True)
class Session:
    """Every set of one exercise done on one day."""

    day: date
    sets: Tuple[SetRecord, ...]

    @property
    def working_sets(self) -> Tuple[SetRecord, ...]:
        """The sets without warm-ups, unless warming up is all you did."""
        return tuple(s for s in self.sets if not s.warmup) or self.sets

    @property
    def main_sets(self) -> Tuple[SetRecord, ...]:
        """The sets without warm-ups and drops. A drop is done tired, so it says little about your max."""
        return tuple(s for s in self.working_sets if not s.drop) or self.working_sets

    @property
    def set_count(self) -> int:
        """How many sets you did. A set and its drops count as one."""
        return len(self.main_sets)

    @property
    def best_set(self) -> SetRecord:
        """The set with the highest estimated max, leaving out drops. The earliest set wins a tie."""
        return max(self.main_sets, key=lambda s: (s.e1rm, -s.id))

    @property
    def usual_rest(self) -> Optional[int]:
        """Your average rest between sets in seconds, from the ones you timed."""
        timed = [s.rest for s in self.sets if s.rest]
        return round(sum(timed) / len(timed)) if timed else None

    @property
    def best_e1rm(self) -> float:
        return self.best_set.e1rm

    @property
    def top_set(self) -> SetRecord:
        """The heaviest set. More reps, then the earliest set, wins a tie."""
        return max(self.working_sets, key=lambda s: (s.weight, s.reps, -s.id))

    @property
    def volume(self) -> float:
        return sum(s.volume for s in self.working_sets)


def group_sessions(sets: Iterable[SetRecord]) -> List[Session]:
    """Group sets into sessions (one per day), oldest first."""
    by_day: Dict[date, List[SetRecord]] = {}
    for record in sorted(sets, key=lambda s: (s.day, s.id)):
        by_day.setdefault(record.day, []).append(record)
    return [Session(day, tuple(records)) for day, records in sorted(by_day.items())]


def record_flags(sessions: Sequence[Session]) -> List[bool]:
    """For each session, whether it beat the best estimated max of every earlier one.

    The first session sets the baseline, so it never counts as a record.
    """
    flags = []
    best: Optional[float] = None
    for session in sessions:
        value = session.best_e1rm
        flags.append(best is not None and value > best + _EPSILON)
        best = value if best is None else max(best, value)
    return flags


def is_plateau(
    bests: Sequence[float],
    window: int = PLATEAU_WINDOW,
    min_gain_pct: float = PLATEAU_MIN_GAIN_PCT,
) -> bool:
    """True when the last ``window`` sessions failed to beat the earlier best by ``min_gain_pct``."""
    if window < 1:
        raise ValueError("window must be at least 1")
    if len(bests) <= window:
        return False
    prior_best = max(bests[:-window])
    recent_best = max(bests[-window:])
    return recent_best < prior_best * (1 + min_gain_pct / 100)


def trend_per_week(sessions: Sequence[Session]) -> Optional[float]:
    """Least-squares slope of the estimated max over recent sessions, in kg per week.

    Returns None until there are at least 3 sessions spread over 2 weeks,
    because a slope from fewer points is mostly noise.
    """
    recent = list(sessions[-TREND_SESSIONS:])
    if len(recent) < TREND_MIN_SESSIONS:
        return None
    xs = [s.day.toordinal() for s in recent]
    if xs[-1] - xs[0] < TREND_MIN_DAYS:
        return None
    ys = [s.best_e1rm for s in recent]
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    spread = sum((x - mean_x) ** 2 for x in xs)
    slope_per_day = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / spread
    return slope_per_day * 7


def weight_increment(weight: float, equipment: str = "barbell") -> float:
    """The jump to suggest: 2.5 kg for most lifts, 1 kg for light ones.

    Dumbbell racks usually go up in 2.5 kg steps from 10 kg, so dumbbells
    only drop to 1 kg steps below that.
    """
    limit = SMALL_DUMBBELL_LIMIT if equipment == "dumbbell" else SMALL_WEIGHT_LIMIT
    return 2.5 if weight >= limit else 1.0


def deload_weight(weight: float, equipment: str = "barbell") -> float:
    """About 90% of ``weight``, rounded to a weight you can actually load."""
    increment = weight_increment(weight, equipment)
    target = round(weight * DELOAD_FACTOR / increment) * increment
    if target >= weight:
        target = weight - increment
    if target <= 0:
        return weight
    return round(target, 2)


@dataclass(frozen=True)
class Advice:
    """What to try next session.

    ``kind`` is one of "repeat", "add_weight", "add_rep" or "deload".
    """

    kind: str
    weight: float
    reps: int
    increment: float


@dataclass(frozen=True)
class Assessment:
    """Where an exercise stands. ``status`` is "baseline", "record", "plateau" or "building"."""

    status: str
    advice: Advice


def assess(sessions: Sequence[Session], equipment: str = "barbell") -> Assessment:
    """Decide the status of an exercise and suggest the next session.

    The suggestion is based on the best set of the latest session:

    * first session: repeat the weight and try one more rep
    * new record, or matched the best: add weight
    * plateau (see ``is_plateau``): drop to about 90% and build back up
    * otherwise: keep the weight and try one more rep
    """
    if not sessions:
        raise ValueError("need at least one session")

    best = sessions[-1].best_set
    increment = weight_increment(best.weight, equipment)
    more_reps = min(best.reps + 1, MAX_REPS)
    heavier = round(best.weight + increment, 2)

    if len(sessions) == 1:
        return Assessment("baseline", Advice("repeat", best.weight, more_reps, increment))

    bests = [s.best_e1rm for s in sessions]
    previous_best = max(bests[:-1])
    latest_best = bests[-1]

    if latest_best > previous_best + _EPSILON:
        return Assessment("record", Advice("add_weight", heavier, best.reps, increment))
    if is_plateau(bests):
        return Assessment("plateau", Advice("deload", deload_weight(best.weight, equipment), best.reps, increment))
    if latest_best >= previous_best - _EPSILON:
        return Assessment("building", Advice("add_weight", heavier, best.reps, increment))
    return Assessment("building", Advice("add_rep", best.weight, more_reps, increment))


@dataclass(frozen=True)
class ExerciseStats:
    """Everything the pages show about one exercise."""

    sessions: Tuple[Session, ...]
    records: Tuple[bool, ...]
    assessment: Assessment
    trend: Optional[float]

    @property
    def status(self) -> str:
        return self.assessment.status

    @property
    def advice(self) -> Advice:
        return self.assessment.advice

    @property
    def first(self) -> Session:
        return self.sessions[0]

    @property
    def latest(self) -> Session:
        return self.sessions[-1]

    @property
    def best_session(self) -> Session:
        """The session with the highest estimated max. The earliest wins a tie."""
        return max(self.sessions, key=lambda s: (s.best_e1rm, -s.day.toordinal()))

    @property
    def best_e1rm(self) -> float:
        return self.best_session.best_e1rm

    @property
    def heaviest_set(self) -> SetRecord:
        """The heaviest set ever lifted. More reps, then the earliest set, wins a tie."""
        return max(
            (s for session in self.sessions for s in session.working_sets),
            key=lambda s: (s.weight, s.reps, -s.day.toordinal(), -s.id),
        )

    @property
    def total_volume(self) -> float:
        return sum(session.volume for session in self.sessions)

    @property
    def total_sets(self) -> int:
        return sum(session.set_count for session in self.sessions)

    @property
    def record_count(self) -> int:
        return sum(self.records)

    @property
    def latest_record(self) -> Optional[Session]:
        """The most recent session that set a record, if any."""
        for session, is_record in zip(reversed(self.sessions), reversed(self.records)):
            if is_record:
                return session
        return None

    def spark_values(self, count: int = SPARKLINE_SESSIONS) -> List[float]:
        return [session.best_e1rm for session in self.sessions[-count:]]


def summarize(sets: Iterable[SetRecord], equipment: str = "barbell") -> Optional[ExerciseStats]:
    """Build the stats for one exercise, or return None if it has no sets."""
    sessions = group_sessions(sets)
    if not sessions:
        return None
    return ExerciseStats(
        sessions=tuple(sessions),
        records=tuple(record_flags(sessions)),
        assessment=assess(sessions, equipment),
        trend=trend_per_week(sessions),
    )


def week_start(day: date) -> date:
    """The Monday of the week that ``day`` falls in."""
    return day - timedelta(days=day.weekday())


def weekly_streak(days: Iterable[date], today: date) -> int:
    """How many weeks in a row (Monday to Sunday) include at least one workout.

    The current week only breaks the streak once it is over, so a streak
    still counts on Monday morning before you have trained.
    """
    weeks = {week_start(day) for day in days}
    current = week_start(today)
    if current not in weeks:
        current -= timedelta(weeks=1)
    streak = 0
    while current in weeks:
        streak += 1
        current -= timedelta(weeks=1)
    return streak


def workouts_this_week(days: Iterable[date], today: date) -> int:
    """How many different days this week (Monday to Sunday) had a workout."""
    this_week = week_start(today)
    return len({day for day in days if week_start(day) == this_week})
