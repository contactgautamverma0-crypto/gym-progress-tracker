"""Create and configure the Flask app."""

from __future__ import annotations

import contextlib
import mimetypes
import os
import secrets
import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Any, Mapping, Optional

from flask import Flask, abort, current_app, g, render_template, request, session
from werkzeug.exceptions import HTTPException

from . import (  # noqa: F401 - some add their addresses to api.bp or food.bp
    accounts,
    api,
    api_food,
    api_friends,
    api_you,
    backups,
    badges,
    barcodes,
    context,
    db,
    delivery,
    dieting,
    exercise_library,
    feed,
    google_auth,
    importer,
    invites,
    library,
    notices,
    nutrition,
    owner,
    pwa,
    social,
    streaks,
    training,
    versus,
    views,
)
from .auth import HASH_METHOD
from .compare import MIN_PEOPLE
from .csrf import init_csrf
from .formatting import register_template_helpers

# Everything the pages load comes from this app, so the policy can be strict.
# Inline style attributes are allowed because templates use them for CSS variables.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


# Some Windows computers map .js and .css to text/plain in the registry. Browsers
# refuse to run scripts or styles with the wrong type when nosniff is set, so
# the types are set here rather than trusting the system.
STATIC_TYPES = {
    ".js": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
}


def _register_static_types() -> None:
    for extension, mime_type in STATIC_TYPES.items():
        mimetypes.add_type(mime_type, extension)


def create_app(config: Optional[Mapping[str, Any]] = None, instance_path: Optional[str] = None) -> Flask:
    """Build the app.

    ``config`` can set DATABASE (path to the SQLite file), SECRET_KEY, TODAY
    (a fixed date, used by the tests), PASSWORD_HASH_METHOD,
    AVERAGE_MIN_PEOPLE, BACKUPS (whether to copy the database every day),
    GOOGLE (a google_auth.Settings, or None to turn Google sign-in off) and
    LOCAL_SIGN_IN. Without them, the database, a generated secret key and the
    Google settings are kept in the ``instance`` folder, next to the
    ``gym_tracker`` folder unless ``instance_path`` says otherwise.

    LOCAL_SIGN_IN lets people in with just a username when Google isn't set
    up. Only ``python -m gym_tracker`` turns it on, and only when it listens
    on this computer's own address. Pages are then only served to addresses
    that mean this computer, so another website can't reach them through a
    look-alike domain (DNS rebinding).
    """
    _register_static_types()
    app = Flask(__name__, instance_relative_config=True, instance_path=instance_path)
    app.config.update(
        DATABASE=None,
        SECRET_KEY=None,
        TODAY=None,
        PASSWORD_HASH_METHOD=HASH_METHOD,
        AVERAGE_MIN_PEOPLE=MIN_PEOPLE,
        # Lax, not Strict: the session must come back with the browser from Google's sign-in page.
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_HTTPONLY=True,
        LOCAL_SIGN_IN=False,
        GOOGLE_AUTH_URL=google_auth.AUTH_URL,
        GOOGLE_TOKEN_URL=google_auth.TOKEN_URL,
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        BACKUPS=not config,  # copy the real database every day, but not a test's
        MAX_CONTENT_LENGTH=280 * 1024,  # enough for a shared photo, which the browser shrinks first
    )
    if config:
        app.config.update(config)

    if not app.config["DATABASE"]:
        app.config["DATABASE"] = os.environ.get("GYM_DB") or str(Path(app.instance_path) / "gym.db")
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or _instance_secret_key(app)
    if "GOOGLE" not in app.config:
        app.config["GOOGLE"] = google_auth.load_settings(app.instance_path)
    if app.config["BACKUPS"]:
        backups.before_update(app.config["DATABASE"], db.SCHEMA_VERSION)
    settings = app.config["GOOGLE"]
    online = settings is not None and (settings.public_url or "").startswith("https://")
    if online:
        # The session cookie only travels over HTTPS once the site is online.
        app.config["SESSION_COOKIE_SECURE"] = True

    # Registered first, so nothing else runs for a request that doesn't belong here.
    @app.before_request
    def only_this_computer():
        if current_app.config.get("LOCAL_SIGN_IN") and not is_loopback_host(request.host):
            abort(400)

    context.init_app(app)
    backups.init_app(app)
    delivery.init_app(app)

    # A file of workouts can be bigger than anything else people send. Before the form is first read.
    @app.before_request
    def room_for_workouts():
        if request.endpoint == "importer.start":
            request.max_content_length = importer.MOST_BYTES + 64 * 1024

    init_csrf(app)  # before the blueprints, so a forged form is turned away first
    register_template_helpers(app)
    versus.register(app)
    app.add_template_global(exercise_library.BODY_SIDES, "body_sides")
    app.add_template_global(exercise_library.EQUIPMENT_ICONS, "equipment_icons")
    app.add_template_global(exercise_library.AREA_NAMES, "area_names")
    app.register_blueprint(accounts.bp)
    app.register_blueprint(views.bp)
    app.register_blueprint(social.bp)
    app.register_blueprint(library.bp)
    app.register_blueprint(training.bp)
    app.register_blueprint(nutrition.bp)
    app.register_blueprint(pwa.bp)
    app.register_blueprint(owner.bp)
    app.register_blueprint(importer.bp)
    app.register_blueprint(invites.bp)
    feed.register(app)
    notices.register(app)
    app.register_blueprint(api.bp)
    app.register_blueprint(api.connect)

    @app.context_processor
    def inject_globals():
        return {
            "today": context.today(),
            "current_user": g.get("user"),
            "has_sample_workouts": _has_sample_workouts,
            "header_streak": _header_streak,
            "new_badge": _new_badge,
            "has_plan_days": _has_plan_days,
            "site_url": context.site_url,
        }

    # Also used for unexpected crashes, which Flask turns into a 500 error
    # after logging the traceback to the terminal.
    @app.errorhandler(HTTPException)
    def http_error(error: HTTPException):
        if request.path.startswith(api.PREFIX):
            return api.problem(error.code or 500, error.name)
        return render_template("error.html", error=error), error.code

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if online:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
        return response

    return app


