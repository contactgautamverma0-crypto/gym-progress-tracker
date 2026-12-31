"""Pointing out what's easy to miss: small tips on the page they're about, and one page that lists them all."""

from __future__ import annotations

from typing import Dict, NamedTuple, Optional

from flask import Blueprint, abort, g, redirect, render_template, request, url_for

from . import db
from .accounts import login_required, safe_next
from .context import get_db

bp = Blueprint("tips", __name__)

SHOWINGS = 3  # how many times each one shows, unless it's closed sooner


class Tip(NamedTuple):
    title: str
    words: str


TIPS: Dict[str, Tip] = {
    "home": Tip("Put your workout on a photo", "Tap the plus, or swipe right. Swipe left for the other pages."),
    "workout": Tip("Your rest is timed for you", "The clock starts when you log a set. Pick when it should tell you."),
    "plan": Tip("Hold the lines and drag to swap days", "Missed one? Move it and carry on."),
    "library": Tip("Choose a muscle to see what trains it", "Then pick your equipment to narrow it down."),
    "food": Tip("Scan it instead of typing", "Take a photo of your plate, or scan the barcode on the packet."),
    "profile": Tip("See how you compare", "Invite a friend and you'll see each other's lifts side by side."),
    "progress": Tip("Tap a point on the chart", "It shows what you lifted that day."),
}

# What new people don't find by themselves: name, what it does, and where it is.
FEATURES = (
    ("Scan your food", "A photo or a barcode", "food.index"),
    ("Rest timer", "Starts by itself after a set", "training.workout"),
    ("Photos with your lifts on", "Share your workout or your meal", "main.workout_photo"),
    ("Compare with friends", "See who lifts more", "social.sharing"),
    ("Warm-ups for each day", "They go round anything that hurts", "training.warm_up"),
    ("A diet plan", "Built from what you like to eat", "food.diet_plan"),
    ("People like you", "What others your size lift", "social.averages"),
    ("Bring your old workouts", "From Strong, Hevy or a CSV file", "importer.start"),
)


def tip(key: str) -> Optional[dict]:
    """A page's tip, until it's been seen three times or closed. tips.js counts it once it's on screen."""
    if g.get("user") is None or key not in TIPS:
        return None
    if "tips_seen" not in g:
        g.tips_seen = db.tips_seen(get_db(), g.user.id)
    seen = g.tips_seen.get(key, 0)
    return {"key": key, "number": seen + 1, "of": SHOWINGS, **TIPS[key]._asdict()} if seen < SHOWINGS else None


@bp.app_context_processor
def tip_words():
    return {"tip_for": tip}


@bp.post("/tips/<key>")
@login_required
def seen(key: str):
    """Count a tip that's been on screen, or stop showing one that's been closed."""
    if key not in TIPS:
        abort(404)
    closed = request.form.get("closed") == "1"
    db.see_tip(get_db(), g.user.id, key, SHOWINGS if closed else 1)
    if closed and request.form.get("next"):  # without JavaScript, it's a form
        return redirect(safe_next(request.form["next"]) or url_for("main.dashboard"), code=303)
    return "", 204


@bp.get("/whats-inside")
@login_required
def features():
    if request.args.get("first") == "1":
        db.tour_seen(get_db(), g.user.id)  # this shows them round, so the tour would be a second time
    return render_template("features.html", page="features", features=FEATURES, first=request.args.get("first") == "1")
