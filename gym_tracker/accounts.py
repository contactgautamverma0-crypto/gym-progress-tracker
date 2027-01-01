"""Accounts: signing in with Google, choosing a username, and the account page.

A logged-in browser keeps the account's id and session key in Flask's signed
session cookie. Changing the session key logs out every browser, which is how
"Log out everywhere" works.

People sign in with Google (see google_auth.py). The first time, they choose
a username, which is what other people see; their email address is only ever
shown to them. Accounts made with a password before Google sign-in can be
moved over once, by entering that password.

When the app runs on this computer without Google set up, it offers a local
sign-in with just a username instead. ``python -m gym_tracker`` turns that on
only when it listens on this computer's own address, never on a server.
"""

from __future__ import annotations

import functools
import hmac
import re
import secrets
import time
import unicodedata
from datetime import date
from typing import Any, Callable, Dict, List, Mapping, Optional
from urllib.parse import urlsplit

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for

from . import auth, badges, db, google_auth, injuries, personal, pictures, targets
from .context import get_db, today
from .csrf import same_site_path
from .formatting import plain_number
from .forms import FormErrors, Profile, parse_profile
from .lifts import load_lifts

bp = Blueprint("accounts", __name__)

SESSION_USER = "user_id"
SESSION_KEY = "session_key"
SESSION_FLOW = "google_flow"  # the state, nonce and PKCE verifier while someone is at Google
SESSION_NEW = "google_new"  # a Google account that hasn't chosen a username yet
NEW_ACCOUNT_LIFETIME = 30 * 60  # seconds to choose a username before signing in again
AUTH_PATHS = ("/login", "/signup", "/logout", "/login/google", google_auth.CALLBACK_PATH, "/welcome", "/login/local")
# What the number boxes on the account page can be given back after a mistake.
_BODYWEIGHT = re.compile(r"^[0-9]{1,3}(\.[0-9]{1,2})?$")
_WHOLE = re.compile(r"^[0-9]{1,2}$")
_NOT_ALLOWED_IN_USERNAME = re.compile(r"[^A-Za-z0-9._-]+")


def _now() -> float:
    """The time in seconds. Tests replace this to move the clock on."""
    return time.time()


def hash_method() -> str:
    return current_app.config.get("PASSWORD_HASH_METHOD") or auth.HASH_METHOD


def google_settings() -> Optional[google_auth.Settings]:
    return current_app.config.get("GOOGLE")


def local_sign_in() -> bool:
    return bool(current_app.config.get("LOCAL_SIGN_IN")) and google_settings() is None


_dummy_hashes: Dict[str, str] = {}


def _dummy_hash() -> str:
    """A hash of a random password. Checking it when a username doesn't exist
    makes a wrong username take as long as a wrong password."""
    method = hash_method()
    if method not in _dummy_hashes:
        _dummy_hashes[method] = auth.hash_password(secrets.token_urlsafe(16), method)
    return _dummy_hashes[method]


# ---------- Who is logged in ----------


@bp.before_app_request
def load_user() -> None:
    g.user = None
    if request.endpoint == "static":
        return
    user_id = session.get(SESSION_USER)
    if not isinstance(user_id, int):
        return
    user = db.get_user(get_db(), user_id)
    key = session.get(SESSION_KEY)
    if user is None or not isinstance(key, str) or not hmac.compare_digest(key.encode(), user.session_key.encode()):
        # The account was deleted, or logged out everywhere from another browser.
        session.pop(SESSION_USER, None)
        session.pop(SESSION_KEY, None)
        return
    g.user = user


def login_user(user: db.User) -> None:
    """Start a fresh session for ``user``. Clearing the old one prevents session fixation."""
    session.clear()
    session[SESSION_USER] = user.id
    session[SESSION_KEY] = user.session_key
    session.permanent = True  # lasts PERMANENT_SESSION_LIFETIME, renewed each day you visit


