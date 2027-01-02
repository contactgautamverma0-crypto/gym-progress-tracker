"""Protection against cross-site request forgery.

Every form includes a random token that is also stored in the signed session
cookie. A POST without the matching token is rejected, so another website
can't submit forms to the site in your browser.

Pages are compressed, and how well a page compresses can give away what's in it
(the BREACH attack). So the token is mixed with fresh random bytes each time
it's written, and never looks the same twice.
"""

from __future__ import annotations

import base64
import binascii
import hmac
import secrets
from typing import Optional
from urllib.parse import urlsplit

from flask import Flask, flash, jsonify, redirect, request, session, url_for

SESSION_KEY = "_csrf_token"
FORM_FIELD = "csrf_token"


def _mix(one: bytes, other: bytes) -> bytes:
    return bytes(a ^ b for a, b in zip(one, other))


def mask_token(token: str) -> str:
    """Random bytes, then the token mixed with them."""
    secret = token.encode()
    mask = secrets.token_bytes(len(secret))
    return base64.urlsafe_b64encode(mask + _mix(mask, secret)).decode()


def csrf_token() -> str:
    """The token for a form. Different every time, but all of them work until you sign out."""
    token = session.get(SESSION_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[SESSION_KEY] = token
    return mask_token(token)


def token_matches(sent: str, expected: str) -> bool:
    """Whether a form's token, once unmixed, is the session's."""
    try:
        raw = base64.urlsafe_b64decode(sent.encode())
    except (ValueError, binascii.Error):
        return False
    half = len(raw) // 2
    return hmac.compare_digest(_mix(raw[:half], raw[half:]), expected.encode())


def same_site_path(url: Optional[str]) -> Optional[str]:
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
        if request.blueprint == "api":
            return None  # it never looks at cookies, so another website has nothing to borrow
        expected = session.get(SESSION_KEY)
        sent = request.form.get(FORM_FIELD, "")
        if expected and sent and token_matches(sent, expected):
            return None
        if request.headers.get("X-Queued"):
            return jsonify(token=csrf_token()), 409  # outbox.js tries again with it. Other websites can't read this
        flash("That form had expired, so nothing was saved. Please try again.", "error")
        return redirect(same_site_path(request.referrer) or url_for("main.dashboard"), code=303)
