"""Stories and posts: the pages, sharing, reactions, comments, blocking and reporting.

They're for people 16 and over who have turned them on, and only friends see them: people who share their
progress with each other. posts.py decides who can see what.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Collection, Dict, List, Mapping, Optional, Sequence, Tuple

from flask import Blueprint, Response, abort, flash, g, jsonify, redirect, render_template, request, session, url_for

from . import pictures, posts
from .accounts import require_login
from .context import get_db, local_time, today
from .csrf import same_site_path
from .db import User, find_user
from .delivery import YEAR
from .formatting import date_short, weight
from .forms import MAX_AGE, MIN_AGE, _whole_number
from .lifts import LiftRecords, load_lifts, record_board

OLD_ENOUGH = 16
ON_HOME = 3  # posts
ON_A_PAGE = 10
CAPTION_MOST = 200
COMMENT_MOST = 300
MOST_RECORDS = 4  # on one post
REASONS = (
    ("nude", "Nudity or sexual content"),
    ("mean", "Bullying, hate or threats"),
    ("harm", "Self-harm, or dangerous advice"),
    ("fake", "Pretending to be someone else"),
    ("other", "Something else"),
)
NOT_FOUND = "That's no longer there. It may have been deleted, or the story may be over."

bp = Blueprint("feed", __name__)
bp.before_request(require_login)


def clock() -> float:
    return time.time()


# ---------- Who it's for ----------


def feed_state(user: Optional[User] = None) -> str:
    """Whether they use stories and posts: "on", "ask" (not asked yet), "no" or "young" (under 16)."""
    user = user or g.get("user")
    if user is None or user.is_demo:
        return "no"
    age = user.age(today())
    if age is not None and age < OLD_ENOUGH:
        return "young"
    if user.feed_joined == "no":
        return "no"
    return "on" if user.feed_joined and age is not None else "ask"


def turn_on(form: Mapping[str, Any]) -> Optional[str]:
    """Turn stories and posts on from a form with their age and a ticked box. Returns what's wrong, if anything is."""
    age = g.user.age(today())
    given = None
    if age is None:
        given = _whole_number(str(form.get("age", "")).strip())
        if given is None or not MIN_AGE <= given <= MAX_AGE:
            return f"Enter your age in years, from {MIN_AGE} to {MAX_AGE}."
        age = given
    if age < OLD_ENOUGH:
        if given is not None:
            posts.join(get_db(), g.user.id, "no", age=given, on=today())
        return f"Stories and posts are for people {OLD_ENOUGH} and over. The rest of the app works the same."
    if form.get("agree") != "1":
        return "Tick the box to say you'll keep it friendly."
    posts.join(get_db(), g.user.id, today().isoformat(), age=given, on=today())
    return None


def _on_or_ask():
    """Send someone who hasn't turned stories and posts on to the page where they can."""
    return None if feed_state() == "on" else redirect(url_for("feed.join"), code=303)


def _wants_json() -> bool:
    return request.accept_mimetypes.best == "application/json"


def _gone():
    if _wants_json():
        return jsonify(error=NOT_FOUND), 404
    flash(NOT_FOUND, "error")
    return redirect(url_for("main.dashboard"), code=303)


def _back(fallback: str):
    return redirect(same_site_path(request.referrer) or fallback, code=303)


# ---------- Words ----------


def ago(at: float) -> str:
    """Like "20 min ago", "Yesterday" or "9 Dec"."""
    seconds = max(0, clock() - at)
    if seconds < 90:
        return "Just now"
    if seconds < 3600:
        return f"{round(seconds / 60)} min ago"
    if seconds < 6 * 3600:
        return f"{round(seconds / 3600)} h ago"
    day = local_time(at).date()
    here = local_time(clock()).date()
    days = (here - day).days
    if days == 0:
        return f"{round(seconds / 3600)} h ago"
    return "Yesterday" if days == 1 else date_short(day, here)


def left(expires_at: float) -> str:
    """How long a story has to go, like "23 hours left"."""
    minutes = max(1, round((expires_at - clock()) / 60))
    if minutes < 60:
        return f"{minutes} min left"
    hours = minutes // 60
    return f"{hours} {'hour' if hours == 1 else 'hours'} left"


