"""You, for the iPhone app: badges, your streak, averages, your profile and your account.

These add to the addresses in api.py, which checks who's asking.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable, Dict, Optional

from flask import Response, current_app, g, jsonify, request

from . import accounts, auth, badges, compare, db, pictures, social, standards, streaks, targets
from .analytics import weekly_streak
from .api import badge_card, bp, face, problem, sent, text_of, this_phone, usual_row
from .api_food import plan_card
from .context import get_db, today
from .forms import FormErrors, parse_profile
from .lifts import load_lifts
from .sample_data import EQUIPMENT as SAMPLE_EQUIPMENT
from .sample_data import sample_rows
from .training import export_cardio
from .views import badge_collection, export_csv

# What the app calls each detail, and what the website's form does.
DETAILS = {
    "bodyweight": "bodyweight",
    "heightFeet": "height_feet",
    "heightInches": "height_inches",
    "age": "age",
    "sex": "sex",
    "activity": "activity",
    "goal": "goal",
    "liftingYears": "lifting_years",
    "liftingMonths": "lifting_months",
}


# ---------- Badges and your streak ----------


@bp.get("/badges")
def all_badges():
    found = badge_collection(get_db())
    return jsonify(
        earned=found.count,
        total=found.total,
        next=[status.badge.id for status in found.next_up()],
        groups=[
            {"key": key, "name": name, "about": about, "badges": [badge_card(status) for status in found.group(key)]}
            for key, name, about in badges.GROUPS
        ],
    )


@bp.get("/streak")
def streak():
    conn = get_db()
    days = db.active_days(conn, g.user.id)
    now = streaks.streak(days, today())
    medals = [status for status in badge_collection(conn).statuses if status.badge.kind == "day_streak"]
    return jsonify(
        days=now.days,
        best=now.best_days,
        state=now.state,
        headline=now.headline,
        message=now.message,
        since=now.current.start.isoformat() if now.current else None,
        progress=now.progress,
        next=now.next_milestone,
        weeks=weekly_streak(days, today()),
        workouts=len(days),
        restDays=streaks.REST_DAYS,
        milestones=list(streaks.MILESTONES),
        badges=[badge_card(status) for status in medals],
        calendar=[
            [{"day": cell.day.isoformat(), "kind": cell.kind} for cell in week]
            for week in streaks.calendar(days, today())
        ],
    )


# ---------- What people like you lift ----------


def _average(found: Optional[compare.Average]) -> Optional[Dict[str, Any]]:
    return {"people": found.people, "value": found.value} if found and found.value is not None else None


@bp.get("/averages")
def averages():
    conn, me, day = get_db(), g.user, today()
    people, lifts = db.averages_people(conn, me.id), load_lifts(conn, me.id)
    least = current_app.config["AVERAGE_MIN_PEOPLE"]
    rows = compare.compare_with_groups(me, lifts, people, db.others_best_lifts(conn, me.id), day, min_people=least)
    sizes, usual = compare.group_sizes(me, people, day), standards.compare(me, lifts, day)
    return jsonify(
        usual=[usual_row(row) for row in usual.typical],
        missing=usual.missing,
        underAge=usual.under_age,
        time=usual.time,
        bodyweight=me.bodyweight,
        least=least,
        people={
            "everyone": sizes.everyone,
            "weight": sizes.weight_class,
            "height": sizes.height_class,
            "time": sizes.time_class,
        },
        lifts=[
            {
                "id": row.exercise.id,
                "name": row.exercise.name,
                "mine": round(row.mine, 1),
                "weight": _average(row.weight_class),
                "height": _average(row.height_class),
                "time": _average(row.time_class),
                "everyone": _average(row.everyone),
            }
            for row in rows
            if row.everyone.value is not None
        ],
    )


# ---------- Your profile ----------


def _me() -> Response:
    user, day, conn = db.get_user(get_db(), g.user.id) or g.user, today(), get_db()
    months, plan = user.months_lifting(day), user.plan(day)
    lifts, workouts, sets = db.account_summary(conn, user.id)
    return jsonify(
        **face(user),
        email=user.email,
        banner=f"{bp.url_prefix}/people/{user.username}/banner?v={user.banner}" if user.banner else None,
        since=user.created_on.isoformat(),
        details={
            "bodyweight": user.bodyweight,
            "heightFeet": None if user.height is None else user.height // 12,
            "heightInches": None if user.height is None else user.height % 12,
            "age": user.age(day),
            "sex": user.sex,
            "activity": user.activity,
            "goal": user.goal,
            "goals": list(user.goals),
            "liftingYears": None if months is None else months // 12,
            "liftingMonths": None if months is None else months % 12,
            "inAverages": user.in_averages,
        },
        choices={
            "sex": [{"key": key, "name": name, "about": ""} for key, name in targets.SEXES.items()],
            "activity": [
                {"key": key, "name": name, "about": about} for key, (name, about) in targets.ACTIVITIES.items()
            ],
            "goal": [{"key": key, "name": goal.name, "about": goal.detail} for key, goal in targets.GOALS.items()],
        },
        plan=plan_card(plan, db.food_targets(conn, user.id)),
        underAge=accounts.under_age(user),
        logged={"lifts": lifts, "workouts": workouts, "sets": sets},
        sample=db.has_sample_data(conn, user.id),
        empty=not db.has_data(conn, user.id),
    )


@bp.get("/me")
def me():
    return _me()


@bp.put("/me/details")
def save_details():
    body = sent()
    form = {field: text_of(body.get(name)) for name, field in DETAILS.items()}
    form["in_averages"] = "1" if body.get("inAverages") is True else ""
    try:
        profile = parse_profile(form)
    except FormErrors as wrong:
        return problem(422, " ".join(wrong.errors.values()), fields=wrong.errors)
    if profile.goal == g.user.goal:  # the app shows one goal, so leaving it alone leaves the others alone too
        profile = replace(profile, goals=g.user.goals)
    accounts.save_details(profile)
    return _me()


def _keep_picture(acceptable: Callable[[bytes], bool], save: Callable, most: int):
    data = request.get_data(cache=False)
    if len(data) > most or not acceptable(data):
        return problem(422, "That photo didn't work. Try another one.")
    save(get_db(), g.user.id, data)
    return _me()


@bp.put("/me/picture")
def change_picture():
    return _keep_picture(pictures.acceptable, db.set_picture, pictures.MOST_BYTES)


@bp.put("/me/banner")
def change_banner():
    return _keep_picture(pictures.acceptable_banner, db.set_banner, pictures.BANNER_MOST_BYTES)


@bp.delete("/me/picture")
def remove_picture():
    db.set_picture(get_db(), g.user.id, None)
    return _me()


@bp.delete("/me/banner")
def remove_banner():
    db.set_banner(get_db(), g.user.id, None)
    return _me()


@bp.get("/people/<username>/picture")
def picture(username: str):
    """Your own picture, or one of anyone you share with, either way round."""
    return social.photo_of(username, db.picture) or problem(404, "There's no picture.")


@bp.get("/people/<username>/banner")
def banner(username: str):
    return social.photo_of(username, db.banner) or problem(404, "There's no banner.")


# ---------- Your account ----------


@bp.put("/me/username")
def change_username():
    wrong = accounts.rename(str(sent().get("username", "")).strip())
    return problem(422, wrong) if wrong else _me()


@bp.post("/me/sign-out-everywhere")
def sign_out_everywhere():
    """Sign out every browser and every other phone. This one stays."""
    updated = db.new_session_key(get_db(), g.user.id)
    assert updated is not None
    db.keep_device(get_db(), this_phone(), updated.session_key)
    return jsonify(done=True)


@bp.delete("/me")
def delete_account():
    typed = str(sent().get("username", "")).strip()
    if auth.username_key(typed) != auth.username_key(g.user.username):
        return problem(422, f"Type {g.user.username} to delete your account.")
    db.delete_user(get_db(), g.user.id)
    return jsonify(done=True)


@bp.get("/export/<what>.csv")
def export(what: str):
    made = {"sets": export_csv, "cardio": export_cardio}.get(what)
    return made() if made else problem(404, "There's nothing to download there.")


@bp.post("/sample")
def add_sample():
    conn = get_db()
    if db.has_data(conn, g.user.id):
        return problem(422, "Sample workouts can only be added before you've logged anything.")
    db.bulk_insert(conn, g.user.id, sample_rows(today()), sample=True, equipment=SAMPLE_EQUIPMENT)
    return jsonify(done=True)


@bp.delete("/sample")
def remove_sample():
    db.remove_sample_data(get_db(), g.user.id)
    return jsonify(done=True)
