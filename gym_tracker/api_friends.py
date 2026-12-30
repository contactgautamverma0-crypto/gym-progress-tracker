"""Friends, for the iPhone app: sharing, going head to head, stories and posts.

These add to the addresses in api.py, which checks who's asking. The rules about who can see what are the
website's own, in social.py, feed.py and posts.py.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

from flask import g, jsonify, make_response, request

from . import badges, compare, db, feed, friends, pictures, posts, social, versus
from . import exercise_library as library
from .api import PREFIX, badge_card, bp, face, lifted, picture_of, problem, sent
from .context import get_db, today
from .lifts import Lift, LiftRecords, Totals, load_lifts, record_board, totals_for

ON_A_PAGE = 20  # posts
ON_A_PROFILE = 9


# ---------- Friends ----------


def _score(rival: friends.FaceOff) -> Dict[str, Any]:
    return {
        "verdict": rival.verdict,
        "started": rival.started,
        "mine": rival.score.mine,
        "theirs": rival.score.theirs,
    }


def _friends():
    conn = get_db()
    board = friends.friends_board(conn, g.user.id, today(), most=social.ON_THE_PAGE)
    scores = {rival.user.id: _score(rival) for rival in board.rivals}
    mine, theirs = db.people_i_share_with(conn, g.user.id), db.people_sharing_with_me(conn, g.user.id)
    both = {share.user.id for share in mine} & {share.user.id for share in theirs}
    return jsonify(
        state=feed.feed_state(),
        age=feed.OLD_ENOUGH,
        username=g.user.username,
        theirs=[
            {"person": face(share.user), "since": share.since.isoformat(), "score": scores.get(share.user.id)}
            for share in theirs
        ],
        mine=[
            {"person": face(share.user), "since": share.since.isoformat(), "both": share.user.id in both}
            for share in mine
        ],
        blocked=[face(user) for user in posts.blocked(conn, g.user.id)],
    )


@bp.get("/friends")
def friends_list():
    """Who shares with you and how you're doing against them, who you share with, and who's blocked."""
    return _friends()


@bp.post("/friends")
def share_with():
    other, error, _ = social.start_sharing(str(sent().get("username", "")).strip()[:60])
    return _friends() if other else problem(422, error)


@bp.delete("/friends/<username>")
def stop_sharing_with(username: str):
    """Stop sharing yours with someone, or take theirs off your list with ``?theirs=1``."""
    other, theirs = social.find(username), request.args.get("theirs") == "1"
    ways = (other.id, g.user.id) if other and theirs else (g.user.id, other.id) if other else None
    if ways is None or not db.unshare(get_db(), *ways):
        return problem(404, "That's already stopped.")
    return _friends()


@bp.put("/people/<username>/block")
def block_person(username: str):
    other = social.find(username)
    if other is None or other.id == g.user.id or other.is_demo:
        return problem(404, "There's no one called that.")
    posts.block(get_db(), g.user.id, other.id, feed.clock())
    return _friends()


@bp.delete("/people/<username>/block")
def unblock_person(username: str):
    other = social.find(username)
    if other is None or not posts.unblock(get_db(), g.user.id, other.id):
        return problem(404, "They aren't blocked.")
    return _friends()


# ---------- Someone's profile, and you against them ----------


def _records(boards: Sequence[LiftRecords]) -> List[Dict[str, Any]]:
    """Each lift's best, and every record on the way there, newest first."""
    return [
        {
            "name": board.lift.exercise.name,
            "group": board.guide.group_name if board.guide else "Other",
            "picture": picture_of(board.guide),
            "max": round(board.best.e1rm, 1),
            "best": lifted(board.best.best_set),
            "day": board.best.day.isoformat(),
            "gain": round(board.gain, 1),
            "gainDays": board.gain_days,
            "history": [
                {"day": entry.day.isoformat(), "max": round(entry.e1rm, 1), **lifted(entry.best_set)}
                for entry in board.history
            ],
        }
        for board in boards
    ]


def _line(lift: Lift) -> List[Dict[str, Any]]:
    return [{"day": each.day.isoformat(), "max": round(each.best_e1rm, 1)} for each in lift.stats.sessions]


