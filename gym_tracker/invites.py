"""Your invite link: whoever opens it and says yes becomes your friend, with no usernames to type.

Sharing goes both ways, and both of you agreed: you by giving them the link, they by pressing the button.
The link has a long random key in it, and making a new one stops the old one working.
"""

from __future__ import annotations

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from . import db, feed, notices, posts
from .accounts import login_required
from .context import get_db, site_url, today
from .nutrition import WASM_CSP

bp = Blueprint("invites", __name__)


def invite_url(user: db.User) -> str:
    """The user's link, making its key the first time."""
    key = db.invite_key(get_db(), user.id)
    return site_url() + url_for("invites.join", key=key)


def _inviter(key: str):
    found = db.find_invite(get_db(), key) if 8 <= len(key) <= 64 else None
    return None if found is None or found.is_demo else found


@bp.get("/invite")
@login_required
def invite():
    return render_template("invite.html", page="invite", link=invite_url(g.user), site=site_url() + "/")


@bp.get("/invite/scan")
@login_required
def scan():
    """Reads a friend's code with the camera."""
    return render_template("scan_code.html", page="invite")


@bp.after_request
def allow_the_reader(response):
    """The page that reads codes may compile WebAssembly."""
    if request.endpoint == "invites.scan":
        from .web import CONTENT_SECURITY_POLICY

        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY.replace("script-src 'self'", WASM_CSP)
    return response


@bp.post("/invite/new")
@login_required
def new_link():
    db.invite_key(get_db(), g.user.id, fresh=True)
    flash("That's your new link. The old one doesn't work any more.", "success")
    return redirect(url_for("invites.invite"), code=303)


@bp.get("/join/<key>")
def join(key: str):
    """What someone sees when they open an invite. It works before they have an account."""
    who = _inviter(key)
    conn = get_db()
    if g.user is not None and who is not None:
        if who.id == g.user.id:
            return redirect(url_for("invites.invite"))
        if db.shared_since(conn, who.id, g.user.id) and db.shared_since(conn, g.user.id, who.id):
            return redirect(url_for("social.person", username=who.username))
        if posts.has_blocked(conn, who.id, g.user.id) or posts.has_blocked(conn, g.user.id, who.id):
            who = None
    return render_template("join.html", page="join", who=who, key=key), 200 if who else 404


@bp.post("/join/<key>")
@login_required
def accept(key: str):
    who, conn = _inviter(key), get_db()
    blocked = who and (posts.has_blocked(conn, who.id, g.user.id) or posts.has_blocked(conn, g.user.id, who.id))
    if who is None or blocked or who.id == g.user.id:
        flash("That invite doesn't work any more. Ask your friend for a new one.", "error")
        return redirect(url_for("social.sharing"), code=303)
    nothing_new = not notices.unread()
    db.share(conn, who.id, g.user.id, today())
    db.share(conn, g.user.id, who.id, today())
    if nothing_new:  # they don't need telling what they've just done
        db.read_news(conn, g.user.id, feed.clock())
    flash(f"You and {who.username} are friends now.", "friend")
    return redirect(url_for("social.person", username=who.username), code=303)
