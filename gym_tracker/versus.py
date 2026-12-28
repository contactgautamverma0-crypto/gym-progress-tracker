"""You against one person who shares with you: the score, what each of you trains, and the set that would beat them.

It also works out the drawings on the page: the muscle web, and the line on each record card. Plain
functions over data that has already been loaded, so the rules are easy to test.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from flask import Flask

from . import exercise_library as library
from .analytics import Session, estimated_1rm, weight_increment
from .compare import Matchup
from .lifts import Lift, LiftRecords, Totals, record_groups, strongest

LEVEL = 0.05  # kg; closer than this shows as the same number
MOST_REPS = 12  # estimates get rough above this, so a set to aim for stays under it
HEAVIEST_JUMP = 1.25  # and within this much of the weight you already use
MUSCLE_DAYS = 28
RECENT_DAYS = 14
CLEAR_LEAD = 3  # sets before a difference is worth pointing out


# ---------- The score ----------


@dataclass(frozen=True)
class Tally:
    """One total, side by side."""

    name: str
    mine: int
    theirs: int

    def share(self, value: int) -> float:
        return value / max(self.mine, self.theirs, 1)


def tallies(mine: Optional[Totals], theirs: Totals, my_badges: int, their_badges: int) -> List[Tally]:
    return [
        Tally("Workouts", mine.workouts if mine else 0, theirs.workouts),
        Tally("Day streak", mine.day_streak if mine else 0, theirs.day_streak),
        Tally("Badges", my_badges, their_badges),
        Tally("Records broken", mine.records if mine else 0, theirs.records),
    ]


@dataclass(frozen=True)
class Score:
    mine: int
    theirs: int


def score(totals: Iterable[Tally], matchups: Iterable[Matchup]) -> Score:
    """A point for each total and each shared lift you're ahead in. Ties give nobody a point."""
    gaps = [float(tally.mine - tally.theirs) for tally in totals]
    gaps += [matchup.gap if abs(matchup.gap) >= LEVEL else 0.0 for matchup in matchups]
    return Score(sum(gap > 0 for gap in gaps), sum(gap < 0 for gap in gaps))


# ---------- A set to aim for ----------


def set_to_beat(target: float, weight: float, reps: int, equipment: str) -> Optional[Tuple[float, int]]:
    """The nearest set to ``weight`` for ``reps`` that beats an estimated max of ``target``, as (weight, reps).

    More reps with the same weight if that's enough, then a bit more weight. None if it's too far off to
    aim for in one go.
    """
    step = weight_increment(weight, equipment)
    most = max(MOST_REPS, reps + 1)
    lifted = weight
    while lifted <= weight * HEAVIEST_JUMP + 1e-9:
        for count in range(1, most + 1):
            if estimated_1rm(lifted, count) >= target + LEVEL:
                return lifted, count
        lifted = round(lifted + step, 2)
        most = MOST_REPS
    return None


def next_record(board: LiftRecords) -> Optional[Tuple[float, int]]:
    """The nearest set that would beat a lift's record, as (weight, reps)."""
    best = board.best.best_set
    return set_to_beat(board.best.e1rm, best.weight, best.reps, board.lift.exercise.equipment)


def matchup_target(matchup: Matchup) -> Optional[Tuple[float, int]]:
    """What whoever is behind needs to go in front. For a tie, it's what you need."""
    behind, ahead = (matchup.theirs, matchup.mine) if matchup.gap >= LEVEL else (matchup.mine, matchup.theirs)
    best = behind.stats.best_session.best_set
    return set_to_beat(ahead.stats.best_e1rm, best.weight, best.reps, behind.exercise.equipment)


def most_history(matchups: Sequence[Matchup]) -> int:
    """Which shared lift to chart first: the one you've both done most, going by whoever has done it less."""
    counts = [(len(each.mine.stats.sessions), len(each.theirs.stats.sessions)) for each in matchups]
    return max(range(len(counts)), key=lambda at: (min(counts[at]), sum(counts[at]), -at), default=0)


# ---------- What you train ----------


@dataclass(frozen=True)
class MuscleShare:
    name: str
    mine: int  # sets
    theirs: int


MUSCLES = tuple((key, name) for key, name in library.GROUPS if key != "full")


def _sets_by_group(lifts: Sequence[Lift], today: date) -> Dict[str, int]:
    since = today - timedelta(days=MUSCLE_DAYS - 1)
    counts: Dict[str, int] = {}
    for lift in lifts:
        guide = library.find(lift.exercise.name)
        if guide is not None:
            done = sum(session.set_count for session in lift.stats.sessions if since <= session.day <= today)
            counts[guide.group] = counts.get(guide.group, 0) + done
    return counts


def muscle_split(mine: Sequence[Lift], theirs: Sequence[Lift], today: date) -> List[MuscleShare]:
    """Sets each of you did for each body part in the last four weeks. Empty if neither did any."""
    me, them = _sets_by_group(mine, today), _sets_by_group(theirs, today)
    split = [MuscleShare(name, me.get(key, 0), them.get(key, 0)) for key, name in MUSCLES]
    return split if any(part.mine or part.theirs for part in split) else []


