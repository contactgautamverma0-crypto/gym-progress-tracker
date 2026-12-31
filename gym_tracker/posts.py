"""Storage for stories and posts, with their reactions, comments, blocks and reports.

You see posts from people you share with who share with you too, and nobody else's. Every query that reads a
post takes who's looking, so one can't be shown to somebody it isn't for.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from .db import USER_COLUMNS, User, _to_user

STORY_LASTS = 24 * 3600  # seconds
MOST_A_DAY = 30  # stories and posts together
MOST_COMMENTS_A_DAY = 200
ROOM = 220 * 1024 * 1024  # bytes for everyone's pictures: the free hosting has 512 MB for everything

# (what it's called in the database, the emoji, what a screen reader says)
REACTIONS = (("strong", "💪", "Strong"), ("fire", "🔥", "Fire"), ("clap", "👏", "Respect"), ("dead", "💀", "Dead"))
EMOJI = {key: emoji for key, emoji, _ in REACTIONS}

# You and someone else, when each of you shares with the other.
_FRIENDS = """SELECT a.owner_id FROM shares a
    JOIN shares b ON b.owner_id = a.viewer_id AND b.viewer_id = a.owner_id
    JOIN users u ON u.id = a.owner_id AND u.is_demo = 0
    WHERE a.viewer_id = ?"""
_BLOCKED = "SELECT blocked_id FROM blocks WHERE user_id = ? UNION SELECT user_id FROM blocks WHERE blocked_id = ?"
_AUTHOR = ", ".join(f"u.{column} AS u_{column}" for column in USER_COLUMNS.split(", "))


@dataclass(frozen=True)
class Post:
    id: int
    user: User
    is_story: bool
    caption: str
    at: float  # seconds since 1970, like time.time()
    expires_at: Optional[float]
    width: int
    height: int  # both 0 if there's no picture
    title: str = ""  # what it's of, like "Leg day"
    records: Tuple[Mapping[str, Any], ...] = ()
    reactions: Mapping[str, int] = field(default_factory=dict)
    mine: Optional[str] = None  # how you reacted
    comments: int = 0
    seen: bool = False


@dataclass(frozen=True)
class Comment:
    id: int
    post_id: int
    user: User
    body: str
    at: float


@dataclass(frozen=True)
class News:
    """Somebody did something with one of your posts."""

    user: User
    post_id: int
    is_story: bool
    at: float
    reaction: Optional[str] = None
    body: str = ""


def _author(row: sqlite3.Row) -> User:
    return _to_user({column: row[f"u_{column}"] for column in USER_COLUMNS.split(", ")})  # type: ignore[arg-type]


# ---------- Friends ----------


def friend_ids(conn: sqlite3.Connection, user_id: int) -> Set[int]:
    return {row[0] for row in conn.execute(_FRIENDS, (user_id,))}


def friends(conn: sqlite3.Connection, user_id: int) -> List[User]:
    rows = conn.execute(f"SELECT {_AUTHOR} FROM users u WHERE u.id IN ({_FRIENDS}) ORDER BY u.username_key", (user_id,))
    return [_author(row) for row in rows]


def join(conn: sqlite3.Connection, user_id: int, answer: str, *, age: Optional[int] = None, on: date) -> None:
    """Keep whether they want stories and posts: the day they said yes, or "no". Their age too, if it was asked."""
    with conn:
        conn.execute("UPDATE users SET feed_joined = ? WHERE id = ?", (answer, user_id))
        if age is not None:
            conn.execute("UPDATE users SET age = ?, age_on = ? WHERE id = ?", (age, on.isoformat(), user_id))


def leave(conn: sqlite3.Connection, user_id: int) -> None:
    """Turn it off, and delete everything they shared and said."""
    with conn:
        conn.execute("UPDATE users SET feed_joined = 'no' WHERE id = ?", (user_id,))
        for table in ("posts", "comments", "reactions", "story_views"):
            conn.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))


# ---------- Sharing ----------


def room_left(conn: sqlite3.Connection) -> bool:
    used = sum(
        conn.execute(f"SELECT COALESCE(SUM(LENGTH(jpeg)), 0) FROM {table}").fetchone()[0]
        for table in ("post_pictures", "own_photos")
    )
    return used < ROOM


def shared_since(conn: sqlite3.Connection, user_id: int, since: float) -> int:
    return conn.execute("SELECT COUNT(*) FROM posts WHERE user_id = ? AND at > ?", (user_id, since)).fetchone()[0]


def add(
    conn: sqlite3.Connection,
    user_id: int,
    at: float,
    *,
    story: bool = False,
    caption: str = "",
    title: str = "",
    records: Sequence[Mapping[str, Any]] = (),
    picture: Optional[bytes] = None,
    size: Tuple[int, int] = (0, 0),
) -> int:
    with conn:
        post_id = conn.execute(
            "INSERT INTO posts (user_id, is_story, caption, title, records, width, height, at, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, story, caption, title, json.dumps(list(records)), *size, at, at + STORY_LASTS if story else None),
        ).lastrowid
        if picture:
            conn.execute("INSERT INTO post_pictures (post_id, jpeg) VALUES (?, ?)", (post_id, picture))
    return post_id


def forget_old_stories(conn: sqlite3.Connection, now: float) -> None:
    """Delete the stories that are over, with everything on them. Looks first, so it hardly ever writes."""
    if conn.execute("SELECT EXISTS (SELECT 1 FROM posts WHERE expires_at <= ?)", (now,)).fetchone()[0]:
        with conn:
            conn.execute("DELETE FROM posts WHERE expires_at <= ?", (now,))


def delete(conn: sqlite3.Connection, user_id: int, post_id: int) -> Optional[bool]:
    """Delete your own post. Returns whether it was a story, or None if there's no such post of yours."""
    row = conn.execute("SELECT is_story FROM posts WHERE id = ? AND user_id = ?", (post_id, user_id)).fetchone()
    if row is None:
        return None
    with conn:
        conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    return bool(row[0])


