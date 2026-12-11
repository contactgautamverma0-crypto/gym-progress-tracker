"""Number and date formatting shared by the templates."""

from __future__ import annotations

from datetime import date
from typing import Dict, Optional, Sequence

from flask import Flask, url_for

from . import __version__
from .plates import BAR_WEIGHT, BarLoad, load_bar

MINUS = "−"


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


def asset(filename: str) -> str:
    """URL for a static file, with the app version added so updates aren't cached."""
    return url_for("static", filename=filename, v=__version__)


def register_template_helpers(app: Flask) -> None:
    app.add_template_filter(weight, "weight")
    app.add_template_filter(estimate, "estimate")
    app.add_template_filter(integer, "integer")
    app.add_template_filter(plain_number, "plain")
    app.add_template_filter(trend, "trend")
    app.add_template_filter(date_long, "date_long")
    app.add_template_filter(date_short, "date_short")
    app.add_template_global(volume_parts)
    app.add_template_global(trend_parts)
    app.add_template_global(relative_day)
    app.add_template_global(bar_caption)
    app.add_template_global(load_bar)
    app.add_template_global(sparkline)
    app.add_template_global(asset)
    app.add_template_global(__version__, "app_version")