def safe_next(target: Optional[str]) -> Optional[str]:
    """``target`` if it's a page on this site to go to after logging in, otherwise None.

    Stops the login page being used to send people to another website.
    """
    if not isinstance(target, str) or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    # Browsers drop tabs and newlines from addresses, which could turn "/\t/evil.example" into "//evil.example".
    if any(character.isspace() or ord(character) < 32 or ord(character) == 127 for character in target):
        return None
    if len(target) > 2000:
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or parts.path in AUTH_PATHS or target == "/":
        return None
    return target


def require_login():
    """Send anyone who isn't logged in to the login page."""
    if g.get("user") is not None:
        return None
    if request.method == "GET":
        query = request.query_string.decode("utf-8", "replace")
        return redirect(url_for("accounts.login", next=safe_next(request.path + ("?" + query if query else ""))))
    flash("You're logged out, so nothing was saved. Log in and try again.", "error")
    return redirect(url_for("accounts.login", next=safe_next(same_site_path(request.referrer))), code=303)


def login_required(view: Callable) -> Callable:
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        response = require_login()
        return response if response is not None else view(*args, **kwargs)

    return wrapped


OLD_WORKOUTS = "The workouts logged before accounts existed are in yours."


def _signed_in(user: db.User, next_page: Optional[str], message: str, *, new: bool = False):
    login_user(user)
    if message:
        flash(message, "success")
    if new:  # straight to a few questions, and then a workout
        db.see_tip(get_db(), user.id, "new-here")
        session["after_start"] = next_page
        return redirect(url_for("first_visit.start"), code=303)
    return redirect(next_page or url_for("main.dashboard"), code=303)


# ---------- The login page ----------


@bp.get("/login")
def login():
    if g.user is not None:
        return redirect(safe_next(request.args.get("next")) or url_for("main.dashboard"))
    conn = get_db()
    has_accounts = db.has_real_users(conn)
    return render_template(
        "auth.html",
        page="login",
        next_page=safe_next(request.args.get("next")),
        google_ready=google_settings() is not None,
        local=local_sign_in(),
        username="",
        errors={},
        has_accounts=has_accounts,
        unclaimed=not has_accounts and db.has_unclaimed_lifts(conn),
        username_max=auth.USERNAME_MAX,
    )


@bp.get("/signup")
def signup():
    """Old address for creating an account. Google sign-in does both now."""
    return redirect(url_for("accounts.login", next=safe_next(request.args.get("next"))), code=301)


@bp.post("/logout")
def logout():
    session.clear()
    flash("You've logged out.", "success")
    return redirect(url_for("accounts.login"), code=303)


# ---------- Signing in with Google ----------


@bp.get("/login/google")
def google_start():
    settings = google_settings()
    next_page = safe_next(request.args.get("next"))
    if g.user is not None:
        return redirect(next_page or url_for("main.dashboard"))
    if settings is None:
        flash("Google sign-in isn't set up here yet.", "error")
        return redirect(url_for("accounts.login", next=next_page))
    redirect_uri = settings.redirect_uri(request.host_url)
    address, flow = google_auth.start(
        settings, redirect_uri, _now(), current_app.config.get("GOOGLE_AUTH_URL") or google_auth.AUTH_URL
    )
    flow["redirect_uri"] = redirect_uri
    flow["next"] = next_page
    session[SESSION_FLOW] = flow
    return redirect(address)