def names(users: Sequence[User]) -> str:
    """Like "Divesh, Marcus and 3 more"."""
    known = [user.username for user in users]
    if len(known) > 4:
        known = [*known[:3], f"{len(known) - 3} more"]
    return known[0] if len(known) == 1 else f"{', '.join(known[:-1])} and {known[-1]}" if known else ""


# ---------- What other pages show ----------


@dataclass(frozen=True)
class HomeFeed:
    state: str
    friends: Sequence[User]
    stories: Sequence[Sequence[posts.Post]]  # yours first if you have one
    posts: Sequence[posts.Post]
    news: Sequence[posts.News]

    @property
    def mine(self) -> Sequence[posts.Post]:
        return next((own for own in self.stories if own[0].user.id == g.user.id), ())

    @property
    def theirs(self) -> Sequence[Sequence[posts.Post]]:
        return [own for own in self.stories if own[0].user.id != g.user.id]

    @property
    def news_line(self) -> str:
        """Like "Divesh and Priya reacted to your posts"."""
        people = list({item.user.id: item.user for item in self.news}.values())
        said = {bool(item.body) for item in self.news}
        did = "reacted and commented" if len(said) == 2 else "commented" if True in said else "reacted"
        return f"{names(people)} {did}"


def home_feed() -> Optional[HomeFeed]:
    """What Home shows from friends, or None if there's nothing to say."""
    state = feed_state()
    if state not in ("on", "ask"):
        return None
    conn = get_db()
    friends = posts.friends(conn, g.user.id)
    if state == "ask":
        return HomeFeed(state, friends, (), (), ()) if friends else None
    posts.forget_old_stories(conn, clock())
    stories = posts.stories(conn, g.user.id, clock())
    latest = posts.latest(conn, g.user.id, most=ON_HOME, others_only=True)
    news = posts.news(conn, g.user.id, since=g.user.feed_seen)
    if not friends and not stories:
        return None
    return HomeFeed(state, friends, stories, latest, news)


def share_audience() -> Sequence[User]:
    return posts.friends(get_db(), g.user.id)


def posts_by(user: User, most: int = 9) -> Sequence[posts.Post]:
    if feed_state() != "on":
        return ()
    return posts.latest(get_db(), g.user.id, by=user.id, most=most)


def post_count(user: Optional[User] = None) -> int:
    return posts.count_by(get_db(), (user or g.user).id)


def story_of(user: User) -> Optional[Sequence[posts.Post]]:
    """Someone's stories that are still going, if you can see them."""
    if feed_state() != "on":
        return None
    return next((own for own in posts.stories(get_db(), g.user.id, clock()) if own[0].user.id == user.id), None)


# ---------- Records to share ----------


def offer_record(exercise_id: int) -> None:
    """Remember a new record, so the next page can ask whether to share it."""
    if feed_state() not in ("on", "ask"):
        return
    offer = session.get("record_offer") or {}
    ids = offer.get("ids", []) if offer.get("day") == today().isoformat() else []
    ids = [item for item in ids if item != exercise_id][-(MOST_RECORDS - 1) :]
    session["record_offer"] = {"day": today().isoformat(), "ids": [*ids, exercise_id]}


def todays_records(ids: Collection[int]) -> List[LiftRecords]:
    """The lifts, out of these, that you set a record on today."""
    boards = record_board(load_lifts(get_db(), g.user.id, include_sample=False))
    wanted = [board for board in boards if board.lift.exercise.id in ids and board.count > 0]
    return [board for board in wanted if board.best.day == today()]


def _offered() -> List[LiftRecords]:
    offer = session.get("record_offer")
    return todays_records(offer["ids"]) if offer and offer.get("day") == today().isoformat() else []


def record_offer() -> List[LiftRecords]:
    """The records to ask about now. Nothing if there's nobody to share them with."""
    if not session.get("record_offer") or feed_state() not in ("on", "ask") or not share_audience():
        return []
    return _offered()


def record_card(board: LiftRecords) -> Dict[str, Any]:
    """What a post keeps about a record. It stays as it was, even if the workout is changed later."""
    best = board.best
    before = board.history[1]
    return {
        "name": board.lift.exercise.name,
        "equipment": board.lift.exercise.equipment,
        "best": f"{weight(best.best_set.weight)} kg \u00d7 {best.best_set.reps}",
        "gain": f"{round(best.e1rm - before.e1rm, 1):g}",
        "days": (best.day - before.day).days,
    }


