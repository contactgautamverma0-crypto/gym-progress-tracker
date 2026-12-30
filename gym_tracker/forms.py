"""Check what someone typed into the log form and turn it into clean values."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from . import targets

MAX_NAME_LENGTH = 60
MAX_WEIGHT = 1000.0
MAX_REPS = 100
MAX_SETS = 20
MAX_DROPS = 3  # after one set
MAX_REST = 30 * 60  # seconds; longer than that and it's another workout

# Bodyweight in kg and height in feet and inches, for the averages page.
MIN_BODYWEIGHT = 30.0
MAX_BODYWEIGHT = 300.0
MIN_FEET = 4
MAX_FEET = 7
MIN_HEIGHT = MIN_FEET * 12  # inches
MAX_HEIGHT = MAX_FEET * 12 + 11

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
    drops: Tuple[Tuple[float, int], ...] = ()  # (weight, reps) of each drop after the last set
    rest: Optional[int] = None  # seconds rested before the first set, from the timer
    warmup: bool = False


def clean_name(raw: object) -> str:
    """Trim the name and collapse repeated spaces, keeping the capitals as typed."""
    return " ".join(str(raw or "").split())


def name_key(name: str) -> str:
    """The key used to match names, so "Back  Squat" and "back squat" are one exercise."""
    return clean_name(name).lower()


def parse_entry(form: Mapping[str, object], today: date, drops: Sequence[Tuple[str, str]] = ()) -> SetEntry:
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
    dropped = _parse_drops(drops, weight, errors)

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
        drops=dropped,
        rest=_parse_rest(form.get("rest")),
        warmup=str(form.get("warmup", "")) == "1",
    )


def parse_partner(form: Mapping[str, object], entry: SetEntry) -> Optional[SetEntry]:
    """The other half of a superset, or None if there isn't one. It has the same date and number of sets."""
    if not any(str(form.get(f"partner_{field}") or "").strip() for field in ("exercise", "weight", "reps")):
        return None
    errors: Dict[str, str] = {}
    name = clean_name(form.get("partner_exercise"))
    weight = _parse_weight(form.get("partner_weight"), errors)
    reps = _parse_count(form.get("partner_reps"), "reps", 1, MAX_REPS, errors)
    if not name:
        errors["exercise"] = "Enter the other exercise."
    elif len(name) > MAX_NAME_LENGTH:
        errors["exercise"] = f"Keep the name to {MAX_NAME_LENGTH} characters or fewer."
    elif name_key(name) == name_key(entry.exercise):
        errors["exercise"] = "A superset needs two different exercises."
    if errors:
        raise FormErrors({"partner": "Superset: " + " ".join(errors.values())})
    assert weight is not None and reps is not None
    return SetEntry(name, entry.day, weight, reps, entry.sets, warmup=entry.warmup)


def _parse_rest(raw: object) -> Optional[int]:
    """What the rest timer sent. It isn't typed, so anything odd is left out rather than being a mistake."""
    seconds = _whole_number(str(raw or "").strip())
    return seconds if seconds and seconds <= MAX_REST else None


def _parse_drops(
    drops: Sequence[Tuple[str, str]], weight: Optional[float], errors: Dict[str, str]
) -> Tuple[Tuple[float, int], ...]:
    """The drops after a set, each lighter than what came before it. Empty rows are skipped."""
    found: List[Tuple[float, int]] = []
    before = weight
    for raw_weight, raw_reps in drops[:MAX_DROPS]:
        if not raw_weight and not raw_reps:
            continue
        problems: Dict[str, str] = {}
        lighter = _parse_weight(raw_weight, problems)
        reps = _parse_count(raw_reps, "reps", 1, MAX_REPS, problems)
        if lighter is not None and before is not None and lighter >= before:
            problems["weight"] = "A drop has to be lighter than the weight before it."
        if problems:
            errors["drops"] = "Drop set: " + " ".join(problems.values())
            break
        found.append((lighter, reps))
        before = lighter
    return tuple(found)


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


