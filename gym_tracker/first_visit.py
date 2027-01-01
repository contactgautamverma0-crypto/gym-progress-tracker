"""The first few minutes: five short questions, then a workout that fits. After that, one new thing at a time."""

from __future__ import annotations

from dataclasses import replace
from typing import List, NamedTuple, Optional, Sequence, Tuple

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for

from . import coach, db, injuries, personal, targets, week
from . import exercise_library as library
from .accounts import login_required
from .context import get_db, today
from .lifts import load_lifts

bp = Blueprint("first_visit", __name__)

STEPS = ("goal", "level", "days", "plan", "hurts")
NEW_HERE = "new-here"  # kept with the tips they've seen, from the day they join
SESSION_AFTER = "after_start"  # where they were going when they signed up, such as a friend's invite


class NewThing(NamedTuple):
    name: str
    what: str
    button: str
    endpoint: str
    clip: str = ""  # the feature on What's inside that shows it


# What to point out after each of their first workouts, in order.
NEW_THINGS = (
    NewThing("Track your food", "Scan a meal and see its calories.", "Try it", "food.index"),
    NewThing("Warm-ups", "A short one for whatever you're training next.", "Show me", "tips.features", "warmup"),
    NewThing(
        "Supersets",
        "Two exercises back to back, then rest. It saves time. Choose Superset when you start an exercise.",
        "See my workouts",
        "training.index",
    ),
    NewThing("Put it on a photo", "Your photo, with today's lifts on it.", "Make a photo", "main.workout_photo"),
    NewThing(
        "Compare with friends", "Invite one and see your lifts side by side.", "Show me", "tips.features", "compare"
    ),
)


def is_new_here() -> bool:
    """Whether they joined since these screens were added. Everyone else knows their way around."""
    if g.get("user") is None:
        return False
    if "tips_seen" not in g:
        g.tips_seen = db.tips_seen(get_db(), g.user.id)
    return NEW_HERE in g.tips_seen


def days_trained() -> int:
    if "days_trained" not in g:
        g.days_trained = len(db.workout_days(get_db(), g.user.id, include_sample=False))
    return g.days_trained


def new_thing() -> Optional[Tuple[NewThing, Optional[NewThing]]]:
    """What to show them after today's workout, and what comes after the next one."""
    if not is_new_here() or not 1 <= days_trained() <= len(NEW_THINGS):
        return None
    at = days_trained()
    return NEW_THINGS[at - 1], NEW_THINGS[at] if at < len(NEW_THINGS) else None


def keep_simple(level: str) -> bool:
    """A beginner's first workout: weight, reps, log it, and nothing else."""
    if level not in coach.BEGINNERS or not is_new_here():
        return False
    days = db.workout_days(get_db(), g.user.id, include_sample=False)
    return not any(day < today() for day in days)


def app_can_wait() -> bool:
    """They haven't done a workout yet, so it's too soon to ask them to install it."""
    if not is_new_here():
        return False
    days = db.workout_days(get_db(), g.user.id, include_sample=False)
    return not any(day < today() for day in days)


@bp.app_context_processor
def first_words():
    return {"app_can_wait": app_can_wait, "new_thing": new_thing, "split_names": coach.SPLIT_NAMES}


def save_made(days: int, place: str, made: Sequence[week.PlanDay], length: int) -> bool:
    """Keep a plan that was made for them, and use it. False if they have as many as they can."""
    from . import my_plans

    conn = get_db()
    if not db.plan_week(conn, g.user.id):
        db.save_plan_week(conn, g.user.id, list(made))
    elif my_plans.has_room(conn, g.user.id):
        name = f"{days} days, {coach.PLACES[place][0].lower()}"
        my_plans.start_new(conn, g.user.id, name, list(made), length)
    else:
        return False
    return True


def _goal(answers: personal.Personal) -> bool:
    goals = targets.tidy_goals(request.form.getlist("goal"))
    if not goals or targets.clash(goals):
        return False
    db.save_goals(get_db(), g.user.id, goals)
    return True


def _level(answers: personal.Personal) -> bool:
    level = request.form.get("level", "")
    if level not in coach.LEVELS:
        return False
    db.save_personal(get_db(), g.user.id, replace(answers, level=level, split=""))
    if level == "new":
        db.save_lifting_since(get_db(), g.user.id, today())  # so it counts up by itself from here
    return True