def post_records(boards: Sequence[LiftRecords]) -> int:
    title = "New record" if len(boards) == 1 else f"{len(boards)} new records"
    records = [record_card(board) for board in boards]
    return posts.add(get_db(), g.user.id, clock(), title=title, records=records)


@bp.post("/feed/record")
def share_record():
    boards = _offered()
    if request.form.get("skip"):
        session.pop("record_offer", None)
        return _back(url_for("main.dashboard"))
    if feed_state() != "on":
        return redirect(url_for("feed.join"), code=303)
    session.pop("record_offer", None)
    if not boards:
        flash("That record has changed since, so nothing was shared.", "error")
        return _back(url_for("main.dashboard"))
    problem = too_much()
    if problem:
        flash(problem, "error")
        return _back(url_for("main.dashboard"))
    post_id = post_records(boards)
    flash("Shared with your friends.", "success")
    return redirect(url_for("feed.post", post_id=post_id), code=303)


# ---------- Turning it on ----------


@bp.route("/feed/join", methods=["GET", "POST"])
def join():
    error = None
    if request.method == "POST":
        if request.form.get("answer") == "no":
            posts.join(get_db(), g.user.id, "no", on=today())
            flash("Stories and posts are off. You can turn them on from Friends.", "success")
            return redirect(url_for("main.dashboard"), code=303)
        error = turn_on(request.form)
        if error is None:
            flash("Stories and posts are on.", "success")
            return redirect(url_for("main.dashboard"), code=303)
        g.user = find_user(get_db(), g.user.username) or g.user  # their age may have just been saved
    elif feed_state() == "on":
        return redirect(url_for("feed.feed"))
    return render_template("feed_join.html", page="feed", error=error, typed=request.form.get("age", ""))


@bp.post("/feed/off")
def turn_off():
    """Stop using stories and posts, and delete everything shared so far."""
    posts.leave(get_db(), g.user.id)
    flash("Stories and posts are off, and everything you shared is deleted.", "success")
    return redirect(url_for("social.sharing"), code=303)


# ---------- Sharing ----------


def too_much() -> Optional[str]:
    if posts.shared_since(get_db(), g.user.id, clock() - 86400) >= posts.MOST_A_DAY:
        return f"That's {posts.MOST_A_DAY} shares in a day, which is the most. Try again tomorrow."
    return None


def share_picture(data: bytes, *, story: bool, post: bool, caption: str, title: str) -> Optional[str]:
    """Put a picture in your story, your posts or both. Returns what's wrong, if anything is."""
    if not (story or post):
        return "Pick your story, a post or both."
    size = pictures.acceptable_post(data)
    if size is None:
        return "That picture didn't work. Try another style or photo."
    conn = get_db()
    posts.forget_old_stories(conn, clock())
    problem = too_much()
    if problem:
        return problem
    if not posts.room_left(conn):
        return "There's no room for more pictures right now. Save it to your phone instead."
    said = {
        "caption": " ".join(caption.split())[:CAPTION_MOST],
        "title": " ".join(title.split())[:40],
        "picture": data,
        "size": size,
    }
    if post:
        posts.add(conn, g.user.id, clock(), **said)
    if story:
        posts.add(conn, g.user.id, clock(), story=True, **said)
    return None


def picked_places(form: Mapping[str, str]) -> Tuple[bool, bool]:
    return form.get("story") == "1", form.get("post") == "1"


@bp.post("/feed/share")
def share():
    """Put a picture made on the photo page in your story, your posts or both. Answers with JSON."""
    if feed_state() != "on":
        error = turn_on(request.form)
        if error:
            return jsonify(error=error), 400
    to_story, to_posts = picked_places(request.form)
    file = request.files.get("picture")
    data = file.read(pictures.POST_MOST_BYTES + 1) if file else b""
    said = {name: request.form.get(name, "") for name in ("caption", "title")}
    error = share_picture(data, story=to_story, post=to_posts, **said)
    if error:
        return jsonify(error=error), 400
    where = "your story and posts" if to_story and to_posts else "your story" if to_story else "your posts"
    flash(f"Shared to {where}.", "success")
    return jsonify(next=url_for("main.dashboard") if to_story else url_for("feed.feed"))


