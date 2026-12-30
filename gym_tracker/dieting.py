"""Your diet plan's pages: the week, changing a meal, and logging one."""

from __future__ import annotations

from datetime import date
from typing import List, Optional

from flask import abort, flash, g, redirect, render_template, request, url_for

from . import db, diet, personal, targets
from .accounts import under_age
from .context import get_db, today
from .nutrition import MEAL_NAMES, bp
from .week import DAYS


def _aim() -> diet.Aim:
    """What a day should add up to: never under the least we'd suggest, and nothing for under-18s."""
    user = g.user
    if under_age(user):
        return diet.Aim(None)
    wanted, plan = db.food_targets(get_db(), user.id), user.plan(today())
    kcal = wanted["kcal"] or (plan.kcal if plan else None)
    if not kcal:
        return diet.Aim(None)
    least = targets.LEAST_KCAL[user.sex if user.sex in targets.SEXES else None]
    return diet.Aim(max(kcal, least), wanted["protein"] or (plan.protein if plan else None))


def _current(fresh: bool = False) -> dict:
    """Their plan, made again if their answers or targets have changed since."""
    conn, aim = get_db(), _aim()
    answers = db.personal(conn, g.user.id)
    made_for = [diet.VERSION, aim.kcal, aim.protein, answers.diet, answers.region]
    made_for += [list(answers.cuisines), list(answers.likes), list(answers.avoids)]
    saved = db.diet_plan(conn, g.user.id)
    if saved and saved["for"] == made_for and not fresh:
        return saved
    seed = (saved["seed"] + 1) if saved else g.user.id
    plan = {"for": made_for, "seed": seed, "days": diet.make_week(answers, aim, seed), "passed": {}}
    db.save_diet_plan(conn, g.user.id, plan)
    return plan


def _weekday() -> int:
    chosen: Optional[int] = request.values.get("weekday", type=int)
    return chosen if chosen in range(7) else today().weekday()


def _place(plan: dict, weekday: int) -> int:
    at = request.form.get("at", type=int)
    if at is None or not 0 <= at < len(plan["days"][weekday]):
        abort(400)
    return at


@bp.get("/plan")
def diet_plan():
    answers = db.personal(get_db(), g.user.id)
    if not answers.diet:
        return redirect(url_for("accounts.about_food"))
    weekday, aim = _weekday(), _aim()
    set_kcal = db.food_targets(get_db(), g.user.id)["kcal"]
    plates = diet.plates(_current()["days"][weekday])
    totals = {key: sum(plate.total(key) for plate in plates) for key in ("kcal", "protein", "carbs", "fat")}
    missing = [diet.SLOTS[slot] for slot in diet.slots_for(aim) if slot not in {plate.slot for plate in plates}]
    return render_template(
        "diet_plan.html",
        page="food",
        days=DAYS,
        weekday=weekday,
        plates=plates,
        totals=totals,
        aim=aim,
        short=round(aim.protein - totals["protein"]) if aim.protein else 0,
        raised=bool(aim.kcal and set_kcal and set_kcal < aim.kcal),
        missing=missing,
        young=under_age(g.user),
        answers=answers,
        diet_name=personal.DIETS[answers.diet][0],
        avoided=[personal.AVOIDS[key][0].lower() for key in answers.avoids],
    )


@bp.post("/plan/swap")
def swap_meal():
    """Another meal for the same time of day. Ones already turned down come back only once there's nothing else."""
    plan, weekday = _current(), _weekday()
    at, day = _place(plan, weekday), plan["days"][weekday]
    answers, aim, key = db.personal(get_db(), g.user.id), _aim(), f"{weekday}-{at}"
    passed: List[str] = plan["passed"].get(key, []) + [day[at]["meal"]]
    new = diet.swap(day, at, answers, aim, passed) or diet.swap(day, at, answers, aim, passed := passed[-1:])
    if new is None:
        flash("That's the only one that fits what you eat.", "error")
    else:
        day[at] = new
        plan["passed"][key] = passed
        db.save_diet_plan(get_db(), g.user.id, plan)
    return redirect(url_for("food.diet_plan", weekday=weekday, _anchor=f"meal-{at}"), code=303)


@bp.post("/plan/again")
def new_diet_week():
    _current(fresh=True)
    flash("That's a new week of meals.", "success")
    return redirect(url_for("food.diet_plan", weekday=_weekday()), code=303)


@bp.post("/plan/log")
def log_plate():
    """Put one planned meal in today's food log, a food at a time so each can be changed."""
    plan, weekday = _current(), _weekday()
    plate = diet.plates(plan["days"][weekday])[_place(plan, weekday)]
    meal, eaten_on = diet.LOGGED_AS[plate.slot], today()
    _log(plate, meal, eaten_on)
    flash(
        f"Added {plate.meal.name} to {MEAL_NAMES[meal].lower()} ({plate.total('kcal'):,.0f} kcal).",
        "success",
    )
    return redirect(url_for("food.diet_plan", weekday=weekday), code=303)


def _log(plate: diet.Plate, meal: str, eaten_on: date) -> None:
    for item in plate.items:
        db.add_food_entry(
            get_db(),
            g.user.id,
            eaten_on=eaten_on,
            meal=meal,
            food_id=item.food_id,
            name=item.name,
            grams=item.grams,
            portion=item.portion,
            nutrients=item.nutrients,
        )
