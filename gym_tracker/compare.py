"""Comparing your lifts with one person who shares with you, and with group averages.

Plain functions over data that has already been loaded, so the rules are easy to test.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from .analytics import ExerciseStats
from .db import Exercise, LiftKey, User
from .formatting import date_long
from .forms import name_key
from .lifts import Lift
from .standards import level

# Height classes are 3 inches wide and lined up so 5'7" to 5'9" is one of them.
HEIGHT_BAND = 3
BAND_ANCHOR = 67  # 5'7" in inches
# A weight class is everyone within 5 kg of your bodyweight, either way.
WEIGHT_RANGE = 5.0
# An average needs this many other people, so nobody's own numbers can be picked out.
MIN_PEOPLE = 2

EPOCH_ORDINAL = date(1970, 1, 1).toordinal()


def lift_key(exercise: Exercise) -> LiftKey:
    return name_key(exercise.name), exercise.equipment


def height_band(height: int) -> Tuple[int, int]:
    """The first and last height, in inches, of the class ``height`` falls in."""
    low = BAND_ANCHOR + HEIGHT_BAND * ((height - BAND_ANCHOR) // HEIGHT_BAND)
    return low, low + HEIGHT_BAND - 1


def weight_range(bodyweight: float) -> Tuple[float, float]:
    return round(bodyweight - WEIGHT_RANGE, 1), round(bodyweight + WEIGHT_RANGE, 1)


def in_weight_class(me: User, other: User) -> bool:
    if me.bodyweight is None or other.bodyweight is None:
        return False
    return abs(other.bodyweight - me.bodyweight) <= WEIGHT_RANGE + 1e-9


def in_height_class(me: User, other: User) -> bool:
    if me.height is None or other.height is None:
        return False
    return height_band(me.height) == height_band(other.height)


def in_time_class(me: User, other: User, today: date) -> bool:
    mine, theirs = me.months_lifting(today), other.months_lifting(today)
    return mine is not None and theirs is not None and level(mine) == level(theirs)


@dataclass(frozen=True)
class Average:
    people: int
    value: Optional[float]  # None until enough people are in the group


def average(values: Sequence[float], min_people: int = MIN_PEOPLE) -> Average:
    if not values or len(values) < min_people:
        return Average(len(values), None)
    return Average(len(values), sum(values) / len(values))


@dataclass(frozen=True)
class GroupRow:
    """One of your lifts next to the average best of four groups of other people."""

    exercise: Exercise
    mine: float  # your best estimated max
    weight_class: Optional[Average]  # None until you enter your bodyweight
    height_class: Optional[Average]  # None until you enter your height
    everyone: Average
    time_class: Optional[Average] = None  # None until you enter how long you've been lifting

    @property
    def scale(self) -> float:
        """The biggest number in the row, so its bars share one scale."""
        groups = (self.weight_class, self.height_class, self.time_class, self.everyone)
        return max([self.mine] + [group.value for group in groups if group is not None and group.value is not None])


@dataclass(frozen=True)
class GroupSizes:
    everyone: int
    weight_class: Optional[int]  # None until you enter your bodyweight
    height_class: Optional[int]  # None until you enter your height
    demo: int  # how many of everyone are demo lifters
    time_class: Optional[int] = None  # None until you enter how long you've been lifting


def group_sizes(me: User, people: Mapping[int, User], today: date) -> GroupSizes:
    """How many other people are in each group, lifts or not."""
    others = list(people.values())
    return GroupSizes(
        everyone=len(others),
        weight_class=sum(in_weight_class(me, other) for other in others) if me.bodyweight is not None else None,
        height_class=sum(in_height_class(me, other) for other in others) if me.height is not None else None,
        demo=sum(other.is_demo for other in others),
        time_class=sum(in_time_class(me, other, today) for other in others) if me.lifting_since is not None else None,
    )


def compare_with_groups(
    me: User,
    lifts: Sequence[Lift],
    people: Mapping[int, User],
    bests: Mapping[LiftKey, Mapping[int, float]],
    today: date,
    min_people: int = MIN_PEOPLE,
) -> List[GroupRow]:
    """Each of your lifts with the averages of people who do the same lift.

    ``people`` is everyone else who counts in averages and ``bests`` is their
    best estimated max for each lift, both as loaded by the db module.
    """
    rows = []
    for lift in lifts:
        others = {
            person_id: value
            for person_id, value in bests.get(lift_key(lift.exercise), {}).items()
            if person_id in people
        }
        weight_class = height_class = time_class = None
        if me.bodyweight is not None:
            weight_class = average(
                [value for person_id, value in others.items() if in_weight_class(me, people[person_id])], min_people
            )
        if me.height is not None:
            height_class = average(
                [value for person_id, value in others.items() if in_height_class(me, people[person_id])], min_people
            )
        if me.lifting_since is not None:
            time_class = average(
                [value for person_id, value in others.items() if in_time_class(me, people[person_id], today)],
                min_people,
            )
        rows.append(
            GroupRow(
                exercise=lift.exercise,
                mine=lift.stats.best_e1rm,
                weight_class=weight_class,
                height_class=height_class,
                everyone=average(list(others.values()), min_people),
                time_class=time_class,
            )
        )
    return rows


@dataclass(frozen=True)
class Matchup:
    """A lift you both do, matched by name and equipment."""

    mine: Lift
    theirs: Lift

    @property
    def gap(self) -> float:
        """How far your best estimated max is ahead of theirs. Negative when behind."""
        return self.mine.stats.best_e1rm - self.theirs.stats.best_e1rm

    @property
    def scale(self) -> float:
        return max(self.mine.stats.best_e1rm, self.theirs.stats.best_e1rm)


def match_lifts(mine: Sequence[Lift], theirs: Sequence[Lift]) -> Tuple[List[Matchup], List[Lift]]:
    """Lifts you both do, in your order, and their lifts you don't do."""
    their_lifts = {lift_key(lift.exercise): lift for lift in theirs}
    my_keys = set()
    matchups = []
    for lift in mine:
        key = lift_key(lift.exercise)
        my_keys.add(key)
        if key in their_lifts:
            matchups.append(Matchup(lift, their_lifts[key]))
    return matchups, [lift for lift in theirs if lift_key(lift.exercise) not in my_keys]


def _series(stats: ExerciseStats) -> List[Dict[str, object]]:
    return [
        {
            "day": session.day.toordinal() - EPOCH_ORDINAL,
            "date": date_long(session.day),
            "e1rm": round(session.best_e1rm, 2),
            "weight": session.best_set.weight,
            "reps": session.best_set.reps,
        }
        for session in stats.sessions
    ]


def race_data(matchups: Sequence[Matchup], their_name: str) -> Dict[str, object]:
    """What the side-by-side chart needs: both people's estimated max for each shared lift."""
    return {
        "names": {"mine": "You", "theirs": their_name},
        "lifts": [
            {
                "name": matchup.mine.exercise.name,
                "mine": _series(matchup.mine.stats),
                "theirs": _series(matchup.theirs.stats),
            }
            for matchup in matchups
        ],
    }