# ---------- Posts ----------


def find_post(post_id: int) -> Optional[posts.Post]:
    return posts.find(get_db(), g.user.id, post_id, clock()) if feed_state() == "on" else None


@bp.get("/feed")
def feed():
    away = _on_or_ask()
    if away:
        return away
    conn = get_db()
    by = find_user(conn, request.args["by"]) if request.args.get("by") else None
    if by is not None and by.id != g.user.id and by.id not in posts.friend_ids(conn, g.user.id):
        by = None
    found = posts.latest(
        conn,
        g.user.id,
        most=ON_A_PAGE + 1,
        before=request.args.get("before", type=int),
        by=by.id if by else None,
    )
    return render_template(
        "feed.html",
        page="feed",
        by=by,
        found=found[:ON_A_PAGE],
        more=len(found) > ON_A_PAGE,
        friends=posts.friends(conn, g.user.id),
    )


@bp.get("/posts/<int:post_id>")
def post(post_id: int):
    away = _on_or_ask()
    if away:
        return away
    found = find_post(post_id)
    if found is None:
        return _gone()
    if found.is_story:
        return redirect(url_for("feed.story", username=found.user.username))
    return render_template(
        "post.html", page="feed", post=found, talk=posts.comments(get_db(), g.user.id, found), most=COMMENT_MOST
    )


@bp.get("/posts/<int:post_id>/picture")
def picture(post_id: int):
    found = find_post(post_id)
    data = posts.picture(get_db(), post_id) if found else None
    if data is None:
        abort(404)
    response = Response(data, mimetype="image/jpeg")
    keep = f"max-age={YEAR}, immutable" if not found.is_story else "max-age=3600"
    response.headers["Cache-Control"] = f"private, {keep}"
    return response


@bp.post("/posts/<int:post_id>/delete")
def delete(post_id: int):
    was_story = posts.delete(get_db(), g.user.id, post_id)
    if was_story is None:
        return _gone()
    flash("Story deleted." if was_story else "Post deleted.", "success")
    return redirect(url_for("main.dashboard" if was_story else "feed.feed"), code=303)


@bp.post("/posts/<int:post_id>/react")
def react(post_id: int):
    kind = request.form.get("kind", "")
    found = find_post(post_id)
    if found is None or kind not in posts.EMOJI:
        return _gone()
    posts.react(get_db(), g.user.id, post_id, kind, clock())
    now = find_post(post_id) or found
    if _wants_json():
        return jsonify(mine=now.mine, counts=dict(now.reactions))
    return redirect(url_for("feed.post", post_id=post_id), code=303)


def say(post_id: int, words: str) -> Optional[str]:
    """Comment on a post, or reply to a story. Returns what's wrong, if anything is."""
    body, conn = " ".join(words.split())[:COMMENT_MOST], get_db()
    if not body:
        return "Write something first."
    if posts.comments_since(conn, g.user.id, clock() - 86400) >= posts.MOST_COMMENTS_A_DAY:
        return "That's a lot of comments for one day. Try again tomorrow."
    posts.add_comment(conn, g.user.id, post_id, body, clock())
    return None


@bp.post("/posts/<int:post_id>/comment")
def comment(post_id: int):
    found = find_post(post_id)
    if found is None:
        return _gone()
    problem = say(post_id, request.form.get("body", ""))
    if _wants_json():
        return (jsonify(error=problem), 400) if problem else jsonify(sent=True)
    if problem:
        flash(problem, "error")
    where = "feed.story" if found.is_story else "feed.post"
    values: Dict[str, Any] = {"username": found.user.username} if found.is_story else {"post_id": post_id}
    return redirect(url_for(where, _anchor=None if found.is_story else "talk", **values), code=303)


def take_back(comment_id: int) -> bool:
    """Delete your own comment, or anyone's on something of yours. Returns whether there was one."""
    found = posts.find_comment(get_db(), g.user.id, comment_id, clock()) if feed_state() == "on" else None
    if found is None or g.user.id not in (found[0].user.id, found[1].user.id):
        return False
    posts.delete_comment(get_db(), comment_id)
    return True


