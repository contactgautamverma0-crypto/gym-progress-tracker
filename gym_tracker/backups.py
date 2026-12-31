"""Copies of the database, one a day, so a broken file doesn't lose everyone's workouts.

There's nothing to schedule: the first page someone opens each day makes that day's copy, after the page has been
sent. Copies are in a folder called "backups" next to the database. They're on the same disk as the database, so
whoever runs the site should also download one now and then, from the owner page.
"""

from __future__ import annotations

import contextlib
import gzip
import logging
import os
import re
import shutil
import sqlite3
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import List, Optional

from flask import Flask, Response, request

KEEP = 7
ROOM = 90 * 1024 * 1024  # bytes for all the copies: the free hosting has 512 MB for everything
ROOM_FOR_ONE = 30 * 1024 * 1024  # a bigger database is copied without the pictures in posts
STALE = 600  # seconds before another copy can take over from one that never finished
_NAME = re.compile(r"^gym-(\d{4}-\d{2}-\d{2})(-[a-z-]+)?\.db\.gz$")

log = logging.getLogger(__name__)


class BackupError(Exception):
    """A copy couldn't be made or used. The message is for whoever runs the site."""


@dataclass(frozen=True)
class Backup:
    path: Path
    day: date
    label: str  # "", or why it was made, like "before update"
    bytes: int


def folder(database: str) -> Path:
    return Path(database).resolve().parent / "backups"


def listed(database: str) -> List[Backup]:
    """Every copy, newest first."""
    found = []
    place = folder(database)
    for path in place.iterdir() if place.is_dir() else ():
        match = _NAME.match(path.name)
        if match:
            with contextlib.suppress(ValueError, OSError):
                label = (match.group(2) or "").strip("-").replace("-", " ")
                stat = path.stat()
                found.append((stat.st_mtime, Backup(path, date.fromisoformat(match.group(1)), label, stat.st_size)))
    return [backup for _, backup in sorted(found, key=lambda each: each[0], reverse=True)]


def _copy(source_path: str, target: Path, *, pictures: bool) -> None:
    """A whole, checked copy of a database that may be in use."""
    with contextlib.suppress(FileNotFoundError):
        target.unlink()
    with (
        contextlib.closing(sqlite3.connect(source_path)) as source,
        contextlib.closing(sqlite3.connect(target)) as copy,
    ):
        with contextlib.suppress(OSError):  # it holds everyone's data, so only this account may read it
            os.chmod(target, 0o600)
        source.backup(copy)
        if not pictures:
            with contextlib.suppress(sqlite3.OperationalError):  # a database from before posts has no such table
                copy.execute("DELETE FROM post_pictures")
                copy.execute("DELETE FROM own_photos")
                copy.commit()
                copy.execute("VACUUM")
        if copy.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise BackupError("The database looks damaged, so it wasn't copied. The older copies are still there.")


def make(database: str, day: date, label: str = "") -> Backup:
    """Copy the database into the folder, then clear out the oldest copies."""
    place = folder(database)
    place.mkdir(parents=True, exist_ok=True)
    name = f"gym-{day.isoformat()}" + (f"-{label.replace(' ', '-')}" if label else "") + ".db.gz"
    plain, packed = place / f".{name}.{os.getpid()}.part", place / f".{name}.{os.getpid()}.gz"
    try:
        _copy(database, plain, pictures=os.path.getsize(database) <= ROOM_FOR_ONE)
        with plain.open("rb") as source, _private(packed) as raw, gzip.GzipFile("", "wb", 6, raw) as target:
            shutil.copyfileobj(source, target)
        os.replace(packed, place / name)
    except (OSError, sqlite3.Error) as error:
        raise BackupError(f"The copy couldn't be made: {error}") from error
    finally:
        for left_over in (plain, packed):
            with contextlib.suppress(OSError):
                left_over.unlink()
    _tidy(database)
    return next(backup for backup in listed(database) if backup.path.name == name)


def _private(path: Path):
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb")


def _tidy(database: str) -> None:
    """Keep the newest few that fit. The newest always stays."""
    used = 0
    for number, backup in enumerate(listed(database)):
        used += backup.bytes
        if number and (number >= KEEP or used > ROOM):
            with contextlib.suppress(OSError):
                backup.path.unlink()


def whole_copy(database: str, target: Path) -> None:
    """Everything, pictures included, for downloading."""
    try:
        _copy(database, target, pictures=True)
    except (OSError, sqlite3.Error) as error:
        raise BackupError(f"The copy couldn't be made: {error}") from error


def restore(database: str, source: Path, day: date) -> Optional[Backup]:
    """Put a copy back in place of the database. What was there is copied first, and that copy is returned."""
    place = folder(database)
    place.mkdir(parents=True, exist_ok=True)
    plain = place / f".restore.{os.getpid()}.part"
    try:
        opener = gzip.open if source.suffix == ".gz" else open
        with opener(source, "rb") as packed, _private(plain) as target:
            shutil.copyfileobj(packed, target)
        with contextlib.closing(sqlite3.connect(plain)) as copy:
            if copy.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise BackupError("That copy is damaged. Nothing was changed.")
            copy.execute("SELECT count(*) FROM sets").fetchone()
            before = make(database, day, "before restore") if Path(database).exists() else None
            with contextlib.closing(sqlite3.connect(database)) as live:
                copy.backup(live)
        return before
    except (OSError, EOFError, sqlite3.Error) as error:
        raise BackupError(f"That isn't a copy of the database that can be used: {error}") from error
    finally:
        with contextlib.suppress(OSError):
            plain.unlink()


def before_update(database: str, version: int) -> None:
    """Copy the database if this version of the app is about to change how it's laid out."""
    if not Path(database).exists():
        return
    try:
        with contextlib.closing(sqlite3.connect(database)) as conn:
            has_tables = conn.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] > 0
            old = conn.execute("PRAGMA user_version").fetchone()[0] < version
        if has_tables and old:
            make(database, date.today(), "before update")
    except (BackupError, sqlite3.Error):
        log.exception("Couldn't copy the database before the update")


def _todays(database: str) -> None:
    """Make today's copy, unless it's there or another process is on it."""
    today = date.today()
    place = folder(database)
    if (place / f"gym-{today.isoformat()}.db.gz").exists():
        return
    place.mkdir(parents=True, exist_ok=True)
    lock = place / ".lock"
    with contextlib.suppress(FileNotFoundError):
        if time.time() - lock.stat().st_mtime > STALE:
            lock.unlink()
    try:
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
    except FileExistsError:
        return
    try:
        make(database, today)
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()


def init_app(app: Flask) -> None:
    database = app.config["DATABASE"]
    done = {"day": None}

    @app.after_request
    def daily(response: Response) -> Response:
        today = date.today()
        if app.config["BACKUPS"] and done["day"] != today and request.endpoint != "static":
            done["day"] = today  # tried once a day in each process, even if it doesn't work

            @response.call_on_close  # after the page has gone out, so nobody waits for it
            def copy() -> None:
                try:
                    _todays(database)
                except (BackupError, OSError):
                    log.exception("Couldn't make today's copy of the database")

        return response
