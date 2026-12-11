"""Protection against cross-site request forgery.

Every form includes a random token that is also stored in the signed session
cookie. A POST without the matching token is rejected, so another website
can't submit forms to the tracker in your browser.
"""

from __future__ import annotations

import hmac
import secrets
from typing import Optional
from urllib.parse import urlsplit

from flask import Flask, flash, redirect, request, session, url_for

SESSION_KEY = "_csrf_token"
FORM_FIELD = "csrf_token"


def csrf_token() -> str:
    token = session.get(SESSION_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[SESSION_KEY] = token
    return token


def _same_site_path(url: Optional[str]) -> Optional[str]:
    """The path of ``url`` if it points back at this site, otherwise None."""
    if not url:
        return None
    parts = urlsplit(url)
    if parts.netloc != request.host or parts.scheme not in ("http", "https"):
        return None
    path = parts.path or "/"
    return f"{path}?{parts.query}" if parts.query else path


def init_csrf(app: Flask) -> None:
    app.add_template_global(csrf_token)
    app.add_template_global(FORM_FIELD, "csrf_field_name")

    @app.before_request
    def check_csrf_token():
        if request.method != "POST":
            return None
        expected = session.get(SESSION_KEY)
        sent = request.form.get(FORM_FIELD, "")
        if expected and sent and hmac.compare_digest(str(sent).encode(), str(expected).encode()):
            return None
        flash("That form had expired, so nothing was saved. Please try again.", "error")
        return redirect(_same_site_path(request.referrer) or url_for("main.dashboard"), code=303)