def _days(answers: personal.Personal) -> bool:
    days, place = request.form.get("days", type=int), request.form.get("place", "")
    if days not in range(coach.FEW_DAYS, coach.MOST_DAYS + 1) or place not in coach.PLACES:
        return False
    db.save_personal(get_db(), g.user.id, replace(answers, days=days, place=place, split=""))
    return True


def _plan(answers: personal.Personal) -> bool:
    split, focus = request.form.get("split", ""), coach.tidy_focus(request.form.getlist("focus"))
    if split not in coach.choices(answers.days or 0):
        return False
    db.save_personal(get_db(), g.user.id, replace(answers, split=split, focus=focus))
    return True


def _hurts(answers: personal.Personal) -> bool:
    hurts = request.form.get("hurts", "")
    spots = request.form.getlist("spots") if hurts == "yes" else []
    if hurts == "skip":  # they can say later
        return True
    if hurts not in ("yes", "no") or (hurts == "yes" and not spots):
        return False
    answers = personal.injury_answers(answers, spots)
    db.save_personal(get_db(), g.user.id, answers)
    return True


SAVE = {"goal": _goal, "level": _level, "days": _days, "plan": _plan, "hurts": _hurts}


def _missing(step: str, answers: personal.Personal) -> Optional[str]:
    """The first question this step needs an answer to, if they've jumped ahead."""
    if step in ("plan", "hurts") and not (answers.days and answers.place in coach.PLACES):
        return "days"
    return None


@bp.get("/start")
@login_required
def start():
    return redirect(url_for("first_visit.question", step=STEPS[0]))


@bp.route("/start/<step>", methods=["GET", "POST"])
@login_required
def question(step: str):
    if step not in STEPS:
        abort(404)
    conn = get_db()
    if db.plan_week(conn, g.user.id):  # they've been through it, so this is for making another
        return redirect(url_for("training.make"), code=303)
    answers = db.personal(conn, g.user.id)
    earlier = _missing(step, answers)
    if earlier:
        return redirect(url_for("first_visit.question", step=earlier), code=303)
    wrong = False
    if request.method == "POST":
        wrong = not SAVE[step](answers)
        if not wrong:
            at = STEPS.index(step) + 1
            if at < len(STEPS):
                return redirect(url_for("first_visit.question", step=STEPS[at]), code=303)
            return _make()
    at = STEPS.index(step)
    days = answers.days or 3
    return render_template(
        "start.html",
        page="start",
        step=step,
        number=at + 1,
        steps=len(STEPS),
        back=STEPS[at - 1] if at else None,
        skip_to=session.get(SESSION_AFTER) or url_for("main.dashboard"),
        wrong=wrong,
        answers=answers,
        goals=targets.GOALS,
        levels=coach.LEVELS,
        places=coach.PLACES,
        days=days,
        day_counts=range(coach.FEW_DAYS, coach.MOST_DAYS + 1),
        splits=coach.choices(days),
        best=coach.best(days, answers.level),
        focuses=coach.FOCUS,
        spots=injuries.NAMES,
        advice=injuries.ADVICE,
        see_someone=injuries.SEE_SOMEONE,
    ), 422 if wrong else 200


def _make():
    """Make their workouts, with the first one today."""
    conn = get_db()
    answers = db.personal(conn, g.user.id)
    user = db.get_user(conn, g.user.id)
    length = db.cycle(conn, g.user.id).length
    wish = coach.Wish(
        answers.days,
        answers.place,
        user.goals,
        answers.sore,
        user.months_lifting(today()),
        length,
        level=answers.level,
        split=answers.split,
        focus=answers.focus,
        start=db.cycle(conn, g.user.id).on(today()),
    )
    save_made(wish.days, wish.place, coach.make_week(wish, load_lifts(conn, g.user.id)), length)
    db.tour_seen(conn, g.user.id)  # they've just been shown round
    after = session.pop(SESSION_AFTER, None)
    if after:
        flash("Your workouts are ready. They're on Home.", "success")
    return redirect(after or url_for("first_visit.ready"), code=303)


@bp.get("/start/ready")
@login_required
def ready():
    conn = get_db()
    plan, cycle = db.plan_week(conn, g.user.id), db.cycle(conn, g.user.id)
    day = plan.get(cycle.on(today()))
    if day is None or day.rest:
        return redirect(url_for("training.index") if plan else url_for("first_visit.start"))
    found: List[Tuple[str, Optional[library.Guide]]] = [(name, library.find(name)) for name in day.exercises]
    answers = db.personal(conn, g.user.id)
    return render_template(
        "start_ready.html",
        page="start",
        day=day,
        exercises=found,
        advice=coach.STARTING.get(answers.level, ""),
    )
