"""Your training week: setting it up, doing today's workout, and cardio."""

from __future__ import annotations

import csv
import io
from datetime import timedelta
from typing import Dict, Optional

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for

from . import cardio, coach, db, injuries, targets, warmups, week
from . import exercise_library as library
from . import plan as planning
from .accounts import require_login
from .context import get_db, today
from .formatting import plain_number
from .forms import MAX_DROPS, MAX_NAME_LENGTH, MAX_REPS, MAX_SETS, MAX_WEIGHT, FormErrors, name_key, parse_entry
from .library import picker_data
from .lifts import load_lifts
from .views import badge_collection, celebrate, day_streak, drop_rows, save_sets, sent_drops

bp = Blueprint("training", __name__)
bp.before_request(require_login)

RECENT_CARDIO = 20
USUAL_SETS = 3


# ---------- The plan ----------


@bp.get("/plan")
def index():
    conn = get_db()
    plan, answers = db.plan_week(conn, g.user.id), db.personal(conn, g.user.id)
    clashes = [
        name
        for day in plan.values()
        for name in (*day.exercises, *(kind.name for kind in day.cardio_kinds))
        if injuries.strains(library.find(name), answers.sore)
    ]
    return render_template(
        "plan.html",
        page="plan",
        days=week.DAYS,
        plan=plan,
        answers=answers,
        sore=injuries.named(answers.sore),
        clashes=len(set(clashes)),
        advice=coach.how_to_train(g.user.goals) if g.user.goals else "",
        warning=injuries.ADVICE,
    )


@bp.route("/plan/make", methods=["GET", "POST"])
def make():
    """A week made for them: how many days they have and what gear, with the rest from what they've told us."""
    conn = get_db()
    answers = db.personal(conn, g.user.id)
    if request.method == "POST":
        days, place = request.form.get("days", type=int), request.form.get("place", "")
        if days not in coach.SPLIT or place not in coach.PLACES:
            abort(400)
        wish = coach.Wish(days, place, g.user.goals, answers.sore, g.user.months_lifting(today()))
        db.save_plan_week(conn, g.user.id, coach.make_week(wish, load_lifts(conn, g.user.id)))
        flash("Your week is ready. Tap a day to change anything.", "success")
        return redirect(url_for("training.index"), code=303)
    aim = targets.combined(g.user.goals)
    return render_template(
        "plan_make.html",
        page="plan",
        goal=aim.name if aim else "",
        answers=answers,
        sore=injuries.named(answers.sore),
        usual={"low": 2, "light": 3, "moderate": 4, "high": 5}.get(g.user.activity or "", 3),
        most=coach.MOST_DAYS,
        fewest=coach.FEW_DAYS,
        places=coach.PLACES,
        replaces=bool(db.plan_week(conn, g.user.id)),
        warning=injuries.ADVICE,
    )


@bp.post("/plan/<int:weekday>/swap")
def swap_exercise(weekday: int):
    """Change one exercise of a day for one that's easier on what hurts."""
    conn = get_db()
    day = db.plan_week(conn, g.user.id).get(weekday)
    was = name_key(request.form.get("exercise", ""))
    guide = library.find(was)
    if day is None or guide is None or was not in map(name_key, day.exercises):
        abort(400)
    taken = [found.slug for found in map(library.find, day.exercises) if found]
    other = injuries.instead(guide, db.personal(conn, g.user.id).sore, taken)
    if other is None:
        abort(400)
    names = tuple(other.name if name_key(name) == was else name for name in day.exercises)
    db.save_plan_day(conn, g.user.id, week.PlanDay(weekday, day.parts, names, day.cardio))
    flash(f"Swapped {guide.name.lower()} for {other.name.lower()}.", "success")
    return redirect(url_for("training.workout", day=weekday), code=303)


# ---------- Warming up ----------


