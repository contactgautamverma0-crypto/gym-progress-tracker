"""Number and date formatting shared by the templates."""

from __future__ import annotations

import hashlib
import math
import os
import zlib
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional, Sequence

from flask import Flask, current_app, request, url_for

from . import APP_NAME, __version__
from .plates import BAR_WEIGHT, BarLoad, load_bar

MINUS = "\u2212"  # a true minus sign, wider than a hyphen
FEET = "\u2032"  # prime, as in 5′9″
INCHES = "\u2033"  # double prime
AVATAR_PLATES = ("25", "20", "15", "10")  # avatars are weight plates in these colours

EQUIPMENT_LABELS = {"barbell": "Barbell", "dumbbell": "Dumbbells", "other": "Other"}
DUMBBELL_MAX = 60.0  # heads stop growing past this weight
DUMBBELL_NEUTRAL = 10.0  # size shown before a weight is entered


def weight(value: float) -> str:
    """A weight as typed: 100 -> "100", 102.5 -> "102.5", 1000 -> "1,000"."""
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def estimate(value: float) -> str:
    """An estimated max, always to one decimal place: "116.7"."""
    return f"{value:,.1f}"


def integer(value: int) -> str:
    return f"{value:,}"


def plain_number(value: float) -> str:
    """A number for a URL or form field: no thousands separator, no trailing zeros."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def volume_parts(kilograms: float) -> Dict[str, str]:
    """Total weight moved, in tonnes from 1,000 kg up: {"value": "18.2", "unit": "tonnes"}."""
    if kilograms >= 1000:
        return {"value": f"{kilograms / 1000:,.1f}", "unit": "tonnes"}
    return {"value": f"{kilograms:,.0f}", "unit": "kg"}


def trend(kg_per_week: Optional[float]) -> str:
    """Format a trend like "+1.2 kg a week", with a true minus sign for drops."""
    if kg_per_week is None:
        return ""
    rounded = round(kg_per_week, 1)
    if rounded == 0:
        return "Holding steady"
    sign = "+" if rounded > 0 else MINUS
    return f"{sign}{abs(rounded):,.1f} kg a week"


def trend_parts(kg_per_week: Optional[float]) -> Optional[Dict[str, str]]:
    """Split a trend into a number and unit for display, or None if there isn't one."""
    if kg_per_week is None:
        return None
    rounded = round(kg_per_week, 1)
    if rounded == 0:
        return {"value": "0.0", "unit": "kg a week"}
    sign = "+" if rounded > 0 else MINUS
    return {"value": f"{sign}{abs(rounded):,.1f}", "unit": "kg a week"}


def date_long(day: date) -> str:
    """Format a date like "Tue 9 Dec 2026". Avoids %-d, which Windows doesn't support."""
    return f"{day:%a} {day.day} {day:%b} {day.year}"


def date_short(day: date, today: Optional[date] = None) -> str:
    """Format a date like "9 Dec", adding the year when it isn't this year."""
    text = f"{day.day} {day:%b}"
    if today is not None and day.year != today.year:
        text += f" {day.year}"
    return text


def relative_day(day: date, today: date, sentence: bool = False) -> str:
    """Describe a date as "today", "yesterday" or "3 days ago", then a short date after a week.

    With ``sentence=True`` an older date reads "on 9 Dec", to fit mid-sentence.
    """
    days = (today - day).days
    if days == 0:
        return "today"
    if days == 1:
        return "yesterday"
    if 1 < days < 7:
        return f"{days} days ago"
    text = date_short(day, today)
    return f"on {text}" if sentence else text


def bar_caption(load: Optional[BarLoad]) -> str:
    """Describe the plates per side. Must match barCaption() in static/js/app.js."""
    if load is None:
        return "Enter a weight to see the plates."
    if load.below_bar:
        return f"Lighter than the {weight(BAR_WEIGHT)} kg bar."
    if load.per_side:
        plates = " + ".join(weight(size) for size in load.per_side)
        text = f"Each side: {plates} kg"
    else:
        text = f"Just the {weight(BAR_WEIGHT)} kg bar"
    if not load.exact and load.loaded is not None:
        text += f" (nearest load {weight(load.loaded)} kg)"
    return text + "."


def plate_caption(target: Optional[float]) -> str:
    """The plate caption for a weight, or an empty string if it can't be loaded."""
    if target is None:
        return bar_caption(None)
    try:
        return bar_caption(load_bar(target))
    except ValueError:
        return ""


def dumbbell_caption(kilograms: Optional[float]) -> str:
    """Describe a pair of dumbbells. Must match dumbbellCaption() in static/js/app.js."""
    if kilograms is None or not math.isfinite(kilograms) or kilograms <= 0:
        return "Enter a weight to see the dumbbells."
    return f"A pair of {weight(kilograms)} kg dumbbells."


def dumbbell_scale(kilograms: Optional[float]) -> Dict[str, float]:
    """How much to scale each dumbbell head (drawn at its biggest) for a weight.

    Heavier dumbbells have bigger heads: the height grows with the square root
    of the weight, like the diameter of a real one. Must match
    dumbbellScale() in static/js/app.js.
    """
    usable = kilograms is not None and math.isfinite(kilograms) and kilograms > 0
    clamped = min(max(kilograms if usable else DUMBBELL_NEUTRAL, 1.0), DUMBBELL_MAX)
    share = clamped / DUMBBELL_MAX
    length = 22 + 68 * share
    height = 80 + 100 * math.sqrt(share)
    return {"x": round(length / 90, 4), "y": round(height / 180, 4)}


