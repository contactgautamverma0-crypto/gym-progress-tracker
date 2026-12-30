"""One day of your training plan: the parts it's made of and what you do on it.

Apart from plan.py, which suggests exercises, so the database can use it too.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, FrozenSet, List, Tuple

from . import cardio

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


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
class PlanDay:
    weekday: int  # 0 is Monday
    parts: Tuple[str, ...] = ()
    exercises: Tuple[str, ...] = ()  # names, as they'll be logged
    cardio: Tuple[str, ...] = ()  # keys of cardio.KINDS

    @property
    def rest(self) -> bool:
        return not self.exercises and not self.cardio

    @property
    def day(self) -> str:
        return DAYS[self.weekday]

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
    def cardio_kinds(self) -> List[cardio.Kind]:
        return [cardio.BY_KEY[key] for key in self.cardio if key in cardio.BY_KEY]

    @property
    def count(self) -> int:
        return len(self.exercises) + len(self.cardio_kinds)
