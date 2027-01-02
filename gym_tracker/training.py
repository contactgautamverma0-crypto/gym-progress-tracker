"""Your workouts: how many days they go round in, what's on each one, and cardio. workouts.py is for doing them."""

from __future__ import annotations

import csv
import io
from dataclasses import replace
from datetime import timedelta
from typing import Dict

from flask import Blueprint, Response, abort, flash, g, jsonify, redirect, render_template, request, url_for

from . import cardio, coach, db, injuries, supersets, targets, warmups, week
from . import exercise_library as library
from . import plan as planning
from .accounts import require_login
from .context import get_db, today
from .forms import MAX_NAME_LENGTH, FormErrors, name_key
from .library import picker_data
from .lifts import load_lifts
from .views import badge_collection, celebrate, day_streak

bp = Blueprint("training", __name__)
bp.before_request(require_login)

RECENT_CARDIO = 20
NOTE_LENGTH = 120


# ---------- The plan ----------


@bp.get("/plan")
def index():
    conn = get_db()
    plan, answers, cycle = db.plan_week(conn, g.user.id), db.personal(conn, g.user.id), db.cycle(conn, g.user.id)
    clashes = [
        name
        for day in plan.values()
        for name in (*day.exercises, *(kind.name for kind in day.cardio_kinds))
        if injuries.strains(library.find(name), answers.sore)
    ]
    from . import my_plans  # it adds its pages to this blueprint

    return render_template(
        "plan.html",
        page="plan",
        **my_plans.for_page(conn, g.user.id),
        days=[plan.get(at) or week.PlanDay(at, length=cycle.length) for at in range(cycle.length)],
        plan=plan,
        cycle=cycle,
        now=cycle.on(today()),
        answers=answers,
        sore=injuries.named(answers.sore),
        clashes=len(set(clashes)),
        advice=coach.how_to_train(g.user.goals) if g.user.goals else "",
        warning=injuries.ADVICE,
    )


@bp.route("/plan/cycle", methods=["GET", "POST"])
def cycle_length():
    """How many days their workouts take before they start again, and which of them today is."""
    conn, first = get_db(), request.values.get("first") == "1"
    now = db.cycle(conn, g.user.id)
    plan = db.plan_week(conn, g.user.id)
    if request.method == "POST":
        length = request.form.get("length", type=int)
        if length is None or not week.SHORTEST <= length <= week.LONGEST:
            abort(400)
        # Today keeps its place, unless there's no longer a day with that number. A first plan starts today.
        at = request.form.get("at", now.on(today()) if plan else 0, type=int)
        db.save_cycle(conn, g.user.id, week.make_cycle(length, at if 0 <= at < length else 0, today()))
        if first or not plan:
            return redirect(url_for("training.index", first=1 if first else None), code=303)
        weekly = length == week.WEEK
        flash("Your workouts start again every week." if weekly else f"Saved your {length}-day cycle.", "success")
        return redirect(url_for("training.index"), code=303)
    return render_template(
        "cycle.html",
        page="plan",
        first=first,
        cycle=now,
        plan=plan,
        most_used=max(plan, default=-1) + 1,
        shortest=week.SHORTEST,
        longest=week.LONGEST,
    )


@bp.post("/plan/today")
def move_today():
    """Say which day of the cycle today is, or push everything back a day after missing one."""
    conn = get_db()
    now = db.cycle(conn, g.user.id)
    at = request.form.get("at", type=int)
    if now.weekly or at is None or not 0 <= at < now.length:
        abort(400)
    db.save_cycle(conn, g.user.id, week.make_cycle(now.length, at, today()))
    flash(f"Today is day {at + 1}.", "success")
    return redirect(url_for("training.index"), code=303)


