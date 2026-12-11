"""What every page needs while it handles a request: the database and today's date."""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Optional

from flask import Flask, current_app, g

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


def init_app(app: Flask) -> None:
    app.teardown_appcontext(close_db)