@bp.get("/login/google/callback")
def google_callback():
    settings = google_settings()
    flow = session.pop(SESSION_FLOW, None)
    next_page = safe_next(flow.get("next")) if isinstance(flow, dict) else None
    if settings is None:
        abort(404)
    try:
        identity = google_auth.finish(
            settings,
            flow,
            request.args,
            str(flow.get("redirect_uri", "")) if isinstance(flow, dict) else "",
            _now(),
            current_app.config.get("GOOGLE_TOKEN_URL") or google_auth.TOKEN_URL,
        )
    except google_auth.SignInError as error:
        flash(str(error), "error")
        return redirect(url_for("accounts.login", next=next_page), code=303)

    conn = get_db()
    user = db.find_google_user(conn, identity.sub)
    if user is not None:
        if user.email != identity.email:
            db.update_email(conn, user.id, identity.email)
        return _signed_in(user, next_page, f"Welcome back, {user.username}.")

    # A new face. Their account gets a username from their first name, which they can change in Settings.
    session.clear()
    pending = {
        "sub": identity.sub,
        "email": identity.email,
        "name": identity.name,
        "at": _now(),
        "next": next_page,
    }
    if identity.name and not db.has_password_accounts(conn) and not db.has_unclaimed_lifts(conn):
        try:
            return _make_account(pending, suggest_username(conn, identity.name))
        except (db.UsernameTaken, db.GoogleAccountTaken):
            pass  # two people with the same name at the same moment, so let them choose
    # They choose one when there's no name to go by, or when they may have an older account to move over.
    session[SESSION_NEW] = pending
    return redirect(url_for("accounts.welcome"), code=303)


def _new_google_account() -> Optional[Mapping[str, Any]]:
    """The Google account waiting to choose a username, if it hasn't waited too long."""
    pending = session.get(SESSION_NEW)
    if not isinstance(pending, dict):
        return None
    started = pending.get("at")
    if not isinstance(started, (int, float)) or not 0 <= _now() - started <= NEW_ACCOUNT_LIFETIME:
        session.pop(SESSION_NEW, None)
        return None
    if not isinstance(pending.get("sub"), str) or not isinstance(pending.get("email"), str):
        return None
    return pending


def suggest_username(conn, name: str = "") -> str:
    """A free username from someone's first name, like "Priya", or "Priya2" if that's taken.

    It never comes from the email address, which stays private: a username
    made from it would show part of the address to everyone.
    """
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")  # José -> Jose
    base = _NOT_ALLOWED_IN_USERNAME.sub("", plain).lstrip("._-")[: auth.USERNAME_MAX]
    if len(base) < auth.USERNAME_MIN or base.lower().startswith(auth.DEMO_PREFIX):
        base = "lifter"
    candidate = base
    number = 2
    while db.find_user(conn, candidate) is not None and number < 10_000:
        suffix = str(number)
        candidate = base[: auth.USERNAME_MAX - len(suffix)] + suffix
        number += 1
    return candidate


def _render_welcome(pending: Mapping[str, Any], username: str, errors: Dict[str, str], link_username: str = ""):
    conn = get_db()
    body = render_template(
        "welcome.html",
        page="welcome",
        email=pending["email"],
        name=pending.get("name") or "",
        username=username,
        link_username=link_username,
        errors=errors,
        can_link=db.has_password_accounts(conn),
        unclaimed=not db.has_real_users(conn) and db.has_unclaimed_lifts(conn),
        username_min=auth.USERNAME_MIN,
        username_max=auth.USERNAME_MAX,
    )
    return body, 200


def _start_again():
    flash("That took too long, so sign in with Google again.", "error")
    return redirect(url_for("accounts.login"), code=303)


@bp.route("/welcome", methods=["GET", "POST"])
def welcome():
    if g.user is not None:
        session.pop(SESSION_NEW, None)
        return redirect(url_for("main.dashboard"))
    pending = _new_google_account()
    if pending is None:
        return _start_again()
    conn = get_db()
    if request.method == "GET":
        return _render_welcome(pending, suggest_username(conn, pending.get("name") or ""), {})

    typed = request.form.get("username", "").strip()
    errors: Dict[str, str] = {}
    username = auth.check_username(typed, errors)
    if username and db.find_user(conn, username) is not None:
        errors["username"] = "That username is taken. Try another."
    if errors or username is None:
        return _render_welcome(pending, typed[:60], errors)
    try:
        return _make_account(pending, username)
    except db.UsernameTaken:
        return _render_welcome(pending, typed[:60], {"username": "That username is taken. Try another."})
    except db.GoogleAccountTaken:
        # Sent twice, perhaps from two tabs. The first one made the account.
        existing = db.find_google_user(conn, pending["sub"])
        if existing is None:
            return _start_again()
        return _signed_in(existing, safe_next(pending.get("next")), f"Welcome back, {existing.username}.")