def is_loopback_host(host: str) -> bool:
    """True if a Host header names this computer, like 127.0.0.1:8000 or localhost."""
    if host.startswith("["):
        name = host[1 : host.find("]")] if "]" in host else ""
    else:
        name = host.rsplit(":", 1)[0] if host.count(":") == 1 else host
    return name.lower() in google_auth.LOOPBACK_HOSTS


def _header_streak() -> Optional[streaks.Streak]:
    """The day streak shown in the top bar. Worked out only when a page draws it."""
    user = g.get("user")
    if user is None:
        return None
    if "header_streak" not in g:
        try:
            g.header_streak = streaks.streak(db.active_days(context.get_db(), user.id), context.today())
        except sqlite3.Error:  # an error page shouldn't fail because of the streak
            g.header_streak = None
    return g.header_streak


def _has_plan_days() -> bool:
    """Whether they've planned a day of training, so the plus opens their plan rather than an empty form."""
    user = g.get("user")
    if user is None:
        return False
    if "has_plan_days" not in g:
        try:
            g.has_plan_days = any(not day.rest for day in db.plan_week(context.get_db(), user.id).values())
        except sqlite3.Error:  # an error page shouldn't fail because of the menu
            g.has_plan_days = False
    return g.has_plan_days


def _new_badge() -> Optional[badges.Status]:
    """The hardest badge just earned, so its toast can show the medal. None once the badges page has shown it."""
    ids = set(session.get("new_badges") or [])
    fresh = [badge for badge in badges.CATALOGUE if badge.id in ids]
    if not fresh:
        return None
    return badges.Status(max(fresh, key=lambda badge: badge.tier), earned_on=context.today())


def _has_sample_workouts() -> bool:
    """Whether to show the sample banner. Asked only when a page is drawn."""
    user = g.get("user")
    if user is None:
        return False
    try:
        return db.has_sample_data(context.get_db(), user.id)
    except sqlite3.Error:  # an error page shouldn't fail because of the banner
        return False


def _instance_secret_key(app: Flask) -> str:
    """Read the secret key from the instance folder, creating one on first run.

    Keeping it in a file means you stay signed in to your own forms after a
    restart, without putting a secret in the code.
    """
    path = Path(app.instance_path) / "secret_key"
    if path.exists():
        key = path.read_text(encoding="utf-8").strip()
        if key:
            return key
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_hex(32)
    path.write_text(key, encoding="utf-8")
    with contextlib.suppress(OSError):  # not every file system supports permissions
        path.chmod(0o600)
    return key