@bp.post("/comments/<int:comment_id>/delete")
def delete_comment(comment_id: int):
    if not take_back(comment_id):
        return _gone()
    flash("Comment deleted.", "success")
    return _back(url_for("feed.feed"))


@bp.get("/feed/news")
def news():
    away = _on_or_ask()
    if away:
        return away
    conn = get_db()
    body = render_template(
        "feed_news.html", page="feed", news=posts.news(conn, g.user.id), since=g.user.feed_seen, emoji=posts.EMOJI
    )
    posts.read_news(conn, g.user.id, clock())
    return body


# ---------- Stories ----------


@bp.get("/stories/<username>")
def story(username: str):
    away = _on_or_ask()
    if away:
        return away
    everyone = posts.stories(get_db(), g.user.id, clock())
    at = next((n for n, own in enumerate(everyone) if own[0].user.username.lower() == username.lower()), None)
    if at is None:
        return _gone()
    shown = everyone[at]
    yours = shown[0].user.id == g.user.id
    after = next((own for own in everyone[at + 1 :] if not all(item.seen for item in own)), None)
    return render_template(
        "story.html",
        page="story",
        shown=shown,
        yours=yours,
        start=next((n for n, item in enumerate(shown) if not item.seen), 0) if not yours else 0,
        after=url_for("feed.story", username=after[0].user.username) if after else url_for("main.dashboard"),
        viewers={item.id: posts.viewers(get_db(), item.id) for item in shown} if yours else {},
        replies={item.id: posts.comments(get_db(), g.user.id, item) for item in shown},
        emoji=posts.EMOJI,
        most=COMMENT_MOST,
    )


@bp.post("/posts/<int:post_id>/seen")
def seen(post_id: int):
    found = find_post(post_id)
    if found is not None and found.is_story and found.user.id != g.user.id:
        posts.saw(get_db(), g.user.id, post_id)
    return "", 204


# ---------- Reporting and blocking ----------


def reported(kind: str, item_id: int) -> Tuple[Optional[posts.Post], Optional[posts.Comment]]:
    if kind == "post":
        return find_post(item_id), None
    found = posts.find_comment(get_db(), g.user.id, item_id, clock()) if feed_state() == "on" else None
    return found if found else (None, None)


@bp.route("/report/<kind>/<int:item_id>", methods=["GET", "POST"])
def report(kind: str, item_id: int):
    found, said = reported(kind, item_id)
    who = said.user if said else found.user if found else None
    if found is None or who is None or who.id == g.user.id:
        return _gone()
    error = None
    if request.method == "POST":
        reason = request.form.get("reason", "")
        if reason in dict(REASONS):
            posts.report(get_db(), g.user.id, found, said, reason, clock())
            if request.form.get("block") == "1":
                posts.block(get_db(), g.user.id, who.id, clock())
                flash(f"Reported, and {who.username} is blocked. Thanks for saying something.", "success")
            else:
                flash("Reported. Thanks for saying something. I'll take a look.", "success")
            return redirect(url_for("main.dashboard"), code=303)
        error = "Pick what's wrong with it."
    return render_template(
        "report.html", page="feed", post=found, comment=said, who=who, reasons=REASONS, kind=kind, error=error
    )


@bp.post("/people/<username>/block")
def block(username: str):
    other = find_user(get_db(), username)
    if other is None or other.id == g.user.id or other.is_demo:
        return _gone()
    posts.block(get_db(), g.user.id, other.id, clock())
    flash(f"Blocked {other.username}. Neither of you can see the other any more.", "success")
    return redirect(url_for("social.sharing"), code=303)


@bp.post("/people/<username>/unblock")
def unblock(username: str):
    other = find_user(get_db(), username)
    if other is None or not posts.unblock(get_db(), g.user.id, other.id):
        return _gone()
    flash(f"Unblocked {other.username}. You'll need to share with each other again.", "success")
    return redirect(url_for("social.sharing"), code=303)


def register(app) -> None:
    app.register_blueprint(bp)
    app.add_template_filter(ago, "ago")
    app.add_template_filter(left, "left")
    app.add_template_filter(names, "names")
    for helper in (feed_state, home_feed, share_audience, posts_by, post_count, story_of, record_offer):
        app.add_template_global(helper)
    app.add_template_global(posts.REACTIONS, "reactions")
    app.add_template_global(OLD_ENOUGH, "feed_age")