@dataclass(frozen=True)
class SetEdit:
    """What one logged set should become."""

    set_id: int
    exercise: str
    equipment: Optional[str]  # for an exercise that's new
    day: date
    weight: float
    reps: int
    delete: bool = False
    drop: bool = False
    warmup: Optional[bool] = None  # None leaves it as it was


def parse_workout(
    form: Mapping[str, object], sets: Mapping[int, Sequence[Tuple[int, float, int]]], today: date
) -> Tuple[Optional[date], Dict[int, str], List[Tuple[int, int, float, int, bool, bool, Optional[bool]]]]:
    """Validate the form that edits a workout.

    ``sets`` maps each exercise id to its sets as (id, weight, reps). Sets the
    form didn't have, say because they were logged after it opened, are left
    out. Returns the date, each exercise's name, and each set as (exercise id,
    set id, weight, reps, delete, drop, warm-up). Raises FormErrors with every problem.

    Each set's kind is "set", "warmup" or "drop". The iPhone app only says whether
    it's a drop, so then whether it was a warm-up stays as it was.

    A drop needs a set to follow, so the first set you keep is never one, and
    deleting a set makes its first drop a set of its own.
    """
    errors: Dict[str, str] = {}
    day = _parse_day(form.get("session_date"), today, errors)
    names: Dict[int, str] = {}
    changes: List[Tuple[int, int, float, int, bool, bool, Optional[bool]]] = []
    for exercise_id, rows in sets.items():
        sent = [row for row in rows if f"weight-{row[0]}" in form]
        if not sent:
            continue
        keeping = False
        alone = True  # nothing to be a drop of yet
        for set_id, old_weight, old_reps in sent:
            kind = str(form.get(f"kind-{set_id}", ""))
            drop = kind == "drop" or (not kind and str(form.get(f"drop-{set_id}", "")) == "1")
            warmup = kind == "warmup" if kind else (False if drop else None)
            if str(form.get(f"delete-{set_id}", "")) == "1":
                changes.append((exercise_id, set_id, old_weight, old_reps, True, drop, warmup))
                alone = alone or not drop
                continue
            keeping = True
            problems: Dict[str, str] = {}
            new_weight = _parse_weight(form.get(f"weight-{set_id}"), problems)
            new_reps = _parse_count(form.get(f"reps-{set_id}"), "reps", 1, MAX_REPS, problems)
            errors.update({f"{field}-{set_id}": message for field, message in problems.items()})
            if new_weight is not None and new_reps is not None:
                changes.append((exercise_id, set_id, new_weight, new_reps, False, drop and not alone, warmup))
            alone = False
        name = clean_name(form.get(f"exercise-{exercise_id}"))
        names[exercise_id] = name
        if keeping and not name:
            errors[f"exercise-{exercise_id}"] = "Enter an exercise name."
        elif keeping and len(name) > MAX_NAME_LENGTH:
            errors[f"exercise-{exercise_id}"] = f"Keep the name to {MAX_NAME_LENGTH} characters or fewer."
    if errors:
        raise FormErrors(errors)
    return day, names, changes


# The youngest to have an account: Google's own rule in most countries.
MIN_AGE = 13
MAX_AGE = 100


@dataclass(frozen=True)
class Profile:
    bodyweight: Optional[float]  # kg, or None if not given
    height: Optional[int]  # total inches, or None if not given
    in_averages: bool
    age: Optional[int] = None
    sex: Optional[str] = None
    activity: Optional[str] = None
    goals: Tuple[str, ...] = ()
    months_lifting: Optional[int] = None  # time lifting, or None if not given

    @property
    def goal(self) -> Optional[str]:
        """The main one, for the iPhone app, which has room for one."""
        return self.goals[0] if self.goals else None


