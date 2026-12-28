"""The body map: which part of it each muscle belongs to, what you've trained, and what to call a workout.

The library names 23 muscles, which is more than anyone wants to pick from. The body map
groups them into 15 areas, one for each shape in static/body.svg.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, Iterable, List, Sequence, Tuple

from . import exercise_library as library
from .lifts import Lift

WEEK = 7  # days that count as "this week" on the body map
# Sets in a week as the area's main job, from which it's drawn brighter.
BRIGHT_SETS = 5
FULL_SETS = 10


def areas_worked(names: Iterable[str]) -> Tuple[List[str], List[str]]:
    """The areas these exercises mainly train, and the ones they only help with, in body-map order."""
    main, helped = set(), set()
    for name in names:
        guide = library.find(name)
        if guide:
            main.update(guide.areas)
            helped.update(guide.helped_areas)
    order = library.AREA_NAMES
    return [area for area in order if area in main], [area for area in order if area in helped - main]


@dataclass(frozen=True)
class AreaWeek:
    """One area's week on the body map."""

    key: str
    name: str
    sets: int  # sets of exercises that mainly train it
    helped: int  # sets of exercises where it only helps

    @property
    def level(self) -> int:
        """How bright to draw it: 0 is untouched, 1 only helped, then 2 to 4 for more and more sets."""
        if self.sets >= FULL_SETS:
            return 4
        if self.sets >= BRIGHT_SETS:
            return 3
        if self.sets:
            return 2
        return 1 if self.helped else 0


@dataclass(frozen=True)
class MuscleWeek:
    areas: Tuple[AreaWeek, ...]
    unknown: Tuple[str, ...]  # lifts you did that the library doesn't have, so they're not counted

    @property
    def trained(self) -> List[AreaWeek]:
        """Areas you've trained, most sets first."""
        return sorted((area for area in self.areas if area.sets), key=lambda area: -area.sets)

    @property
    def missed(self) -> List[AreaWeek]:
        """Areas nothing has mainly trained this week."""
        return [area for area in self.areas if not area.sets]

    def level(self, key: str) -> int:
        return next((area.level for area in self.areas if area.key == key), 0)


def muscle_week(lifts: Sequence[Lift], today: date) -> MuscleWeek:
    """What the last ``WEEK`` days have trained, counted in sets."""
    since = today - timedelta(days=WEEK - 1)
    sets: Dict[str, int] = {}
    helped: Dict[str, int] = {}
    unknown = []
    for lift in lifts:
        done = sum(session.set_count for session in lift.stats.sessions if since <= session.day <= today)
        if not done:
            continue
        guide = library.find(lift.exercise.name)
        if guide is None:
            unknown.append(lift.exercise.name)
            continue
        for area in guide.areas:
            sets[area] = sets.get(area, 0) + done
        for area in guide.helped_areas:
            helped[area] = helped.get(area, 0) + done
    return MuscleWeek(
        areas=tuple(AreaWeek(key, name, sets.get(key, 0), helped.get(key, 0)) for key, name in library.AREAS),
        unknown=tuple(unknown),
    )


# ---------- Naming a workout ----------

# Which day each area belongs to, for "Push day", "Pull day" and "Leg day".
_SPLIT = {
    "chest": "push",
    "shoulders": "push",
    "triceps": "push",
    "back": "pull",
    "traps": "pull",
    "biceps": "pull",
    "forearms": "pull",
    "lower_back": "pull",
    "glutes": "legs",
    "quads": "legs",
    "hamstrings": "legs",
    "adductors": "legs",
    "calves": "legs",
    "abs": "core",
    "obliques": "core",
}
_ARMS = {"biceps", "triceps", "forearms"}
_MOSTLY = 0.75  # this much of a workout decides its name


def _split(guide: library.Guide) -> str:
    """Push, pull, legs or core. Face pulls and reverse flies train rear shoulders, so they're pulls."""
    if guide.primary[0] == "rear_delts":
        return "pull"
    return _SPLIT[guide.areas[0]]


def workout_title(done: Sequence[Tuple[str, int]]) -> str:
    """A name for a workout, like "Push day", from its exercises and how many sets of each.

    Deadlifts train legs and back, so they count as pulls on a pull day and as
    legs otherwise. Full-body moves, like kettlebell swings, fit in with any day.
    With nothing to go on, it's just "Workout".
    """
    if len(done) == 1:
        return done[0][0]
    known = [(library.find(name), sets) for name, sets in done]
    total = sum(sets for _, sets in known)
    known = [(guide, sets) for guide, sets in known if guide]
    if not known or sum(sets for _, sets in known) < total / 2:
        return "Workout"
    total = sum(sets for _, sets in known)
    whole = sum(sets for guide, sets in known if guide.group == "full")
    if whole >= total * _MOSTLY:
        return "Full body"
    known = [(guide, sets) for guide, sets in known if guide.group != "full"]
    total -= whole

    counts = {"push": 0, "pull": 0, "legs": 0, "core": 0}
    either = 0
    areas: Dict[str, int] = {}
    for guide, sets in known:
        if guide.group == "back" and _split(guide) == "legs":  # deadlifts
            either += sets
        else:
            counts[_split(guide)] += sets
            areas[guide.areas[0]] = areas.get(guide.areas[0], 0) + sets
    if total == either:
        return "Workout"
    counts["pull" if counts["pull"] >= (total - either) * _MOSTLY else "legs"] += either

    def mostly(sets: float) -> bool:
        return sets >= total * _MOSTLY

    if mostly(sum(sets for area, sets in areas.items() if area in _ARMS)):
        return "Arm day"
    for area, title in (("chest", "Chest day"), ("shoulders", "Shoulder day"), ("back", "Back day")):
        if areas.get(area, 0) == total:
            return title
    for key, title in (("legs", "Leg day"), ("push", "Push day"), ("pull", "Pull day"), ("core", "Core day")):
        if mostly(counts[key]):
            return title
    if mostly(counts["push"] + counts["pull"]):
        return "Upper body"
    return "Full body"