def _make_account(pending: Mapping[str, Any], username: str):
    conn = get_db()
    user, claimed = db.create_user(
        conn, username, db.NO_PASSWORD, today(), google_sub=pending["sub"], email=pending["email"]
    )
    db.share_demo_people(conn, user.id, today())  # only if someone added them, to try sharing
    return _signed_in(user, safe_next(pending.get("next")), OLD_WORKOUTS if claimed else "", new=True)


def _locked_for(conn, key: str) -> float:
    now = _now()
    return auth.lockout_remaining(db.login_failures(conn, key, since=now - auth.LOGIN_WINDOW), now)


def _note_failure(conn, key: str) -> None:
    now = _now()
    db.record_login_failure(conn, key, now, forget_before=now - auth.LOGIN_WINDOW)


@bp.post("/welcome/link")
def link_account():
    """Move an account from before Google sign-in over to the Google account that just signed in."""
    if g.user is not None:
        return redirect(url_for("main.dashboard"))
    pending = _new_google_account()
    if pending is None:
        return _start_again()
    conn = get_db()
    typed = request.form.get("link_username", "").strip()
    password = request.form.get("link_password", "")
    suggestion = suggest_username(conn, pending.get("name") or "")
    errors: Dict[str, str] = {}
    if not typed:
        errors["link_username"] = "Enter the username of your old account."
    if not password:
        errors["link_password"] = "Enter its password."
    if errors:
        return _render_welcome(pending, suggestion, errors, typed[:60])

    key = auth.username_key(typed)[:64]
    wait = _locked_for(conn, key)
    if wait:
        errors["link"] = f"Too many wrong passwords for that username. Wait {auth.wait_text(wait)}, then try again."
        return _render_welcome(pending, suggestion, errors, typed[:60])

    user = db.find_user(conn, typed) if len(typed) <= auth.USERNAME_MAX else None
    stored = db.password_hash(conn, user.id) if user is not None and not user.is_demo else None
    if user is None or not stored or stored == db.NO_PASSWORD:
        auth.check_password(_dummy_hash(), password)  # the same work as a real check
    elif auth.check_password(stored, password):
        db.clear_login_failures(conn, key)
        try:
            linked = db.link_google(conn, user.id, pending["sub"], pending["email"])
        except db.GoogleAccountTaken:
            return _start_again()
        assert linked is not None
        return _signed_in(
            linked,
            safe_next(pending.get("next")),
            f"Your Google account now signs in to {linked.username}. Your password won't be needed again.",
        )
    _note_failure(conn, key)
    errors["link"] = "That username and password don't match an account from before Google sign-in."
    return _render_welcome(pending, suggestion, errors, typed[:60])


# ---------- Signing in on this computer, without Google ----------


@bp.post("/login/local")
def local_login():
    if not local_sign_in():
        abort(404)
    if g.user is not None:
        return redirect(url_for("main.dashboard"), code=303)
    conn = get_db()
    next_page = safe_next(request.form.get("next"))
    typed = request.form.get("username", "").strip()
    user = db.find_user(conn, typed) if typed and len(typed) <= auth.USERNAME_MAX else None
    if user is not None and not user.is_demo:
        return _signed_in(user, next_page, f"Welcome back, {user.username}.")

    errors: Dict[str, str] = {}
    username = auth.check_username(typed, errors)
    if username is not None:
        try:
            user, claimed = db.create_user(conn, username, db.NO_PASSWORD, today())
        except db.UsernameTaken:
            errors["username"] = "That username belongs to a demo lifter. Choose another."
        else:
            db.share_demo_people(conn, user.id, today())
            return _signed_in(user, next_page, OLD_WORKOUTS if claimed else "", new=True)
    has_accounts = db.has_real_users(conn)
    body = render_template(
        "auth.html",
        page="login",
        next_page=next_page,
        google_ready=False,
        local=True,
        username=typed[:60],
        errors=errors,
        has_accounts=has_accounts,
        unclaimed=not has_accounts and db.has_unclaimed_lifts(conn),
        username_max=auth.USERNAME_MAX,
    )
    return body, 200


