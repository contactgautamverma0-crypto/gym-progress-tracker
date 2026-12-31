"""Notifications: a friend's new record, someone sharing with you, reactions and comments, and a streak about to end.

They're shown in the app, with a count on Home, rather than sent to your phone. Reading them is a press of its
own, sent by static/js/notices.js, so loading the page ahead of time doesn't mark them as read.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import List, Optional

from flask import Blueprint, Flask, g, render_template, url_for

from . import db, feed, my_plans, posts, streaks
from .accounts import login_required
from .context import get_db, local_time, today
from .formatting import weight

bp = Blueprint("notices", __name__)
RECENT = 2  # days after a workout that a record in it is still news, so catching up on old ones stays quiet
MOST = 40


@dataclass(frozen=True)
class Notice:
    kind: str  # streak, record, friend, plan, reaction or comment
    text: str
    link: str
    at: float  # when, in seconds since 1970. 0 for a streak, which is about today.
    new: bool
    user: Optional[db.User] = None


def tell_friends(conn: sqlite3.Connection, result: db.AddResult, day: date) -> None:
    """Remember a new record, for the people who can see it."""
    if result.is_record and (today() - day).days <= RECENT:
        db.keep_record_news(conn, g.user.id, result.first_id, feed.clock())


def streak_warning(conn: sqlite3.Connection, user: db.User) -> Optional[Notice]:
    """On the last day a streak can be kept going."""
    streak = streaks.streak(db.active_days(conn, user.id), today())
    if streak.state != "last_chance" or streak.days < streaks.MILESTONES[0]:
        return None
    words = f"Train today to keep your {streak.days}-day streak. Cardio counts too."
    seen_today = bool(user.news_seen) and local_time(user.news_seen).date() >= today()
    return Notice("streak", words, url_for("main.streak"), 0, not seen_today)


def everything(conn: sqlite3.Connection, user: db.User, since: float = 0) -> List[Notice]:
    """What's happened since a moment, newest first, with a streak about to end at the top."""
    found: List[Notice] = []
    for who, exercise, kg, reps, at in db.record_news(conn, user.id, since, MOST):
        words = f"set a new record on {exercise}: {weight(kg)} kg \u00d7 {reps}"
        found.append(
            Notice("record", words, url_for("social.person", username=who.username), at, at > user.news_seen, who)
        )
    for who, at in db.new_sharers(conn, user.id, since, MOST):
        words = "started sharing their progress with you"
        found.append(
            Notice("friend", words, url_for("social.person", username=who.username), at, at > user.news_seen, who)
        )
    for gift in my_plans.gifts(conn, user.id, since):
        words = f"sent you a workout plan: {gift.plan.name}"
        link = url_for("training.plan_from_friend", gift_id=gift.id)
        found.append(Notice("plan", words, link, gift.at, gift.at > user.news_seen, gift.user))
    if user.feed_joined not in (None, "no"):
        for item in posts.news(conn, user.id, since=since):
            thing = "story" if item.is_story else "post"
            if item.body:
                words = f"{'replied to your story' if item.is_story else 'commented'}: {item.body}"
            else:
                words = f"reacted {posts.EMOJI.get(item.reaction, '')} to your {thing}"
            link = (
                url_for("feed.story", username=user.username)
                if item.is_story
                else url_for("feed.post", post_id=item.post_id) + ("#talk" if item.body else "")
            )
            kind = "comment" if item.body else "reaction"
            found.append(Notice(kind, words, link, item.at, item.at > user.feed_seen, item.user))
    found.sort(key=lambda notice: -notice.at)
    warning = streak_warning(conn, user)
    return ([warning] if warning else []) + found[:MOST]


def unread() -> int:
    """How many to show on the bell. Worked out only when a page draws it."""
    user = g.get("user")
    if user is None:
        return 0
    if "unread" not in g:
        try:
            since = min(user.news_seen, user.feed_seen)
            g.unread = sum(notice.new for notice in everything(get_db(), user, since))
        except sqlite3.Error:  # an error page shouldn't fail because of the bell
            g.unread = 0
    return g.unread


@bp.get("/notifications")
@login_required
def index():
    return render_template("notices.html", page="notices", notices=everything(get_db(), g.user))


@bp.post("/notifications/seen")
@login_required
def seen():
    now = feed.clock()
    db.read_news(get_db(), g.user.id, now)
    posts.read_news(get_db(), g.user.id, now)
    return "", 204


def register(app: Flask) -> None:
    app.register_blueprint(bp)
    app.add_template_global(unread, "unread_notices")
