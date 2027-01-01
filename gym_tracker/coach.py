"""A training week made for someone: their goals, how many days they have, what gear, and what hurts.

Each day is a list of movements, like a squat or a row. For each one it takes the first exercise from an ordered
list that they have the gear for and that doesn't load a sore spot. No database and no Flask here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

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
# Ways to share the week out. Full body stops at 4 days, as more leaves no time to recover.
SPLITS: Dict[str, Dict[int, Tuple[str, ...]]] = {
    "full": {
        2: ("full1", "full2"),
        3: ("full1", "full2", "full3"),
        4: ("full1", "full2", "full3", "full1"),
    },
    "upper": {
        2: ("upper1", "lower1"),
        3: ("upper1", "lower1", "upper2"),
        4: ("upper1", "lower1", "upper2", "lower2"),
        5: ("upper1", "lower1", "upper2", "lower2", "upper1"),
        6: ("upper1", "lower1", "upper2", "lower2", "upper1", "lower1"),
    },
    "ppl": {
        3: ("push1", "pull1", "lower1"),
        4: ("push1", "pull1", "lower1", "upper1"),
        5: ("upper1", "lower1", "push2", "pull2", "lower2"),
        6: ("push1", "pull1", "lower1", "push2", "pull2", "lower2"),
    },
}
SPLIT_NAMES = {
    "full": ("Full body", "Every muscle, every workout"),
    "upper": ("Upper and lower", "Top half one day, legs the next"),
    "ppl": ("Push, pull, legs", "Chest day, back day, leg day"),
}
LEVELS = {
    "new": ("I'm new to this", "We'll keep it simple"),
    "back": ("Coming back after a break", "We'll ease you back in"),
    "learning": ("Less than a year", "Still learning the lifts"),
    "steady": ("1 to 3 years", "You know your way around"),
    "long": ("More than 3 years", "You know what works for you"),
}
MONTHS = {"new": 0, "back": 0, "learning": 3, "steady": 24, "long": 48}  # about, when that's all they've said
GENTLE = ("new", "back")  # fewer exercises each day
BEGINNERS = ("new", "back", "learning")
GENTLE_MOST = 5
STARTING = {
    "new": "Start light. Get the movement right first, then add weight.",
    "back": "Start well under what you used to lift, and build back up over a few weeks.",
}
FOCUS = {
    "chest": "Chest",
    "back": "Back",
    "shoulders": "Shoulders",
    "arms": "Arms",
    "legs": "Legs",
    "glutes": "Glutes",
    "abs": "Abs",
}
# What to add for a muscle they want more of, on the kinds of day it suits.
EXTRA: Dict[str, Dict[str, str]] = {
    "full": {
        "chest": "fly incline",
        "back": "row2 pulldown",
        "shoulders": "side rear",
        "arms": "biceps triceps",
        "legs": "quads hams",
        "glutes": "glutes",
        "abs": "core2 core",
    },
    "upper": {
        "chest": "fly incline",
        "back": "row2 pulldown",
        "shoulders": "side rear",
        "arms": "biceps2 triceps2",
        "abs": "core2 core",
    },
    "lower": {"legs": "quads hams", "glutes": "glutes", "abs": "core2 core"},
    "push": {"chest": "fly incline", "shoulders": "side", "arms": "triceps2 triceps", "abs": "core2 core"},
    "pull": {"back": "row2 pulldown", "shoulders": "rear", "arms": "biceps2 biceps", "abs": "core2 core"},
}
EXTRA_MOST = 2  # a day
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
    level: str = ""  # a key of LEVELS, if they've said
    split: str = ""  # a key of SPLITS, or whichever suits them best
    focus: Tuple[str, ...] = ()  # keys of FOCUS
    start: int = 0  # the day of the cycle their first workout is on

    @property
    def lifting(self) -> int:
        """Months of training to plan for. After a long break, that starts again."""
        if self.level == "back" or self.months is None:
            return MONTHS.get(self.level, 0)
        return self.months

    @property
    def days_on(self) -> Tuple[str, ...]:
        split = self.split if self.split in choices(self.days) else best(self.days, self.level)
        return SPLITS[split][self.days]


def choices(days: int) -> Tuple[str, ...]:
    """The splits that work on that many days."""
    return tuple(key for key, each in SPLITS.items() if days in each)


def best(days: int, level: str = "") -> str:
    """Full body while there are few days to fill. Push, pull, legs needs 5 or 6, and some practice first."""
    if days <= 3:
        return "full"
    return "upper" if days == 4 or level in BEGINNERS else "ppl"


def level_of(months: Optional[int]) -> str:
    """The level to start on for someone who has told us how long they've trained."""
    if months is None:
        return ""
    return "new" if months < 3 else "learning" if months < 12 else "steady" if months < 36 else "long"


def tidy_focus(sent: Iterable[str]) -> Tuple[str, ...]:
    chosen = set(sent)
    return tuple(key for key in FOCUS if key in chosen)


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
        elif wish.lifting < NEW:
            fine.sort(key=lambda each: each.equipment == "barbell")  # easier to learn, and no spotter needed
    if move == "pulldown" and wish.lifting < NEW:
        fine.sort(key=lambda each: each.slug == "pull-up")  # hard to do for sets when you're new
    return fine


def _pick(move: str, wish: Wish, today: List[library.Guide], used: Set[str]) -> List[library.Guide]:
    """One exercise for a movement: something new this week if there is anything, else the usual one again."""
    options = [each for each in _choices(move, wish) if each not in today]
    return [next((each for each in options if each.slug not in used), options[0])] if options else []


def _extra(key: str, wish: Wish, at: int, moves: Sequence[str]) -> List[Tuple[str, str]]:
    """What to add for the muscles they want more of, taking turns when there are more than fit in a day."""
    kinds, most = EXTRA[key.rstrip("123")], 1 if wish.level in GENTLE else EXTRA_MOST
    wanted = [part for part in wish.focus if part in kinds]
    turn = at * most % len(wanted) if len(wanted) > most else 0
    found = []
    for part in (wanted[turn:] + wanted[:turn])[:most]:
        options = kinds[part].split()
        fresh = [move for move in options if move not in moves] or options  # something the day doesn't have yet
        found.append((fresh[at % len(fresh)], part))
    return found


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
    for at, (day, key) in enumerate(zip(training_days(wish.days, wish.length), wish.days_on)):
        weekday = (day + wish.start) % wish.length
        parts, moves = DAY[key]
        today: List[library.Guide] = []

        main = moves.split()[: GENTLE_MOST if wish.level in GENTLE else None]
        for move in main:
            today += _pick(move, wish, today, used)
        for move, part in _extra(key, wish, at, main):
            today += _pick(move, wish, today, used)
            parts = (*parts, part) if part == "abs" and part not in parts else parts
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
        names, pairs = supersets.tidy(names, supersets.suggest(names) if wish.lifting >= NEW else ())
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
