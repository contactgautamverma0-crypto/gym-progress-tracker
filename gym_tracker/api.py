"""What the iPhone and Apple Watch app uses: signing in, and its data as JSON.

Signing in happens on the website, in the browser sheet the app opens, so the
app never sees a Google password or the website's cookie. The website hands the
app a code that works once, for a minute. The app swaps it for its own key,
proving with PKCE that it's the one that asked. After that every request
carries the key. These addresses ignore cookies completely.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
from datetime import date, timedelta
from typing import Any, Dict, List, Mapping, Optional
from urllib.parse import urlencode

from flask import Blueprint, Response, g, jsonify, make_response, redirect, render_template, request

from . import badges, cardio, db, streaks, week
from . import exercise_library as library
from . import plan as planning
from .accounts import login_required
from .context import get_db, today
from .formatting import asset
from .forms import MAX_BODYWEIGHT, MAX_NAME_LENGTH, MIN_BODYWEIGHT, FormErrors, name_key, parse_entry
from .lifts import load_lifts
from .training import day_cards
from .views import badge_collection, day_streak, recent_workouts, workout_lifts

PREFIX = "/api/v1"
bp = Blueprint("api", __name__, url_prefix=PREFIX)
connect = Blueprint("connect", __name__)

APP_SCHEME = "spotmebro"
CODE_LASTS = 60  # seconds
MOST_POINTS = 60  # workouts on a lift's chart
RECENT = 30  # workouts in the history
_CHALLENGE = re.compile(r"^[A-Za-z0-9_-]{43}$")  # SHA-256, as PKCE writes it
_STATE = re.compile(r"^[A-Za-z0-9_-]{16,128}$")
_SENT_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")


def clock() -> float:
    """The time in seconds. Tests replace this to move it on."""
    return time.time()


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def problem(status: int, message: str, **more: Any):
    return make_response(jsonify(error=message, **more), status)


# ---------- Signing in ----------


@connect.route("/app/connect", methods=["GET", "POST"])
@login_required
def approve():
    """Asks whether to let the app in, then sends it a code."""
    challenge, state = request.values.get("challenge", ""), request.values.get("state", "")
    if not _CHALLENGE.match(challenge) or not _STATE.match(state):
        return render_template("connect.html", page="connect", wrong=True), 400
    if request.method == "POST":
        code, now = secrets.token_urlsafe(32), clock()
        db.add_app_code(get_db(), g.user.id, _digest(code), challenge, now, now + CODE_LASTS)
        return redirect(f"{APP_SCHEME}://connected?{urlencode({'code': code, 'state': state})}", code=303)
    page = make_response(render_template("connect.html", page="connect", challenge=challenge, state=state))
    # Browsers check where a form ends up as well as where it's sent.
    page.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        f"object-src 'none'; base-uri 'none'; form-action 'self' {APP_SCHEME}:; frame-ancestors 'none'"
    )
    return page


def _sent() -> Mapping[str, Any]:
    body = request.get_json(silent=True)
    return body if isinstance(body, dict) else {}


@bp.before_request
def who():
    """Every address needs a phone's key, apart from the one that hands them out."""
    g.user = None  # whatever the cookies said
    if request.endpoint == "api.sign_in":
        return None
    scheme, _, key = request.headers.get("Authorization", "").partition(" ")
    g.user = db.device_user(get_db(), _digest(key)) if scheme == "Bearer" and key else None
    return None if g.user else problem(401, "Sign in again.")


