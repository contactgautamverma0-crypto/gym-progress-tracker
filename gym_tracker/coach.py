"""A training week made for someone: their goals, how many days they have, what gear, and what hurts.

Each day is a list of movements, like a squat or a row. For each one it takes the first exercise from an ordered
list that they have the gear for and that doesn't load a sore spot. No database and no Flask here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Sequence, Set, Tuple

from . import exercise_library as library
from . import injuries, supersets
from .lifts import Lift
from .week import WEEK, PlanDay

PLACES = {
    "gym": ("Gym", "Bars, machines and cables"),
    "home": ("Dumbbells at home", "Dumbbells and your own weight"),
    "none": ("No gear", "Just your own weight, anywhere"),
}
_GEAR = {"home": {"dumbbell", "bodyweight"}, "none": {"bodyweight"}}
# At home, there's no bench, bar to hang from, box or partner.
_NEEDS_MORE = re.compile(
    r"incline|decline|preacher|spider|chest-supported|bench|pullover|pull-up|chin-up|hang|dip|captain|toes-to-bar|"
    r"muscle-up|hyperextension|lever|nordic|box|step|sliding|pistol|shrimp|dragon|handstand|bulgarian|jump|concentration|"
    r"hip-thrust|inverted|rope|dumbbell-fly|skull"
)
FEW_DAYS, MOST_DAYS = 2, 6
WEEKDAYS = {2: (0, 3), 3: (0, 2, 4), 4: (0, 1, 3, 4), 5: (0, 1, 2, 4, 5), 6: (0, 1, 2, 3, 4, 5)}
NEW = 6  # months of lifting before barbells come first

MOVES: Dict[str, str] = {
    "squat": (
        "back-squat leg-press hack-squat goblet-squat smith-machine-squat belt-squat dumbbell-squat "
        "bodyweight-squat wall-sit"
    ),
    "legs2": (
        "leg-press front-squat hack-squat dumbbell-squat reverse-lunge sumo-squat bodyweight-reverse-lunge wall-sit"
    ),
    "single": (
        "walking-lunge bulgarian-split-squat reverse-lunge dumbbell-lunge split-squat lunge bodyweight-reverse-lunge"
    ),
    "hinge": (
        "romanian-deadlift deadlift dumbbell-romanian-deadlift cable-pull-through machine-hip-thrust "
        "dumbbell-deadlift single-leg-glute-bridge glute-bridge"
    ),
    "glutes": (
        "hip-thrust machine-hip-thrust barbell-glute-bridge cable-glute-kickback single-leg-glute-bridge "
        "glute-bridge frog-pump clamshell"
    ),
    "quads": "leg-extension single-leg-extension wall-sit",
    "hams": (
        "seated-leg-curl lying-leg-curl standing-leg-curl hamstring-walkout glute-bridge-march reverse-hyperextension"
    ),
    "calves": ("standing-calf-raise seated-calf-raise dumbbell-calf-raise single-leg-calf-raise bodyweight-calf-raise"),
    "press": (
        "bench-press dumbbell-bench-press machine-chest-press smith-machine-bench-press dumbbell-floor-press "
        "push-up knee-push-up wall-push-up"
    ),
    "incline": (
        "incline-dumbbell-press incline-bench-press smith-machine-incline-press incline-chest-press-machine "
        "dumbbell-squeeze-press wide-push-up incline-push-up"
    ),
    "fly": "cable-fly pec-deck dumbbell-fly dumbbell-squeeze-press diamond-push-up",
    "pulldown": (
        "lat-pulldown pull-up assisted-pull-up close-grip-lat-pulldown one-arm-lat-pulldown "
        "straight-arm-pulldown one-arm-dumbbell-row superman-pulldown"
    ),
    "row": (
        "barbell-row seated-cable-row chest-supported-dumbbell-row one-arm-dumbbell-row machine-row "
        "bent-over-dumbbell-row table-row superman"
    ),
    "row2": (
        "seated-cable-row machine-row chest-supported-t-bar-row one-arm-cable-row bent-over-dumbbell-row "
        "renegade-row reverse-snow-angel"
    ),
    "overhead": "overhead-press seated-dumbbell-press machine-shoulder-press dumbbell-shoulder-press pike-push-up",
    "side": "lateral-raise cable-lateral-raise machine-lateral-raise side-lying-lateral-raise",
    "rear": "face-pull reverse-pec-deck cable-reverse-fly dumbbell-reverse-fly prone-t-raise reverse-snow-angel",
    "biceps": "dumbbell-curl cable-curl barbell-curl machine-preacher-curl seated-dumbbell-curl",
    "biceps2": "hammer-curl rope-hammer-curl cross-body-hammer-curl incline-dumbbell-curl",
    "triceps": "triceps-pushdown machine-triceps-extension triceps-kickback close-grip-push-up",
    "triceps2": (
        "overhead-triceps-extension dumbbell-overhead-extension v-bar-pushdown close-grip-dumbbell-press sphinx-push-up"
    ),
    "core": "plank dead-bug pallof-press side-plank bird-dog heel-tap",
    "core2": "cable-crunch hanging-knee-raise lying-leg-raise crunch pallof-press dead-bug side-plank heel-tap",
}
DAY = {
    "full1": (("chest", "back", "legs"), "squat press row hinge side core"),
    "full2": (("chest", "back", "legs"), "hinge incline pulldown single rear core2"),
    "full3": (("back", "shoulders", "legs"), "legs2 overhead row2 hams biceps triceps core"),
    "upper1": (("chest", "back", "shoulders"), "press row overhead pulldown biceps triceps"),
    "upper2": (("chest", "back", "shoulders"), "incline pulldown side row2 rear biceps2 triceps2"),
    "lower1": (("legs", "abs"), "squat hinge quads hams calves core"),
    "lower2": (("legs", "abs"), "legs2 glutes single hams calves core2"),
    "push1": (("chest", "shoulders", "triceps"), "press overhead incline side triceps"),
    "push2": (("chest", "shoulders", "triceps"), "incline overhead fly side triceps2"),
    "pull1": (("back", "biceps"), "row pulldown rear biceps biceps2"),
    "pull2": (("back", "biceps"), "pulldown row2 rear biceps2 biceps"),
}
SPLIT = {
    2: ("full1", "full2"),
    3: ("full1", "full2", "full3"),
    4: ("upper1", "lower1", "upper2", "lower2"),
    5: ("upper1", "lower1", "push2", "pull2", "lower2"),
    6: ("push1", "pull1", "lower1", "push2", "pull2", "lower2"),
}
# When a sore spot empties a day, what to top it up with, easiest on the joints first.
TOP_UP = ("core", "core2", "glutes", "hams", "row2", "press", "rear", "biceps", "triceps", "calves", "quads")
SHORT = 4  # exercises


@dataclass(frozen=True)
class Wish:
    days: int
    place: str
    goals: Tuple[str, ...] = ()
    sore: Tuple[str, ...] = ()
    months: Optional[int] = None  # lifting, if they've said
    length: int = WEEK  # of the cycle to fill


def training_days(days: int, length: int) -> Tuple[int, ...]:
    """Which days of the cycle to train on, with the rest days spread out."""
    return WEEKDAYS[days] if length == WEEK else tuple(at * length // days for at in range(days))


def _has_gear(guide: library.Guide, place: str) -> bool:
    if place == "gym":
        return True
    if guide.slug == "table-row":
        return True
    return guide.equipment in _GEAR[place] and not _NEEDS_MORE.search(guide.slug)


def _choices(move: str, wish: Wish) -> List[library.Guide]:
    guides = [library.BY_SLUG[slug] for slug in MOVES[move].split()]
    fine = [each for each in guides if _has_gear(each, wish.place) and not injuries.strains(each, wish.sore)]
    if wish.place == "gym" and move in ("squat", "press", "row", "overhead", "hinge", "incline", "legs2"):
        if "strength" in wish.goals:
            fine.sort(key=lambda each: (each.slug != "deadlift", each.equipment != "barbell"))
        elif wish.months is None or wish.months < NEW:
            fine.sort(key=lambda each: each.equipment == "barbell")  # easier to learn, and no spotter needed
    if move == "pulldown" and (wish.months is None or wish.months < NEW):
        fine.sort(key=lambda each: each.slug == "pull-up")  # hard to do for sets when you're new
    return fine


def _pick(move: str, wish: Wish, today: List[library.Guide], used: Set[str]) -> List[library.Guide]:
    """One exercise for a movement: something new this week if there is anything, else the usual one again."""
    options = [each for each in _choices(move, wish) if each not in today]
    return [next((each for each in options if each.slug not in used), options[0])] if options else []


def _cardio(wish: Wish) -> List[str]:
    order = "incline-walk bike elliptical walk cycle rower" if wish.place == "gym" else "walk cycle"
    return [kind for kind in order.split() if not injuries.cardio_strains(kind, wish.sore)]


def make_week(wish: Wish, lifts: Sequence[Lift] = ()) -> List[PlanDay]:
    """Every day of the cycle, in order. In a week, Monday is first."""
    yours = {}
    for lift in lifts:
        guide = library.find(lift.exercise.name)
        if guide:
            yours.setdefault(guide.slug, lift.exercise.name)
    used: Set[str] = set()
    trained: Dict[int, PlanDay] = {}
    split = SPLIT[wish.days]
    for weekday, key in zip(training_days(wish.days, wish.length), split):
        parts, moves = DAY[key]
        today: List[library.Guide] = []

        for move in moves.split():
            today += _pick(move, wish, today, used)
        for move in TOP_UP:
            if len(today) >= SHORT:
                break
            today += _pick(move, wish, today, used)
        used.update(each.slug for each in today)
        groups = {each.group for each in today}
        kept = [part for part in parts if _group(part) in groups]
        if "core" in groups and "abs" not in kept and len(kept) < 2:
            kept.append("abs")
        names = tuple(yours.get(each.slug, each.name) for each in today)
        # New lifters learn each exercise on its own first.
        names, pairs = supersets.tidy(names, supersets.suggest(names) if (wish.months or 0) >= NEW else ())
        trained[weekday] = PlanDay(weekday, tuple(kept), names, (), wish.length, pairs)
    return _with_cardio(trained, wish)


def _group(part: str) -> str:
    return {"biceps": "arms", "triceps": "arms", "forearms": "arms", "abs": "core"}.get(part, part)


def _with_cardio(trained: Dict[int, PlanDay], wish: Wish) -> List[PlanDay]:
    """Cardio after lifting, and on days off, depending on what they're after."""
    kinds = _cardio(wish)
    after, off = 0, 0
    if kinds:
        if "lose" in wish.goals:
            after, off = len(trained), 2
        elif "maintain" in wish.goals or not wish.goals:
            after, off = 1, 1
        elif "gain" not in wish.goals:
            after = 1
    rotate = min(2, len(kinds)) if wish.place == "gym" else 1  # not everyone has a bike at home
    gentle = [kind for kind in ("walk", "bike", "cycle", "elliptical") if kind in kinds] or kinds
    week = []
    for weekday in range(wish.length):
        day = trained.get(weekday)
        if day is None:
            if off and weekday != wish.length - 1:  # one day with nothing at all
                off -= 1
                week.append(PlanDay(weekday, ("cardio",), (), (gentle[0],), wish.length))
            else:
                week.append(PlanDay(weekday, length=wish.length))
            continue
        if after:
            after -= 1
            day = replace(day, parts=(*day.parts, "cardio"), cardio=(kinds[weekday % rotate],))
        week.append(day)
    return week


def how_to_train(goals: Sequence[str]) -> str:
    """Sets, reps and rest for what they're after."""
    if "strength" in goals:
        return (
            "On your first lift or two, 3 to 5 sets of 3 to 6 heavy reps, resting 2 to 4 minutes. "
            "On the rest, 3 sets of 8 to 12."
        )
    if "muscle" in goals or "gain" in goals:
        return "3 or 4 sets of 6 to 12 reps, stopping when you could do about 2 more. Rest 1 to 2 minutes."
    if "lose" in goals:
        return "3 sets of 8 to 12 reps. Keep the weights as heavy as you can, as that's what holds on to muscle."
    return "2 or 3 sets of 8 to 12 reps, resting 1 to 2 minutes."