@bp.get("/warm-up")
def warm_up():
    """A warm-up for whatever they're about to train, whether or not it's in their plan."""
    answers, asked = db.personal(get_db(), g.user.id), request.args.getlist("part")
    planned = db.plan_week(get_db(), g.user.id).get(today().weekday())
    parts = [part.key for part in week.PARTS if part.key in asked]
    if not asked and planned and not planned.rest:
        parts = list(planned.parts)
    return render_template(
        "warm_up.html",
        page="warmup",
        parts=week.PARTS,
        chosen=parts,
        warmup=warmups.warmup(parts or ["full"], answers.sore),
        answers=answers,
        sore=injuries.named(answers.sore),
        warning=injuries.ADVICE,
    )


@bp.post("/plan/order")
def reorder():
    """Save the week after its workouts were dragged to other days."""
    order = request.form.getlist("order", type=int)
    if sorted(order) != list(range(7)):
        abort(400)
    db.reorder_plan(get_db(), g.user.id, order)
    return "", 204


@bp.route("/plan/<int:weekday>", methods=["GET", "POST"])
def edit_day(weekday: int):
    """Choose what a day trains and which exercises you do. Setting up goes through the week a day at a time."""
    if weekday > 6:
        abort(404)
    conn = get_db()
    if request.method == "POST":
        setup = request.form.get("setup") == "1"
        if request.form.get("rest") == "1":
            day = week.PlanDay(weekday)
        else:
            parts = tuple(part.key for part in week.PARTS if part.key in request.form.getlist("parts"))
            chosen = planning.clean([*request.form.getlist("exercise"), request.form.get("extra", "")], MAX_NAME_LENGTH)
            kinds = tuple(kind.key for kind in cardio.KINDS if kind.key in request.form.getlist("cardio"))
            day = week.PlanDay(weekday, parts, chosen, kinds)
        db.save_plan_day(conn, g.user.id, day)
        if setup and weekday < 6:
            return redirect(url_for("training.edit_day", weekday=weekday + 1, setup=1), code=303)
        flash("Your week is set." if setup else f"Saved {day.day}: {day.title.lower()}.", "success")
        return redirect(url_for("main.dashboard" if setup else "training.index"), code=303)

    saved = db.plan_week(conn, g.user.id)
    day = saved.get(weekday, week.PlanDay(weekday))
    copied = saved.get(request.args.get("copy", -1, type=int))
    if copied and not copied.rest:
        day = week.PlanDay(weekday, copied.parts, copied.exercises, copied.cardio)
    lifts = load_lifts(conn, g.user.id)
    sore = db.personal(conn, g.user.id).sore
    options = planning.suggestions(lifts, sore)
    listed = {name_key(option.name) for key in day.parts for option in options.get(key, [])}
    return render_template(
        "plan_day.html",
        page="plan",
        day=day,
        is_set=weekday in saved or bool(copied),
        setup=request.args.get("setup") == "1",
        parts=week.PARTS,
        options=options,
        gear=planning.GEAR,
        chosen={name_key(name) for name in day.exercises},
        extras=[name for name in day.exercises if name_key(name) not in listed],
        cardio_kinds=[kind for kind in cardio.KINDS if not injuries.cardio_strains(kind.key, sore)],
        sore=injuries.named(sore),
        others=[other for other in saved.values() if other.weekday != weekday and not other.rest],
        name_key=name_key,
        longest=MAX_NAME_LENGTH,
        picker=picker_data([lift.exercise.name for lift in lifts]),
    )


# ---------- Doing it ----------


