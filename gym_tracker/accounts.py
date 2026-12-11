"""Accounts: signing up, logging in and out, and the account page.

A logged-in browser keeps the account's id and session key in Flask's signed
session cookie. The session key changes with the password, so changing it
logs out every other browser.
"""

from __future__ import annotations

import functools
import hmac
import re
import secrets
import time
from typing import Callable, Dict, Optional
from urllib.parse import urlsplit

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, session, url_for

from . import auth, db
from .context import get_db, today
from .csrf import same_site_path
from .formatting import plain_number
from .forms import FormErrors, parse_profile

bp = Blueprint("accounts", __name__)

SESSION_USER = "user_id"
SESSION_KEY = "session_key"
AUTH_PATHS = ("/login", "/signup", "/logout")
# What the number boxes on the account page can be given back after a mistake.
_BODYWEIGHT = re.compile(r"^[0-9]{1,3}(\.[0-9]{1,2})?$")
_WHOLE = re.compile(r"^[0-9]{1,2}$")


def _now() -> float:
    """The time in seconds. Tests replace this to move the clock on."""
    return time.time()


def hash_method() -> str:
    return current_app.config.get("PASSWORD_HASH_METHOD") or auth.HASH_METHOD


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
        # The account was deleted, or its password changed in another browser.
        session.pop(SESSION_USER, None)
        session.pop(SESSION_KEY, None)
        return
    g.user = user


def login_user(user: db.User) -> None:
    """Start a fresh session for ``user``. Clearing the old one prevents session fixation."""
    session.clear()
    session[SESSION_USER] = user.id
    session[SESSION_KEY] = user.session_key
    session.permanent = True  # lasts PERMANENT_SESSION_LIFETIME, renewed on every visit


def safe_next(target: Optional[str]) -> Optional[str]:
    """``target`` if it's a page on this site to go to after logging in, otherwise None.

    Stops the login form being used to send people to another website.
    """
    if not target or not target.startswith("/") or target.startswith("//") or "\\" in target:
        return None
    # Browsers drop tabs and newlines from addresses, which could turn "/\t/evil.example" into "//evil.example".
    if any(character.isspace() or ord(character) < 32 or ord(character) == 127 for character in target):
        return None
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or parts.path in AUTH_PATHS or target == "/":
        return None
    return target


def require_login():
    """Send anyone who isn't logged in to the login page, or the sign-up page if there are no accounts yet."""
    if g.get("user") is not None:
        return None
    endpoint = "accounts.login" if db.has_real_users(get_db()) else "accounts.signup"
    if request.method == "GET":
        query = request.query_string.decode("utf-8", "replace")
        return redirect(url_for(endpoint, next=safe_next(request.path + ("?" + query if query else ""))))
    flash("You're logged out, so nothing was saved. Log in and try again.", "error")
    return redirect(url_for(endpoint, next=safe_next(same_site_path(request.referrer))), code=303)


def login_required(view: Callable) -> Callable:
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        response = require_login()
        return response if response is not None else view(*args, **kwargs)

    return wrapped


# ---------- Wrong-password limits ----------


def _locked_for(conn, key: str) -> float:
    now = _now()
    return auth.lockout_remaining(db.login_failures(conn, key, since=now - auth.LOGIN_WINDOW), now)


def _note_failure(conn, key: str) -> None:
    now = _now()
    db.record_login_failure(conn, key, now, forget_before=now - auth.LOGIN_WINDOW)


def _confirm_password(conn, user: db.User, password: str, errors: Dict[str, str], field: str) -> bool:
    """Check the password of the logged-in account, with the same limits as the login form."""
    key = auth.username_key(user.username)
    wait = _locked_for(conn, key)
    if wait:
        errors[field] = f"Too many wrong passwords. Wait {auth.wait_text(wait)}, then try again."
        return False
    stored = db.password_hash(conn, user.id)
    if stored and auth.check_password(stored, password):
        db.clear_login_failures(conn, key)
        return True
    _note_failure(conn, key)
    errors[field] = "That isn't your current password."
    return False


# ---------- Signing up and logging in ----------


def _logged_in_redirect():
    return redirect(safe_next(request.values.get("next")) or url_for("main.dashboard"))