def biggest_leads(split: Sequence[MuscleShare]) -> Tuple[Optional[MuscleShare], Optional[MuscleShare]]:
    """The body part you're furthest ahead on, and the one they are, if either is a clear lead."""
    if not split:
        return None, None
    mine = max(split, key=lambda part: part.mine - part.theirs)
    theirs = max(split, key=lambda part: part.theirs - part.mine)
    return (
        mine if mine.mine - mine.theirs >= CLEAR_LEAD else None,
        theirs if theirs.theirs - theirs.mine >= CLEAR_LEAD else None,
    )


# ---------- The days you trained ----------


@dataclass(frozen=True)
class DayPair:
    day: date
    mine: bool
    theirs: bool


def training_days(lifts: Sequence[Lift], cardio: Iterable[date]) -> Set[date]:
    return {session.day for lift in lifts for session in lift.stats.sessions} | set(cardio)


def recent_days(mine: Set[date], theirs: Set[date], today: date) -> List[DayPair]:
    days = [today - timedelta(days=back) for back in range(RECENT_DAYS - 1, -1, -1)]
    return [DayPair(day, day in mine, day in theirs) for day in days]


# ---------- Drawings ----------

WEB_CENTRE = (168, 142)
WEB_RADIUS = 96


def _web_point(at: int, share: float, spokes: int) -> Tuple[float, float]:
    angle = 2 * math.pi * at / spokes
    return (
        round(WEB_CENTRE[0] + WEB_RADIUS * share * math.sin(angle), 1),
        round(WEB_CENTRE[1] - WEB_RADIUS * share * math.cos(angle), 1),
    )


def _path(points: Iterable[Tuple[float, float]], closed: bool = False) -> str:
    return "M" + "L".join(f"{x} {y}" for x, y in points) + ("Z" if closed else "")


def muscle_web(split: Sequence[MuscleShare]) -> Optional[Dict[str, object]]:
    """The muscle chart: a web with a spoke for each body part, and a shape for each of you."""
    if not split:
        return None
    count = len(split)
    most = max(max(part.mine, part.theirs) for part in split)
    labels = []
    for at, part in enumerate(split):
        x, y = _web_point(at, 1.2, count)
        side = x - WEB_CENTRE[0]
        anchor = "middle" if abs(side) < 5 else "start" if side > 0 else "end"
        if anchor == "middle":
            y += -8 if y < WEB_CENTRE[1] else 8
        labels.append({"part": part, "x": x, "y": round(y, 1), "anchor": anchor})
    return {
        "rings": [_path((_web_point(at, ring / 3, count) for at in range(count)), closed=True) for ring in (1, 2, 3)],
        "spokes": [_path([WEB_CENTRE, _web_point(at, 1, count)]) for at in range(count)],
        "mine": _path((_web_point(at, part.mine / most, count) for at, part in enumerate(split)), closed=True),
        "theirs": _path((_web_point(at, part.theirs / most, count) for at, part in enumerate(split)), closed=True),
        "labels": labels,
    }


LINE_SIZE = (334, 150)
_STEPS = (1, 2, 5, 10, 20, 25, 50, 100, 200, 500)


def record_line(sessions: Sequence[Session], records: Sequence[bool]) -> Optional[Dict[str, object]]:
    """A lift's estimated max over time, for its record card. None until there are two workouts."""
    if len(sessions) < 2:
        return None
    width, height = LINE_SIZE
    left, right, top, bottom = 40, 16, 24, 26
    values = [session.best_e1rm for session in sessions]
    low, high = min(values), max(values)
    step = next((size for size in _STEPS if (high - low) / size <= 3), _STEPS[-1])
    floor = math.floor(low / step) * step
    ceiling = max(math.ceil(high / step) * step, floor + step)
    first = sessions[0].day
    span = (sessions[-1].day - first).days

    def x(day: date) -> float:
        return round(left + (width - left - right) * (day - first).days / span, 1)

    def y(value: float) -> float:
        return round(top + (height - top - bottom) * (1 - (value - floor) / (ceiling - floor)), 1)

    best = max(range(len(values)), key=lambda at: (values[at], -at))
    points = [
        {"x": x(session.day), "y": y(value), "record": record or at == 0}
        for at, (session, value, record) in enumerate(zip(sessions, values, records))
    ]
    return {
        "width": width,
        "height": height,
        "left": left,
        "right": width - right,
        "ticks": [{"value": value, "y": y(value)} for value in range(floor, ceiling + 1, step)],
        "path": _path((point["x"], point["y"]) for point in points),
        "points": points,
        "best": {
            "x": min(max(points[best]["x"], left + 20), width - right - 20),
            "y": round(points[best]["y"] - 11, 1),
            "value": values[best],
        },
        "from": first,
        "to": sessions[-1].day,
    }


def register(app: Flask) -> None:
    """What the record cards need, for any page that shows them."""
    app.add_template_global(library.find, "guide_for")
    app.add_template_global(next_record)
    app.add_template_global(record_groups)
    app.add_template_global(record_line)
    app.add_template_global(strongest)
