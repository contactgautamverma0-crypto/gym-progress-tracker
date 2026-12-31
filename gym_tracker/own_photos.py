"""Photos you keep for yourself, like how your body changes. Nobody else can see them, friends included."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Tuple

from flask import Blueprint, Response, abort, flash, g, jsonify, redirect, render_template, request, url_for

from . import pictures, posts
from .accounts import require_login
from .context import get_db, today
from .feed import OLD_ENOUGH

MOST = 100  # each, so everyone fits on the free hosting

bp = Blueprint("own_photos", __name__)
bp.before_request(require_login)


@dataclass(frozen=True)
class OwnPhoto:
    id: int
    day: date
    width: int
    height: int


def photos(conn: sqlite3.Connection, user_id: int) -> List[OwnPhoto]:
    """Newest first."""
    rows = conn.execute(
        "SELECT id, taken_on, width, height FROM own_photos WHERE user_id = ? ORDER BY id DESC", (user_id,)
    )
    return [OwnPhoto(row[0], date.fromisoformat(row[1]), row[2], row[3]) for row in rows]


def keep(conn: sqlite3.Connection, user_id: int, day: date, data: bytes, size: Tuple[int, int]) -> int:
    with conn:
        return conn.execute(
            "INSERT INTO own_photos (user_id, taken_on, width, height, jpeg) VALUES (?, ?, ?, ?, ?)",
            (user_id, day.isoformat(), *size, data),
        ).lastrowid


def can_keep() -> str:
    """Whether they can keep photos here: "yes", "ask" if their age isn't known yet, or "no"."""
    user = g.get("user")
    if user is None or user.is_demo:
        return "no"
    age = user.age(today())
    return "ask" if age is None else "yes" if age >= OLD_ENOUGH else "no"


def _wrong(data: bytes) -> Tuple[Optional[str], Optional[Tuple[int, int]]]:
    """What's wrong with a photo someone wants to keep, or its size."""
    size = pictures.acceptable_post(data)
    if can_keep() != "yes":
        return f"Keeping photos here is for people {OLD_ENOUGH} and over. Add your age to your details first.", None
    if size is None:
        return "That photo didn't work. Try another one.", None
    if len(photos(get_db(), g.user.id)) >= MOST:
        return f"You have {MOST} photos here, which is the most. Delete one to make room.", None
    if not posts.room_left(get_db()):
        return "There's no room for more photos right now. Save it to your phone instead.", None
    return None, size


@bp.get("/photo/plain")
def make():
    """A photo as it is: no words, no filter."""
    return render_template(
        "plain_photo.html",
        page="photo",
        keeping=can_keep(),
        photo={"kind": "plain", "day": today().isoformat(), "title": ""},
    )


@bp.route("/photos", methods=["GET", "POST"])
def album():
    if request.method == "GET":
        return render_template("own_photos.html", page="own-photos", found=photos(get_db(), g.user.id))
    file = request.files.get("picture")
    data = file.read(pictures.POST_MOST_BYTES + 1) if file else b""
    error, size = _wrong(data)
    if error or size is None:
        return jsonify(error=error), 400
    keep(get_db(), g.user.id, today(), data, size)
    flash("Kept. Only you can see it.", "success")
    return jsonify(next=url_for("own_photos.album"))


@bp.get("/photos/<int:photo_id>")
def picture(photo_id: int):
    row = get_db().execute("SELECT jpeg FROM own_photos WHERE id = ? AND user_id = ?", (photo_id, g.user.id)).fetchone()
    if row is None:
        abort(404)
    response = Response(row[0], mimetype="image/jpeg")
    # Kept by this browser for a day, but not shown to whoever signs in next.
    response.headers["Cache-Control"] = "private, max-age=86400"
    response.headers["Vary"] = "Cookie"
    return response


@bp.post("/photos/<int:photo_id>/delete")
def delete(photo_id: int):
    conn = get_db()
    with conn:
        gone = conn.execute("DELETE FROM own_photos WHERE id = ? AND user_id = ?", (photo_id, g.user.id)).rowcount
    flash("Photo deleted." if gone else "That photo was already deleted.", "success" if gone else "error")
    return redirect(url_for("own_photos.album"), code=303)


def register(app) -> None:
    app.register_blueprint(bp)
