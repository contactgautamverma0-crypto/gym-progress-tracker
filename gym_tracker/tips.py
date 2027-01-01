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
    "workout": Tip("Machine taken?", "Tap Swap under the exercise. Swipe left or right for your other exercises."),
    "plan": Tip("Hold a workout to move it", "Slide it to another day. Missed one? Move it and carry on."),
    "library": Tip("Choose a muscle to see what trains it", "Then pick your equipment to narrow it down."),
    "food": Tip("Scan it instead of typing", "Take a photo of your plate, or scan the barcode on the packet."),
    "profile": Tip("See how you compare", "Invite a friend and you'll see each other's lifts side by side."),
    "progress": Tip("Tap a point on the chart", "It shows what you lifted that day."),
}


class Place(NamedTuple):
    name: str
    where: str
    endpoint: str
    words: str  # what people call it
    more: Dict[str, object] = {}


# "What do you want to do?" and where that is.
PLACES = (
    Place("Skip an exercise", "In your workout", "training.workout", "skip miss leave pass not do", {"list": 1}),
    Place(
        "Swap an exercise",
        "In your workout",
        "training.workout",
        "swap change exercise machine busy taken replace different instead",
        {"list": 1},
    ),
    Place(
        "Add or remove an exercise", "In your workout", "training.workout", "add remove delete exercise", {"list": 1}
    ),
    Place("Fix or delete a set", "Progress", "main.progress", "wrong weight delete set fix edit mistake reps undo"),
    Place("Change my plan", "Your workouts", "training.index", "plan change new routine split programme edit"),
    Place("Move a workout to another day", "Your workouts", "training.index", "change day move order week tomorrow"),
    Place("Make a new plan for me", "Your workouts", "training.make", "new plan make create days gym home"),
    Place("Log cardio", "Cardio", "training.cardio_log", "cardio run walk treadmill bike cycling steps"),
    Place("Warm up", "Warm-ups", "training.warm_up", "warm stretch before"),
    Place("Log food", "Food", "food.index", "food eat meal calories scan log protein barcode"),
    Place("Change how much I should eat", "Your target", "accounts.your_target", "calories target goal protein macros"),
    Place("Put my workout on a photo", "Photo", "main.workout_photo", "photo picture share story post camera"),
    Place("Add a friend", "Friends", "social.sharing", "friend add invite share code compare"),
    Place("Change my username or picture", "Settings", "accounts.account", "username name change picture photo avatar"),
    Place("Change my weight, height or goal", "About you", "accounts.about_you", "weight height age goal body details"),
    Place("Say what hurts", "Injuries", "accounts.about_injuries", "injury hurt pain sore shoulder knee back"),
    Place("See my progress", "Progress", "main.progress", "progress chart history stronger record best"),
    Place("Use it as an app", "Install", "pwa.get_app", "app install home screen download"),
)


class Feature(NamedTuple):
    name: str
    what: str
    endpoint: str  # where it is
    clip: str  # a short recording of the app doing it, in static/clips
    steps: str  # the same in words


# What new people don't find by themselves.
FEATURES = (
    Feature(
        "Scan your food",
        "A photo or a barcode",
        "food.index",
        "scan",
        "Take a photo of your meal, tap the right guess, check the portion and add it.",
    ),
    Feature(
        "Rest timer",
        "Starts by itself after a set",
        "training.workout",
        "rest",
        "Log a set and the clock starts. Set it to 2 or 3 minutes and it counts down, then tap Start set.",
    ),
    Feature(
        "Photos with your lifts on",
        "Share your workout or your meal",
        "main.workout_photo",
        "photo",
        "Pick a style, then drag your stats wherever you like.",
    ),
    Feature(
        "Compare with friends",
        "See who lifts more",
        "social.sharing",
        "compare",
        "Open a friend and tap the score to see your lifts side by side.",
    ),
    Feature(
        "Warm-ups for each day",
        "They go round anything that hurts",
        "training.warm_up",
        "warmup",
        "Choose what you're training and get a warm-up for it.",
    ),
    Feature(
        "A diet plan",
        "Built from what you like to eat",
        "food.diet_plan",
        "diet",
        "Get a week of meals that fits your target. Don't fancy one? Tap Swap.",
    ),
    Feature(
        "People like you",
        "What others your size lift",
        "social.averages",
        "averages",
        "See the usual range for your size on each lift. The white line is you.",
    ),
    Feature(
        "Bring your old workouts",
        "From Strong, Hevy or a CSV file",
        "importer.start",
        "import",
        "Choose the file you exported, check what was found, then import it.",
    ),
)


def tip(key: str) -> Optional[dict]:
    """A page's tip, until it's been seen three times or closed. tips.js counts it once it's on screen."""
    if g.get("user") is None or key not in TIPS:
        return None
    if "tips_seen" not in g:
        g.tips_seen = db.tips_seen(get_db(), g.user.id)
    seen = g.tips_seen.get(key, 0)
    return {"key": key, **TIPS[key]._asdict()} if seen < SHOWINGS else None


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
    return render_template(
        "features.html",
        page="features",
        features=FEATURES,
        shown=request.args.get("show"),
        first=request.args.get("first") == "1",
    )


@bp.get("/find")
@login_required
def find():
    """What do you want to do? Type it in your own words."""
    return render_template("find.html", page="find", places=PLACES)
