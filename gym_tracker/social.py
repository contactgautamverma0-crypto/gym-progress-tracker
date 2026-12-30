"""Sharing your progress, profiles, comparing with someone who shares theirs, and group averages.

A profile shows someone's badges and personal records. People see the
profile of anyone who shares with them, under the comparison, and your own
profile shows you what they see. Profiles leave out sample workouts and
bodyweight badges, so they never give away anyone's bodyweight.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

from flask import Blueprint, Response, abort, current_app, flash, g, redirect, render_template, request, url_for

from . import auth, badges, db, friends, posts, standards, versus
from .accounts import require_login
from .compare import compare_with_groups, group_sizes, height_band, race_data, weight_range
from .context import get_db, today
from .delivery import YEAR
from .lifts import load_lifts, record_board, totals_for
from .targets import GOALS

ON_THE_PAGE = 12  # friends with a score on the Friends page. The rest are listed without one

bp = Blueprint("social", __name__)
bp.before_request(require_login)


def find(username: str) -> Optional[db.User]:
    username = username.strip()
    if not username or len(username) > auth.USERNAME_MAX:
        return None
    return db.find_user(get_db(), username)


# ---------- Sharing ----------


def render_sharing(errors: Optional[Dict[str, str]] = None, typed: str = ""):
    conn = get_db()
    body = render_template(
        "sharing.html",
        page="sharing",
        sharing_with=db.people_i_share_with(conn, g.user.id),
        friends=friends.friends_board(conn, g.user.id, today(), most=ON_THE_PAGE),
        shared_with_me=db.people_sharing_with_me(conn, g.user.id),
        blocked=posts.blocked(conn, g.user.id),
        errors=errors or {},
        typed=typed,
    )
    return body, 200


@bp.get("/sharing")
def sharing():
    return render_sharing()


def start_sharing(typed: str) -> Tuple[Optional[db.User], str, bool]:
    """Share your progress with whoever has a username. Returns them, or None and what's wrong, and whether it's new."""
    other = find(typed)
    error = ""
    if not typed.strip():
        error = "Enter the username of the person to share with."
    elif other is None:
        error = f"There's no account called {typed.strip()[:40]}. Check the spelling."
    elif other.id == g.user.id:
        error = "That's you. Enter someone else's username."
    elif other.is_demo:
        error = f"{other.username} is a demo lifter. Nobody can log in as them, so there's no one to share with."
    elif posts.has_blocked(get_db(), g.user.id, other.id):
        error = f"You've blocked {other.username}. Unblock them below first."
    elif posts.has_blocked(get_db(), other.id, g.user.id):
        error = f"You can't share with {other.username}."
    if error or other is None:
        return None, error, False
    return other, "", db.share(get_db(), g.user.id, other.id, today())


@bp.post("/sharing")
def share():
    typed = request.form.get("username", "").strip()
    other, error, new = start_sharing(typed)
    if other is None:
        return render_sharing({"username": error}, typed[:60])
    if new:
        flash(f"{other.username} can now see your progress and compare it with theirs.", "success")
    else:
        flash(f"You already share your progress with {other.username}.", "success")
    # The "share yours back" button on someone's page returns to it.
    if request.form.get("back") == "person" and db.shared_since(get_db(), other.id, g.user.id) is not None:
        return redirect(url_for("social.person", username=other.username), code=303)
    return redirect(url_for("social.sharing"), code=303)


@bp.post("/sharing/stop")
def stop_sharing():
    other = find(request.form.get("username", ""))
    if other is not None and db.unshare(get_db(), g.user.id, other.id):
        flash(f"Stopped sharing with {other.username}. They can no longer see your progress.", "success")
    else:
        flash("You weren't sharing with that person, so nothing changed.", "error")
    return redirect(url_for("social.sharing"), code=303)


@bp.post("/sharing/remove")
def remove_shared():
    other = find(request.form.get("username", ""))
    if other is not None and db.unshare(get_db(), other.id, g.user.id):
        flash(f"Removed {other.username}. Their progress won't appear here unless they share it again.", "success")
    else:
        flash("That person wasn't sharing with you, so nothing changed.", "error")
    return redirect(url_for("social.sharing"), code=303)


# ---------- Profiles and comparing with one person ----------


def render_own_profile():
    """Your profile, as the people you share with see it."""
    conn = get_db()
    lifts = load_lifts(conn, g.user.id, include_sample=False)
    cardio = db.cardio_days(conn, g.user.id)
    awards = badges.shared_collection(lifts, today(), cardio)
    has_sample = db.has_sample_data(conn, g.user.id)
    return render_template(
        "profile.html",
        page="profile",
        goal_name=GOALS[g.user.goal].name if g.user.goal in GOALS else None,
        lifts=lifts,
        totals=totals_for(lifts, today(), cardio) if lifts or cardio else None,
        awards=awards,
        showcase=badges.showcase(awards),
        records=record_board(lifts),
        sharing_with=db.people_i_share_with(conn, g.user.id),
        has_sample=has_sample,
        friends=friends.friends_board(conn, g.user.id, today(), lifts=None if has_sample else lifts),
    )


@bp.get("/profile")
def own_profile():
    return redirect(url_for("social.person", username=g.user.username))


@bp.get("/people/<username>")
def person(username: str):
    conn = get_db()
    other = find(username)
    if other is not None and other.id == g.user.id:
        if other.username != username:
            return redirect(url_for("social.person", username=other.username))
        return render_own_profile()
    since = db.shared_since(conn, other.id, g.user.id) if other is not None else None
    if other is None or since is None:
        abort(404)  # the same whether they don't exist or just don't share with you
    if other.username != username:
        return redirect(url_for("social.person", username=other.username))

    rivals = friends.face_off(conn, friends.load_side(conn, g.user.id, today(), include_sample=True), other, today())
    mine, theirs, matchups = rivals.mine, rivals.theirs, rivals.matchups
    split = versus.muscle_split(mine.lifts, theirs.lifts, today())
    return render_template(
        "person.html",
        page="person",
        other=other,
        since=since,
        matchups=matchups,
        targets=[versus.matchup_target(matchup) for matchup in matchups],
        tallies=rivals.tallies,
        score=rivals.score,
        verdict=rivals.verdict,
        web=versus.muscle_web(split),
        leads=versus.biggest_leads(split),
        days=versus.recent_days(
            versus.training_days(mine.lifts, mine.cardio), versus.training_days(theirs.lifts, theirs.cardio), today()
        ),
        they_have_lifts=rivals.started,
        race=race_data(matchups, other.username),
        race_first=versus.most_history(matchups),
        shares_back=db.shared_since(conn, g.user.id, other.id) is not None,
        my_awards=mine.awards,
        their_awards=theirs.awards,
        their_totals=theirs.totals,
        their_showcase=badges.showcase(theirs.awards),
        their_records=record_board(theirs.lifts),
    )


def photo_of(username: str, load) -> Optional[Response]:
    """Someone's picture or banner: your own, or of anyone you share with, either way round."""
    conn = get_db()
    other = find(username)
    if other is not None and other.id != g.user.id:
        ways = ((other.id, g.user.id), (g.user.id, other.id))
        if all(db.shared_since(conn, *way) is None for way in ways):
            other = None
    jpeg = load(conn, other.id) if other is not None else None
    if jpeg is None:
        return None
    response = Response(jpeg, mimetype="image/jpeg")
    # Its address changes when the photo does. Private, so only that person's own browser keeps it.
    response.headers["Cache-Control"] = f"private, max-age={YEAR}, immutable"
    return response


@bp.get("/people/<username>/picture")
def picture(username: str):
    return photo_of(username, db.picture) or abort(404)


@bp.get("/people/<username>/banner")
def banner(username: str):
    return photo_of(username, db.banner) or abort(404)


# ---------- Averages ----------


@bp.get("/averages")
def averages():
    conn = get_db()
    me = g.user
    people = db.averages_people(conn, me.id)
    lifts = load_lifts(conn, me.id)
    day = today()
    rows = compare_with_groups(
        me,
        lifts,
        people,
        db.others_best_lifts(conn, me.id),
        day,
        min_people=current_app.config["AVERAGE_MIN_PEOPLE"],
    )
    return render_template(
        "averages.html",
        page="averages",
        rows=rows,
        sizes=group_sizes(me, people, day),
        weight_class=weight_range(me.bodyweight) if me.bodyweight is not None else None,
        height_class=height_band(me.height) if me.height is not None else None,
        usual=standards.compare(me, lifts, day),
        min_people=current_app.config["AVERAGE_MIN_PEOPLE"],
    )