def day_cards(day: week.PlanDay) -> list:
    """Each exercise of a planned day: what to lift, going by last time, and what's done already today."""
    conn = get_db()
    lifts = {name_key(lift.exercise.name): lift for lift in load_lifts(conn, g.user.id)}
    logged = {name_key(exercise.name): sets for exercise, sets in db.sets_on(conn, g.user.id, today())}
    sore = db.personal(conn, g.user.id).sore
    slugs = [guide.slug for guide in map(library.find, day.exercises) if guide]
    cards = []
    for name in day.exercises:
        key = name_key(name)
        lift, guide = lifts.get(key), library.find(name)
        card: Dict[str, object] = {
            "name": name,
            "picture": guide.thumbnail if guide else None,
            "done": logged.get(key, []),
            "equipment": lift.exercise.equipment if lift else guide.log_equipment if guide else "barbell",
            "weight": "",
            "reps": "",
            "sets": 1,  # most people log each set as they finish it
            "aim": USUAL_SETS,  # how many to do in all: as many as last time
            "last": None,
            "url": url_for("main.exercise", exercise_id=lift.exercise.id) if lift else None,
            "sore": injuries.named(injuries.strains(guide, sore)),
        }
        if guide and card["sore"]:
            other = injuries.instead(guide, sore, slugs)
            card["instead"] = other.name if other else None
        if guide and guide.equipment == "bodyweight" and g.user.bodyweight:
            card["weight"] = plain_number(g.user.bodyweight)  # what you lift is yourself
        earlier = [session.set_count for session in lift.stats.sessions if session.day < today()] if lift else []
        if earlier:
            card["aim"] = earlier[-1]
        if card["done"]:
            latest = [item for item in card["done"] if not item.drop][-1]  # a warm-up too, as more often follow it
            card.update(weight=plain_number(latest.weight), reps=latest.reps)
        elif lift:
            advice, before = lift.stats.advice, lift.stats.latest
            card.update(weight=plain_number(advice.weight), reps=advice.reps, last=before.best_set)
        cards.append(card)
    return cards


def _cardio_cards(day: week.PlanDay) -> list:
    sessions = db.cardio_sessions(get_db(), g.user.id)
    cards = []
    for kind in day.cardio_kinds:
        same = [item for item in sessions if item.kind == kind.key]
        last, done = same[0] if same else None, [item for item in same if item.day == today()]
        cards.append({"kind": kind, "done": done, "last": last, "form": {} if done else cardio.remembered(last)})
    return cards


@bp.app_context_processor
def cardio_words():
    """How a cardio session reads, for any page that shows one."""
    return {
        "cardio_kind": cardio.BY_KEY.get,
        "cardio_time": cardio.described,
        "cardio_details": cardio.details,
        "cardio_summary": cardio.summary,
        "cardio_worked_out": cardio.worked_out,
    }


def _render_today(day: Optional[week.PlanDay], errors: Dict[str, str], typed: Dict[str, str]):
    saved = db.plan_week(get_db(), g.user.id)
    cards = day_cards(day) if day else []
    runs = _cardio_cards(day) if day else []
    for card in cards:
        if typed and name_key(card["name"]) == name_key(typed["exercise"]):
            card.update(
                weight=typed["weight"],
                reps=typed["reps"],
                sets=typed["sets"],
                errors=errors,
                drops=drop_rows(),
                warmup=typed["warmup"],
            )
    done = sum(bool(card["done"]) for card in cards + runs)
    answers = db.personal(get_db(), g.user.id)
    first = next((card for card in cards if card["equipment"] in ("barbell", "dumbbell", "other")), None)
    lighter = warmups.lighter_sets(float(first["weight"] or 0), str(first["equipment"])) if first else []
    return render_template(
        "today.html",
        page="today",
        day=day,
        cards=cards,
        runs=runs,
        done=done,
        total=len(cards) + len(runs),
        others=[other for other in saved.values() if not other.rest and other != day],
        weekday_today=today().weekday(),
        warmup=warmups.warmup(day.parts, answers.sore) if day else None,
        lighter=lighter,
        lighter_for=first["name"] if first else None,
        answers=answers,
        advice=coach.how_to_train(g.user.goals) if g.user.goals and cards else "",
        warning=injuries.ADVICE,
        limits={"weight": MAX_WEIGHT, "reps": MAX_REPS, "sets": MAX_SETS, "drops": MAX_DROPS},
    )


