"""Getting pages to the browser quickly.

The site may be hosted an ocean away from the person using it, where every
trip to the server and back takes a quarter of a second or more. So:

- Pages, styles and scripts are compressed, to arrive in fewer trips.
- Static files are kept by the browser for a year. Their addresses carry the
  app's version, so an update still shows up straight away.
- The service worker (templates/sw.js) loads the pages you're likely to open
  next ahead of time. Those requests leave your session alone, so they can't
  use up a message meant for you or bring back a session you've just ended.
"""

from __future__ import annotations

import gzip
import time
from collections import OrderedDict
from typing import Tuple

from flask import Flask, Response, g, request, session
from flask.globals import request_ctx
from flask.sessions import SecureCookieSessionInterface

DAY = 86400
YEAR = 365 * DAY
WEEK = 7 * DAY
SMALLEST = 700  # bytes: anything smaller fits in one packet as it is
COMPRESSIBLE = {
    "text/html",
    "text/css",
    "text/javascript",
    "text/csv",
    "application/json",
    "application/manifest+json",
    "image/svg+xml",
}
PRELOAD_HEADER = "X-Preload"
ONE_TIME_HEADER = "X-One-Time"

_packed: OrderedDict[Tuple[str, str], bytes] = OrderedDict()  # static files, already compressed
PACKED_FILES = 64


def is_preload() -> bool:
    """Whether the service worker is loading this page ahead of time, with nobody looking at it yet."""
    return PRELOAD_HEADER in request.headers


def only_once() -> None:
    """Mark this page as one that shouldn't be shown again, because it says something just happened."""
    g.only_once = True


class SessionInterface(SecureCookieSessionInterface):
    """The usual signed cookie, sent back only when it has to be.

    Flask sends it with every answer, to keep you signed in for longer. But a browser asks for several things
    at once, and the slowest answer would bring back the cookie from before a quicker one changed it. A form's
    token went missing that way, so saving said the form had expired. Now it's sent when something in it has
    changed, and once a day with a page you open. Files, the service worker and pages loaded ahead leave it alone.
    """

    def should_set_cookie(self, app: Flask, session_) -> bool:
        return session_.modified

    def save_session(self, app: Flask, session_, response: Response) -> None:
        if is_preload():
            return
        opened = request.method == "GET" and response.status_code == 200 and response.mimetype == "text/html"
        day = int(time.time() // DAY)
        if opened and session_.permanent and session_.get("renewed") != day:
            session_["renewed"] = day
        super().save_session(app, session_, response)


def _compress(response: Response) -> None:
    if (
        response.status_code != 200
        or response.mimetype not in COMPRESSIBLE
        or "Content-Encoding" in response.headers
        or "gzip" not in request.headers.get("Accept-Encoding", "")
        or (response.is_streamed and not response.direct_passthrough)
    ):
        return
    response.vary.add("Accept-Encoding")
    if response.content_length is not None and response.content_length < SMALLEST:
        return
    etag, _ = response.get_etag()
    key = (request.path, etag) if request.endpoint == "static" and etag else None
    packed = _packed.get(key) if key else None
    if packed is None:
        response.direct_passthrough = False  # a file is normally sent straight from disk
        body = response.get_data()
        if len(body) < SMALLEST:
            return
        packed = gzip.compress(body, 6, mtime=0)
        if key:
            _packed[key] = packed
            while len(_packed) > PACKED_FILES:
                _packed.popitem(last=False)
    response.direct_passthrough = False
    response.set_data(packed)
    response.headers["Content-Encoding"] = "gzip"
    if etag:  # the same file, but not the same bytes
        response.set_etag(etag, weak=True)


def init_app(app: Flask) -> None:
    app.session_interface = SessionInterface()

    @app.before_request
    def leave_messages_alone():
        # A message is waiting for the next page you open, so don't let a page nobody's looking at have it.
        if is_preload() and (session.get("_flashes") or "just_logged" in session):
            return "", 204
        return None

    @app.after_request
    def deliver(response: Response) -> Response:
        if request.endpoint == "static" and response.status_code in (200, 206, 304):
            versioned = bool(request.args.get("v"))
            response.headers["Cache-Control"] = (
                f"public, max-age={YEAR}, immutable" if versioned else f"public, max-age={WEEK}"
            )
        if g.get("only_once") or request_ctx.flashes:
            response.headers[ONE_TIME_HEADER] = "1"
        _compress(response)
        return response
