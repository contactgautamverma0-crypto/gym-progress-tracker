"""Create and configure the Flask app."""

from __future__ import annotations

import contextlib
import mimetypes
import os
import secrets
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Mapping, Optional

from flask import Flask, current_app, g, render_template
from werkzeug.exceptions import HTTPException

from . import accounts, context, db, social, views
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
    (a fixed date, used by the tests), PASSWORD_HASH_METHOD and
    AVERAGE_MIN_PEOPLE. Without them, the database and a generated secret key
    are kept in the ``instance`` folder, next to the ``gym_tracker`` folder
    unless ``instance_path`` says otherwise.
    """
    _register_static_types()
    app = Flask(__name__, instance_relative_config=True, instance_path=instance_path)
    app.config.update(
        DATABASE=None,
        SECRET_KEY=None,
        TODAY=None,
        PASSWORD_HASH_METHOD=HASH_METHOD,
        AVERAGE_MIN_PEOPLE=MIN_PEOPLE,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        MAX_CONTENT_LENGTH=64 * 1024,
    )
    if config:
        app.config.update(config)

    if not app.config["DATABASE"]:
        app.config["DATABASE"] = os.environ.get("GYM_DB") or str(Path(app.instance_path) / "gym.db")
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY") or _instance_secret_key(app)

    context.init_app(app)
    init_csrf(app)  # before the blueprints, so a forged form is turned away first
    register_template_helpers(app)
    app.register_blueprint(accounts.bp)
    app.register_blueprint(views.bp)
    app.register_blueprint(social.bp)

    @app.context_processor
    def inject_globals():
        return {
            "today": current_app.config.get("TODAY") or date.today(),
            "current_user": g.get("user"),
            "has_sample_workouts": _has_sample_workouts,
        }

    # Also used for unexpected crashes, which Flask turns into a 500 error
    # after logging the traceback to the terminal.
    @app.errorhandler(HTTPException)
    def http_error(error: HTTPException):
        return render_template("error.html", error=error), error.code

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        return response

    return app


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