def _duel(matchup: compare.Matchup) -> Dict[str, Any]:
    """One lift you both do, and the set that would put whoever's behind in front."""
    aim = versus.matchup_target(matchup)

    def side(lift: Lift) -> Dict[str, Any]:
        best = lift.stats.best_session.best_set
        return {"max": round(lift.stats.best_e1rm, 1), "best": lifted(best), "line": _line(lift)}

    return {
        "id": matchup.mine.exercise.id,
        "name": matchup.mine.exercise.name,
        "picture": picture_of(library.find(matchup.mine.exercise.name)),
        "gap": round(matchup.gap, 1),
        "level": abs(matchup.gap) < versus.LEVEL,
        "aim": {"weight": aim[0], "reps": aim[1]} if aim else None,
        "mine": side(matchup.mine),
        "theirs": side(matchup.theirs),
    }


def _part(part: Optional[versus.MuscleShare]) -> Optional[Dict[str, Any]]:
    return {"name": part.name, "mine": part.mine, "theirs": part.theirs} if part else None


def _versus(rivals: friends.FaceOff) -> Dict[str, Any]:
    mine, theirs = rivals.mine, rivals.theirs
    split = versus.muscle_split(mine.lifts, theirs.lifts, today())
    ahead, behind = versus.biggest_leads(split)
    trained = (versus.training_days(side.lifts, side.cardio) for side in (mine, theirs))
    return {
        "score": _score(rivals),
        "tallies": [{"name": tally.name, "mine": tally.mine, "theirs": tally.theirs} for tally in rivals.tallies],
        "duels": [_duel(matchup) for matchup in rivals.matchups],
        "chartFirst": versus.most_history(rivals.matchups),
        "muscles": [_part(part) for part in split],
        "ahead": _part(ahead),
        "behind": _part(behind),
        "days": [
            {"day": pair.day.isoformat(), "mine": pair.mine, "theirs": pair.theirs}
            for pair in versus.recent_days(*trained, today())
        ],
        "myBadges": mine.awards.count,
    }


def _shared(user: db.User, lifts: Sequence[Lift], awards: badges.Collection, totals: Totals) -> Dict[str, Any]:
    """What anyone's friends see: records, badges and posts."""
    story = feed.story_of(user)
    return {
        "person": face(user),
        "banner": f"{PREFIX}/people/{user.username}/banner?v={user.banner}" if user.banner else None,
        "workoutCount": totals.workouts,
        "recordCount": totals.records,
        "postCount": feed.post_count(user) if feed.feed_state() == "on" else 0,
        "records": _records(record_board(list(lifts))),
        "badges": [badge_card(status) for status in badges.showcase(awards)],
        "badgeCount": awards.count,
        "badgeTotal": awards.total,
        "posts": [_post(post) for post in feed.posts_by(user, ON_A_PROFILE)],
        "story": bool(story),
        "storySeen": bool(story) and all(item.seen for item in story),
    }


@bp.get("/people/<username>")
def person(username: str):
    """You against someone who shares with you, or your own profile the way your friends see it."""
    conn, other = get_db(), social.find(username)
    if other is not None and other.id == g.user.id:
        lifts = load_lifts(conn, g.user.id, include_sample=False)
        cardio = db.cardio_days(conn, g.user.id)
        awards, totals = badges.shared_collection(lifts, today(), cardio), totals_for(lifts, today(), cardio)
        return jsonify(you=True, since=g.user.created_on.isoformat(), **_shared(g.user, lifts, awards, totals))
    since = db.shared_since(conn, other.id, g.user.id) if other is not None else None
    if other is None or since is None:
        return problem(404, "They don't share with you, or there's no one called that.")
    mine = friends.load_side(conn, g.user.id, today(), include_sample=True)
    rivals = friends.face_off(conn, mine, other, today())
    return jsonify(
        you=False,
        since=since.isoformat(),
        sharesBack=db.shared_since(conn, g.user.id, other.id) is not None,
        versus=_versus(rivals),
        **_shared(other, rivals.theirs.lifts, rivals.theirs.awards, rivals.theirs.totals),
    )


# ---------- Stories and posts ----------


def _post(post: posts.Post) -> Dict[str, Any]:
    return {
        "id": post.id,
        "person": face(post.user),
        "yours": post.user.id == g.user.id,
        "story": post.is_story,
        "title": post.title,
        "caption": post.caption,
        "when": feed.ago(post.at),
        "left": feed.left(post.expires_at) if post.expires_at else None,
        "width": post.width,
        "height": post.height,
        "picture": f"{PREFIX}/posts/{post.id}/picture" if post.width else None,
        "records": [
            {**record, "days": record.get("days", 0), "picture": picture_of(library.find(record["name"]))}
            for record in post.records
        ],
        "counts": dict(post.reactions),
        "mine": post.mine,
        "comments": post.comments,
        "seen": post.seen,
    }


