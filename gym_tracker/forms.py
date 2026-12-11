"""Check what someone typed into the log form and turn it into clean values."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Dict, Mapping, Optional

MAX_NAME_LENGTH = 60
MAX_WEIGHT = 1000.0
MAX_REPS = 100
MAX_SETS = 20

# What an exercise is done with. It decides which picture the app draws.
EQUIPMENT = ("barbell", "dumbbell", "other")

_DATE_PATTERN = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class FormErrors(Exception):
    """Raised when the form can't be saved. ``errors`` maps each field to a message."""

    def __init__(self, errors: Dict[str, str]):
        super().__init__("; ".join(errors.values()))
        self.errors = errors


@dataclass(frozen=True)
class SetEntry:
    exercise: str
    day: date
    weight: float
    reps: int
    sets: int
    equipment: Optional[str] = None  # None when the form didn't say
    equipment_chosen: bool = False  # True when you picked it yourself, rather than a default


def clean_name(raw: object) -> str:
    """Trim the name and collapse repeated spaces, keeping the capitals as typed."""
    return " ".join(str(raw or "").split())


def name_key(name: str) -> str:
    """The key used to match names, so "Back  Squat" and "back squat" are one exercise."""
    return clean_name(name).lower()


def parse_entry(form: Mapping[str, object], today: date) -> SetEntry:
    """Validate the log form. Raises FormErrors listing every problem at once."""
    errors: Dict[str, str] = {}

    name = clean_name(form.get("exercise"))
    if not name:
        errors["exercise"] = "Enter an exercise name."
    elif len(name) > MAX_NAME_LENGTH:
        errors["exercise"] = f"Keep the name to {MAX_NAME_LENGTH} characters or fewer."

    day = _parse_day(form.get("session_date"), today, errors)
    weight = _parse_weight(form.get("weight"), errors)
    reps = _parse_count(form.get("reps"), "reps", 1, MAX_REPS, errors)
    sets = _parse_count(form.get("sets", "1"), "sets", 1, MAX_SETS, errors)
    equipment = parse_equipment(form.get("equipment"), errors)

    if errors:
        raise FormErrors(errors)
    assert day is not None and weight is not None and reps is not None and sets is not None
    return SetEntry(
        exercise=name,
        day=day,
        weight=weight,
        reps=reps,
        sets=sets,
        equipment=equipment,
        equipment_chosen=equipment is not None and str(form.get("equipment_touched", "")) == "1",
    )


def parse_equipment(raw: object, errors: Dict[str, str]) -> Optional[str]:
    """The equipment value, or None if none was sent. Unknown values are an error."""
    text = str(raw or "").strip()
    if not text:
        return None
    if text not in EQUIPMENT:
        errors["equipment"] = "Choose barbell, dumbbells or other."
        return None
    return text


def _parse_day(raw: object, today: date, errors: Dict[str, str]) -> Optional[date]:
    text = str(raw or "").strip()
    if not text:
        errors["session_date"] = "Choose the date of the workout."
        return None
    if not _DATE_PATTERN.match(text):
        errors["session_date"] = "Enter the date as YYYY-MM-DD."
        return None
    try:
        day = date.fromisoformat(text)
    except ValueError:
        errors["session_date"] = "That date doesn't exist. Check the day and month."
        return None
    if day > today:
        errors["session_date"] = "The date can't be in the future."
        return None
    if day.year < 1900:
        errors["session_date"] = "Enter a date from 1900 onwards."
        return None
    return day


def _parse_weight(raw: object, errors: Dict[str, str]) -> Optional[float]:
    text = str(raw or "").strip().replace(",", ".")
    if not text:
        errors["weight"] = "Enter the weight in kg."
        return None
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if math.isnan(value):
        errors["weight"] = "Enter the weight as a number, like 60 or 62.5."
        return None
    if value <= 0:
        errors["weight"] = "Weight must be more than 0 kg."
        return None
    if value > MAX_WEIGHT:
        errors["weight"] = f"Weight must be {MAX_WEIGHT:,.0f} kg or less."
        return None
    return round(value, 2)


def _parse_count(raw: object, field: str, low: int, high: int, errors: Dict[str, str]) -> Optional[int]:
    text = str(raw if raw is not None else "").strip()
    label = field.capitalize()
    if not text:
        errors[field] = f"Enter the number of {field}."
        return None
    if not (text.isascii() and text.isdigit()):
        errors[field] = f"{label} must be a whole number."
        return None
    value = int(text)
    if not low <= value <= high:
        errors[field] = f"{label} must be between {low} and {high}."
        return None
    return value
