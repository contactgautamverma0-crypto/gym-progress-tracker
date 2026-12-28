"""Cardio: what kinds there are, checking the form, and how a session reads.

Cardio is logged by time, with a distance where that makes sense, so it's kept
apart from sets. It counts as training for streaks. No database and no Flask here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, Mapping, Optional, Tuple

from .forms import FormErrors, _parse_day, _whole_number, name_key

MAX_MINUTES = 600
MAX_KM = 300.0


@dataclass(frozen=True)
class Kind:
    key: str
    name: str
    picture: str  # in static/cardio, from RepDB
    source: str  # the picture's name in RepDB, for tools/copy_exercise_pictures.py
    distance: bool = True
    aliases: Tuple[str, ...] = ()


KINDS = (
    Kind("treadmill", "Treadmill", "treadmill", "treadmill-running-main", True, ("Treadmill run", "Trademill")),
    Kind(
        "incline-walk",
        "Incline walk",
        "incline-walk",
        "incline-treadmill-walk-main",
        True,
        ("12-3-30",),
    ),
    Kind("run", "Running", "run", "running-main", True, ("Run", "Outdoor run")),
    Kind("jog", "Jogging", "run", "running-main", True, ("Jog",)),
    Kind("walk", "Walking", "walk", "walking-main", True, ("Walk",)),
    Kind("stairs", "Stairmaster", "stairs", "stair-climber-main", False, ("Stair climber", "Stepmill", "Stairs")),
    Kind("bike", "Exercise bike", "bike", "stationary-bike-main", True, ("Stationary bike", "Spin bike", "Spinning")),
    Kind("cycle", "Cycling", "cycle", "cycling-main", True, ("Bike ride", "Cycle", "Bicycle")),
    Kind("elliptical", "Elliptical", "elliptical", "elliptical-trainer-main", True, ("Cross trainer",)),
    Kind("rower", "Rowing machine", "rower", "rowing-machine-peak", True, ("Rower", "Erg", "Rowing")),
    Kind("rope", "Jump rope", "rope", "jump-rope-main", False, ("Skipping", "Skipping rope")),
)
BY_KEY: Dict[str, Kind] = {kind.key: kind for kind in KINDS}


@dataclass(frozen=True)
class CardioEntry:
    kind: Kind
    day: date
    minutes: int
    km: Optional[float] = None


def find(name: str) -> Optional[Kind]:
    """The kind of cardio with this name, however it's written."""
    wanted = name_key(name)
    return next((kind for kind in KINDS if wanted in {name_key(each) for each in (kind.name, *kind.aliases)}), None)


def parse(form: Mapping[str, object], today: date) -> CardioEntry:
    """Validate the cardio form. Raises FormErrors with every problem."""
    errors: Dict[str, str] = {}
    kind = BY_KEY.get(str(form.get("kind", "")))
    if kind is None:
        errors["kind"] = "Choose what you did."
    day = _parse_day(form.get("session_date"), today, errors)
    minutes = _whole_number(str(form.get("minutes") or "").strip())
    if minutes is None or not 1 <= minutes <= MAX_MINUTES:
        errors["minutes"] = f"Enter the time in whole minutes, from 1 to {MAX_MINUTES}."
    km = None
    typed = str(form.get("km") or "").strip()
    if typed and kind is not None and kind.distance:
        try:
            km = float(typed.replace(",", "."))
        except ValueError:
            km = None
        if km is None or not 0.01 <= km <= MAX_KM:  # also turns away "nan"
            errors["km"] = f"Enter the distance in km, like 3.5, up to {MAX_KM:g}."
    if errors:
        raise FormErrors(errors)
    return CardioEntry(kind, day, minutes, round(km, 2) if km else None)


def described(minutes: int, km: Optional[float]) -> str:
    """Like "30 min, 5 km"."""
    hours, rest = divmod(minutes, 60)
    time = " ".join(part for part in (f"{hours} h" if hours else "", f"{rest} min" if rest else "") if part)
    return f"{time}, {km:g} km" if km else time