# ---------- Looking ----------


def _posts(conn: sqlite3.Connection, viewer_id: int, where: str, values: Sequence[Any], tail: str) -> List[Post]:
    rows = conn.execute(
        f"""SELECT p.*, {_AUTHOR},
            (SELECT kind FROM reactions r WHERE r.post_id = p.id AND r.user_id = ?) AS mine,
            (SELECT COUNT(*) FROM comments c WHERE c.post_id = p.id AND c.user_id NOT IN ({_BLOCKED})) AS talk,
            EXISTS (SELECT 1 FROM story_views v WHERE v.post_id = p.id AND v.user_id = ?) AS seen
            FROM posts p JOIN users u ON u.id = p.user_id
            WHERE (p.user_id = ? OR (u.feed_joined IS NOT NULL AND p.user_id IN ({_FRIENDS}))) AND {where} {tail}""",
        (viewer_id, viewer_id, viewer_id, viewer_id, viewer_id, viewer_id, *values),
    ).fetchall()
    counts: Dict[int, Dict[str, int]] = {row["id"]: {} for row in rows}
    if rows:
        marks = ", ".join("?" * len(rows))
        for post_id, kind, many in conn.execute(
            f"SELECT post_id, kind, COUNT(*) FROM reactions WHERE post_id IN ({marks}) GROUP BY post_id, kind",
            list(counts),
        ):
            counts[post_id][kind] = many
    return [
        Post(
            id=row["id"],
            user=_author(row),
            is_story=bool(row["is_story"]),
            caption=row["caption"],
            at=row["at"],
            expires_at=row["expires_at"],
            width=row["width"],
            height=row["height"],
            title=row["title"],
            records=tuple(json.loads(row["records"])),
            reactions=counts[row["id"]],
            mine=row["mine"],
            comments=row["talk"],
            seen=bool(row["seen"]),
        )
        for row in rows
    ]


def latest(
    conn: sqlite3.Connection,
    viewer_id: int,
    *,
    most: int,
    before: Optional[int] = None,
    by: Optional[int] = None,
    others_only: bool = False,
) -> List[Post]:
    """Posts you can see, newest first."""
    where, values = "p.is_story = 0", []
    if before is not None:
        where, values = f"{where} AND p.id < ?", [*values, before]
    if by is not None:
        where, values = f"{where} AND p.user_id = ?", [*values, by]
    if others_only:
        where, values = f"{where} AND p.user_id <> ?", [*values, viewer_id]
    return _posts(conn, viewer_id, where, [*values, most], "ORDER BY p.id DESC LIMIT ?")


def count_by(conn: sqlite3.Connection, user_id: int) -> int:
    return conn.execute("SELECT COUNT(*) FROM posts WHERE user_id = ? AND is_story = 0", (user_id,)).fetchone()[0]


def find(conn: sqlite3.Connection, viewer_id: int, post_id: int, now: float) -> Optional[Post]:
    """A post or story, if it's one this person can see."""
    found = _posts(
        conn, viewer_id, "p.id = ? AND (p.expires_at IS NULL OR p.expires_at > ?)", [post_id, now], "LIMIT 1"
    )
    return found[0] if found else None


def stories(conn: sqlite3.Connection, viewer_id: int, now: float) -> List[List[Post]]:
    """Everyone's stories, a list for each person, oldest first. You, then whoever has something new for you."""
    people: Dict[int, List[Post]] = {}
    for post in _posts(conn, viewer_id, "p.is_story = 1 AND p.expires_at > ?", [now], "ORDER BY p.id"):
        people.setdefault(post.user.id, []).append(post)
    return sorted(
        people.values(), key=lambda own: (own[0].user.id != viewer_id, all(post.seen for post in own), -own[-1].at)
    )