@bp.route("/today", methods=["GET", "POST"])
def workout():
    """Today's planned workout, or another day's, logged an exercise at a time."""
    conn = get_db()
    saved = db.plan_week(conn, g.user.id)
    if not saved:
        return redirect(url_for("training.index"))
    weekday = request.values.get("day", today().weekday(), type=int)
    day = saved.get(weekday)
    if day is not None and day.rest:
        day = None
    if request.method == "POST" and day is not None:
        form = {
            name: request.form.get(name, "").strip()
            for name in ("exercise", "weight", "reps", "sets", "rest", "warmup")
        }
        card = next((card for card in day_cards(day) if name_key(card["name"]) == name_key(form["exercise"])), None)
        if card is None:
            abort(400)
        try:
            entry = parse_entry(
                {**form, "session_date": today().isoformat(), "equipment": card["equipment"]}, today(), sent_drops()
            )
        except FormErrors as exc:
            safe = {
                name: value.replace(",", ".")
                for name, value in form.items()
                if name not in ("exercise", "rest", "warmup")
            }
            safe = {name: value if value.replace(".", "", 1).isdigit() else "" for name, value in safe.items()}
            return _render_today(day, exc.errors, {**form, **safe})
        save_sets(conn, entry)
        cards = day_cards(day)
        here = next(at for at, item in enumerate(cards) if item["name"] == card["name"])
        if sum(not (item.drop or item.warmup) for item in cards[here]["done"]) < cards[here]["aim"]:
            following = here  # more sets of this one to go
        else:
            following = next((at for at, item in enumerate(cards) if not item["done"]), None)
        anchor = f"lift-{following}" if following is not None else "after-lifts"
        return redirect(url_for("training.workout", day=weekday, _anchor=anchor), code=303)
    return _render_today(day, {}, {})


# ---------- Cardio ----------


@bp.route("/cardio", methods=["GET", "POST"])
def cardio_log():
    """Choose what you did, then answer what that machine shows."""
    conn = get_db()
    errors: Dict[str, str] = {}
    chosen = cardio.BY_KEY.get(request.values.get("kind", ""))
    sessions = [item for item in db.cardio_sessions(conn, g.user.id) if item.kind in cardio.BY_KEY]
    last = next((item for item in sessions if chosen and item.kind == chosen.key), None)
    form = {"session_date": today().isoformat(), **cardio.remembered(last)}
    weekday = request.form.get("day", type=int)
    if request.method == "POST":
        try:
            entry = cardio.parse(request.form, today())
        except FormErrors as exc:
            errors = exc.errors
            for name in ("minutes", *(ask.key for ask in chosen.asks)) if chosen else ():
                typed = request.form.get(name, "").strip().replace(",", ".")
                form[name] = typed if typed.replace(".", "", 1).isdigit() else ""
        else:
            earned_before, streak_before = badge_collection(conn).earned_ids, day_streak(conn)
            db.add_cardio(conn, g.user.id, entry)
            flash(f"Logged {cardio.BY_KEY[entry.kind].name.lower()}: {cardio.summary(entry)}.", "success")
            celebrate(conn, earned_before, streak_before)
            if weekday is not None:
                return redirect(url_for("training.workout", day=weekday, _anchor="after-lifts"), code=303)
            return redirect(url_for("training.cardio_log"), code=303)
    monday = today() - timedelta(days=today().weekday())
    this_week = [item for item in sessions if item.day >= monday]
    return render_template(
        "cardio.html",
        page="cardio",
        kinds=cardio.KINDS,
        chosen=chosen,
        last=last,
        form=form,
        errors=errors,
        weekday=weekday,
        sessions=sessions[:RECENT_CARDIO],
        week_minutes=sum(item.minutes for item in this_week),
        week_km=round(sum(cardio.distance(item) or 0 for item in this_week), 1),
        most_minutes=cardio.MAX_MINUTES,
    )


@bp.post("/cardio/<int:session_id>/delete")
def delete_cardio(session_id: int):
    gone = db.delete_cardio(get_db(), g.user.id, session_id)
    flash("Cardio deleted." if gone else "That had already been deleted.", "success")
    return redirect(url_for("training.cardio_log"), code=303)


@bp.get("/cardio.csv")
def export_cardio():
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["date", "cardio", "minutes", "km", "speed_kmh", "incline_percent", "level", "floors", "jumps"])
    for item in reversed(db.cardio_sessions(get_db(), g.user.id)):
        kind = cardio.BY_KEY.get(item.kind)
        answers = [cardio.distance(item), item.speed, item.incline, item.level, item.floors, item.jumps]
        writer.writerow(
            [item.day.isoformat(), kind.name if kind else item.kind, item.minutes]
            + ["" if value is None else f"{value:g}" for value in answers]
        )
    return Response(
        buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": 'attachment; filename="spot-me-bro-cardio.csv"'},
    )
