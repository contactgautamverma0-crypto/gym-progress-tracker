"""What every page needs while it handles a request: the database, today's date and the site's address."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from flask import Flask, current_app, g, has_request_context, request

from . import db


def get_db() -> sqlite3.Connection:
    """One connection per request, closed when the request ends."""
    if "db" not in g:
        g.db = db.connect(current_app.config["DATABASE"])
    return g.db


def close_db(_error: Optional[BaseException] = None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


OFFSET_COOKIE = "utc_offset"  # minutes ahead of UTC, set by static/js/page-transitions.js
OFFSET_HEADER = "Utc-Offset"  # the same, from the iPhone app
FURTHEST_BEHIND, FURTHEST_AHEAD = -12 * 60, 14 * 60


def utc_offset() -> Optional[int]:
    """The visitor's time zone, in minutes ahead of UTC, if the browser or the iPhone app has said."""
    if not has_request_context():
        return None
    offset = request.headers.get(OFFSET_HEADER, type=int)
    if offset is None:
        offset = request.cookies.get(OFFSET_COOKIE, type=int)
    return offset if offset is not None and FURTHEST_BEHIND <= offset <= FURTHEST_AHEAD else None


def today() -> date:
    """Today's date where the visitor is, as the server may be in another time zone.

    Tests can pin it with the TODAY config value. Until the browser has said its time zone, the server's is used.
    """
    pinned = current_app.config.get("TODAY")
    if pinned:
        return pinned
    offset = utc_offset()
    if offset is None:
        return date.today()
    return (now_utc() + timedelta(minutes=offset)).date()


def local_time(at: float) -> datetime:
    """When something happened, in the visitor's time. ``at`` is in seconds since 1970."""
    offset = utc_offset()
    if offset is None:
        return datetime.fromtimestamp(at)
    return datetime.fromtimestamp(at, timezone(timedelta(minutes=offset))).replace(tzinfo=None)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def site_url() -> str:
    """The address people open the site at, like https://example.com, with no slash at the end."""
    settings = current_app.config.get("GOOGLE")
    return (settings.public_url if settings and settings.public_url else request.url_root).rstrip("/")


def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)
