"""Cardio: what kinds there are, checking the form, and how a session reads.

Cardio is logged by time, with a distance where that makes sense, so it's kept
apart from sets. It counts as training for streaks. No database and no Flask here.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from typing import Any, Dict, List, Mapping, Optional, Tuple

from .forms import FormErrors, _parse_day, _whole_number, name_key

MAX_MINUTES = 600


@dataclass(frozen=True)
class Ask:
    """One thing the form asks about, like a treadmill's speed."""

    key: str  # the box's name in the form
    label: str
    unit: str
    short: str  # over a small box on the day's plan
    least: float
    most: float
    step: float = 0  # how much a press of + adds, or 0 for a plain box
    start: float = 0  # where the first press of + starts
    whole: bool = False

    @property
    def setting(self) -> bool:
        """Something you set on the machine, so it's likely to be the same next time."""
        return self.step > 0


SPEED = Ask("speed", "Speed", "km/h", "km/h", 0.5, 30, 0.5, 8)
INCLINE = Ask("incline", "Incline", "%", "incline %", 0, 40, 0.5, 1)
STAIR_LEVEL = Ask("level", "Speed level", "", "level", 1, 25, 1, 5, True)  # StairMasters go to 20 or 25
RESISTANCE = Ask("level", "Resistance level", "", "level", 1, 100, 1, 5, True)
KM = Ask("km", "Distance", "km", "km", 0.01, 300)
METRES = Ask("metres", "Distance", "metres", "metres", 10, 100_000, whole=True)  # what rowing machines show
FLOORS = Ask("floors", "Floors climbed", "", "floors", 1, 2000, whole=True)
JUMPS = Ask("jumps", "Jumps", "", "jumps", 1, 50_000, whole=True)


@dataclass(frozen=True)
class Kind:
    key: str
    name: str
    picture: str  # in static/cardio, from RepDB
    source: str  # the picture's name in RepDB, for tools/copy_exercise_pictures.py
    asks: Tuple[Ask, ...]  # besides the time
    works_out: str = ""  # what follows from the answers: "distance", "pace", "speed" or "split"
    aliases: Tuple[str, ...] = ()

    @property
    def asked_about(self) -> str:
        """Like "time, speed and incline"."""
        names = ["time", *(ask.label.lower() for ask in self.asks)]
        return ", ".join(names[:-1]) + " and " + names[-1]


KINDS = (
    Kind(
        "treadmill",
        "Treadmill",
        "treadmill",
        "treadmill-running-main",
        (SPEED, INCLINE),
        "distance",
        ("Treadmill run", "Trademill"),
    ),
    Kind(
        "incline-walk",
        "Incline walk",
        "incline-walk",
        "incline-treadmill-walk-main",
        (replace(INCLINE, start=10), replace(SPEED, start=5)),
        "distance",
        ("12-3-30",),
    ),
    Kind("run", "Running", "run", "running-main", (KM,), "pace", ("Run", "Outdoor run")),
    Kind("jog", "Jogging", "run", "running-main", (KM,), "pace", ("Jog",)),
    Kind("walk", "Walking", "walk", "walking-main", (KM,), "pace", ("Walk",)),
    Kind(
        "stairs",
        "Stairmaster",
        "stairs",
        "stair-climber-main",
        (STAIR_LEVEL, FLOORS),
        "",
        ("Stair climber", "Stepmill", "Stairs"),
    ),
    Kind(
        "bike",
        "Exercise bike",
        "bike",
        "stationary-bike-main",
        (RESISTANCE, KM),
        "",
        ("Stationary bike", "Spin bike", "Spinning"),
    ),
    Kind("cycle", "Cycling", "cycle", "cycling-main", (KM,), "speed", ("Bike ride", "Cycle", "Bicycle")),
    Kind("elliptical", "Elliptical", "elliptical", "elliptical-trainer-main", (RESISTANCE, KM), "", ("Cross trainer",)),
    Kind(
        "rower",
        "Rowing machine",
        "rower",
        "rowing-machine-peak",
        (replace(RESISTANCE, most=20), METRES),
        "split",
        ("Rower", "Erg", "Rowing"),
    ),
    Kind("rope", "Jump rope", "rope", "jump-rope-main", (JUMPS,), "", ("Skipping", "Skipping rope")),
)
BY_KEY: Dict[str, Kind] = {kind.key: kind for kind in KINDS}


@dataclass(frozen=True)
class CardioEntry:
    """A session. ``kind`` is a key of BY_KEY. What the machine doesn't have, or wasn't filled in, is None."""

    kind: str
    day: date
    minutes: int
    km: Optional[float] = None
    speed: Optional[float] = None  # km/h
    incline: Optional[float] = None  # %
    level: Optional[int] = None
    floors: Optional[int] = None
    jumps: Optional[int] = None