def render_auth(mode: str, username: str, errors: Dict[str, str], next_page: Optional[str]):
    conn = get_db()
    has_accounts = db.has_real_users(conn)
    body = render_template(
        "auth.html",
        page=mode,
        mode=mode,
        username=username,
        errors=errors,
        next_page=next_page,
        has_accounts=has_accounts,
        unclaimed=mode == "signup" and not has_accounts and db.has_unclaimed_lifts(conn),
        limits={
            "username_min": auth.USERNAME_MIN,
            "username_max": auth.USERNAME_MAX,
            "password_min": auth.PASSWORD_MIN,
            "password_max": auth.PASSWORD_MAX,
        },
    )
    return body, 200


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if g.user is not None:
        return _logged_in_redirect()
    next_page = safe_next(request.values.get("next"))
    if request.method == "GET":
        return render_auth("signup", "", {}, next_page)

    conn = get_db()
    typed = request.form.get("username", "").strip()
    errors: Dict[str, str] = {}
    username = auth.check_username(typed, errors)
    password = auth.check_new_password(
        request.form.get("password"), request.form.get("confirm"), errors, username=username or typed
    )
    if username and "username" not in errors and db.find_user(conn, username) is not None:
        errors["username"] = "That username is taken. Try another."
    if errors or username is None or password is None:
        return render_auth("signup", typed[:60], errors, next_page)
    try:
        user, claimed = db.create_user(conn, username, auth.hash_password(password, hash_method()), today())
    except db.UsernameTaken:
        return render_auth("signup", typed[:60], {"username": "That username is taken. Try another."}, next_page)

    db.share_demo_people(conn, user.id, today())  # only if someone added them, to try sharing
    login_user(user)
    message = f"Welcome, {user.username}. Your account is ready."
    if claimed:
        message += " The workouts you logged before accounts existed are in it."
    flash(message, "success")
    return redirect(next_page or url_for("main.dashboard"), code=303)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return _logged_in_redirect()
    next_page = safe_next(request.values.get("next"))
    if request.method == "GET":
        return render_auth("login", "", {}, next_page)

    conn = get_db()
    typed = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    errors: Dict[str, str] = {}
    if not typed:
        errors["username"] = "Enter your username."
    if not password:
        errors["password"] = "Enter your password."
    if errors:
        return render_auth("login", typed[:60], errors, next_page)

    key = auth.username_key(typed)[:64]
    wait = _locked_for(conn, key)
    if wait:
        errors["form"] = f"Too many wrong passwords for that username. Wait {auth.wait_text(wait)}, then try again."
        return render_auth("login", typed[:60], errors, next_page)

    user = db.find_user(conn, typed) if len(typed) <= auth.USERNAME_MAX else None
    stored = db.password_hash(conn, user.id) if user is not None else None
    if user is None or stored is None:
        auth.check_password(_dummy_hash(), password)  # the same work as a real check
    elif auth.check_password(stored, password):
        db.clear_login_failures(conn, key)
        if auth.needs_rehash(stored, hash_method()):
            db.set_password(conn, user.id, auth.hash_password(password, hash_method()), sign_out_others=False)
        login_user(user)
        flash(f"Welcome back, {user.username}.", "success")
        return redirect(next_page or url_for("main.dashboard"), code=303)

    _note_failure(conn, key)
    errors["form"] = "That username and password don't match. Check them and try again."
    return render_auth("login", typed[:60], errors, next_page)


@bp.post("/logout")
def logout():
    session.clear()
    flash("You've logged out.", "success")
    return redirect(url_for("accounts.login"), code=303)


# ---------- The account page ----------


def render_account(errors: Optional[Dict[str, Dict[str, str]]] = None, profile: Optional[Dict[str, object]] = None):
    user = g.user
    lifts, workouts, sets = db.account_summary(get_db(), user.id)
    if profile is None:
        profile = {
            "bodyweight": plain_number(user.bodyweight) if user.bodyweight is not None else "",
            "height_feet": str(user.height // 12) if user.height is not None else "",
            "height_inches": str(user.height % 12) if user.height is not None else "",
            "in_averages": user.in_averages,
        }
    body = render_template(
        "account.html",
        page="account",
        user=user,
        summary={"lifts": lifts, "workouts": workouts, "sets": sets},
        profile=profile,
        errors=errors or {},
        password_min=auth.PASSWORD_MIN,
    )
    return body, 200


@bp.get("/account")
@login_required
def account():
    return render_account()


@bp.post("/account/profile")
@login_required
def update_profile():
    try:
        profile = parse_profile(request.form)
    except FormErrors as exc:
        # Number boxes only accept plain numbers, so anything else isn't put back.
        bodyweight = request.form.get("bodyweight", "").strip().replace(",", ".")
        feet = request.form.get("height_feet", "").strip()
        inches = request.form.get("height_inches", "").strip()
        values: Dict[str, object] = {
            "bodyweight": bodyweight if _BODYWEIGHT.match(bodyweight) else "",
            "height_feet": feet if _WHOLE.match(feet) else "",
            "height_inches": inches if _WHOLE.match(inches) else "",
            "in_averages": request.form.get("in_averages") == "1",
        }
        return render_account(errors={"profile": exc.errors}, profile=values)
    db.update_profile(get_db(), g.user.id, profile.bodyweight, profile.height, profile.in_averages)
    flash("Saved your details.", "success")
    return redirect(url_for("accounts.account"), code=303)


@bp.post("/account/password")
@login_required
def change_password():
    conn = get_db()
    user = g.user
    errors: Dict[str, str] = {}
    current = request.form.get("current_password", "")
    new = auth.check_new_password(
        request.form.get("new_password"),
        request.form.get("confirm_password"),
        errors,
        username=user.username,
        field="new_password",
        confirm_field="confirm_password",
    )
    if not current:
        errors["current_password"] = "Enter your current password."
    elif new is not None and not errors:
        if new == auth.normalize(current):
            errors["new_password"] = "Choose a password that's different from your current one."
        else:
            _confirm_password(conn, user, current, errors, "current_password")
    if errors or new is None:
        return render_account(errors={"password": errors})

    updated = db.set_password(conn, user.id, auth.hash_password(new, hash_method()))
    assert updated is not None
    login_user(updated)  # this browser stays logged in with the new session key
    flash("Password changed. Any other browsers you were logged in on will need to log in again.", "success")
    return redirect(url_for("accounts.account"), code=303)


@bp.post("/account/delete")
@login_required
def delete_account():
    conn = get_db()
    user = g.user
    errors: Dict[str, str] = {}
    password = request.form.get("delete_password", "")
    if not password:
        errors["delete_password"] = "Enter your password to delete your account."
    elif _confirm_password(conn, user, password, errors, "delete_password"):
        db.delete_user(conn, user.id)
        session.clear()
        flash(f"Deleted the account {user.username} and all its workouts.", "success")
        return redirect(url_for("accounts.signup"), code=303)
    return render_account(errors={"delete": errors})