# ---------- The account page ----------


def render_account(errors: Optional[Dict[str, Dict[str, str]]] = None, username: Optional[str] = None):
    user = g.user
    lifts, workouts, sets = db.account_summary(get_db(), user.id)
    body = render_template(
        "account.html",
        page="account",
        user=user,
        summary={"lifts": lifts, "workouts": workouts, "sets": sets},
        new_username=user.username if username is None else username,
        errors=errors or {},
        username_max=auth.USERNAME_MAX,
        back="start" if request.values.get("back") == "start" else "",
    )
    return body, 200


@bp.get("/account")
@login_required
def account():
    return render_account()


# ---------- About you, and the daily target worked out from it ----------


def _render_about(details: Dict[str, object], errors: Dict[str, str], first: bool, next_page: Optional[str]):
    body = render_template(
        "about_you.html",
        page="about",
        user=g.user,
        details=details,
        errors=errors,
        first=first,
        next_page=next_page,
        sexes=targets.SEXES,
        activities=targets.ACTIVITIES,
        goals=targets.GOALS,
    )
    return body, 200


@bp.route("/about-you", methods=["GET", "POST"])
@login_required
def about_you():
    """Size, age, activity and goal. With "first", it's the first half of working out how much to eat."""
    user = g.user
    if request.method == "GET":
        months = user.months_lifting(today())
        details: Dict[str, object] = {
            "bodyweight": plain_number(user.bodyweight) if user.bodyweight is not None else "",
            "height_feet": str(user.height // 12) if user.height is not None else "",
            "height_inches": str(user.height % 12) if user.height is not None else "",
            "age": user.age(today()) or "",
            "lifting_years": "" if months is None else str(months // 12),
            "lifting_months": "" if months is None else str(months % 12),
            "sex": user.sex or "",
            "activity": user.activity or "",
            "goals": user.goals,
            "in_averages": user.in_averages,
        }
        return _render_about(details, {}, request.args.get("first") == "1", safe_next(request.args.get("next")))

    first = request.form.get("first") == "1"
    next_page = safe_next(request.form.get("next"))
    try:
        profile = parse_profile(request.form)
    except FormErrors as exc:
        # Number boxes only accept plain numbers, so anything else isn't put back.
        details = {name: request.form.get(name, "").strip() for name in ("sex", "activity")}
        details["goals"] = request.form.getlist("goal")
        details["in_averages"] = request.form.get("in_averages") == "1"
        bodyweight = request.form.get("bodyweight", "").strip().replace(",", ".")
        details["bodyweight"] = bodyweight if _BODYWEIGHT.match(bodyweight) else ""
        for name in ("height_feet", "height_inches", "age", "lifting_years", "lifting_months"):
            typed = request.form.get(name, "").strip()
            details[name] = typed if _WHOLE.match(typed) else ""
        return _render_about(details, exc.errors, first, next_page)

    fresh = save_details(profile)
    updated = db.get_user(get_db(), user.id) or user
    plan = updated.plan(today())
    flash("Saved your details.", "success")
    if fresh:
        flash(badges.unlocked_message(fresh), "badge")
        session["new_badges"] = [status.badge.id for status in fresh]
    if first:
        return redirect(url_for("accounts.about_food", first=1, next=next_page), code=303)
    if plan or (profile.goal and under_age(updated)):
        return redirect(url_for("accounts.your_target", next=next_page), code=303)
    return redirect(url_for("social.person", username=user.username), code=303)


def _after_food(next_page: Optional[str]):
    """Your target, if there's enough to work one out."""
    next_page = next_page or url_for("food.index")
    if g.user.plan(today()) or (g.user.goals and under_age(g.user)):
        return redirect(url_for("accounts.your_target", first=1, next=next_page), code=303)
    return redirect(next_page, code=303)


@bp.route("/about-you/food", methods=["GET", "POST"])
@login_required
def about_food():
    """What they eat, for the diet plan."""
    conn, first = get_db(), request.values.get("first") == "1"
    next_page = safe_next(request.values.get("next"))
    answers = db.personal(conn, g.user.id)
    if request.method == "POST":
        lists = {name: request.form.getlist(name) for name in ("cuisines", "likes", "avoids")}
        diet, region = request.form.get("diet", ""), request.form.get("region", "")
        answers = personal.food_answers(answers, diet, region, **lists)
        if first or answers.diet:
            db.save_personal(conn, g.user.id, answers)
            if first:
                return _after_food(next_page)
            flash("Saved what you eat.", "success")
            return redirect(next_page or url_for("food.diet_plan"), code=303)
    return render_template(
        "about_food.html",
        page="about",
        answers=answers,
        first=first,
        next_page=next_page,
        missing=request.method == "POST",
        diets=personal.DIETS,
        regions=personal.REGIONS,
        cuisines=personal.CUISINES,
        likes=personal.LIKES,
        avoids=personal.AVOIDS,
    ), 422 if request.method == "POST" else 200


@bp.route("/about-you/injuries", methods=["GET", "POST"])
@login_required
def about_injuries():
    """What hurts, so workouts and warm-ups can go round it."""
    conn = get_db()
    next_page = safe_next(request.values.get("next"))
    answers = db.personal(conn, g.user.id)
    missing = False
    if request.method == "POST":
        hurts = request.form.get("hurts", "")
        spots = request.form.getlist("spots") if hurts == "yes" else []
        missing = hurts not in ("yes", "no") or (hurts == "yes" and not spots)
        if not missing:
            answers = personal.injury_answers(answers, spots)
            db.save_personal(conn, g.user.id, answers)
            if answers.sore:
                flash(f"Saved. We'll go round your {injuries.named(answers.sore)}.", "success")
            else:
                flash("Saved.", "success")
            return redirect(next_page or url_for("training.index"), code=303)
    return render_template(
        "about_injuries.html",
        page="about",
        answers=answers,
        next_page=next_page,
        missing=missing,
        spots=injuries.NAMES,
        advice=injuries.ADVICE,
        see_someone=injuries.SEE_SOMEONE,
    ), 422 if missing else 200


def save_details(profile: Profile) -> List[badges.Status]:
    """Save your details, and move your daily target along with them. Returns any badges that unlocks."""
    user, conn, day = g.user, get_db(), today()
    old_plan = user.plan(day)
    # An age that hasn't changed keeps the day it was first given, so birthdays stay about right.
    age_on = user.age_on if profile.age == user.age(day) else day
    age = user.age_given if profile.age == user.age(day) else profile.age
    since = user.lifting_since
    if profile.months_lifting != user.months_lifting(day):
        since = None if profile.months_lifting is None else _months_before(day, profile.months_lifting)
    updated = db.update_profile(
        conn,
        user.id,
        profile.bodyweight,
        profile.height,
        profile.in_averages,
        age=age,
        age_on=age_on,
        sex=profile.sex,
        activity=profile.activity,
        goals=profile.goals,
        lifting_since=since,
    )
    plan = updated.plan(day)
    # The target follows these details until they set their own.
    now = db.food_targets(conn, user.id)
    if plan and now == (old_plan.targets if old_plan else dict.fromkeys(now)):
        db.set_food_targets(conn, user.id, plan.targets)
    if profile.bodyweight == user.bodyweight:
        return []
    # A new bodyweight moves the targets of the bodyweight badges, which can unlock some.
    lifts, cardio = load_lifts(conn, user.id), db.cardio_days(conn, user.id)
    before = badges.evaluate(lifts, user.bodyweight, day, cardio).earned_ids
    return badges.newly_earned(before, badges.evaluate(lifts, profile.bodyweight, day, cardio))


def _months_before(day: date, months: int) -> date:
    """The same day of the month, that many months earlier (or the 28th, which every month has)."""
    index = day.year * 12 + day.month - 1 - months
    return date(index // 12, index % 12 + 1, min(day.day, 28))


def under_age(user: db.User) -> bool:
    age = user.age(today())
    return age is not None and age < targets.ADULT


@bp.route("/your-target", methods=["GET", "POST"])
@login_required
def your_target():
    """The daily calories and macros suggested for you, and how they're worked out."""
    conn = get_db()
    plan = g.user.plan(today())
    if plan is None and not under_age(g.user):
        return redirect(url_for("accounts.about_you"))
    if request.method == "POST" and plan is not None:
        db.set_food_targets(conn, g.user.id, plan.targets)
        flash("Daily targets saved.", "success")
        return redirect(url_for("food.index"), code=303)
    return render_template(
        "your_target.html",
        page="target",
        plan=plan,
        activity=targets.ACTIVITIES.get(g.user.activity or "", ("", ""))[1],
        in_use=plan is not None and db.food_targets(conn, g.user.id) == plan.targets,
        first=request.args.get("first") == "1",
        next_page=safe_next(request.args.get("next")),
    )


@bp.post("/account/picture")
@login_required
def change_picture():
    file = request.files.get("picture")
    data = file.read(pictures.MOST_BYTES + 1) if file else b""
    if request.form.get("remove"):
        db.set_picture(get_db(), g.user.id, None)
        flash("Removed your picture.", "success")
    elif pictures.acceptable(data):
        db.set_picture(get_db(), g.user.id, data)
        flash("That's your new picture.", "success")
    else:
        flash("That picture didn't work. Try another photo.", "error")
    return redirect(url_for("social.person", username=g.user.username), code=303)


@bp.post("/account/banner")
@login_required
def change_banner():
    file = request.files.get("banner")
    data = file.read(pictures.BANNER_MOST_BYTES + 1) if file else b""
    if request.form.get("remove"):
        db.set_banner(get_db(), g.user.id, None)
        flash("Removed your banner.", "success")
    elif pictures.acceptable_banner(data):
        db.set_banner(get_db(), g.user.id, data)
        flash("That's your new banner.", "success")
    else:
        flash("That banner didn't work. Try another photo.", "error")
    return redirect(url_for("social.person", username=g.user.username), code=303)


@bp.post("/tour/done")
@login_required
def finish_tour():
    db.tour_seen(get_db(), g.user.id)
    return "", 204


@bp.post("/account/username")
@login_required
def change_username():
    typed = request.form.get("username", "").strip()
    error = rename(typed)
    if error:
        return render_account(errors={"username": {"username": error}}, username=typed[:60])
    flash(f"Your username is now {typed}. People you share with will see the new name.", "success")
    back = "first_visit.ready" if request.form.get("back") == "start" else "accounts.account"
    return redirect(url_for(back), code=303)


def rename(typed: str) -> Optional[str]:
    """Change your username. Returns what's wrong with the new one, if anything is."""
    conn, errors = get_db(), {}
    username = auth.check_username(typed, errors)
    if username is None:
        return errors["username"]
    if username == g.user.username:
        return "That's already your username."
    other = db.find_user(conn, username)
    if other is None or other.id == g.user.id:
        try:
            db.rename_user(conn, g.user.id, username)
            return None
        except db.UsernameTaken:
            pass
    return "That username is taken. Try another."


@bp.post("/account/logout-everywhere")
@login_required
def logout_everywhere():
    updated = db.new_session_key(get_db(), g.user.id)
    assert updated is not None
    login_user(updated)  # this browser stays logged in with the new key
    flash("Logged out of every other browser and device.", "success")
    return redirect(url_for("accounts.account"), code=303)


@bp.post("/account/delete")
@login_required
def delete_account():
    conn = get_db()
    user = g.user
    typed = request.form.get("confirm_username", "").strip()
    if not typed:
        error = "Type your username to delete your account."
    elif auth.username_key(typed) != auth.username_key(user.username):
        error = f"That isn't your username. Type {user.username} to delete your account."
    else:
        db.delete_user(conn, user.id)
        session.clear()
        flash(f"Deleted the account {user.username} and all its workouts.", "success")
        return redirect(url_for("accounts.login"), code=303)
    return render_account(errors={"delete": {"confirm_username": error}})