@bp.after_request
def private(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.post("/session")
def sign_in():
    body = _sent()
    code, verifier = str(body.get("code", "")), str(body.get("verifier", ""))
    found = db.use_app_code(get_db(), _digest(code), clock())
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    user = db.get_user(get_db(), found[0]) if found and secrets.compare_digest(found[1], challenge) else None
    if user is None:
        return problem(400, "That sign-in ran out. Try again.")
    key = secrets.token_urlsafe(32)
    name = " ".join(str(body.get("device", "")).split())[:60] or "iPhone"
    db.add_device(get_db(), user, _digest(key), name, clock())
    return jsonify(key=key, username=user.username)


@bp.delete("/session")
def sign_out():
    db.delete_device(get_db(), _digest(request.headers["Authorization"].partition(" ")[2]))
    return jsonify(done=True)


# ---------- What the app shows ----------


def _picture(guide: Optional[library.Guide]) -> Optional[str]:
    return asset(guide.thumbnail) if guide else None


def _set(item) -> Dict[str, Any]:
    return {"id": item.id, "weight": item.weight, "reps": item.reps, "drop": item.drop}


def _number(text: object) -> Optional[float]:
    return float(text) if text not in ("", None) else None


def _plan_day(day: week.PlanDay) -> Dict[str, Any]:
    items = []
    for card in day_cards(day):
        last = card["last"]
        items.append(
            {
                "name": card["name"],
                "equipment": card["equipment"],
                "picture": asset(card["picture"]) if card["picture"] else None,
                "weight": _number(card["weight"]),
                "reps": _number(card["reps"]) and int(card["reps"]),
                "sets": card["sets"],
                "last": {"weight": last.weight, "reps": last.reps} if last else None,
                "done": [_set(item) for item in card["done"]],
            }
        )
    done = {item.kind for item in db.cardio_sessions(get_db(), g.user.id) if item.day == today()}
    return {
        "weekday": day.weekday,
        "title": day.title,
        "exercises": items,
        "cardio": [{"kind": kind.key, "name": kind.name, "done": kind.key in done} for kind in day.cardio_kinds],
    }


def _streak(streak: streaks.Streak, trained: List[date]) -> Dict[str, Any]:
    days, monday = set(trained), today() - timedelta(days=today().weekday())
    return {
        "days": streak.days,
        "best": streak.best_days,
        "trainedToday": streak.trained_today,
        "deadline": streak.deadline.isoformat() if streak.deadline else None,
        "week": [monday + timedelta(days=at) in days for at in range(7)],
    }


@bp.get("/home")
def home():
    """Everything the first screen, the widgets and the watch show. ``day`` picks another day of the plan."""
    conn = get_db()
    lifts = load_lifts(conn, g.user.id)
    plan = db.plan_week(conn, g.user.id)
    weekday = request.args.get("day", today().weekday(), type=int)
    chosen = plan.get(weekday)
    totals = badge_collection(conn)
    return jsonify(
        date=today().isoformat(),
        user={"username": g.user.username, "bodyweight": g.user.bodyweight},
        streak=_streak(day_streak(conn), db.active_days(conn, g.user.id)),
        plan=_plan_day(chosen) if chosen and not chosen.rest else None,
        week=[
            {"weekday": day.weekday, "title": day.title, "count": day.count}
            for day in sorted(plan.values(), key=lambda day: day.weekday)
            if not day.rest
        ],
        today=[
            {"name": exercise.name, "sets": [_set(item) for item in sets]}
            for exercise, sets in db.sets_on(conn, g.user.id, today())
        ],
        workouts=[
            {
                "day": item.day.isoformat(),
                "title": item.title,
                "exercises": [exercise.name for exercise in item.exercises],
                "sets": item.set_count,
                "heaviest": item.heaviest,
                "records": item.records,
                "cardio": list(item.cardio),
            }
            for item in recent_workouts(lifts, db.cardio_sessions(conn, g.user.id), RECENT)
        ],
        badges={"earned": totals.count, "total": totals.total},
        workoutCount=len(db.active_days(conn, g.user.id)),
    )


@bp.get("/exercises")
def exercises():
    """Every exercise you could log: your own first, with what to try next, then the library."""
    found, known = [], set()
    for lift in sorted(load_lifts(get_db(), g.user.id), key=lambda lift: lift.stats.latest.day, reverse=True):
        guide, advice, last = library.find(lift.exercise.name), lift.stats.advice, lift.stats.latest.best_set
        known.update({name_key(lift.exercise.name), guide.slug if guide else ""})
        found.append(
            {
                "name": lift.exercise.name,
                "equipment": lift.exercise.equipment,
                "group": guide.group_name if guide else "Yours",
                "picture": _picture(guide),
                "words": " ".join(guide.aliases) if guide else "",
                "weight": advice.weight,
                "reps": advice.reps,
                "last": {"weight": last.weight, "reps": last.reps},
                "yours": True,
            }
        )
    for guide in library.GUIDES:
        if guide.slug not in known and name_key(guide.name) not in known:
            found.append(
                {
                    "name": guide.name,
                    "equipment": guide.log_equipment,
                    "group": guide.group_name,
                    "picture": _picture(guide),
                    "words": " ".join((*guide.aliases, guide.equipment_name)),
                    "weight": g.user.bodyweight if guide.equipment == "bodyweight" else None,
                    "reps": None,
                    "last": None,
                    "yours": False,
                }
            )
    return jsonify(exercises=found)


@bp.get("/lifts")
def lifts():
    """How each lift is going, with its estimated max for every workout, for the charts."""
    found = []
    for lift in sorted(load_lifts(get_db(), g.user.id), key=lambda lift: lift.stats.latest.day, reverse=True):
        stats, guide = lift.stats, library.find(lift.exercise.name)
        points = list(zip(stats.sessions, stats.records))[-MOST_POINTS:]
        found.append(
            {
                "name": lift.exercise.name,
                "group": guide.group_name if guide else "Yours",
                "picture": _picture(guide),
                "best": round(stats.best_e1rm, 1),
                "bestDay": stats.best_session.day.isoformat(),
                "heaviest": {"weight": stats.heaviest_set.weight, "reps": stats.heaviest_set.reps},
                "points": [
                    {
                        "day": session.day.isoformat(),
                        "max": round(session.best_e1rm, 1),
                        "weight": session.best_set.weight,
                        "reps": session.best_set.reps,
                        "record": record,
                    }
                    for session, record in points
                ],
            }
        )
    return jsonify(lifts=found)


@bp.get("/workouts/<day>")
def workout(day: str):
    try:
        when = date.fromisoformat(day)
    except ValueError:
        return problem(404, "There's no workout that day.")
    entries = workout_lifts(load_lifts(get_db(), g.user.id), when)
    if not entries:
        return problem(404, "There's no workout that day.")
    return jsonify(
        day=when.isoformat(),
        exercises=[
            {
                "name": entry.exercise.name,
                "picture": _picture(library.find(entry.exercise.name)),
                "record": entry.is_record,
                "sets": [_set(item) for item in entry.session.sets],
            }
            for entry in entries
        ],
    )


@bp.get("/guide")
def guide():
    """How to do an exercise, by its name."""
    found = library.find(request.args.get("name", "")[:MAX_NAME_LENGTH])
    if found is None:
        return problem(404, "There's no guide for that one yet.")
    labels = {"start": "Start", "peak": "Finish", "main": "Hold"}
    return jsonify(
        name=found.name,
        group=found.group_name,
        equipment=found.equipment_name,
        summary=found.summary,
        steps=list(found.steps),
        tip=found.tip,
        pictures=[{"label": labels[which], "url": asset(found.picture(which))} for which in found.pictures],
        mainly=[library.MUSCLE_NAMES[key] for key in found.primary],
        also=[library.MUSCLE_NAMES[key] for key in found.secondary],
    )


def _day(day: week.PlanDay) -> Dict[str, Any]:
    return {
        "weekday": day.weekday,
        "title": day.title,
        "parts": list(day.parts),
        "exercises": list(day.exercises),
        "cardio": list(day.cardio),
    }


def _week():
    """The seven days, and what there is to choose from for each part."""
    saved = db.plan_week(get_db(), g.user.id)
    options = planning.suggestions(load_lifts(get_db(), g.user.id))
    return jsonify(
        days=[_day(saved.get(at, week.PlanDay(at))) for at in range(7)],
        parts=[
            {
                "key": part.key,
                "name": part.name,
                "usual": part.usual,
                "options": [
                    {"name": option.name, "picture": asset(option.picture), "yours": option.yours}
                    for option in options.get(part.key, [])
                ],
            }
            for part in week.PARTS
        ],
        cardio=[{"key": kind.key, "name": kind.name} for kind in cardio.KINDS],
    )


@bp.get("/plan")
def plan():
    return _week()


@bp.get("/cardio")
def cardio_log():
    """Each machine with what it asks, what you set it to last time, and your latest sessions."""
    sessions = [item for item in db.cardio_sessions(get_db(), g.user.id) if item.kind in cardio.BY_KEY]
    latest: Dict[str, Any] = {}
    for item in sessions:
        latest.setdefault(item.kind, item)
    monday = today() - timedelta(days=today().weekday())
    lately = [item for item in sessions if item.day >= monday]
    return jsonify(
        kinds=[
            {
                "key": kind.key,
                "name": kind.name,
                "picture": asset(f"cardio/{kind.picture}.webp"),
                "asks": [
                    {
                        "key": ask.key,
                        "label": ask.label,
                        "unit": ask.unit,
                        "least": ask.least,
                        "most": ask.most,
                        "step": ask.step,
                        "start": ask.start,
                        "whole": ask.whole,
                    }
                    for ask in kind.asks
                ],
                "last": {key: float(value) for key, value in cardio.remembered(latest.get(kind.key)).items()},
            }
            for kind in cardio.KINDS
        ],
        sessions=[
            {
                "id": item.id,
                "kind": item.kind,
                "name": cardio.BY_KEY[item.kind].name,
                "day": item.day.isoformat(),
                "words": cardio.summary(item),
                "more": cardio.worked_out(item),
            }
            for item in sessions[:RECENT]
        ],
        week={
            "minutes": sum(item.minutes for item in lately),
            "km": round(sum(cardio.distance(item) or 0 for item in lately), 1),
        },
    )


# ---------- What the app changes ----------


def _text(value: object) -> str:
    """A JSON number or string as the text the website's forms send."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""


def _seen(sent_id: str) -> Optional[Response]:
    """What to answer without logging anything: it had no id, or it's already been logged."""
    if not _SENT_ID.match(sent_id):
        return problem(400, "That had no id, so it wasn't logged.")
    before = db.app_answer(get_db(), g.user.id, sent_id)
    return None if before is None else Response(before, mimetype="application/json")


def _logged(sent_id: str, earned: frozenset, **answer: Any) -> Response:
    """The answer to something logged, with what it earned. Kept, in case the app asks again."""
    fresh = badges.newly_earned(earned, badge_collection(get_db()))
    answer.update(badges=[status.badge.name for status in fresh], streak=day_streak(get_db()).days)
    text = json.dumps(answer)
    db.keep_app_answer(get_db(), g.user.id, sent_id, text, clock())
    return Response(text, mimetype="application/json")


@bp.post("/sets")
def log_sets():
    """Log some sets. ``id`` is the app's own, so a set sent again after a lost connection is only logged once."""
    conn, body = get_db(), _sent()
    sent_id = str(body.get("id", ""))
    before = _seen(sent_id)
    if before is not None:
        return before
    fields = ("exercise", "weight", "reps", "sets", "rest", "equipment")
    form = {name: _text(body[name]) for name in fields if body.get(name) is not None}
    form["session_date"] = _text(body.get("day")) or today().isoformat()
    drops = body.get("drops") if isinstance(body.get("drops"), list) else []
    pairs = [(_text(item.get("weight")), _text(item.get("reps"))) for item in drops if isinstance(item, dict)]
    try:
        entry = parse_entry(form, today(), pairs)
    except FormErrors as wrong:
        return problem(422, " ".join(wrong.errors.values()), fields=wrong.errors)
    earned = badge_collection(conn).earned_ids
    result = db.add_sets(conn, g.user.id, entry)
    return _logged(
        sent_id,
        earned,
        exercise=result.exercise.name,
        sets=result.count,
        max=round(result.e1rm, 1),
        record=result.is_record,
    )


@bp.delete("/sets/<int:set_id>")
def delete_set(set_id: int):
    if db.delete_set(get_db(), g.user.id, set_id) is None:
        return problem(404, "That set is already gone.")
    return jsonify(done=True)


@bp.post("/cardio")
def log_cardio():
    body = _sent()
    sent_id = str(body.get("id", ""))
    before = _seen(sent_id)
    if before is not None:
        return before
    form = {name: _text(value) for name, value in body.items() if value is not None}
    form["session_date"] = form.get("day") or today().isoformat()
    try:
        entry = cardio.parse(form, today())
    except FormErrors as wrong:
        return problem(422, " ".join(wrong.errors.values()), fields=wrong.errors)
    earned = badge_collection(get_db()).earned_ids
    db.add_cardio(get_db(), g.user.id, entry)
    return _logged(sent_id, earned, name=cardio.BY_KEY[entry.kind].name, words=cardio.summary(entry))


@bp.delete("/cardio/<int:session_id>")
def delete_cardio(session_id: int):
    if not db.delete_cardio(get_db(), g.user.id, session_id):
        return problem(404, "That's already gone.")
    return jsonify(done=True)


def _names(value: object) -> List[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


@bp.put("/plan/<int:weekday>")
def save_day(weekday: int):
    """Save one day of the week. Nothing chosen makes it a rest day."""
    if weekday > 6:
        return problem(404, "There's no such day.")
    body = _sent()
    parts, kinds = _names(body.get("parts")), _names(body.get("cardio"))
    day = week.PlanDay(
        weekday,
        tuple(part.key for part in week.PARTS if part.key in parts),
        planning.clean(_names(body.get("exercises")), MAX_NAME_LENGTH),
        tuple(kind.key for kind in cardio.KINDS if kind.key in kinds),
    )
    db.save_plan_day(get_db(), g.user.id, week.PlanDay(weekday) if day.rest else day)
    return _week()


@bp.put("/plan/order")
def reorder():
    """Move workouts to other days: ``order`` says which old day each new day takes its workout from."""
    order = _sent().get("order")
    if not isinstance(order, list) or not all(type(day) is int for day in order) or sorted(order) != list(range(7)):
        return problem(422, "That isn't a whole week.")
    db.reorder_plan(get_db(), g.user.id, order)
    return _week()


@bp.put("/bodyweight")
def bodyweight():
    value = _sent().get("kg")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not MIN_BODYWEIGHT <= value <= MAX_BODYWEIGHT:
        return problem(422, f"Enter a weight from {MIN_BODYWEIGHT:g} to {MAX_BODYWEIGHT:g} kg.")
    db.set_bodyweight(get_db(), g.user.id, round(float(value), 2))
    return jsonify(kg=round(float(value), 2))