def find(name: str) -> Optional[Kind]:
    """The kind of cardio with this name, however it's written."""
    wanted = name_key(name)
    return next((kind for kind in KINDS if wanted in {name_key(each) for each in (kind.name, *kind.aliases)}), None)


def parse(form: Mapping[str, object], today: date) -> CardioEntry:
    """Validate the cardio form. Raises FormErrors with every problem. Only the time has to be filled in."""
    errors: Dict[str, str] = {}
    kind = BY_KEY.get(str(form.get("kind", "")))
    if kind is None:
        errors["kind"] = "Choose what you did."
    day = _parse_day(form.get("session_date"), today, errors)
    minutes = _whole_number(str(form.get("minutes") or "").strip())
    if minutes is None or not 1 <= minutes <= MAX_MINUTES:
        errors["minutes"] = f"Enter the time in whole minutes, from 1 to {MAX_MINUTES}."
    answers: Dict[str, Any] = {}
    for ask in kind.asks if kind else ():
        typed = str(form.get(ask.key) or "").strip()
        if not typed:
            continue
        try:
            number = float(typed.replace(",", ".")) if not ask.whole else float(_whole_number(typed))
        except (TypeError, ValueError):
            number = -1.0
        if not ask.least <= number <= ask.most:  # also turns away "nan"
            name = "speed" if ask.key == "speed" else ask.label.lower()
            whole, unit = "a whole number " if ask.whole else "", f" {ask.unit}" if ask.unit else ""
            errors[ask.key] = f"The {name} needs to be {whole}from {ask.least:g} to {ask.most:,g}{unit}."
        else:
            answers[ask.key] = int(number) if ask.whole else round(number, 2)
    if errors:
        raise FormErrors(errors)
    if "metres" in answers:
        answers["km"] = answers.pop("metres") / 1000
    return CardioEntry(kind.key, day, minutes, **answers)


# ---------- How a session reads ----------


def described(minutes: int, km: Optional[float] = None) -> str:
    """Like "30 min, 5 km"."""
    hours, rest = divmod(minutes, 60)
    time = " ".join(part for part in (f"{hours} h" if hours else "", f"{rest} min" if rest else "") if part)
    return f"{time}, {km:g} km" if km else time


def distance(item: Any) -> Optional[float]:
    """How far a session went in km, worked out from the speed if that's what was asked."""
    if item.km:
        return item.km
    kind = BY_KEY.get(item.kind)
    if kind and kind.works_out == "distance" and item.speed:
        return round(item.speed * item.minutes / 60, 2)
    return None


def details(item: Any) -> List[str]:
    """What was filled in besides the time, like ["10 km/h", "2% incline"]."""
    kind = BY_KEY.get(item.kind)
    found = []
    if item.speed:
        found.append(f"{item.speed:g} km/h")
    if item.incline:
        found.append(f"{item.incline:g}% incline")
    if item.level:
        found.append(f"level {item.level}")
    if item.km:
        metres = kind is not None and METRES in kind.asks
        found.append(f"{round(item.km * 1000):,} m" if metres else f"{item.km:g} km")
    if item.floors:
        found.append(f"{item.floors:,} floor{'' if item.floors == 1 else 's'}")
    if item.jumps:
        found.append(f"{item.jumps:,} jump{'' if item.jumps == 1 else 's'}")
    return found


def summary(item: Any) -> str:
    """Like "30 min, 10 km/h, 2% incline"."""
    return ", ".join([described(item.minutes), *details(item)])


def worked_out(item: Any) -> str:
    """What follows from the numbers, like "about 5 km" or "6:00 per km". static/js/cardio.js does the same live."""
    kind, km = BY_KEY.get(item.kind), distance(item)
    if kind is None or not km:
        return ""
    if kind.works_out == "distance":
        return "" if item.km else f"about {round(km, 1):g} km"
    if kind.works_out == "speed":
        return f"{round(km / item.minutes * 60, 1):g} km/h on average"
    if kind.works_out in ("pace", "split"):
        part, name = (1, "km") if kind.works_out == "pace" else (0.5, "500 m")
        minutes, seconds = divmod(round(item.minutes * 60 / km * part), 60)
        return f"{minutes}:{seconds:02d} per {name}"
    return ""


def remembered(last: Any) -> Dict[str, str]:
    """What to fill in from last time: the time and the machine's settings, but not how far you got."""
    kind = BY_KEY.get(last.kind) if last else None
    if kind is None:
        return {}
    values = {ask.key: getattr(last, ask.key) for ask in kind.asks if ask.setting}
    return {"minutes": str(last.minutes), **{key: f"{value:g}" for key, value in values.items() if value is not None}}