def _comments(post: posts.Post) -> List[Dict[str, Any]]:
    yours = post.user.id == g.user.id
    return [
        {
            "id": item.id,
            "person": face(item.user),
            "yours": item.user.id == g.user.id,
            "canDelete": yours or item.user.id == g.user.id,
            "words": item.body,
            "when": feed.ago(item.at),
        }
        for item in posts.comments(get_db(), g.user.id, post)
    ]


def _off():
    """What to answer someone who hasn't turned stories and posts on, or None if they have."""
    state = feed.feed_state()
    return None if state == "on" else problem(403, "Turn on stories and posts first.", state=state)


def _gone():
    return problem(404, feed.NOT_FOUND)


def _stories(everyone: Sequence[Sequence[posts.Post]]) -> List[Dict[str, Any]]:
    """Each person's stories. Yours come with who has seen them, and what they said."""
    found = []
    for own in everyone:
        yours = own[0].user.id == g.user.id
        items = []
        for item in own:
            seen_by = posts.viewers(get_db(), item.id) if yours else []
            items.append(
                {
                    "post": _post(item),
                    "replies": _comments(item) if yours or item.comments else [],
                    "viewers": [{"person": face(user), "reaction": kind} for user, kind in seen_by],
                }
            )
        found.append(
            {
                "person": face(own[0].user),
                "yours": yours,
                "seen": not yours and all(item.seen for item in own),
                "items": items,
            }
        )
    return found


@bp.get("/feed/home")
def feed_on_home():
    """The friends part of the first screen. Asked for after the rest, because it loads other people's workouts."""
    conn = get_db()
    board = friends.friends_board(conn, g.user.id, today())
    home = feed.home_feed()
    return jsonify(
        state=feed.feed_state(),
        age=feed.OLD_ENOUGH,
        friends=[user.username for user in (home.friends if home else feed.share_audience())],
        rivals=[{"person": face(rival.user), "score": _score(rival)} for rival in board.rivals],
        more=board.more,
        waiting=[user.username for user in board.waiting],
        stories=_stories(home.stories) if home else [],
        posts=[_post(post) for post in home.posts] if home else [],
        news=len(home.news) if home else 0,
        newsLine=home.news_line if home and home.news else "",
    )


@bp.get("/feed")
def feed_page():
    """Posts from you and your friends, newest first. ``by`` is one person's, ``before`` the ones after a post."""
    off = _off()
    if off:
        return off
    conn, by = get_db(), social.find(request.args.get("by", ""))
    if by is not None and by.id != g.user.id and by.id not in posts.friend_ids(conn, g.user.id):
        by = None
    before = request.args.get("before", type=int)
    found = posts.latest(conn, g.user.id, most=ON_A_PAGE + 1, before=before, by=by.id if by else None)
    return jsonify(
        posts=[_post(post) for post in found[:ON_A_PAGE]],
        more=len(found) > ON_A_PAGE,
        friends=[user.username for user in posts.friends(conn, g.user.id)],
    )


@bp.post("/feed/join")
def feed_join():
    """Turn stories and posts on, with ``age`` if it isn't known yet and ``agree``, or say no thanks."""
    body = sent()
    if body.get("answer") == "no":
        posts.join(get_db(), g.user.id, "no", on=today())
        return jsonify(state="no")
    age = body.get("age")
    answers = {"age": str(age) if type(age) is int else "", "agree": "1" if body.get("agree") is True else ""}
    error = feed.turn_on(answers)
    if error:
        g.user = db.get_user(get_db(), g.user.id) or g.user  # their age may have just been saved
        return problem(422, error, state=feed.feed_state())
    return jsonify(state="on")


@bp.post("/feed/off")
def feed_off():
    posts.leave(get_db(), g.user.id)
    return jsonify(state="no")


@bp.post("/feed/share")
def feed_share():
    """Share a picture: a form with ``picture``, ``caption``, ``title``, and ``story`` or ``post`` or both."""
    off = _off()
    if off:
        return off
    story, post = feed.picked_places(request.form)
    file = request.files.get("picture")
    data = file.read(pictures.POST_MOST_BYTES + 1) if file else b""
    said = {name: request.form.get(name, "") for name in ("caption", "title")}
    error = feed.share_picture(data, story=story, post=post, **said)
    return problem(422, error) if error else jsonify(done=True)


