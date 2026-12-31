"""Your workouts: the days they go round in, what each one trains and what you do on it.

Apart from plan.py, which suggests exercises, so the database can use it too.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Dict, FrozenSet, List, Tuple

from . import cardio

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
WEEK = 7
SHORTEST, LONGEST = 2, 14  # days before your workouts start again
A_MONDAY = date(2024, 1, 1)


HIPS = frozenset({"glutes", "side_glutes", "adductors"})


@dataclass(frozen=True)
class Part:
    key: str
    name: str
    group: str  # of the exercise library
    usual: int  # how many exercises to tick to begin with
    muscles: FrozenSet[str] = frozenset()  # only the group's exercises that mainly train these
    # Muscles the common exercises would leave out. One exercise for each group of them is ticked.
    also: Tuple[FrozenSet[str], ...] = ()


PARTS = (
    Part("chest", "Chest", "chest", 4),
    Part("back", "Back", "back", 4),
    Part("shoulders", "Shoulders", "shoulders", 4),
    Part("biceps", "Biceps", "arms", 3, frozenset({"biceps", "brachialis"})),
    Part("triceps", "Triceps", "arms", 3, frozenset({"triceps"})),
    Part("forearms", "Forearms", "arms", 2, frozenset({"forearms"})),
    Part("legs", "Legs", "legs", 6, also=(frozenset({"calves", "soleus"}), HIPS)),
    Part("abs", "Abs", "core", 3),
    Part("full", "Full body", "full", 4),
    Part("cardio", "Cardio", "", 1),
)
BY_KEY: Dict[str, Part] = {part.key: part for part in PARTS}


@dataclass(frozen=True)
class Cycle:
    """How many days your workouts take before they start again, and a date that was day 1.

    Most people's is a week. Then the days are called Monday to Sunday. Any other length is day 1, day 2 and so on.
    """

    length: int = WEEK
    start: date = A_MONDAY

    @property
    def weekly(self) -> bool:
        return self.length == WEEK

    def on(self, day: date) -> int:
        """Which day of the cycle a date is. The first is 0."""
        return (day - self.start).days % self.length

    def next_date(self, at: int, today: date) -> date:
        """When a day of the cycle comes round, from today on."""
        return today + timedelta(days=(at - self.on(today)) % self.length)


def make_cycle(length: int, at: int, today: date) -> Cycle:
    """A cycle where today is day ``at``. A week always starts on Monday."""
    return Cycle() if length == WEEK else Cycle(length, today - timedelta(days=at % length))


@dataclass(frozen=True)
class PlanDay:
    weekday: int  # which day of the cycle. In a week, 0 is Monday
    parts: Tuple[str, ...] = ()
    exercises: Tuple[str, ...] = ()  # names, as they'll be logged
    cardio: Tuple[str, ...] = ()  # keys of cardio.KINDS
    length: int = WEEK  # of the cycle it's in
    supersets: Tuple[Tuple[str, str], ...] = ()  # exercises done back to back

    @property
    def rest(self) -> bool:
        return not self.exercises and not self.cardio

    @property
    def day(self) -> str:
        return DAYS[self.weekday] if self.length == WEEK else f"Day {self.weekday + 1}"

    @property
    def title(self) -> str:
        """Like "Back and biceps"."""
        if self.rest:
            return "Rest day"
        names = [BY_KEY[key].name for key in self.parts if key in BY_KEY]
        if not names:
            return "Workout"
        names = [names[0]] + [name.lower() for name in names[1:]]
        return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}"

    @property
    def lines(self) -> List[str]:
        """The exercises in order, with supersets as "Cable curl + Triceps pushdown"."""
        firsts, seconds = dict(self.supersets), {second for _, second in self.supersets}
        return [
            f"{name} + {firsts[name]}" if name in firsts else name for name in self.exercises if name not in seconds
        ]

    @property
    def cardio_kinds(self) -> List[cardio.Kind]:
        return [cardio.BY_KEY[key] for key in self.cardio if key in cardio.BY_KEY]

    @property
    def count(self) -> int:
        return len(self.exercises) + len(self.cardio_kinds)


def this_week(plan: Dict[int, PlanDay], cycle: Cycle, today: date) -> Dict[int, PlanDay]:
    """What falls on each day of this week, Monday to Sunday, whatever the length of the cycle."""
    if cycle.weekly:
        return plan
    monday = today - timedelta(days=today.weekday())
    falls = {at: plan.get(cycle.on(monday + timedelta(days=at))) for at in range(WEEK)}
    return {at: replace(day, weekday=at, length=WEEK) for at, day in falls.items() if day}