def parse_profile(form: Mapping[str, object]) -> Profile:
    """Validate the details on the About you page. Empty fields clear a value."""
    errors: Dict[str, str] = {}
    bodyweight = _parse_bodyweight(form.get("bodyweight"), errors)
    height = _parse_height(form.get("height_feet"), form.get("height_inches"), errors)
    age = _parse_age(form.get("age"), errors)
    months = _parse_months_lifting(form, age, errors)
    # A web form can tick several. The iPhone app sends one.
    sent = form.getlist("goal") if hasattr(form, "getlist") else [str(form.get("goal") or "")]
    goals = targets.tidy_goals(sent)
    if targets.clash(goals):
        errors["goal"] = "Pick just one of lose weight, gain weight and stay at your weight."
    sex, activity = (
        value if value in known else None
        for value, known in (
            (str(form.get("sex", "")), targets.SEXES),
            (str(form.get("activity", "")), targets.ACTIVITIES),
        )
    )
    if errors:
        raise FormErrors(errors)
    return Profile(bodyweight, height, str(form.get("in_averages", "")) == "1", age, sex, activity, goals, months)


def _parse_months_lifting(form: Mapping[str, object], age: Optional[int], errors: Dict[str, str]) -> Optional[int]:
    years_text, months_text = (str(form.get(name) or "").strip() for name in ("lifting_years", "lifting_months"))
    if not years_text and not months_text:
        return None
    years = _whole_number(years_text or "0")
    months = _whole_number(months_text or "0")
    if years is None or not 0 <= years <= MAX_AGE:
        errors["lifting_years"] = "Enter whole years, like 2."
    elif age is not None and years >= age:
        errors["lifting_years"] = "That's longer than you've been alive."
    if months is None or not 0 <= months <= 11:
        errors["lifting_months"] = "Months must be a whole number from 0 to 11."
    if "lifting_years" in errors or "lifting_months" in errors:
        return None
    return years * 12 + months


def _parse_age(raw: object, errors: Dict[str, str]) -> Optional[int]:
    text = str(raw or "").strip()
    if not text:
        return None
    age = _whole_number(text)
    if age is None or not MIN_AGE <= age <= MAX_AGE:
        errors["age"] = f"Enter your age in years, from {MIN_AGE} to {MAX_AGE}."
        return None
    return age


def _parse_bodyweight(raw: object, errors: Dict[str, str]) -> Optional[float]:
    text = str(raw or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if math.isnan(value):
        errors["bodyweight"] = "Enter your bodyweight as a number of kg, like 78.5."
    elif not MIN_BODYWEIGHT <= value <= MAX_BODYWEIGHT:
        errors["bodyweight"] = f"Bodyweight must be between {MIN_BODYWEIGHT:.0f} and {MAX_BODYWEIGHT:.0f} kg."
    else:
        return round(value, 1)
    return None


def _parse_height(raw_feet: object, raw_inches: object, errors: Dict[str, str]) -> Optional[int]:
    feet_text = str(raw_feet or "").strip()
    inches_text = str(raw_inches or "").strip()
    if not feet_text and not inches_text:
        return None
    if not feet_text:
        errors["height_feet"] = "Enter feet as well, like 5 ft 9 in."
        return None
    feet = _whole_number(feet_text)
    if feet is None or not MIN_FEET <= feet <= MAX_FEET:
        errors["height_feet"] = f"Feet must be a whole number from {MIN_FEET} to {MAX_FEET}."
        return None
    inches = _whole_number(inches_text or "0")
    if inches is None or not 0 <= inches <= 11:
        errors["height_inches"] = "Inches must be a whole number from 0 to 11."
        return None
    return feet * 12 + inches


def _whole_number(text: str) -> Optional[int]:
    """Plain digits as a number. Absurdly long ones count as too big rather than crashing int()."""
    if not (text.isascii() and text.isdigit()):
        return None
    return int(text) if len(text) <= 9 else 10**9


def _parse_count(raw: object, field: str, low: int, high: int, errors: Dict[str, str]) -> Optional[int]:
    text = str(raw if raw is not None else "").strip()
    label = field.capitalize()
    if not text:
        errors[field] = f"Enter the number of {field}."
        return None
    value = _whole_number(text)
    if value is None:
        errors[field] = f"{label} must be a whole number."
        return None
    if not low <= value <= high:
        errors[field] = f"{label} must be between {low} and {high}."
        return None
    return value