@bp.post("/feed/records")
def feed_records():
    """Share the records you set today on some lifts, by id."""
    off = _off()
    if off:
        return off
    ids = sent().get("lifts")
    boards = feed.todays_records([each for each in ids if type(each) is int]) if isinstance(ids, list) else []
    if not boards:
        return problem(422, "That record has changed since, so nothing was shared.")
    error = feed.too_much()
    return problem(422, error) if error else jsonify(id=feed.post_records(boards[-feed.MOST_RECORDS :]))


@bp.get("/feed/news")
def feed_news():
    """Reactions to and comments on your things. Looking at them marks them as read."""
    off = _off()
    if off:
        return off
    conn = get_db()
    found = posts.news(conn, g.user.id)
    items = [
        {
            "person": face(item.user),
            "post": item.post_id,
            "story": item.is_story,
            "reaction": item.reaction,
            "words": item.body,
            "when": feed.ago(item.at),
            "new": item.at > g.user.feed_seen,
        }
        for item in found
    ]
    posts.read_news(conn, g.user.id, feed.clock())
    return jsonify(news=items)


@bp.get("/stories")
def stories():
    off = _off()
    if off:
        return off
    posts.forget_old_stories(get_db(), feed.clock())
    return jsonify(stories=_stories(posts.stories(get_db(), g.user.id, feed.clock())))


def _with_talk(post: posts.Post):
    return jsonify(post=_post(post), comments=_comments(post))


@bp.get("/posts/<int:post_id>")
def one_post(post_id: int):
    found = feed.find_post(post_id)
    return _with_talk(found) if found else _off() or _gone()


@bp.get("/posts/<int:post_id>/picture")
def post_picture(post_id: int):
    found = feed.find_post(post_id)
    data = posts.picture(get_db(), post_id) if found else None
    if data is None:
        return _gone()
    response = make_response(data)
    response.headers["Content-Type"] = "image/jpeg"
    response.headers["Cache-Control"] = "private, max-age=86400"
    return response


@bp.delete("/posts/<int:post_id>")
def delete_post(post_id: int):
    if posts.delete(get_db(), g.user.id, post_id) is None:
        return _gone()
    return jsonify(done=True)


@bp.post("/posts/<int:post_id>/react")
def react_to(post_id: int):
    """React, change how you reacted, or take it back by sending the same one again."""
    kind, found = str(sent().get("kind", "")), feed.find_post(post_id)
    if found is None or kind not in posts.EMOJI:
        return _off() or _gone()
    posts.react(get_db(), g.user.id, post_id, kind, feed.clock())
    now = feed.find_post(post_id) or found
    return jsonify(mine=now.mine, counts=dict(now.reactions))


@bp.post("/posts/<int:post_id>/comments")
def comment_on(post_id: int):
    found = feed.find_post(post_id)
    if found is None:
        return _off() or _gone()
    error = feed.say(post_id, str(sent().get("words", "")))
    return problem(422, error) if error else _with_talk(feed.find_post(post_id) or found)


@bp.delete("/comments/<int:comment_id>")
def delete_comment(comment_id: int):
    return jsonify(done=True) if feed.take_back(comment_id) else _gone()


@bp.post("/posts/<int:post_id>/seen")
def saw_story(post_id: int):
    found = feed.find_post(post_id)
    if found is not None and found.is_story and found.user.id != g.user.id:
        posts.saw(get_db(), g.user.id, post_id)
    return jsonify(done=True)


@bp.post("/report")
def report():
    """Report a post, story or comment, and block whoever it's from if they ask."""
    body: Mapping[str, Any] = sent()
    kind, item_id, reason = body.get("kind"), body.get("id"), body.get("reason")
    if kind not in ("post", "comment") or type(item_id) is not int:
        return _gone()
    found, said = feed.reported(kind, item_id)
    who = said.user if said else found.user if found else None
    if found is None or who is None or who.id == g.user.id:
        return _off() or _gone()
    if reason not in dict(feed.REASONS):
        return problem(422, "Pick what's wrong with it.")
    posts.report(get_db(), g.user.id, found, said, reason, feed.clock())
    if body.get("block") is True:
        posts.block(get_db(), g.user.id, who.id, feed.clock())
    return jsonify(done=True)