def picture(conn: sqlite3.Connection, post_id: int) -> Optional[bytes]:
    row = conn.execute("SELECT jpeg FROM post_pictures WHERE post_id = ?", (post_id,)).fetchone()
    return row[0] if row else None


def saw(conn: sqlite3.Connection, viewer_id: int, post_id: int) -> None:
    with conn:
        conn.execute("INSERT OR IGNORE INTO story_views (post_id, user_id) VALUES (?, ?)", (post_id, viewer_id))


def viewers(conn: sqlite3.Connection, post_id: int) -> List[Tuple[User, Optional[str]]]:
    """Who has seen a story, and how they reacted."""
    rows = conn.execute(
        f"""SELECT {_AUTHOR}, (SELECT kind FROM reactions r WHERE r.post_id = v.post_id AND r.user_id = u.id) AS kind
        FROM story_views v JOIN users u ON u.id = v.user_id WHERE v.post_id = ? ORDER BY u.username_key""",
        (post_id,),
    )
    return [(_author(row), row["kind"]) for row in rows]


# ---------- Reactions and comments ----------


def react(conn: sqlite3.Connection, user_id: int, post_id: int, kind: str, at: float) -> Optional[str]:
    """React, change how you reacted, or take it back by picking the same one. Returns how you react now."""
    row = conn.execute("SELECT kind FROM reactions WHERE post_id = ? AND user_id = ?", (post_id, user_id)).fetchone()
    with conn:
        if row and row[0] == kind:
            conn.execute("DELETE FROM reactions WHERE post_id = ? AND user_id = ?", (post_id, user_id))
            return None
        conn.execute(
            "INSERT OR REPLACE INTO reactions (post_id, user_id, kind, at) VALUES (?, ?, ?, ?)",
            (post_id, user_id, kind, at),
        )
    return kind


def comments_since(conn: sqlite3.Connection, user_id: int, since: float) -> int:
    return conn.execute("SELECT COUNT(*) FROM comments WHERE user_id = ? AND at > ?", (user_id, since)).fetchone()[0]


def add_comment(conn: sqlite3.Connection, user_id: int, post_id: int, body: str, at: float) -> int:
    with conn:
        return conn.execute(
            "INSERT INTO comments (post_id, user_id, body, at) VALUES (?, ?, ?, ?)", (post_id, user_id, body, at)
        ).lastrowid


def comments(conn: sqlite3.Connection, viewer_id: int, post: Post) -> List[Comment]:
    """What people said, oldest first. Replies to a story are between its owner and whoever wrote them.

    Someone you've blocked, or who has blocked you, is left out. Someone who isn't your friend shows as
    just a name, as their picture is only for the people they share with.
    """
    values: List[Any] = [post.id, viewer_id, viewer_id]
    private = ""
    if post.is_story and post.user.id != viewer_id:
        private = "AND c.user_id = ?"
        values.append(viewer_id)
    rows = conn.execute(
        f"""SELECT c.id, c.post_id, c.body, c.at, {_AUTHOR} FROM comments c JOIN users u ON u.id = c.user_id
        WHERE c.post_id = ? AND c.user_id NOT IN ({_BLOCKED}) {private} ORDER BY c.id""",
        values,
    ).fetchall()
    known = friend_ids(conn, viewer_id) | {viewer_id}
    found = []
    for row in rows:
        user = _author(row)
        if user.id not in known:
            user = replace(user, picture=None)
        found.append(Comment(row["id"], row["post_id"], user, row["body"], row["at"]))
    return found


def find_comment(
    conn: sqlite3.Connection, viewer_id: int, comment_id: int, now: float
) -> Optional[Tuple[Post, Comment]]:
    row = conn.execute("SELECT post_id FROM comments WHERE id = ?", (comment_id,)).fetchone()
    post = find(conn, viewer_id, row[0], now) if row else None
    if post is None:
        return None
    return next(((post, item) for item in comments(conn, viewer_id, post) if item.id == comment_id), None)


def delete_comment(conn: sqlite3.Connection, comment_id: int) -> None:
    with conn:
        conn.execute("DELETE FROM comments WHERE id = ?", (comment_id,))


