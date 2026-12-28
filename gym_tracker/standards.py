"""What people like you usually squat, bench press and deadlift.

Two answers, both for one rep:

- **For your time lifting.** Santos Junior and others (Strength and
  Conditioning Journal, 2021) sort lifters into four levels, by how long
  they've trained without a long break and by how much they lift for their
  bodyweight. Matching the two gives the range to expect for your time.
- **People who compete.** The middle lift of everyone in the same sex, age
  group and bodyweight, from OpenPowerlifting's public results. The file is
  made by ``tools/build_strength.py``.

Nobody publishes numbers by height. It's only used to keep the first answer
fair: extra fat doesn't lift, so past a BMI of 30 the bodyweight at that BMI
counts instead. Under-18s get neither. No database and no Flask here.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

from .badges import FAMILIES, lift_family
from .db import User
from .lifts import Lift
from .targets import ADULT, CM_PER_INCH

LIFTS = ("squat", "bench", "deadlift")
FAIR_BMI = 30.0

# The shortest time for each level, in months, and what to call it.
LEVELS = ((0, "under 2 months"), (2, "2 to 12 months"), (12, "1 to 3 years"), (36, "3 years or more"))

# The most each level lifts, in times bodyweight. The last level is anything past the third.
CEILINGS: Dict[str, Dict[str, Tuple[float, float, float]]] = {
    "male": {"bench": (0.6, 1.0, 1.2), "squat": (0.8, 1.2, 1.5), "deadlift": (1.0, 1.5, 1.8)},
    "female": {"bench": (0.4, 0.6, 0.8), "squat": (0.6, 1.0, 1.3), "deadlift": (0.8, 1.2, 1.6)},
}

DATA = Path(__file__).with_name("data") / "strength.csv"


def level(months: int) -> int:
    """Which of LEVELS a time lifting falls in."""
    return max(index for index, (start, _) in enumerate(LEVELS) if months >= start)


@dataclass(frozen=True)
class Typical:
    """What's usual for one lift, in kg, next to your best."""

    lift: str
    low: float  # 0 for someone just starting
    high: Optional[float]  # None when there's no top to the range
    competitors: Optional[float]  # None if too few compete at your size and age
    mine: Optional[float]  # your best estimated max, or None if you haven't logged it

    @property
    def name(self) -> str:
        return FAMILIES[self.lift].capitalize()

    @property
    def gap(self) -> Optional[float]:
        """How far you are above the range, or below it (negative). 0 inside it."""
        if self.mine is None:
            return None
        if self.mine < self.low:
            return self.mine - self.low
        return max(0.0, self.mine - self.high) if self.high is not None else 0.0

    @property
    def scale(self) -> float:
        return max(self.low, self.high or 0.0, self.competitors or 0.0, self.mine or 0.0) * 1.1


@lru_cache(maxsize=1)
def _competitors() -> Dict[Tuple[str, int], List[Tuple[float, Dict[str, float]]]]:
    """For each sex and age group, the middle lifts at each bodyweight."""
    found: Dict[Tuple[str, int], List[Tuple[float, Dict[str, float]]]] = {}
    with open(DATA, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            lifts = {lift: float(row[lift]) for lift in LIFTS}
            found.setdefault((row["sex"], int(row["age_from"])), []).append((float(row["bodyweight"]), lifts))
    return found


def competitors_lift(lift: str, sex: str, age: int, bodyweight: float) -> Optional[float]:
    """The middle lift of people who compete, or None if there are too few like you."""
    ages = [start for known, start in _competitors() if known == sex and start <= age]
    if not ages:
        return None
    rows = _competitors()[sex, max(ages)]
    if not rows[0][0] - 5 <= bodyweight <= rows[-1][0] + 5:
        return None
    if bodyweight <= rows[0][0]:
        return rows[0][1][lift]
    for (weight, lifts), (next_weight, next_lifts) in zip(rows, rows[1:]):
        if bodyweight <= next_weight:
            share = (bodyweight - weight) / (next_weight - weight)
            return lifts[lift] + share * (next_lifts[lift] - lifts[lift])
    return rows[-1][1][lift]


def best_lifts(lifts: Iterable[Lift]) -> Dict[str, float]:
    """Your best estimated max on a barbell squat, bench press and deadlift, whatever you call them."""
    bests: Dict[str, float] = {}
    for lift in lifts:
        family = lift_family(lift.exercise.name, lift.exercise.equipment)
        if family in LIFTS:
            bests[family] = max(bests.get(family, 0.0), lift.stats.best_e1rm)
    return bests


def typical(
    *,
    bodyweight: Optional[float],
    height: Optional[int],  # inches
    age: Optional[int],
    sex: Optional[str],
    months: Optional[int],  # time lifting
    bests: Mapping[str, float],  # your best estimated max for each of LIFTS you've logged
) -> List[Typical]:
    """What's usual for you on each lift. Empty if something is missing or you're under 18."""
    if bodyweight is None or age is None or months is None or sex not in CEILINGS or age < ADULT:
        return []
    counts = bodyweight
    if height is not None:
        counts = min(bodyweight, FAIR_BMI * (height * CM_PER_INCH / 100) ** 2)
    mine = level(months)
    rows = []
    for lift in LIFTS:
        steps = CEILINGS[sex][lift]
        rows.append(
            Typical(
                lift=lift,
                low=steps[mine - 1] * counts if mine else 0.0,
                high=steps[mine] * counts if mine < len(steps) else None,
                competitors=competitors_lift(lift, sex, age, bodyweight),
                mine=bests.get(lift),
            )
        )
    return rows


@dataclass(frozen=True)
class Comparison:
    """What to show someone: the usual lifts, or what's stopping them."""

    typical: List[Typical]
    missing: List[str]  # the details still needed
    under_age: bool
    time: Optional[str]  # like "1 to 3 years"

    def lift(self, family: Optional[str]) -> Optional[Typical]:
        return next((row for row in self.typical if row.lift == family), None)


def compare(user: User, lifts: Iterable[Lift], today: date) -> Comparison:
    months, age = user.months_lifting(today), user.age(today)
    needed = (("weight", user.bodyweight), ("age", age), ("sex", user.sex), ("time lifting", months))
    return Comparison(
        typical=typical(
            bodyweight=user.bodyweight,
            height=user.height,
            age=age,
            sex=user.sex,
            months=months,
            bests=best_lifts(lifts),
        ),
        missing=[name for name, value in needed if value is None],
        under_age=age is not None and age < ADULT,
        time=LEVELS[level(months)][1] if months is not None else None,
    )
