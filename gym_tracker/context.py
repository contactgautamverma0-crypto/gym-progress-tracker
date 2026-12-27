"""What every page needs while it handles a request: the database, today's date and the site's address."""

from __future__ import annotations

import ipaddress
import sqlite3
from datetime import date
from typing import Optional
from urllib.parse import urlsplit

from flask import Flask, current_app, g, request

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


def today() -> date:
    """Today's date. Tests can pin it with the TODAY config value."""
    return current_app.config.get("TODAY") or date.today()


def site_url() -> str:
    """The address people open the site at, like https://example.com, with no slash at the end."""
    settings = current_app.config.get("GOOGLE")
    return (settings.public_url if settings and settings.public_url else request.url_root).rstrip("/")


def site_name() -> str:
    """The site's address as you'd write it on a photo, like example.com.

    Empty when only this computer or network can open it, as it'd be no use to anyone else.
    """
    host = urlsplit(site_url()).hostname or ""
    try:
        ipaddress.ip_address(host)
        return ""
    except ValueError:
        pass
    if "." not in host or host.endswith((".local", ".localhost")):
        return ""
    return host[4:] if host.startswith("www.") else host


def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)