def sparkline(values: Sequence[float], width: int = 120, height: int = 32, pad: int = 6) -> Optional[dict]:
    """SVG path data for a small trend line. The last point gets an end dot."""
    if not values:
        return None
    low, high = min(values), max(values)
    span = high - low
    count = len(values)

    def x(index: int) -> float:
        if count == 1:
            return width - pad
        return pad + index * (width - 2 * pad) / (count - 1)

    def y(value: float) -> float:
        if span == 0:
            return height / 2
        return height - pad - (value - low) / span * (height - 2 * pad)

    points = [(x(i), y(v)) for i, v in enumerate(values)]
    path = "M" + " L".join(f"{px:.1f} {py:.1f}" for px, py in points)
    end_x, end_y = points[-1]
    return {
        "path": path,
        "end_x": f"{end_x:.1f}",
        "end_y": f"{end_y:.1f}",
        "width": width,
        "height": height,
        "single": count == 1,
    }


def height(inches: int) -> str:
    """A height in feet and inches: 69 -> "5′9″"."""
    return f"{inches // 12}{FEET}{inches % 12}{INCHES}"


def time_lifting(months: Optional[int]) -> str:
    """Like 2.5 yrs or 8 mo, to fit a small box."""
    if months is None:
        return "–"
    if months < 12:
        return f"{months} mo" if months else "New"
    years = months // 6 / 2  # to the half year
    return "1 yr" if years == 1 else f"{years:g} yrs"


def height_cm(inches: int) -> str:
    return f"{round(inches * 2.54)} cm"


def height_range(low: int, high: int) -> str:
    return f"{height(low)}\u2013{height(high)}"


def weight_range(low: float, high: float) -> str:
    return f"{weight(low)}\u2013{weight(high)} kg"


def avatar_plate(username: str) -> str:
    """Which plate colour someone's avatar gets. The same name always gets the same colour."""
    return AVATAR_PLATES[zlib.crc32(username.lower().encode("utf-8")) % len(AVATAR_PLATES)]


def avatar_letter(username: str) -> str:
    """The letter on someone's avatar. Demo lifters skip their "demo-" prefix, so they don't all show D."""
    name = username[5:] if username.lower().startswith("demo-") and len(username) > 5 else username
    return name[:1].upper()


def people(count: int) -> str:
    return "1 person" if count == 1 else f"{count:,} people"


def asset(filename: str) -> str:
    """The address of a static file. It changes whenever the file does, so browsers can keep the file for good."""
    folder = current_app.static_folder
    changed = 0  # each file is read once, unless you're working on the app with --debug
    if current_app.debug and os.path.isfile(os.path.join(folder, filename)):
        changed = os.stat(os.path.join(folder, filename)).st_mtime_ns
    return _asset_url(request.script_root, folder, filename, changed)


@lru_cache(maxsize=4096)
def _asset_url(root: str, folder: str, filename: str, changed: int) -> str:
    try:
        version = hashlib.sha256(Path(folder, filename).read_bytes()).hexdigest()[:10]
    except OSError:
        version = __version__
    return url_for("static", filename=filename, v=version)


def in_time(days: int) -> str:
    """How long something took: "in 5 days", "in 3 weeks", "in 4 months"."""
    if days < 14:
        return f"in {days} day" + ("" if days == 1 else "s")
    if days < 70:
        return f"in {round(days / 7)} weeks"
    return f"in {round(days / 30.44)} months"


def register_template_helpers(app: Flask) -> None:
    app.add_template_filter(weight, "weight")
    app.add_template_filter(estimate, "estimate")
    app.add_template_filter(integer, "integer")
    app.add_template_filter(plain_number, "plain")
    app.add_template_filter(clock, "clock")
    app.add_template_filter(in_time, "in_time")
    app.add_template_filter(trend, "trend")
    app.add_template_filter(date_long, "date_long")
    app.add_template_filter(date_short, "date_short")
    app.add_template_global(volume_parts)
    app.add_template_global(trend_parts)
    app.add_template_global(relative_day)
    app.add_template_global(bar_caption)
    app.add_template_global(plate_caption)
    app.add_template_global(dumbbell_caption)
    app.add_template_global(dumbbell_scale)
    app.add_template_global(EQUIPMENT_LABELS, "equipment_labels")
    app.add_template_global(load_bar)
    app.add_template_global(sparkline)
    app.add_template_global(asset)
    app.add_template_filter(height, "height")
    app.add_template_filter(time_lifting, "time_lifting")
    app.add_template_filter(height_cm, "height_cm")
    app.add_template_filter(people, "people")
    app.add_template_global(height_range)
    app.add_template_global(weight_range)
    app.add_template_global(avatar_plate)
    app.add_template_global(avatar_letter)
    app.add_template_global(__version__, "app_version")
    app.add_template_global(APP_NAME, "app_name")


def clock(seconds: int) -> str:
    """A short time: "2:05"."""
    return f"{seconds // 60}:{seconds % 60:02d}"
