"""The owner page, for whoever runs the site: what people have reported, copies of the database and the contact email.

It never shows anyone's email address, bodyweight, lifts or food. To everyone else, these pages don't exist.
Choose who runs the site with ``python -m gym_tracker --owner USERNAME``.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import tempfile
from datetime import date
from pathlib import Path

from flask import Blueprint, Response, abort, current_app, flash, g, redirect, render_template, request, url_for

from . import backups, db, feed, posts
from .accounts import require_login
from .context import get_db

EMAIL = re.compile(r"^[^@\s<>\"']{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")

bp = Blueprint("owner", __name__, url_prefix="/owner")


@bp.before_request
def only_the_owner():
    away = require_login()
    if away is None and not g.user.is_owner:
        abort(404)
    return away


@bp.after_request
def keep_private(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    return response


def _home(anchor: str):
    return redirect(url_for("owner.home", _anchor=anchor), code=303)


@bp.get("")
def home():
    conn, database = get_db(), current_app.config["DATABASE"]
    counts = conn.execute(
        "SELECT count(*) AS people, coalesce(sum(created_on >= date('now', '-30 days')), 0) AS new "
        "FROM users WHERE is_demo = 0"
    ).fetchone()
    return render_template(
        "owner.html",
        page="owner",
        reports=posts.reports(conn),
        reasons=dict(feed.REASONS),
        copies=backups.listed(database),
        size=os.path.getsize(database),
        people=counts["people"],
        new_people=counts["new"],
        email=db.site_setting(conn, "contact_email"),
    )


@bp.get("/reports/<int:number>/picture")
def picture(number: int):
    jpeg = posts.reported_picture(get_db(), number)
    if jpeg is None:
        abort(404)
    return Response(jpeg, mimetype="image/jpeg")


@bp.post("/reports/<int:number>")
def settle(number: int):
    remove = request.form.get("do") == "remove"
    if not posts.settle_report(get_db(), number, remove=remove):
        flash("That report has already been dealt with.", "error")
    else:
        flash("Deleted. The report is finished." if remove else "Left up. The report is finished.", "success")
    return _home("reports")


@bp.post("/email")
def email():
    address = request.form.get("email", "").strip()
    if address and (len(address) > 200 or not EMAIL.match(address)):
        flash("That doesn't look like an email address.", "error")
    else:
        db.set_site_setting(get_db(), "contact_email", address)
        flash("Saved. It's on the privacy page now." if address else "Removed from the privacy page.", "success")
    return _home("email")


@bp.post("/backup")
def back_up():
    try:
        backups.make(current_app.config["DATABASE"], date.today(), "by hand")
    except backups.BackupError as error:
        flash(str(error), "error")
    else:
        flash("Copy made.", "success")
    return _home("backups")


@bp.post("/download")
def download():
    """The whole database as it is now, pictures included. The file is deleted once it's been sent."""
    place = Path(tempfile.mkdtemp(prefix="gym-download-"))
    file = place / "gym.db"
    try:
        backups.whole_copy(current_app.config["DATABASE"], file)
    except backups.BackupError as error:
        shutil.rmtree(place, ignore_errors=True)
        flash(str(error), "error")
        return _home("backups")

    def pieces():
        with file.open("rb") as source:
            while True:
                piece = source.read(256 * 1024)
                if not piece:
                    return
                yield piece

    response = Response(pieces(), mimetype="application/vnd.sqlite3")
    response.headers["Content-Length"] = str(file.stat().st_size)
    response.headers["Content-Disposition"] = f'attachment; filename="spot-me-bro-{date.today().isoformat()}.db"'

    @response.call_on_close
    def clear() -> None:
        with contextlib.suppress(OSError):
            shutil.rmtree(place)

    return response
