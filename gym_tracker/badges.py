"""Badges: plates you earn for showing up, beating your best and hitting strength milestones.

Like analytics.py, everything here is a pure function of the data passed in:
an account's lifts and bodyweight, no database and no Flask. Badges aren't
stored. They're worked out from the logged sets every time, so workouts
logged before badges existed count straight away, and deleting a mistaken
set takes back any badge it earned.

Each badge is drawn as a medal. Its shape and emblem say what kind of badge it
is, its colour which group it's in, and its metal how hard it is: bronze, silver,
gold, then elite, in lime, for the hardest. Plate club badges are coloured like the plate
of their tier: green 10 kg, yellow 15 kg, blue 20 kg, then red 25 kg.

Strength badges only count barbell lifts, using the heaviest weight lifted
for at least one rep (not the estimated max), with the 20 kg bar included.
Lifts are recognised by name, and easier variations, like Romanian or trap
bar deadlifts, don't count. Bodyweight badges use the bodyweight on the
account page, because that's the only one the tracker knows.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Set, Tuple

from . import streaks
from .analytics import is_plateau, week_start, weekly_streak
from .formatting import estimate, volume_parts
from .formatting import weight as kg
from .lifts import Lift

_EPSILON = 1e-9
TIER_PLATES = {1: "10", 2: "15", 3: "20", 4: "25"}  # the plate colour of each tier
TIER_NAMES = {1: "Bronze", 2: "Silver", 3: "Gold", 4: "Elite"}  # the medal of each tier; elite is lime
# The medal's shape and the emblem on it, for each kind of badge.
SHAPES = {
    "workouts": "coin",
    "streak": "octagon",
    "day_streak": "hexagon",
    "records": "burst",
    "hat_trick": "burst",
    "plateau": "burst",
    "lift": "plate",
    "total": "plate",
    "bodyweight": "shield",
    "volume": "tile",
}
EMBLEMS = {
    "workouts": "dumbbell",
    "streak": "calendar",
    "day_streak": "flame",
    "records": "trophy",
    "hat_trick": "trophy",
    "bodyweight": "user",
}

# (key, title, what the group is about), in the order the badges page shows them.
GROUPS = (
    ("showing-up", "Showing up", "Coming back, week after week, is what makes everything else work."),
    ("records", "Records", "A record is any workout that beats your best estimated max on a lift."),
    (
        "plates",
        "Plate club",
        "Barbell squat, bench press, deadlift and overhead press, counting the 20 kg bar. "
        "Easier variations, like Romanian or trap bar deadlifts, don't count.",
    ),
    (
        "bodyweight",
        "Bodyweight club",
        "Lift a multiple of your bodyweight for at least one rep, on a barbell squat, bench press, "
        "deadlift or overhead press.",
    ),
    ("work", "Hard work", "Every set's weight times reps, added up."),
)

# The lifts strength badges look for, and how they read in a sentence.
FAMILIES = {"squat": "squat", "bench": "bench press", "deadlift": "deadlift", "press": "overhead press"}
SHORT_NAMES = {"squat": "squat", "bench": "bench", "deadlift": "deadlift", "press": "press"}  # for badge names
BIG_THREE = ("squat", "bench", "deadlift")

_NOT_DEADLIFT = {"romanian", "rdl", "rdls", "stiff", "straight", "sldl", "single", "trap", "hex", "rack", "block"}
_NOT_SQUAT = {
    "goblet", "split", "bulgarian", "pistol", "hack", "smith", "jump", "sissy", "belt", "cossack", "box", "half",
    "quarter", "partial",
}  # fmt: skip
_NOT_BENCH = {"decline", "smith", "machine", "dumbbell", "dumbbells", "db", "floor"}
_NOT_PRESS = {"push", "leg", "landmine", "machine", "smith", "dumbbell", "dumbbells", "db", "arnold", "bench"}
_PRESS_NAMES = ("overhead press", "ohp", "military press", "shoulder press", "strict press")


def lift_family(name: str, equipment: str) -> Optional[str]:
    """Which strength badge lift an exercise counts as, if any: squat, bench, deadlift or press."""
    if equipment != "barbell":
        return None
    words = re.findall(r"[a-z0-9]+", name.lower())
    found = set(words)
    text = f" {' '.join(words)} "
    if {"deadlift", "deadlifts"} & found or " dead lift " in text:
        return None if found & _NOT_DEADLIFT else "deadlift"
    if {"squat", "squats"} & found:
        return None if found & _NOT_SQUAT else "squat"
    if "bench" in found and ("press" in found or words == ["bench"]):
        return None if found & _NOT_BENCH else "bench"
    if any(f" {phrase} " in text for phrase in _PRESS_NAMES) or words == ["press"]:
        return None if found & _NOT_PRESS else "press"
    return None


@dataclass(frozen=True)
class Badge:
    id: str
    group: str
    name: str
    requirement: str
    tier: int  # 1 to 4, from green to red plates
    # how it's earned: workouts, streak, day_streak, records, hat_trick, plateau, lift, bodyweight, total, volume
    kind: str
    amount: float = 0  # the number to reach
    family: str = ""  # the lift, for lift and bodyweight badges
    label: str = ""  # printed on the plate, like "100" or "2×"
    unit: str = ""  # printed under the label, like "kg"
    icon: str = ""  # printed instead of a label

    @property
    def plate(self) -> str:
        return TIER_PLATES[self.tier]

    @property
    def metal(self) -> str:
        return TIER_NAMES[self.tier]

    @property
    def shape(self) -> str:
        return SHAPES[self.kind]

    @property
    def emblem(self) -> str:
        """The icon on the medal, if any. A badge with its own icon uses that."""
        return self.icon or EMBLEMS.get(self.kind, "")

    @property
    def ladder(self) -> Tuple[str, str]:
        """Badges on the same ladder are steps towards the same thing, like 10, 25 and 50 workouts."""
        return (self.kind, self.family)


def _times(multiple: float) -> str:
    return {1: "your bodyweight", 2: "twice your bodyweight"}.get(multiple, f"{kg(multiple)} times your bodyweight")


def _workouts(count: int, name: str, tier: int) -> Badge:
    requirement = "Log your first workout." if count == 1 else f"Log {count} workouts."
    return Badge(f"workouts-{count}", "showing-up", name, requirement, tier, "workouts", count, label=str(count))


def _streak(weeks: int, name: str, tier: int) -> Badge:
    requirement = f"Train at least once a week for {weeks} weeks in a row."
    return Badge(f"streak-{weeks}", "showing-up", name, requirement, tier, "streak", weeks, label=str(weeks), unit="wk")


def _day_streak(days: int, name: str, tier: int) -> Badge:
    requirement = f"Keep a {days}-day streak going: train without resting more than {streaks.REST_DAYS} days in a row."
    return Badge(
        f"days-{days}", "showing-up", name, requirement, tier, "day_streak", days, label=str(days), unit="days"
    )


def _records(count: int, name: str, tier: int) -> Badge:
    requirement = "Set your first personal record." if count == 1 else f"Set {count} personal records."
    return Badge(f"records-{count}", "records", name, requirement, tier, "records", count, label=str(count), unit="PR")


def _plates(family: str, plates: int, tier: int) -> Badge:
    weight = 20 + plates * 40
    words = {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five"}[plates]
    name = f"{words}-plate {SHORT_NAMES[family]}"
    side = "one 20 kg plate on each side" if plates == 1 else f"{words.lower()} 20 kg plates on each side"
    requirement = f"{FAMILIES[family].capitalize()} {weight} kg: {side}."
    return Badge(
        f"{family}-{weight}", "plates", name, requirement, tier, "lift", weight, family, label=str(weight), unit="kg"
    )


def _total(weight: int, tier: int) -> Badge:
    requirement = f"Your heaviest squat, bench press and deadlift add up to {weight} kg."
    return Badge(
        f"total-{weight}",
        "plates",
        f"{weight} kg club",
        requirement,
        tier,
        "total",
        weight,
        label=str(weight),
        unit="kg",
    )


def _bodyweight(family: str, multiple: float, tier: int, name: str = "") -> Badge:
    label = f"{kg(multiple)}×"
    name = name or f"{label} bodyweight {SHORT_NAMES[family]}"
    requirement = f"{FAMILIES[family].capitalize()} {_times(multiple)}."
    badge_id = f"bw-{family}-{kg(multiple).replace('.', '-')}"
    return Badge(badge_id, "bodyweight", name, requirement, tier, "bodyweight", multiple, family, label, unit="BW")


def _volume(tonnes: int, tier: int) -> Badge:
    requirement = f"Lift {tonnes} tonnes in total."
    return Badge(
        f"volume-{tonnes}",
        "work",
        f"{tonnes} tonnes",
        requirement,
        tier,
        "volume",
        tonnes * 1000,
        label=str(tonnes),
        unit="t",
    )


CATALOGUE: Tuple[Badge, ...] = (
    _workouts(1, "Day one", 1),
    _workouts(10, "Ten in the bank", 1),
    _workouts(25, "Regular", 2),
    _workouts(50, "Half century", 2),
    _workouts(100, "Century", 3),
    _workouts(250, "Lifer", 4),
    _streak(4, "Month strong", 1),
    _streak(12, "Three months straight", 2),
    _streak(26, "Half-year habit", 3),
    _streak(52, "Year of iron", 4),
    _day_streak(7, "Week on fire", 1),
    _day_streak(30, "Thirty days strong", 2),
    _day_streak(100, "Hundred-day fire", 3),
    _day_streak(365, "Unbroken year", 4),
    _records(1, "First PR", 1),
    _records(10, "On a roll", 1),
    _records(25, "Record breaker", 2),
    _records(50, "Record machine", 3),
    _records(100, "Hall of fame", 4),
    Badge(
        "hat-trick",
        "records",
        "Hat trick",
        "Set records on three different lifts in one workout.",
        2,
        "hat_trick",
        3,
        label="×3",
        unit="PR",
    ),
    Badge(
        "plateau-breaker",
        "records",
        "Plateau breaker",
        "Beat your best on a lift that had stalled for three workouts.",
        3,
        "plateau",
        icon="trending-up",
    ),
    _plates("bench", 1, 1),
    _plates("bench", 2, 3),
    _plates("bench", 3, 4),
    _plates("squat", 2, 2),
    _plates("squat", 3, 3),
    _plates("squat", 4, 4),
    _plates("deadlift", 3, 2),
    _plates("deadlift", 4, 3),
    _plates("deadlift", 5, 4),
    _plates("press", 1, 2),
    _total(300, 2),
    _total(400, 3),
    _total(500, 4),
    _bodyweight("bench", 1, 2, "Bodyweight bench"),
    _bodyweight("bench", 1.5, 4),
    _bodyweight("squat", 1.5, 2),
    _bodyweight("squat", 2, 3),
    _bodyweight("deadlift", 1.5, 1),
    _bodyweight("deadlift", 2, 3),
    _bodyweight("deadlift", 2.5, 4),
    _bodyweight("press", 1, 4, "Bodyweight press"),
    _volume(10, 1),
    _volume(50, 2),
    _volume(100, 3),
    _volume(500, 4),
)


@dataclass(frozen=True)
class Status:
    """Where one account stands on one badge."""

    badge: Badge
    earned_on: Optional[date] = None
    current: float = 0.0  # how far along, in the badge's own units
    target: float = 0.0  # what current has to reach; 0 when there's no number to show
    note: str = ""  # what's left to do, for a badge not earned yet
    needs_bodyweight: bool = False

    @property
    def earned(self) -> bool:
        return self.earned_on is not None

    @property
    def progress(self) -> float:
        """From 0 to 1. A badge not earned yet never shows as quite full."""
        if self.earned:
            return 1.0
        if self.target <= 0:
            return 0.0
        return max(0.0, min(0.97, self.current / self.target))

    @property
    def percent(self) -> float:
        return round(self.progress * 100, 1)


@dataclass(frozen=True)
class Collection:
    """Every badge, earned or not, in catalogue order."""

    statuses: Tuple[Status, ...]

    @property
    def earned(self) -> List[Status]:
        return [status for status in self.statuses if status.earned]

    @property
    def earned_ids(self) -> FrozenSet[str]:
        return frozenset(status.badge.id for status in self.earned)

    @property
    def count(self) -> int:
        return len(self.earned)

    @property
    def total(self) -> int:
        return len(self.statuses)

    def group(self, key: str) -> List[Status]:
        return [status for status in self.statuses if status.badge.group == key]

    @property
    def latest(self) -> Optional[Status]:
        """The most recently earned badge. The hardest wins a tie."""
        earned = self.earned
        if not earned:
            return None
        return max(earned, key=lambda status: (status.earned_on, status.badge.tier))

    def next_up(self, count: int = 3) -> List[Status]:
        """The badges closest to unlocking, at most one from each ladder."""
        order = {status.badge.id: index for index, status in enumerate(self.statuses)}
        candidates = sorted(
            (status for status in self.statuses if not status.earned and not status.needs_bodyweight),
            key=lambda status: (-status.progress, status.badge.tier, order[status.badge.id]),
        )
        chosen: List[Status] = []
        ladders: Set[Tuple[str, str]] = set()
        for status in candidates:
            if status.badge.ladder in ladders:
                continue
            ladders.add(status.badge.ladder)
            chosen.append(status)
            if len(chosen) == count:
                break
        return chosen


# ---------- Working out where someone stands ----------


def _kilos(value: float) -> str:
    """A weight with a non-breaking space, so "115 kg" never splits across lines."""
    return f"{kg(value)}\u00a0kg"


def _plural(count: float, word: str) -> str:
    return f"{kg(count)} {word}{'' if count == 1 else 's'}"


def _first_reaching(events: Iterable[Tuple[date, float]], target: float) -> Optional[date]:
    """The first day a running value reaches the target. Events must be oldest first."""
    for day, value in events:
        if value >= target - _EPSILON:
            return day
    return None


def _streaks_reached(days: Sequence[date]) -> Dict[int, date]:
    """For each streak length, the day it was first reached: the first workout of that week."""
    first_in_week: Dict[date, date] = {}
    for day in days:
        first_in_week.setdefault(week_start(day), day)
    reached: Dict[int, date] = {}
    run = 0
    previous: Optional[date] = None
    for week in sorted(first_in_week):
        run = run + 1 if previous is not None and (week - previous).days == 7 else 1
        previous = week
        reached.setdefault(run, first_in_week[week])
    return reached


def _running_totals(family_sets: Dict[str, List[Tuple[date, float]]]) -> List[Tuple[date, float]]:
    """The big three total after each day, once all three have been lifted."""
    events = sorted((day, family, weight) for family in BIG_THREE for day, weight in family_sets[family])
    best = dict.fromkeys(BIG_THREE, 0.0)
    totals: List[Tuple[date, float]] = []
    for day, family, weight in events:
        best[family] = max(best[family], weight)
        if all(best.values()):
            total = sum(best.values())
            if totals and totals[-1][0] == day:
                totals[-1] = (day, total)
            else:
                totals.append((day, total))
    return totals


def evaluate(
    lifts: Sequence[Lift], bodyweight: Optional[float], today: date, cardio: Iterable[date] = ()
) -> Collection:
    """Every badge in the catalogue, with when it was earned or how close it is.

    ``cardio`` is the days with cardio, which count towards workouts and streaks.
    """
    days = sorted({session.day for lift in lifts for session in lift.stats.sessions} | set(cardio))
    record_days = sorted(
        (session.day, index)
        for index, lift in enumerate(lifts)
        for session, is_record in zip(lift.stats.sessions, lift.stats.records)
        if is_record
    )

    records_by_day: Dict[date, Set[int]] = defaultdict(set)
    for day, index in record_days:
        records_by_day[day].add(index)
    hat_tricks = sorted(day for day, lifted in records_by_day.items() if len(lifted) >= 3)
    most_in_a_day = max((len(lifted) for lifted in records_by_day.values()), default=0)

    breaks = []
    for lift in lifts:
        bests = [session.best_e1rm for session in lift.stats.sessions]
        for index, (session, is_record) in enumerate(zip(lift.stats.sessions, lift.stats.records)):
            if is_record and is_plateau(bests[:index]):
                breaks.append(session.day)
    stalled = [lift for lift in lifts if lift.stats.status == "plateau"]

    family_sets: Dict[str, List[Tuple[date, float]]] = {family: [] for family in FAMILIES}
    for lift in lifts:
        family = lift_family(lift.exercise.name, lift.exercise.equipment)
        if family:
            family_sets[family].extend((session.day, session.top_set.weight) for session in lift.stats.sessions)
    for events in family_sets.values():
        events.sort()
    heaviest = {family: max((weight for _day, weight in events), default=0.0) for family, events in family_sets.items()}
    totals = _running_totals(family_sets)
    big_three_total = sum(heaviest[family] for family in BIG_THREE)
    missing = [FAMILIES[family] for family in BIG_THREE if not heaviest[family]]

    volume_by_day: Dict[date, float] = defaultdict(float)
    for lift in lifts:
        for session in lift.stats.sessions:
            volume_by_day[session.day] += session.volume
    cumulative: List[Tuple[date, float]] = []
    running = 0.0
    for day in sorted(volume_by_day):
        running += volume_by_day[day]
        cumulative.append((day, running))

    weeks_reached = _streaks_reached(days)
    streak_now = weekly_streak(days, today)
    day_streak = streaks.streak(days, today)

    def lift_note(family: str, target: float, intro: str = "") -> str:
        best = heaviest[family]
        if not best:
            return f"{intro}Log a barbell {FAMILIES[family]} to start."
        if best >= target - _EPSILON:
            return intro.strip()
        return f"{intro}Heaviest so far: {_kilos(best)}. {_kilos(round(target - best, 2))} to go."

    statuses = []
    for badge in CATALOGUE:
        kind, amount = badge.kind, badge.amount
        if kind == "workouts":
            earned = days[int(amount) - 1] if len(days) >= amount else None
            left = int(amount) - len(days)
            statuses.append(Status(badge, earned, len(days), amount, f"{_plural(left, 'more workout')} to go."))
        elif kind == "streak":
            note = (
                f"Current streak: {_plural(streak_now, 'week')}."
                if streak_now
                else "Train this week to start a streak."
            )
            statuses.append(Status(badge, weeks_reached.get(int(amount)), streak_now, amount, note))
        elif kind == "day_streak":
            if day_streak.days:
                note = f"Current streak: {_plural(day_streak.days, 'day')}."
                if day_streak.best_days > day_streak.days:
                    note += f" Best: {_plural(day_streak.best_days, 'day')}."
            else:
                note = "Log a workout to start a streak."
            statuses.append(Status(badge, streaks.reached(days, int(amount)), day_streak.days, amount, note))
        elif kind == "records":
            earned = record_days[int(amount) - 1][0] if len(record_days) >= amount else None
            left = int(amount) - len(record_days)
            note = f"{_plural(left, 'more record')} to go."
            statuses.append(Status(badge, earned, len(record_days), amount, note))
        elif kind == "hat_trick":
            note = (
                f"Best so far: records on {_plural(most_in_a_day, 'lift')} in one workout."
                if most_in_a_day
                else "Set your first record to get going."
            )
            statuses.append(Status(badge, hat_tricks[0] if hat_tricks else None, most_in_a_day, amount, note))
        elif kind == "plateau":
            if stalled:
                lift = stalled[0]
                note = (
                    f"{lift.exercise.name} has stalled. "
                    f"Beat an estimated max of {estimate(lift.stats.best_e1rm)}\u00a0kg to earn this."
                )
            else:
                note = "When a lift stalls for three workouts, beat your best to earn this."
            statuses.append(Status(badge, min(breaks) if breaks else None, note=note))
        elif kind == "lift":
            earned = _first_reaching(family_sets[badge.family], amount)
            statuses.append(Status(badge, earned, heaviest[badge.family], amount, lift_note(badge.family, amount)))
        elif kind == "total":
            earned = _first_reaching(totals, amount)
            if missing:
                note = f"Log a barbell {' and '.join(missing)} to complete your total."
            else:
                gap = _kilos(round(amount - big_three_total, 2))
                note = f"Your total so far: {_kilos(big_three_total)}. {gap} to go."
            statuses.append(Status(badge, earned, big_three_total, amount, note))
        elif kind == "bodyweight":
            if not bodyweight:
                note = "Add your bodyweight on your account page to track this."
                statuses.append(Status(badge, note=note, needs_bodyweight=True))
                continue
            target = round(bodyweight * amount, 2)
            earned = _first_reaching(family_sets[badge.family], target)
            note = lift_note(badge.family, target, intro=f"That's {_kilos(target)} for you. ")
            statuses.append(Status(badge, earned, heaviest[badge.family], target, note))
        elif kind == "volume":
            earned = _first_reaching(cumulative, amount)
            moved = volume_parts(running)
            note = f"{moved['value']}\u00a0{moved['unit']} lifted so far."
            statuses.append(Status(badge, earned, running, amount, note))
        else:  # pragma: no cover - every kind in the catalogue is handled above
            raise ValueError(f"Unknown badge kind: {kind}")
    return Collection(tuple(statuses))


# Other people never see these: with someone's heaviest lifts, they'd give away their bodyweight.
PRIVATE_GROUPS = ("bodyweight",)


def shared_collection(lifts: Sequence[Lift], today: date, cardio: Iterable[date] = ()) -> Collection:
    """The badges other people see on someone's profile: everything except bodyweight badges."""
    collection = evaluate(lifts, None, today, cardio)
    return Collection(tuple(status for status in collection.statuses if status.badge.group not in PRIVATE_GROUPS))


def showcase(collection: Collection) -> List[Status]:
    """Earned badges for a profile: the hardest first, then the most recent."""
    return sorted(collection.earned, key=lambda status: (-status.badge.tier, -status.earned_on.toordinal()))


def newly_earned(before: FrozenSet[str], after: Collection) -> List[Status]:
    """Badges earned in ``after`` that weren't in ``before``, hardest first."""
    fresh = [status for status in after.earned if status.badge.id not in before]
    return sorted(fresh, key=lambda status: -status.badge.tier)


def unlocked_message(statuses: Sequence[Status]) -> str:
    """The toast for new badges: "Badge unlocked: Two-plate squat." """
    names = [status.badge.name for status in statuses]
    if len(names) == 1:
        return f"Badge unlocked: {names[0]}."
    if len(names) <= 3:
        listed = ", ".join(names[:-1]) + f" and {names[-1]}"
    else:
        listed = ", ".join(names[:3]) + f" and {len(names) - 3} more"
    return f"{len(names)} badges unlocked: {listed}."