def news(conn: sqlite3.Connection, user_id: int, *, since: float = 0, most: int = 40) -> List[News]:
    """Reactions to and comments on your posts, newest first."""
    rows = conn.execute(
        f"""SELECT n.post_id, n.kind, n.body, n.at, p.is_story, {_AUTHOR} FROM (
            SELECT post_id, user_id, kind, '' AS body, at FROM reactions
            UNION ALL SELECT post_id, user_id, NULL, body, at FROM comments
        ) n JOIN posts p ON p.id = n.post_id JOIN users u ON u.id = n.user_id
        WHERE p.user_id = ? AND n.user_id <> ? AND n.at > ? AND n.user_id NOT IN ({_BLOCKED})
        ORDER BY n.at DESC LIMIT ?""",
        (user_id, user_id, since, user_id, user_id, most),
    ).fetchall()
    known = friend_ids(conn, user_id)
    found = []
    for row in rows:
        user = _author(row)
        user = user if user.id in known else replace(user, picture=None)
        found.append(News(user, row["post_id"], bool(row["is_story"]), row["at"], row["kind"], row["body"]))
    return found


def read_news(conn: sqlite3.Connection, user_id: int, at: float) -> None:
    with conn:
        conn.execute("UPDATE users SET feed_seen = ? WHERE id = ?", (at, user_id))


# ---------- Blocking and reporting ----------


def block(conn: sqlite3.Connection, user_id: int, other_id: int, at: float) -> None:
    """Stop sharing both ways, and keep it that way until it's undone."""
    with conn:
        conn.execute("INSERT OR IGNORE INTO blocks (user_id, blocked_id, at) VALUES (?, ?, ?)", (user_id, other_id, at))
        conn.execute(
            "DELETE FROM shares WHERE (owner_id = ? AND viewer_id = ?) OR (owner_id = ? AND viewer_id = ?)",
            (user_id, other_id, other_id, user_id),
        )
        for table in ("reactions", "comments", "story_views"):  # what each left on the other's posts
            conn.execute(
                f"""DELETE FROM {table} WHERE (user_id = ? AND post_id IN (SELECT id FROM posts WHERE user_id = ?))
                OR (user_id = ? AND post_id IN (SELECT id FROM posts WHERE user_id = ?))""",
                (user_id, other_id, other_id, user_id),
            )


def unblock(conn: sqlite3.Connection, user_id: int, other_id: int) -> bool:
    with conn:
        return conn.execute("DELETE FROM blocks WHERE user_id = ? AND blocked_id = ?", (user_id, other_id)).rowcount > 0


def has_blocked(conn: sqlite3.Connection, user_id: int, other_id: int) -> bool:
    return (
        conn.execute("SELECT 1 FROM blocks WHERE user_id = ? AND blocked_id = ?", (user_id, other_id)).fetchone()
        is not None
    )


def blocked(conn: sqlite3.Connection, user_id: int) -> List[User]:
    rows = conn.execute(
        f"SELECT {_AUTHOR} FROM blocks b JOIN users u ON u.id = b.blocked_id "
        "WHERE b.user_id = ? ORDER BY u.username_key",
        (user_id,),
    )
    return [replace(_author(row), picture=None) for row in rows]


def report(
    conn: sqlite3.Connection, reporter_id: int, post: Post, comment: Optional[Comment], reason: str, at: float
) -> None:
    """Keep a copy of what was reported, as a story would be gone before anyone looked at it."""
    who = comment.user if comment else post.user
    with conn:
        conn.execute(
            "INSERT INTO reports (reporter_id, user_id, post_id, comment_id, reason, words, jpeg, at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                reporter_id,
                who.id,
                post.id,
                comment.id if comment else None,
                reason,
                comment.body if comment else post.caption,
                None if comment else picture(conn, post.id),
                at,
            ),
        )


def reports(conn: sqlite3.Connection) -> List[sqlite3.Row]:
    """What people have reported, oldest first, for whoever runs the site."""
    return conn.execute(
        """SELECT r.id, r.reason, r.words, r.jpeg, r.at, r.post_id, r.comment_id, u.username AS who, b.username AS by
        FROM reports r JOIN users u ON u.id = r.user_id LEFT JOIN users b ON b.id = r.reporter_id ORDER BY r.id"""
    ).fetchall()


def count_reports(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT count(*) FROM reports").fetchone()[0]


def reported_picture(conn: sqlite3.Connection, report_id: int) -> Optional[bytes]:
    row = conn.execute("SELECT jpeg FROM reports WHERE id = ?", (report_id,)).fetchone()
    return row["jpeg"] if row else None


def settle_report(conn: sqlite3.Connection, report_id: int, *, remove: bool) -> bool:
    """Finish with a report, taking down what it was about if ``remove``."""
    row = conn.execute("SELECT post_id, comment_id FROM reports WHERE id = ?", (report_id,)).fetchone()
    if row is None:
        return False
    with conn:
        if remove and row["comment_id"]:
            conn.execute("DELETE FROM comments WHERE id = ?", (row["comment_id"],))
        elif remove:
            conn.execute("DELETE FROM posts WHERE id = ?", (row["post_id"],))
        conn.execute("DELETE FROM reports WHERE id = ?", (report_id,))
    return True