@bp.route("/plan/make", methods=["GET", "POST"])
def make():
    """A week made for them: how many days they have and what gear, with the rest from what they've told us."""
    from . import first_visit, my_plans

    conn = get_db()
    answers, length = db.personal(conn, g.user.id), db.cycle(conn, g.user.id).length
    months = g.user.months_lifting(today())
    most, fewest = min(coach.MOST_DAYS, length), min(coach.FEW_DAYS, length)
    if request.method == "POST":
        days, place = request.form.get("days", type=int), request.form.get("place", "")
        if days not in range(fewest, most + 1) or place not in coach.PLACES:
            abort(400)
        level = request.form.get("level", "")
        level = level if level in coach.LEVELS else ""
        split, focus = request.form.get("split", ""), coach.tidy_focus(request.form.getlist("focus"))
        wish = coach.Wish(
            days, place, g.user.goals, answers.sore, months, length, level=level, split=split, focus=focus
        )
        if not first_visit.save_made(days, place, coach.make_week(wish, load_lifts(conn, g.user.id)), length):
            return my_plans.full()
        answers = replace(answers, days=days, place=place, level=level or answers.level, split=split, focus=focus)
        db.save_personal(conn, g.user.id, answers)
        flash("Your workouts are ready. Tap a day to change anything.", "success")
        if request.form.get("first") == "1":
            return redirect(url_for("tips.features", first=1), code=303)
        return redirect(url_for("training.index"), code=303)
    aim = targets.combined(g.user.goals)
    usual = answers.days or {"low": 2, "light": 3, "moderate": 4, "high": 5}.get(g.user.activity or "", 3)
    level = request.args.get("level") or coach.level_of(months) or answers.level
    chosen = request.args.get("days", type=int)
    if chosen in range(fewest, most + 1) and request.args.get("place") in coach.PLACES:  # the second half
        return render_template(
            "plan_pick.html",
            page="plan",
            days=chosen,
            length=length,
            place=request.args["place"],
            level=level if level in coach.LEVELS else "",
            splits=coach.choices(chosen),
            best=coach.best(chosen, level),
            picked=answers.split if answers.days == chosen else "",
            focuses=coach.FOCUS,
            focus=answers.focus,
            first=request.args.get("first") == "1",
            replaces=bool(db.plan_week(conn, g.user.id)),
        )
    return render_template(
        "plan_make.html",
        page="plan",
        goal=aim.name if aim else "",
        answers=answers,
        sore=injuries.named(answers.sore),
        usual=max(fewest, min(most, usual)),
        level=level,
        levels=coach.LEVELS,
        place=answers.place or "gym",
        most=most,
        fewest=fewest,
        length=length,
        first=request.args.get("first") == "1",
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
    pairs = tuple((*(other.name if name_key(name) == was else name for name in pair),) for pair in day.supersets)
    db.save_plan_day(conn, g.user.id, replace(day, exercises=names, supersets=pairs))
    flash(f"Swapped {guide.name.lower()} for {other.name.lower()}.", "success")
    return redirect(url_for("training.workout", day=weekday, lift=other.name), code=303)


# ---------- Warming up ----------


@bp.get("/warm-up")
def warm_up():
    """A warm-up for whatever they're about to train, whether or not it's in their plan."""
    answers, asked = db.personal(get_db(), g.user.id), request.args.getlist("part")
    planned = db.plan_week(get_db(), g.user.id).get(db.cycle(get_db(), g.user.id).on(today()))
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
    """Save the plan after its workouts were dragged to other days."""
    order = request.form.getlist("order", type=int)
    if sorted(order) != list(range(db.cycle(get_db(), g.user.id).length)):
        abort(400)
    db.reorder_plan(get_db(), g.user.id, order)
    return "", 204


@bp.route("/plan/<int:weekday>", methods=["GET", "POST"])
def edit_day(weekday: int):
    """Choose what a day trains and which exercises you do. Setting up goes through them one at a time."""
    conn = get_db()
    length = db.cycle(conn, g.user.id).length
    if weekday >= length:
        abort(404)
    if request.method == "POST":
        setup = request.form.get("setup") == "1"
        if request.form.get("rest") == "1":
            day = week.PlanDay(weekday, length=length)
        else:
            parts = tuple(part.key for part in week.PARTS if part.key in request.form.getlist("parts"))
            chosen = planning.clean([*request.form.getlist("exercise"), request.form.get("extra", "")], MAX_NAME_LENGTH)
            kinds = tuple(kind.key for kind in cardio.KINDS if kind.key in request.form.getlist("cardio"))
            pairs = tuple(zip(request.form.getlist("superset_a"), request.form.getlist("superset_b")))
            day = week.PlanDay(weekday, parts, chosen, kinds, length, pairs)
        db.save_plan_day(conn, g.user.id, day)
        if setup and weekday < length - 1:
            return redirect(url_for("training.edit_day", weekday=weekday + 1, setup=1), code=303)
        flash("Your workouts are set." if setup else f"Saved {day.day}: {day.title.lower()}.", "success")
        if setup:
            return redirect(url_for("tips.features", first=1), code=303)
        return redirect(url_for("training.index"), code=303)

    saved = db.plan_week(conn, g.user.id)
    day = saved.get(weekday, week.PlanDay(weekday, length=length))
    copied = saved.get(request.args.get("copy", -1, type=int))
    if copied and not copied.rest:
        day = replace(copied, weekday=weekday)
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
        side=supersets.side,
        opposite=supersets.OPPOSITE,
        longest=MAX_NAME_LENGTH,
        picker=picker_data([lift.exercise.name for lift in lifts]),
    )


# ---------- Cardio ----------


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


@bp.route("/cardio", methods=["GET", "POST"])
def cardio_log():
    """Choose what you did, then answer what that machine shows."""
    conn = get_db()
    errors: Dict[str, str] = {}
    chosen = cardio.BY_KEY.get(request.values.get("kind", ""))
    sessions = [item for item in db.cardio_sessions(conn, g.user.id) if item.kind in cardio.BY_KEY]
    last = next((item for item in sessions if chosen and item.kind == chosen.key), None)
    form = {"session_date": today().isoformat(), **cardio.remembered(last)}
    weekday = request.values.get("day", type=int)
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
                return redirect(url_for("training.workout", day=weekday, _anchor="workout-list"), code=303)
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


@bp.post("/today/note")
def save_note():
    """Keep a note on an exercise. The workout screen does it without leaving the page."""
    name = request.form.get("exercise", "").strip()[:MAX_NAME_LENGTH]
    if not name:
        abort(400)
    note = " ".join(request.form.get("note", "").split())[:NOTE_LENGTH]
    db.save_exercise_note(get_db(), g.user.id, name_key(name), note)
    if request.headers.get("X-Queued"):  # the last one wins, so it doesn't matter if it comes twice
        return jsonify(saved=True, messages=[])
    return redirect(url_for("training.workout", lift=name), code=303)
