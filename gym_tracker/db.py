"""SQLite storage for accounts, exercises, sets and sharing.

Every exercise belongs to one account, and every query about workouts takes
the account's id, so one person's lifts can never show up in another's pages.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from . import supersets
from .analytics import SetRecord, estimated_1rm
from .auth import username_key
from .cardio import CardioEntry
from .forms import EQUIPMENT, MAX_BODYWEIGHT, MAX_HEIGHT, MIN_BODYWEIGHT, MIN_HEIGHT, SetEdit, SetEntry, name_key
from .personal import Personal
from .targets import Plan, suggest
from .week import Cycle, PlanDay

SCHEMA_VERSION = 25

MAX_DEVICES = 10  # phones signed in to one account
SENT_KEPT = 60 * 24 * 3600  # seconds to remember what the app has sent

# Shared by a new database and the upgrade from version 2, which rebuilds the table.
EXERCISE_COLUMNS = """(
    id INTEGER PRIMARY KEY,
    user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    name TEXT NOT NULL,
    equipment TEXT NOT NULL DEFAULT 'barbell' CHECK (equipment IN ('barbell', 'dumbbell', 'other')),
    UNIQUE (user_id, key)
)"""

SCHEMA = (
    f"""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        username TEXT NOT NULL,
        username_key TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        session_key TEXT NOT NULL,
        created_on TEXT NOT NULL,
        bodyweight REAL CHECK (bodyweight IS NULL OR bodyweight BETWEEN {MIN_BODYWEIGHT} AND {MAX_BODYWEIGHT}),
        height INTEGER CHECK (height IS NULL OR height BETWEEN {MIN_HEIGHT} AND {MAX_HEIGHT}),
        in_averages INTEGER NOT NULL DEFAULT 1 CHECK (in_averages IN (0, 1)),
        is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
        google_sub TEXT,
        email TEXT,
        picture TEXT,
        seen_tour INTEGER NOT NULL DEFAULT 0,
        age INTEGER,
        age_on TEXT,
        sex TEXT,
        activity TEXT,
        goal TEXT,
        lifting_since TEXT
    )
    """,
    "CREATE TABLE IF NOT EXISTS exercises " + EXERCISE_COLUMNS,
    """
    CREATE TABLE IF NOT EXISTS sets (
        id INTEGER PRIMARY KEY,
        exercise_id INTEGER NOT NULL REFERENCES exercises (id) ON DELETE CASCADE,
        session_date TEXT NOT NULL,
        weight REAL NOT NULL CHECK (weight > 0),
        reps INTEGER NOT NULL CHECK (reps > 0),
        is_sample INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        is_drop INTEGER NOT NULL DEFAULT 0,
        rest INTEGER,
        is_warmup INTEGER NOT NULL DEFAULT 0,
        superset INTEGER
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_sets_exercise_day ON sets (exercise_id, session_date)",
    """
    CREATE TABLE IF NOT EXISTS shares (
        owner_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        viewer_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        created_on TEXT NOT NULL,
        PRIMARY KEY (owner_id, viewer_id),
        CHECK (owner_id <> viewer_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_shares_viewer ON shares (viewer_id)",
    """
    CREATE TABLE IF NOT EXISTS login_failures (
        id INTEGER PRIMARY KEY,
        username_key TEXT NOT NULL,
        failed_at REAL NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_login_failures_key ON login_failures (username_key, failed_at)",
    # Version 6 added the food log. Each entry keeps its own nutrients, so it never changes later.
    """
    CREATE TABLE IF NOT EXISTS food_entries (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        eaten_on TEXT NOT NULL,
        meal TEXT NOT NULL CHECK (meal IN ('breakfast', 'lunch', 'dinner', 'snacks')),
        food_id TEXT NOT NULL,
        name TEXT NOT NULL,
        grams REAL NOT NULL CHECK (grams > 0),
        portion TEXT NOT NULL DEFAULT '',
        nutrients TEXT NOT NULL,
        scanned INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_food_entries_user_day ON food_entries (user_id, eaten_on)",
    """
    CREATE TABLE IF NOT EXISTS food_targets (
        user_id INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
        kcal INTEGER,
        protein INTEGER,
        carbs INTEGER,
        fat INTEGER
    )
    """,
    # Version 7 added profile pictures. They're apart from users so that looking up an account stays quick.
    """
    CREATE TABLE IF NOT EXISTS pictures (
        user_id INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
        jpeg BLOB NOT NULL
    )
    """,
    # Version 11 added a banner behind the profile picture.
    """
    CREATE TABLE IF NOT EXISTS banners (
        user_id INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
        jpeg BLOB NOT NULL
    )
    """,
    # Version 10 added cardio and the weekly plan. A day's lists are kept as JSON, as they're only ever read whole.
    """
    CREATE TABLE IF NOT EXISTS cardio (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        done_on TEXT NOT NULL,
        minutes INTEGER NOT NULL CHECK (minutes > 0),
        km REAL CHECK (km IS NULL OR km > 0),
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_cardio_user_day ON cardio (user_id, done_on)",
    """
    CREATE TABLE IF NOT EXISTS plan_days (
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        weekday INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 13),
        parts TEXT NOT NULL,
        exercises TEXT NOT NULL,
        cardio TEXT NOT NULL,
        supersets TEXT NOT NULL DEFAULT '[]',
        PRIMARY KEY (user_id, weekday)
    )
    """,
    # Version 23: your own notes on an exercise, like "seat on 4". "key" is the exercise's name_key.
    """
    CREATE TABLE IF NOT EXISTS exercise_notes (
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        key TEXT NOT NULL,
        note TEXT NOT NULL,
        PRIMARY KEY (user_id, key)
    )
    """,
    # Version 23: what they've changed about one day's workout without changing their plan. "key" is the exercise's
    # name_key in the plan, "sets" how many they want to do and "swapped" the exercise they're doing instead.
    """
    CREATE TABLE IF NOT EXISTS workout_changes (
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        day TEXT NOT NULL,
        key TEXT NOT NULL,
        sets INTEGER,
        swapped TEXT,
        place INTEGER,
        PRIMARY KEY (user_id, day, key)
    )
    """,
    # Version 24: what a phone has sent from a workout, so sending it again after a lost answer changes nothing.
    """
    CREATE TABLE IF NOT EXISTS sent (
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        key TEXT NOT NULL,
        day TEXT NOT NULL,
        PRIMARY KEY (user_id, key)
    )
    """,
    # Version 22: several plans each. The one in use is in plan_days, and the rest wait here. "start" is a date that
    # was day 1, for a cycle that isn't a week. A plan sent by a friend waits in plan_gifts until it's answered.
    """
    CREATE TABLE IF NOT EXISTS plans (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        in_use INTEGER NOT NULL DEFAULT 0,
        length INTEGER NOT NULL DEFAULT 7,
        days TEXT NOT NULL DEFAULT '[]',
        made_by TEXT NOT NULL DEFAULT ''
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_plans_user ON plans (user_id, id)",
    """
    CREATE TABLE IF NOT EXISTS plan_gifts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        from_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        length INTEGER NOT NULL,
        days TEXT NOT NULL,
        at REAL NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_plan_gifts_user ON plan_gifts (user_id, id)",
    # Version 19 lets workouts go round in any number of days from 2 to 14 (CYCLE_COLUMNS), and counts how often each
    # tip has been seen.
    """
    CREATE TABLE IF NOT EXISTS tips (
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        key TEXT NOT NULL,
        seen INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (user_id, key)
    )
    """,
    # Version 20 remembers what was skipped, so a workout can be finished without doing all of it. The key is an
    # exercise's, or "cardio:" and the kind.
    """
    CREATE TABLE IF NOT EXISTS skips (
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        day TEXT NOT NULL,
        key TEXT NOT NULL,
        PRIMARY KEY (user_id, day, key)
    )
    """,
    # Version 13 added stories and posts (posts.py). Times are in seconds since 1970, as a story lasts 24 hours.
    """
    CREATE TABLE IF NOT EXISTS posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        is_story INTEGER NOT NULL DEFAULT 0 CHECK (is_story IN (0, 1)),
        caption TEXT NOT NULL DEFAULT '',
        title TEXT NOT NULL DEFAULT '',
        records TEXT NOT NULL DEFAULT '[]',
        width INTEGER NOT NULL DEFAULT 0,
        height INTEGER NOT NULL DEFAULT 0,
        at REAL NOT NULL,
        expires_at REAL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_posts_user ON posts (user_id, id)",
    "CREATE INDEX IF NOT EXISTS idx_posts_expires ON posts (expires_at)",
    """
    CREATE TABLE IF NOT EXISTS post_pictures (
        post_id INTEGER PRIMARY KEY REFERENCES posts (id) ON DELETE CASCADE,
        jpeg BLOB NOT NULL
    )
    """,
    # Photos only their owner ever sees. Kept apart from posts, so nothing that shows posts can show them.
    """
    CREATE TABLE IF NOT EXISTS own_photos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        taken_on TEXT NOT NULL,
        width INTEGER NOT NULL,
        height INTEGER NOT NULL,
        jpeg BLOB NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_own_photos_user ON own_photos (user_id, id)",
    """
    CREATE TABLE IF NOT EXISTS reactions (
        post_id INTEGER NOT NULL REFERENCES posts (id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        kind TEXT NOT NULL,
        at REAL NOT NULL,
        PRIMARY KEY (post_id, user_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_reactions_user ON reactions (user_id)",
    """
    CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL REFERENCES posts (id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        body TEXT NOT NULL,
        at REAL NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_comments_post ON comments (post_id, id)",
    "CREATE INDEX IF NOT EXISTS idx_comments_user ON comments (user_id, at)",
    """
    CREATE TABLE IF NOT EXISTS story_views (
        post_id INTEGER NOT NULL REFERENCES posts (id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        PRIMARY KEY (post_id, user_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS blocks (
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        blocked_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        at REAL NOT NULL,
        PRIMARY KEY (user_id, blocked_id)
    )
    """,
    # What was reported is copied, so it's still there to look at once a story is over.
    """
    CREATE TABLE IF NOT EXISTS app_codes (
        code TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        challenge TEXT NOT NULL,
        expires_at REAL NOT NULL
    )
    """,
    # Each phone that's signed in. Only a hash of its key is kept. It stops working when the session key changes.
    """
    CREATE TABLE IF NOT EXISTS app_devices (
        key TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        session_key TEXT NOT NULL,
        name TEXT NOT NULL,
        at REAL NOT NULL
    )
    """,
    # What the app was told about each thing it logged, so sending it twice doesn't log it twice.
    """
    CREATE TABLE IF NOT EXISTS app_sent (
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        sent_id TEXT NOT NULL,
        answer TEXT NOT NULL,
        at REAL NOT NULL,
        PRIMARY KEY (user_id, sent_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS reports (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reporter_id INTEGER REFERENCES users (id) ON DELETE SET NULL,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        post_id INTEGER NOT NULL,
        comment_id INTEGER,
        reason TEXT NOT NULL,
        words TEXT NOT NULL,
        jpeg BLOB,
        at REAL NOT NULL
    )
    """,
    # Version 15 added what whoever runs the site can set, like the email address people can write to.
    "CREATE TABLE IF NOT EXISTS site (name TEXT PRIMARY KEY, value TEXT NOT NULL)",
    # Version 16: what was found in a file of workouts, until they say to save it.
    """
    CREATE TABLE IF NOT EXISTS imports (
        user_id INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
        rows TEXT NOT NULL,
        at REAL NOT NULL
    )
    """,
    # Version 17: new records as they're logged, for friends' notifications. What was lifted is read from the set.
    """
    CREATE TABLE IF NOT EXISTS record_news (
        set_id INTEGER PRIMARY KEY REFERENCES sets (id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        at REAL NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_record_news_user ON record_news (user_id, at)",
    # Version 18: what someone eats and what hurts, and the diet plan made from it.
    """
    CREATE TABLE IF NOT EXISTS personal (
        user_id INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
        answers TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS diet_plans (
        user_id INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
        plan TEXT NOT NULL
    )
    """,
)

# Version 4 added Google sign-in. Each Google account can belong to one account here.
GOOGLE_COLUMNS = ("google_sub", "email")
GOOGLE_INDEX = "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_google_sub ON users (google_sub)"
INVITE_INDEX = "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_invite ON users (invite)"

# Version 7 added a picture's version, which goes in its address, and whether someone has seen the tour.
# Version 8 added what a calorie target is worked out from. An age is kept with the day it was given, so it goes up.
CYCLE_COLUMNS = {"cycle_days": "INTEGER", "cycle_start": "TEXT"}  # both empty for a week, which starts on Monday
PROFILE_COLUMNS = {
    "picture": "TEXT",
    "seen_tour": "INTEGER NOT NULL DEFAULT 0",
    "age": "INTEGER",
    "age_on": "TEXT",
    "sex": "TEXT",
    "activity": "TEXT",
    "goal": "TEXT",
    "lifting_since": "TEXT",  # version 9
    "banner": "TEXT",  # version 11: changes with the banner, like picture
    "feed_joined": "TEXT",  # version 13: the day they turned on stories and posts, "no", or nothing yet
    "feed_seen": "REAL NOT NULL DEFAULT 0",  # when they last looked at what people said about their posts
    "is_owner": "INTEGER NOT NULL DEFAULT 0",  # version 15: runs the site, so can see reports and backups
    "invite": "TEXT",  # version 16: the key in their invite link
    "goals": "TEXT",  # version 18: every goal, with commas between. "goal" stays as the main one
    "news_seen": "REAL NOT NULL DEFAULT 0",  # version 17: when they last looked at their notifications
}

# Version 12 added what each kind of cardio is set to and counts, like a treadmill's speed and incline.
CARDIO_COLUMNS = {"speed": "REAL", "incline": "REAL", "level": "INTEGER", "floors": "INTEGER", "jumps": "INTEGER"}

# Version 1 had no equipment column. Exercises from then count as barbell lifts.
ADD_EQUIPMENT_COLUMN = (
    "ALTER TABLE exercises ADD COLUMN equipment TEXT NOT NULL DEFAULT 'barbell' "
    "CHECK (equipment IN ('barbell', 'dumbbell', 'other'))"
)

# (exercise name, date, weight in kg, reps)
Row = Tuple[str, date, float, int]

# Accounts that sign in with Google, and demo lifters, get this instead of a
# password hash, so no password can ever log in to them.
NO_PASSWORD = "!"


@dataclass(frozen=True)
class Exercise:
    id: int
    name: str
    equipment: str = "barbell"


@dataclass(frozen=True)
class AddResult:
    exercise: Exercise
    count: int
    e1rm: float
    is_record: bool
    equipment_changed: bool = False
    first_id: int = 0  # the first of the new sets
    last_id: int = 0


@dataclass(frozen=True)
class User:
    id: int
    username: str
    session_key: str  # changing it logs out every browser
    created_on: date
    bodyweight: Optional[float] = None  # kg
    height: Optional[int] = None  # inches
    in_averages: bool = True
    is_demo: bool = False
    email: Optional[str] = None  # from Google; only ever shown to its owner
    picture: Optional[str] = None  # changes with the picture; None if there isn't one
    seen_tour: bool = False
    age_given: Optional[int] = None
    age_on: Optional[date] = None  # the day they gave it
    sex: Optional[str] = None  # a key of targets.SEXES
    activity: Optional[str] = None  # a key of targets.ACTIVITIES
    goal: Optional[str] = None  # the main one, a key of targets.GOALS
    lifting_since: Optional[date] = None  # about when they started, so their time lifting goes up by itself
    banner: Optional[str] = None  # like picture, for the photo behind it
    feed_joined: Optional[str] = None  # the day they turned on stories and posts, "no", or None if not asked yet
    feed_seen: float = 0  # when they last looked at reactions and comments
    is_owner: bool = False  # runs the site
    goals: Tuple[str, ...] = ()  # all of them
    news_seen: float = 0  # when they last looked at their notifications, in seconds since 1970

    def months_lifting(self, today: date) -> Optional[int]:
        """Whole months since they started lifting."""
        since = self.lifting_since
        if since is None:
            return None
        return max(0, (today.year - since.year) * 12 + today.month - since.month - (today.day < since.day))

    def age(self, today: date) -> Optional[int]:
        """Their age now: the one they gave, plus a year for each that has gone by since."""
        if self.age_given is None or self.age_on is None:
            return None
        years = today.year - self.age_on.year - ((today.month, today.day) < (self.age_on.month, self.age_on.day))
        return self.age_given + max(0, years)

    def plan(self, today: date) -> Optional[Plan]:
        """The daily target suggested for them, or None if they haven't said enough."""
        return suggest(
            bodyweight=self.bodyweight,
            height=self.height,
            age=self.age(today),
            sex=self.sex,
            activity=self.activity,
            goals=self.goals,
        )


@dataclass(frozen=True)
class Share:
    user: User  # the other person
    since: date


class UsernameTaken(Exception):
    """Someone already has that username, whatever its capitals."""


class GoogleAccountTaken(Exception):
    """That Google account already belongs to an account here."""


# ---------- Opening the database ----------


def connect(path: str) -> sqlite3.Connection:
    """Open the database, creating the file and tables if they don't exist yet.

    Older databases are upgraded in place, keeping every set.
    """
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    if _user_version(conn) < SCHEMA_VERSION:
        _upgrade(conn)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _user_version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def _columns(conn: sqlite3.Connection, table: str) -> set:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _upgrade(conn: sqlite3.Connection) -> None:
    """Create the tables, or bring an older database up to date.

    Version 2 had no accounts, so its exercises are kept without an owner
    until the first account is created, which takes them over. SQLite can't
    change a UNIQUE constraint in place, so the exercises table is rebuilt
    with the same ids, the way the SQLite documentation describes. Version 3
    had no Google sign-in, so its accounts get empty Google columns.
    """
    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")  # only allowed outside a transaction
    conn.execute("BEGIN IMMEDIATE")  # one upgrade at a time, even if requests arrive together
    try:
        if _user_version(conn) < SCHEMA_VERSION:  # another connection may have just done it
            for statement in SCHEMA:
                conn.execute(statement)
            columns = _columns(conn, "exercises")
            if "equipment" not in columns:
                conn.execute(ADD_EQUIPMENT_COLUMN)
            if "user_id" not in columns:
                conn.execute("CREATE TABLE exercises_v3 " + EXERCISE_COLUMNS)
                conn.execute(
                    "INSERT INTO exercises_v3 (id, key, name, equipment) SELECT id, key, name, equipment FROM exercises"
                )
                conn.execute("DROP TABLE exercises")
                conn.execute("ALTER TABLE exercises_v3 RENAME TO exercises")
            if "is_drop" not in _columns(conn, "sets"):
                conn.execute("ALTER TABLE sets ADD COLUMN is_drop INTEGER NOT NULL DEFAULT 0")
            if "rest" not in _columns(conn, "sets"):
                conn.execute("ALTER TABLE sets ADD COLUMN rest INTEGER")
            if "is_warmup" not in _columns(conn, "sets"):  # version 16
                conn.execute("ALTER TABLE sets ADD COLUMN is_warmup INTEGER NOT NULL DEFAULT 0")
                conn.execute("ALTER TABLE sets ADD COLUMN superset INTEGER")
            if "place" not in _columns(conn, "workout_changes"):  # version 25
                conn.execute("ALTER TABLE workout_changes ADD COLUMN place INTEGER")
            if "at" not in _columns(conn, "shares"):  # version 17
                conn.execute("ALTER TABLE shares ADD COLUMN at REAL NOT NULL DEFAULT 0")
            cardio_columns = _columns(conn, "cardio")
            for column, kind in CARDIO_COLUMNS.items():
                if column not in cardio_columns:
                    conn.execute(f"ALTER TABLE cardio ADD COLUMN {column} {kind}")
            user_columns = _columns(conn, "users")
            for column in GOOGLE_COLUMNS:
                if column not in user_columns:
                    conn.execute(f"ALTER TABLE users ADD COLUMN {column} TEXT")
            conn.execute(GOOGLE_INDEX)
            for column, kind in PROFILE_COLUMNS.items():
                if column not in user_columns:
                    conn.execute(f"ALTER TABLE users ADD COLUMN {column} {kind}")
            for column, kind in CYCLE_COLUMNS.items():
                if column not in user_columns:
                    conn.execute(f"ALTER TABLE users ADD COLUMN {column} {kind}")
            (made,) = conn.execute("SELECT sql FROM sqlite_master WHERE name = 'plan_days'").fetchone()
            if "BETWEEN 0 AND 6" in made:  # before version 19 a plan was always a week
                conn.execute(made.replace("plan_days", "plan_days_v19").replace("0 AND 6", "0 AND 13"))
                conn.execute("INSERT INTO plan_days_v19 SELECT * FROM plan_days")
                conn.execute("DROP TABLE plan_days")
                conn.execute("ALTER TABLE plan_days_v19 RENAME TO plan_days")
            if "supersets" not in _columns(conn, "plan_days"):
                conn.execute("ALTER TABLE plan_days ADD COLUMN supersets TEXT NOT NULL DEFAULT '[]'")
            conn.execute(INVITE_INDEX)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


# ---------- Cardio ----------


@dataclass(frozen=True)
class CardioSession(CardioEntry):
    id: int = 0


def add_cardio(conn: sqlite3.Connection, user_id: int, entry: CardioEntry) -> int:
    columns = ("minutes", "km", *CARDIO_COLUMNS)
    with conn:
        return conn.execute(
            f"INSERT INTO cardio (user_id, kind, done_on, {', '.join(columns)}) VALUES (?, ?, ?{', ?' * len(columns)})",
            (user_id, entry.kind, entry.day.isoformat(), *(getattr(entry, column) for column in columns)),
        ).lastrowid


def cardio_sessions(conn: sqlite3.Connection, user_id: int) -> List[CardioSession]:
    """Every cardio session of an account, newest first."""
    columns = ("id", "kind", "minutes", "km", *CARDIO_COLUMNS)
    rows = conn.execute(
        f"SELECT done_on, {', '.join(columns)} FROM cardio WHERE user_id = ? ORDER BY done_on DESC, id DESC",
        (user_id,),
    )
    return [
        CardioSession(day=date.fromisoformat(row["done_on"]), **{column: row[column] for column in columns})
        for row in rows
    ]


def cardio_days(conn: sqlite3.Connection, user_id: int) -> List[date]:
    rows = conn.execute("SELECT DISTINCT done_on FROM cardio WHERE user_id = ? ORDER BY done_on", (user_id,))
    return [date.fromisoformat(row[0]) for row in rows]


def delete_cardio(conn: sqlite3.Connection, user_id: int, session_id: int) -> bool:
    with conn:
        return conn.execute("DELETE FROM cardio WHERE id = ? AND user_id = ?", (session_id, user_id)).rowcount == 1


# ---------- Workouts, and the days they go round in ----------


def cycle(conn: sqlite3.Connection, user_id: int) -> Cycle:
    row = conn.execute("SELECT cycle_days, cycle_start FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None or row["cycle_days"] is None or row["cycle_start"] is None:
        return Cycle()
    return Cycle(row["cycle_days"], date.fromisoformat(row["cycle_start"]))


def save_cycle(conn: sqlite3.Connection, user_id: int, new: Cycle) -> None:
    """Change how many days the workouts go round in. Days past the end go."""
    with conn:
        conn.execute(
            "UPDATE users SET cycle_days = ?, cycle_start = ? WHERE id = ?",
            (*((None, None) if new.weekly else (new.length, new.start.isoformat())), user_id),
        )
        conn.execute("DELETE FROM plan_days WHERE user_id = ? AND weekday >= ?", (user_id, new.length))


def tips_seen(conn: sqlite3.Connection, user_id: int) -> Dict[str, int]:
    return {row["key"]: row["seen"] for row in conn.execute("SELECT * FROM tips WHERE user_id = ?", (user_id,))}


def see_tip(conn: sqlite3.Connection, user_id: int, key: str, times: int = 1) -> None:
    with conn:
        conn.execute(
            "INSERT INTO tips (user_id, key, seen) VALUES (?, ?, ?) "
            "ON CONFLICT (user_id, key) DO UPDATE SET seen = seen + excluded.seen",
            (user_id, key, times),
        )


def exercise_notes(conn: sqlite3.Connection, user_id: int) -> Dict[str, str]:
    rows = conn.execute("SELECT key, note FROM exercise_notes WHERE user_id = ?", (user_id,))
    return {row["key"]: row["note"] for row in rows}


def save_exercise_note(conn: sqlite3.Connection, user_id: int, key: str, note: str) -> None:
    """Keep a note on an exercise, or remove it if it's blank."""
    with conn:
        if note:
            conn.execute(
                "INSERT OR REPLACE INTO exercise_notes (user_id, key, note) VALUES (?, ?, ?)", (user_id, key, note)
            )
        else:
            conn.execute("DELETE FROM exercise_notes WHERE user_id = ? AND key = ?", (user_id, key))


def note_sent(conn: sqlite3.Connection, user_id: int, on: date, key: str) -> bool:
    """Remember something a phone sent, or say False if it's been here before.

    It isn't committed here, so it's only remembered if what was sent is saved too.
    """
    row = (user_id, key, on.isoformat())
    return conn.execute("INSERT OR IGNORE INTO sent (user_id, key, day) VALUES (?, ?, ?)", row).rowcount == 1


def sent_keys(conn: sqlite3.Connection, user_id: int, on: date) -> List[str]:
    rows = conn.execute("SELECT key FROM sent WHERE user_id = ? AND day = ? ORDER BY rowid", (user_id, on.isoformat()))
    return [row["key"] for row in rows]


def skipped(conn: sqlite3.Connection, user_id: int, on: date) -> Set[str]:
    rows = conn.execute("SELECT key FROM skips WHERE user_id = ? AND day = ?", (user_id, on.isoformat()))
    return {row["key"] for row in rows}


def skip(conn: sqlite3.Connection, user_id: int, on: date, keys: Iterable[str]) -> None:
    with conn:
        conn.executemany(
            "INSERT OR IGNORE INTO skips (user_id, day, key) VALUES (?, ?, ?)",
            [(user_id, on.isoformat(), key) for key in keys],
        )


def unskip(conn: sqlite3.Connection, user_id: int, on: date, key: str) -> None:
    with conn:
        conn.execute("DELETE FROM skips WHERE user_id = ? AND day = ? AND key = ?", (user_id, on.isoformat(), key))


def workout_changes(conn: sqlite3.Connection, user_id: int, on: date) -> Tuple[Dict[str, int], Dict[str, str]]:
    """How many sets they want of each exercise that day, and what they're doing instead of some."""
    rows = conn.execute(
        "SELECT key, sets, swapped FROM workout_changes WHERE user_id = ? AND day = ?", (user_id, on.isoformat())
    ).fetchall()
    return {row["key"]: row["sets"] for row in rows if row["sets"]}, {
        row["key"]: row["swapped"] for row in rows if row["swapped"]
    }


def want_sets(conn: sqlite3.Connection, user_id: int, on: date, keys: Iterable[str], sets: int) -> None:
    with conn:
        conn.executemany(
            "INSERT INTO workout_changes (user_id, day, key, sets) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (user_id, day, key) DO UPDATE SET sets = excluded.sets",
            [(user_id, on.isoformat(), key, sets) for key in keys],
        )


def workout_order(conn: sqlite3.Connection, user_id: int, on: date) -> Dict[str, int]:
    """Where each exercise goes that day, if they've moved them. By the planned one's key, so a swap stays put."""
    rows = conn.execute(
        "SELECT key, place FROM workout_changes WHERE user_id = ? AND day = ? AND place IS NOT NULL",
        (user_id, on.isoformat()),
    )
    return {row["key"]: row["place"] for row in rows}


def order_for_day(conn: sqlite3.Connection, user_id: int, on: date, keys: Sequence[str]) -> None:
    with conn:
        conn.execute("UPDATE workout_changes SET place = NULL WHERE user_id = ? AND day = ?", (user_id, on.isoformat()))
        conn.executemany(
            "INSERT INTO workout_changes (user_id, day, key, place) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (user_id, day, key) DO UPDATE SET place = excluded.place",
            [(user_id, on.isoformat(), key, place) for place, key in enumerate(keys)],
        )


def swap_for_day(conn: sqlite3.Connection, user_id: int, on: date, key: str, name: Optional[str]) -> None:
    """Do another exercise instead on that day, or go back to the planned one."""
    with conn:
        conn.execute(
            "INSERT INTO workout_changes (user_id, day, key, swapped) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (user_id, day, key) DO UPDATE SET swapped = excluded.swapped",
            (user_id, on.isoformat(), key, name),
        )


_ADD_PLAN_DAY = (
    "INSERT OR REPLACE INTO plan_days (user_id, weekday, parts, exercises, cardio, supersets) VALUES (?, ?, ?, ?, ?, ?)"
)


def _plan_row(day: PlanDay) -> Tuple[str, ...]:
    """A day as it's kept, without any superset whose exercise is no longer there."""
    exercises, pairs = supersets.tidy(day.exercises, day.supersets)
    return tuple(json.dumps(list(part)) for part in (day.parts, exercises, day.cardio, pairs))


def save_plan_day(conn: sqlite3.Connection, user_id: int, day: PlanDay) -> None:
    with conn:
        conn.execute(_ADD_PLAN_DAY, (user_id, day.weekday, *_plan_row(day)))


def save_plan_week(conn: sqlite3.Connection, user_id: int, days: Sequence[PlanDay]) -> None:
    """Replace the whole week at once."""
    with conn:
        conn.execute("DELETE FROM plan_days WHERE user_id = ?", (user_id,))
        conn.executemany(_ADD_PLAN_DAY, [(user_id, day.weekday, *_plan_row(day)) for day in days])


def reorder_plan(conn: sqlite3.Connection, user_id: int, order: Sequence[int]) -> None:
    """Move whole days around: ``order[0]`` is the day whose workout should be on the first day, and so on."""
    with conn:
        rows = conn.execute("SELECT * FROM plan_days WHERE user_id = ?", (user_id,)).fetchall()
        days = {row["weekday"]: row for row in rows}
        conn.execute("DELETE FROM plan_days WHERE user_id = ?", (user_id,))
        conn.executemany(
            _ADD_PLAN_DAY,
            [
                (user_id, weekday, *(days[was][part] for part in ("parts", "exercises", "cardio", "supersets")))
                for weekday, was in enumerate(order)
                if was in days
            ],
        )


def plan_week(conn: sqlite3.Connection, user_id: int) -> Dict[int, PlanDay]:
    """The days someone has set up, by their place in the cycle. In a week, Monday is 0."""
    length = cycle(conn, user_id).length
    rows = conn.execute("SELECT * FROM plan_days WHERE user_id = ? ORDER BY weekday", (user_id,))
    return {
        row["weekday"]: PlanDay(
            row["weekday"],
            *(tuple(json.loads(row[column])) for column in ("parts", "exercises", "cardio")),
            length,
            tuple(tuple(pair) for pair in json.loads(row["supersets"])),
        )
        for row in rows
    }


# ---------- What they eat, what hurts, and their diet plan ----------


def personal(conn: sqlite3.Connection, user_id: int) -> Personal:
    row = conn.execute("SELECT answers FROM personal WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        return Personal()
    answers = json.loads(row["answers"])
    return Personal(**{key: tuple(value) if isinstance(value, list) else value for key, value in answers.items()})


def save_personal(conn: sqlite3.Connection, user_id: int, answers: Personal) -> None:
    with conn:
        conn.execute(
            "INSERT OR REPLACE INTO personal (user_id, answers) VALUES (?, ?)", (user_id, json.dumps(asdict(answers)))
        )


def diet_plan(conn: sqlite3.Connection, user_id: int) -> Optional[dict]:
    row = conn.execute("SELECT plan FROM diet_plans WHERE user_id = ?", (user_id,)).fetchone()
    return json.loads(row["plan"]) if row else None


def save_diet_plan(conn: sqlite3.Connection, user_id: int, plan: dict) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO diet_plans (user_id, plan) VALUES (?, ?)", (user_id, json.dumps(plan)))


# ---------- Food log ----------

MEALS = ("breakfast", "lunch", "dinner", "snacks")


@dataclass(frozen=True)
class FoodEntry:
    id: int
    eaten_on: date
    meal: str
    food_id: str
    name: str
    grams: float
    portion: str
    nutrients: Dict[str, Optional[float]]
    scanned: bool


def add_food_entry(
    conn: sqlite3.Connection,
    user_id: int,
    *,
    eaten_on: date,
    meal: str,
    food_id: str,
    name: str,
    grams: float,
    portion: str,
    nutrients: Dict[str, Optional[float]],
    scanned: bool = False,
) -> int:
    with conn:
        cursor = conn.execute(
            "INSERT INTO food_entries (user_id, eaten_on, meal, food_id, name, grams, portion, nutrients, scanned, "
            "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                user_id,
                eaten_on.isoformat(),
                meal,
                food_id,
                name,
                grams,
                portion,
                json.dumps({key: (None if value is None else round(value, 4)) for key, value in nutrients.items()}),
                int(scanned),
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
            ),
        )
    return cursor.lastrowid


def food_entries(conn: sqlite3.Connection, user_id: int, day: date) -> List[FoodEntry]:
    rows = conn.execute(
        "SELECT * FROM food_entries WHERE user_id = ? AND eaten_on = ? ORDER BY id", (user_id, day.isoformat())
    ).fetchall()
    return [
        FoodEntry(
            id=row["id"],
            eaten_on=date.fromisoformat(row["eaten_on"]),
            meal=row["meal"],
            food_id=row["food_id"],
            name=row["name"],
            grams=row["grams"],
            portion=row["portion"],
            nutrients=json.loads(row["nutrients"]),
            scanned=bool(row["scanned"]),
        )
        for row in rows
    ]


def last_food_entry(conn: sqlite3.Connection, user_id: int, food_id: str) -> Optional[FoodEntry]:
    """The last time an account logged a food."""
    row = conn.execute(
        "SELECT eaten_on, id FROM food_entries WHERE user_id = ? AND food_id = ? ORDER BY id DESC LIMIT 1",
        (user_id, food_id),
    ).fetchone()
    if row is None:
        return None
    entries = food_entries(conn, user_id, date.fromisoformat(row["eaten_on"]))
    return next(entry for entry in entries if entry.id == row["id"])


def food_calories(conn: sqlite3.Connection, user_id: int, first: date, last: date) -> Dict[date, float]:
    """The calories logged on each day that has any food, from the first day to the last."""
    rows = conn.execute(
        "SELECT eaten_on, nutrients FROM food_entries WHERE user_id = ? AND eaten_on BETWEEN ? AND ?",
        (user_id, first.isoformat(), last.isoformat()),
    )
    added: Dict[date, float] = {}
    for row in rows:
        day = date.fromisoformat(row["eaten_on"])
        added[day] = added.get(day, 0) + (json.loads(row["nutrients"]).get("kcal") or 0)
    return added


def eaten_before(conn: sqlite3.Connection, user_id: int, day: date, within: int) -> Optional[date]:
    """The last day before this one with any food on it, if that's recent enough."""
    row = conn.execute(
        "SELECT MAX(eaten_on) AS day FROM food_entries WHERE user_id = ? AND eaten_on BETWEEN ? AND ?",
        (user_id, (day - timedelta(days=within)).isoformat(), (day - timedelta(days=1)).isoformat()),
    ).fetchone()
    return date.fromisoformat(row["day"]) if row["day"] else None


def delete_food_entry(conn: sqlite3.Connection, user_id: int, entry_id: int) -> bool:
    with conn:
        return conn.execute("DELETE FROM food_entries WHERE id = ? AND user_id = ?", (entry_id, user_id)).rowcount == 1


def food_meals(conn: sqlite3.Connection, user_id: int, limit: int = 40) -> List[Tuple[date, str]]:
    """The meals with food logged, newest first: the latest day, and the last meal of each day."""
    rows = conn.execute(
        "SELECT eaten_on, meal FROM food_entries WHERE user_id = ? "
        "GROUP BY eaten_on, meal ORDER BY eaten_on DESC, MAX(id) DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    return [(date.fromisoformat(row["eaten_on"]), row["meal"]) for row in rows]


def food_targets(conn: sqlite3.Connection, user_id: int) -> Dict[str, Optional[int]]:
    row = conn.execute("SELECT kcal, protein, carbs, fat FROM food_targets WHERE user_id = ?", (user_id,)).fetchone()
    keys = ("kcal", "protein", "carbs", "fat")
    return {key: (row[key] if row else None) for key in keys}


def set_food_targets(conn: sqlite3.Connection, user_id: int, targets: Dict[str, Optional[int]]) -> None:
    with conn:
        conn.execute(
            "INSERT INTO food_targets (user_id, kcal, protein, carbs, fat) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (user_id) DO UPDATE SET kcal = excluded.kcal, protein = excluded.protein, "
            "carbs = excluded.carbs, fat = excluded.fat",
            (user_id, targets.get("kcal"), targets.get("protein"), targets.get("carbs"), targets.get("fat")),
        )


# ---------- Accounts ----------

USER_COLUMNS = (
    "id, username, session_key, created_on, bodyweight, height, in_averages, is_demo, email, picture, seen_tour, "
    "age, age_on, sex, activity, goal, lifting_since, banner, feed_joined, feed_seen, is_owner, news_seen, goals"
)


def _to_user(row: sqlite3.Row) -> User:
    return User(
        id=row["id"],
        username=row["username"],
        session_key=row["session_key"],
        created_on=date.fromisoformat(row["created_on"]),
        bodyweight=row["bodyweight"],
        height=row["height"],
        in_averages=bool(row["in_averages"]),
        is_demo=bool(row["is_demo"]),
        email=row["email"],
        picture=row["picture"],
        seen_tour=bool(row["seen_tour"]),
        age_given=row["age"],
        age_on=date.fromisoformat(row["age_on"]) if row["age_on"] else None,
        sex=row["sex"],
        activity=row["activity"],
        goal=row["goal"],
        goals=tuple((row["goals"] or row["goal"] or "").split(",")) if row["goals"] or row["goal"] else (),
        lifting_since=date.fromisoformat(row["lifting_since"]) if row["lifting_since"] else None,
        banner=row["banner"],
        feed_joined=row["feed_joined"],
        feed_seen=row["feed_seen"],
        is_owner=bool(row["is_owner"]),
        news_seen=row["news_seen"],
    )


def _new_session_key() -> str:
    return secrets.token_urlsafe(24)


def create_user(
    conn: sqlite3.Connection,
    username: str,
    password_hash: str,
    created_on: date,
    *,
    is_demo: bool = False,
    google_sub: Optional[str] = None,
    email: Optional[str] = None,
) -> Tuple[User, int]:
    """Add an account. Returns (the account, how many older exercises it took over).

    Lifts logged before accounts existed have no owner. The first real
    account takes them over, in the same transaction that creates it.
    Raises UsernameTaken if the name is in use, whatever its capitals, and
    GoogleAccountTaken if the Google account already has an account here.
    """
    try:
        with conn:
            cursor = conn.execute(
                "INSERT INTO users (username, username_key, password_hash, session_key, created_on, is_demo, "
                "google_sub, email) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    username,
                    username_key(username),
                    password_hash,
                    _new_session_key(),
                    created_on.isoformat(),
                    int(is_demo),
                    google_sub,
                    email,
                ),
            )
            user_id = cursor.lastrowid
            claimed = 0
            if not is_demo:
                claimed = conn.execute(
                    "UPDATE exercises SET user_id = ? WHERE user_id IS NULL "
                    "AND NOT EXISTS (SELECT 1 FROM users WHERE is_demo = 0 AND id <> ?)",
                    (user_id, user_id),
                ).rowcount
    except sqlite3.IntegrityError as error:
        if "username_key" in str(error):
            raise UsernameTaken(username) from error
        if "google_sub" in str(error):
            raise GoogleAccountTaken(username) from error
        raise
    user = get_user(conn, user_id)
    assert user is not None
    return user, claimed


def get_user(conn: sqlite3.Connection, user_id: int) -> Optional[User]:
    row = conn.execute(f"SELECT {USER_COLUMNS} FROM users WHERE id = ?", (user_id,)).fetchone()
    return _to_user(row) if row else None


def find_user(conn: sqlite3.Connection, username: str) -> Optional[User]:
    """The account with this username, whatever its capitals."""
    row = conn.execute(f"SELECT {USER_COLUMNS} FROM users WHERE username_key = ?", (username_key(username),)).fetchone()
    return _to_user(row) if row else None


def find_google_user(conn: sqlite3.Connection, google_sub: str) -> Optional[User]:
    """The account that signs in with this Google account, if there is one."""
    row = conn.execute(f"SELECT {USER_COLUMNS} FROM users WHERE google_sub = ?", (google_sub,)).fetchone()
    return _to_user(row) if row else None


def update_email(conn: sqlite3.Connection, user_id: int, email: str) -> None:
    """Keep the email address up to date when someone changes it at Google."""
    with conn:
        conn.execute("UPDATE users SET email = ? WHERE id = ?", (email, user_id))


def link_google(conn: sqlite3.Connection, user_id: int, google_sub: str, email: str) -> Optional[User]:
    """Move an account from a password to Google sign-in.

    The password stops working and every browser is logged out. Raises
    GoogleAccountTaken if that Google account already has an account here.
    """
    try:
        with conn:
            conn.execute(
                "UPDATE users SET google_sub = ?, email = ?, password_hash = ?, session_key = ? "
                "WHERE id = ? AND is_demo = 0",
                (google_sub, email, NO_PASSWORD, _new_session_key(), user_id),
            )
    except sqlite3.IntegrityError as error:
        raise GoogleAccountTaken(google_sub) from error
    return get_user(conn, user_id)


def has_password_accounts(conn: sqlite3.Connection) -> bool:
    """True if some accounts still log in with a password from before Google sign-in."""
    row = conn.execute(
        "SELECT EXISTS (SELECT 1 FROM users WHERE is_demo = 0 AND google_sub IS NULL AND password_hash <> ?)",
        (NO_PASSWORD,),
    ).fetchone()
    return row[0] == 1


def rename_user(conn: sqlite3.Connection, user_id: int, username: str) -> Optional[User]:
    """Change an account's username. Raises UsernameTaken if someone else has it."""
    try:
        with conn:
            conn.execute(
                "UPDATE users SET username = ?, username_key = ? WHERE id = ?",
                (username, username_key(username), user_id),
            )
    except sqlite3.IntegrityError as error:
        raise UsernameTaken(username) from error
    return get_user(conn, user_id)


def new_session_key(conn: sqlite3.Connection, user_id: int) -> Optional[User]:
    """Log the account out of every browser."""
    with conn:
        conn.execute("UPDATE users SET session_key = ? WHERE id = ?", (_new_session_key(), user_id))
    return get_user(conn, user_id)


def add_app_code(conn: sqlite3.Connection, user_id: int, code: str, challenge: str, now: float, until: float) -> None:
    """Keep the hash of a code the iPhone app can swap for a key, once."""
    with conn:
        conn.execute("DELETE FROM app_codes WHERE expires_at <= ?", (now,))
        conn.execute("INSERT INTO app_codes VALUES (?, ?, ?, ?)", (code, user_id, challenge, until))


def use_app_code(conn: sqlite3.Connection, code: str, now: float) -> Optional[Tuple[int, str]]:
    """The account and challenge a code was made for. It's gone afterwards, right or wrong."""
    with conn:
        row = conn.execute("SELECT user_id, challenge, expires_at FROM app_codes WHERE code = ?", (code,)).fetchone()
        if row is None or conn.execute("DELETE FROM app_codes WHERE code = ?", (code,)).rowcount != 1:
            return None
    return (row["user_id"], row["challenge"]) if row["expires_at"] > now else None


def add_device(conn: sqlite3.Connection, user: User, key: str, name: str, at: float) -> None:
    with conn:
        conn.execute(
            "DELETE FROM app_devices WHERE user_id = ? AND (session_key != ? OR key NOT IN "
            "(SELECT key FROM app_devices WHERE user_id = ? ORDER BY at DESC LIMIT ?))",
            (user.id, user.session_key, user.id, MAX_DEVICES - 1),
        )
        conn.execute("INSERT INTO app_devices VALUES (?, ?, ?, ?, ?)", (key, user.id, user.session_key, name, at))


def device_user(conn: sqlite3.Connection, key: str) -> Optional[User]:
    """Whose phone this key belongs to, unless they've logged out everywhere since."""
    row = conn.execute(
        "SELECT u.* FROM app_devices d JOIN users u ON u.id = d.user_id AND u.session_key = d.session_key "
        "WHERE d.key = ?",
        (key,),
    ).fetchone()
    return _to_user(row) if row else None


def keep_device(conn: sqlite3.Connection, key: str, session_key: str) -> None:
    """Keep one phone signed in after its account was logged out everywhere."""
    with conn:
        conn.execute("UPDATE app_devices SET session_key = ? WHERE key = ?", (session_key, key))


def delete_device(conn: sqlite3.Connection, key: str) -> None:
    with conn:
        conn.execute("DELETE FROM app_devices WHERE key = ?", (key,))


def app_answer(conn: sqlite3.Connection, user_id: int, sent_id: str) -> Optional[str]:
    row = conn.execute("SELECT answer FROM app_sent WHERE user_id = ? AND sent_id = ?", (user_id, sent_id)).fetchone()
    return row[0] if row else None


def keep_app_answer(conn: sqlite3.Connection, user_id: int, sent_id: str, answer: str, at: float) -> None:
    with conn:
        conn.execute("DELETE FROM app_sent WHERE user_id = ? AND at < ?", (user_id, at - SENT_KEPT))
        conn.execute("INSERT OR IGNORE INTO app_sent VALUES (?, ?, ?, ?)", (user_id, sent_id, answer, at))


def set_bodyweight(conn: sqlite3.Connection, user_id: int, bodyweight: float) -> None:
    with conn:
        conn.execute("UPDATE users SET bodyweight = ? WHERE id = ?", (bodyweight, user_id))


def password_hash(conn: sqlite3.Connection, user_id: int) -> Optional[str]:
    """Kept apart from User so the hash can't end up in a page by accident."""
    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
    return row[0] if row else None


def set_password(
    conn: sqlite3.Connection, user_id: int, new_hash: str, *, sign_out_others: bool = True
) -> Optional[User]:
    """Store a new password hash. By default every other browser is logged out too."""
    with conn:
        if sign_out_others:
            conn.execute(
                "UPDATE users SET password_hash = ?, session_key = ? WHERE id = ?",
                (new_hash, _new_session_key(), user_id),
            )
        else:
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_id))
    return get_user(conn, user_id)


def update_profile(
    conn: sqlite3.Connection,
    user_id: int,
    bodyweight: Optional[float],
    height: Optional[int],
    in_averages: bool,
    *,
    age: Optional[int] = None,
    age_on: Optional[date] = None,
    sex: Optional[str] = None,
    activity: Optional[str] = None,
    goals: Sequence[str] = (),
    lifting_since: Optional[date] = None,
) -> Optional[User]:
    with conn:
        conn.execute(
            "UPDATE users SET bodyweight = ?, height = ?, in_averages = ?, age = ?, age_on = ?, sex = ?, "
            "activity = ?, goal = ?, goals = ?, lifting_since = ? WHERE id = ?",
            (
                bodyweight,
                height,
                int(in_averages),
                age,
                age_on.isoformat() if age is not None and age_on is not None else None,
                sex,
                activity,
                goals[0] if goals else None,
                ",".join(goals) or None,
                lifting_since.isoformat() if lifting_since is not None else None,
                user_id,
            ),
        )
    return get_user(conn, user_id)


def save_goals(conn: sqlite3.Connection, user_id: int, goals: Sequence[str]) -> None:
    with conn:
        conn.execute(
            "UPDATE users SET goal = ?, goals = ? WHERE id = ?",
            (goals[0] if goals else None, ",".join(goals) or None, user_id),
        )


def save_lifting_since(conn: sqlite3.Connection, user_id: int, since: date) -> None:
    with conn:
        conn.execute("UPDATE users SET lifting_since = ? WHERE id = ?", (since.isoformat(), user_id))


def set_picture(conn: sqlite3.Connection, user_id: int, jpeg: Optional[bytes]) -> None:
    """Keep a new profile picture, or take the old one away."""
    version = hashlib.sha256(jpeg).hexdigest()[:10] if jpeg else None
    with conn:
        if jpeg:
            conn.execute("INSERT OR REPLACE INTO pictures (user_id, jpeg) VALUES (?, ?)", (user_id, jpeg))
        else:
            conn.execute("DELETE FROM pictures WHERE user_id = ?", (user_id,))
        conn.execute("UPDATE users SET picture = ? WHERE id = ?", (version, user_id))


def picture(conn: sqlite3.Connection, user_id: int) -> Optional[bytes]:
    row = conn.execute("SELECT jpeg FROM pictures WHERE user_id = ?", (user_id,)).fetchone()
    return row["jpeg"] if row else None


def set_banner(conn: sqlite3.Connection, user_id: int, jpeg: Optional[bytes]) -> None:
    """Keep a new profile banner, or take the old one away."""
    version = hashlib.sha256(jpeg).hexdigest()[:10] if jpeg else None
    with conn:
        if jpeg:
            conn.execute("INSERT OR REPLACE INTO banners (user_id, jpeg) VALUES (?, ?)", (user_id, jpeg))
        else:
            conn.execute("DELETE FROM banners WHERE user_id = ?", (user_id,))
        conn.execute("UPDATE users SET banner = ? WHERE id = ?", (version, user_id))


def banner(conn: sqlite3.Connection, user_id: int) -> Optional[bytes]:
    row = conn.execute("SELECT jpeg FROM banners WHERE user_id = ?", (user_id,)).fetchone()
    return row["jpeg"] if row else None


def tour_seen(conn: sqlite3.Connection, user_id: int) -> None:
    with conn:
        conn.execute("UPDATE users SET seen_tour = 1 WHERE id = ?", (user_id,))


def set_owner(conn: sqlite3.Connection, user_id: int, owner: bool) -> None:
    with conn:
        conn.execute("UPDATE users SET is_owner = ? WHERE id = ?", (int(owner), user_id))


def site_setting(conn: sqlite3.Connection, name: str) -> str:
    row = conn.execute("SELECT value FROM site WHERE name = ?", (name,)).fetchone()
    return row["value"] if row else ""


def set_site_setting(conn: sqlite3.Connection, name: str, value: str) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO site (name, value) VALUES (?, ?)", (name, value))


def delete_user(conn: sqlite3.Connection, user_id: int) -> bool:
    """Delete an account with all its exercises, sets and shares."""
    with conn:
        return conn.execute("DELETE FROM users WHERE id = ?", (user_id,)).rowcount == 1


def has_real_users(conn: sqlite3.Connection) -> bool:
    """True once someone has created an account. Demo lifters don't count."""
    return conn.execute("SELECT EXISTS (SELECT 1 FROM users WHERE is_demo = 0)").fetchone()[0] == 1


def usernames(conn: sqlite3.Connection, *, include_demo: bool = False) -> List[str]:
    query = "SELECT username FROM users" + ("" if include_demo else " WHERE is_demo = 0")
    return [row[0] for row in conn.execute(query + " ORDER BY username_key")]


def has_unclaimed_lifts(conn: sqlite3.Connection) -> bool:
    """True if there are lifts from before accounts existed, waiting for the first account."""
    return conn.execute("SELECT EXISTS (SELECT 1 FROM exercises WHERE user_id IS NULL)").fetchone()[0] == 1


def account_summary(conn: sqlite3.Connection, user_id: int) -> Tuple[int, int, int]:
    """(lifts, workouts, sets) for an account."""
    row = conn.execute(
        "SELECT COUNT(DISTINCT e.id), COUNT(DISTINCT s.session_date), COUNT(s.id) "
        "FROM exercises e JOIN sets s ON s.exercise_id = e.id WHERE e.user_id = ?",
        (user_id,),
    ).fetchone()
    return row[0], row[1], row[2]


# ---------- Login throttling ----------


def login_failures(conn: sqlite3.Connection, key: str, since: float) -> List[float]:
    """When each recent wrong password for a username was entered, oldest first."""
    rows = conn.execute(
        "SELECT failed_at FROM login_failures WHERE username_key = ? AND failed_at > ? ORDER BY failed_at",
        (key, since),
    ).fetchall()
    return [row[0] for row in rows]


def record_login_failure(conn: sqlite3.Connection, key: str, at: float, *, forget_before: float) -> None:
    """Note a wrong password, and forget failures too old to matter."""
    with conn:
        conn.execute("DELETE FROM login_failures WHERE failed_at <= ?", (forget_before,))
        conn.execute("INSERT INTO login_failures (username_key, failed_at) VALUES (?, ?)", (key, at))


def clear_login_failures(conn: sqlite3.Connection, key: str) -> None:
    with conn:
        conn.execute("DELETE FROM login_failures WHERE username_key = ?", (key,))


# ---------- Sharing ----------


def share(conn: sqlite3.Connection, owner_id: int, viewer_id: int, on: date) -> bool:
    """Let ``viewer_id`` see ``owner_id``'s lifts. False if they already could."""
    with conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO shares (owner_id, viewer_id, created_on, at) VALUES (?, ?, ?, ?)",
            (owner_id, viewer_id, on.isoformat(), time.time()),
        )
    return cursor.rowcount == 1


def unshare(conn: sqlite3.Connection, owner_id: int, viewer_id: int) -> bool:
    with conn:
        cursor = conn.execute("DELETE FROM shares WHERE owner_id = ? AND viewer_id = ?", (owner_id, viewer_id))
    return cursor.rowcount == 1


def _shares(conn: sqlite3.Connection, query: str, user_id: int) -> List[Share]:
    columns = ", ".join(f"u.{column}" for column in USER_COLUMNS.split(", "))
    rows = conn.execute(f"SELECT {columns}, sh.created_on AS since FROM {query}", (user_id,)).fetchall()
    return [Share(_to_user(row), date.fromisoformat(row["since"])) for row in rows]


def people_i_share_with(conn: sqlite3.Connection, owner_id: int) -> List[Share]:
    return _shares(
        conn, "shares sh JOIN users u ON u.id = sh.viewer_id WHERE sh.owner_id = ? ORDER BY u.username_key", owner_id
    )


def people_sharing_with_me(conn: sqlite3.Connection, viewer_id: int) -> List[Share]:
    return _shares(
        conn, "shares sh JOIN users u ON u.id = sh.owner_id WHERE sh.viewer_id = ? ORDER BY u.username_key", viewer_id
    )


# ---------- Notifications ----------


def keep_record_news(conn: sqlite3.Connection, user_id: int, set_id: int, at: float) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO record_news (set_id, user_id, at) VALUES (?, ?, ?)", (set_id, user_id, at))
        conn.execute("DELETE FROM record_news WHERE at < ?", (at - 60 * 24 * 3600,))


def record_news(
    conn: sqlite3.Connection, viewer_id: int, since: float, most: int
) -> List[Tuple[User, str, float, int, float]]:
    """Records set by people sharing with you, newest first: who, the exercise, weight, reps and when.

    Several on one exercise in a day are one notification, about the latest. Only those from after they started sharing.
    """
    columns = ", ".join(f"u.{column}" for column in USER_COLUMNS.split(", "))
    rows = conn.execute(
        f"SELECT {columns}, e.name AS exercise, s.weight AS kg, s.reps AS reps, MAX(n.at) AS told_at "
        "FROM shares sh JOIN record_news n ON n.user_id = sh.owner_id AND n.at > sh.at JOIN sets s ON s.id = n.set_id "
        "JOIN exercises e ON e.id = s.exercise_id JOIN users u ON u.id = n.user_id "
        "WHERE sh.viewer_id = ? AND n.at > ? GROUP BY s.exercise_id, s.session_date ORDER BY told_at DESC LIMIT ?",
        (viewer_id, since, most),
    )
    return [(_to_user(row), row["exercise"], row["kg"], row["reps"], row["told_at"]) for row in rows]


def new_sharers(conn: sqlite3.Connection, viewer_id: int, since: float, most: int) -> List[Tuple[User, float]]:
    """Who has started sharing with you, newest first. Those from before version 17 are left out."""
    columns = ", ".join(f"u.{column}" for column in USER_COLUMNS.split(", "))
    rows = conn.execute(
        f"SELECT {columns}, sh.at AS shared_at FROM shares sh JOIN users u ON u.id = sh.owner_id "
        "WHERE sh.viewer_id = ? AND sh.at > ? AND u.is_demo = 0 ORDER BY sh.at DESC LIMIT ?",
        (viewer_id, max(since, 0), most),
    )
    return [(_to_user(row), row["shared_at"]) for row in rows]


def read_news(conn: sqlite3.Connection, user_id: int, at: float) -> None:
    with conn:
        conn.execute("UPDATE users SET news_seen = ? WHERE id = ?", (at, user_id))


def invite_key(conn: sqlite3.Connection, user_id: int, *, fresh: bool = False) -> str:
    """The key in someone's invite link, made the first time it's needed or when they ask for a new one."""
    row = conn.execute("SELECT invite FROM users WHERE id = ?", (user_id,)).fetchone()
    if row["invite"] and not fresh:
        return row["invite"]
    key = secrets.token_urlsafe(12)
    with conn:
        conn.execute("UPDATE users SET invite = ? WHERE id = ?", (key, user_id))
    return key


def find_invite(conn: sqlite3.Connection, key: str) -> Optional[User]:
    """Whose invite link has this key."""
    row = conn.execute(f"SELECT {USER_COLUMNS} FROM users WHERE invite = ?", (key,)).fetchone()
    return _to_user(row) if row else None


def share_demo_people(conn: sqlite3.Connection, viewer_id: int, on: date) -> int:
    """Have every demo lifter share with ``viewer_id``. Returns how many new shares there are."""
    with conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO shares (owner_id, viewer_id, created_on) "
            "SELECT id, ?, ? FROM users WHERE is_demo = 1 AND id <> ?",
            (viewer_id, on.isoformat(), viewer_id),
        )
    return cursor.rowcount


def real_user_ids(conn: sqlite3.Connection) -> List[int]:
    return [row[0] for row in conn.execute("SELECT id FROM users WHERE is_demo = 0 ORDER BY id")]


def delete_demo_people(conn: sqlite3.Connection) -> int:
    """Delete every demo lifter with their workouts and shares. Returns how many went."""
    with conn:
        return conn.execute("DELETE FROM users WHERE is_demo = 1").rowcount


def count_demo_people(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM users WHERE is_demo = 1").fetchone()[0]


def shared_since(conn: sqlite3.Connection, owner_id: int, viewer_id: int) -> Optional[date]:
    """When ``owner_id`` started sharing with ``viewer_id``, or None if they don't."""
    row = conn.execute(
        "SELECT created_on FROM shares WHERE owner_id = ? AND viewer_id = ?", (owner_id, viewer_id)
    ).fetchone()
    return date.fromisoformat(row[0]) if row else None


# ---------- Exercises and sets ----------


def _to_set(row: sqlite3.Row) -> SetRecord:
    return SetRecord(
        id=row["id"],
        day=date.fromisoformat(row["session_date"]),
        weight=row["weight"],
        reps=row["reps"],
        rest=row["rest"],
        drop=bool(row["is_drop"]),
        warmup=bool(row["is_warmup"]),
        superset=row["superset"],
    )


def _to_exercise(row: sqlite3.Row) -> Exercise:
    return Exercise(row["id"], row["name"], row["equipment"])


def _check_equipment(equipment: str) -> str:
    if equipment not in EQUIPMENT:
        raise ValueError(f"unknown equipment: {equipment!r}")
    return equipment


def _find_or_create_exercise(
    conn: sqlite3.Connection, user_id: int, name: str, equipment: Optional[str] = None
) -> Tuple[Exercise, bool]:
    """Find one of this account's exercises by name, or create it. Returns (exercise, created)."""
    row = conn.execute(
        "SELECT id, name, equipment FROM exercises WHERE user_id = ? AND key = ?", (user_id, name_key(name))
    ).fetchone()
    if row is not None:
        return _to_exercise(row), False
    kind = _check_equipment(equipment or "barbell")
    cursor = conn.execute(
        "INSERT INTO exercises (user_id, key, name, equipment) VALUES (?, ?, ?, ?)",
        (user_id, name_key(name), name, kind),
    )
    return Exercise(cursor.lastrowid, name, kind), True


def add_sets(conn: sqlite3.Connection, user_id: int, entry: SetEntry) -> AddResult:
    """Save ``entry.sets`` identical sets and report whether they set a new record.

    A record means the new set's estimated max beats every set logged before
    for that exercise. The very first set of an exercise is never a record.
    A new exercise takes the equipment from the form. An existing one only
    changes equipment when you picked a different option yourself.
    """
    with conn:
        exercise, created = _find_or_create_exercise(conn, user_id, entry.exercise, entry.equipment)
        prior_best = None
        equipment_changed = False
        if not created:
            rows = conn.execute(
                "SELECT weight, reps FROM sets WHERE exercise_id = ? AND is_drop = 0 AND is_warmup = 0",
                (exercise.id,),
            ).fetchall()
            prior_best = max((estimated_1rm(r["weight"], r["reps"]) for r in rows), default=None)
            if entry.equipment_chosen and entry.equipment and entry.equipment != exercise.equipment:
                conn.execute(
                    "UPDATE exercises SET equipment = ? WHERE id = ?",
                    (_check_equipment(entry.equipment), exercise.id),
                )
                exercise = Exercise(exercise.id, exercise.name, entry.equipment)
                equipment_changed = True
        ids = [
            conn.execute(
                "INSERT INTO sets (exercise_id, session_date, weight, reps, rest, is_warmup) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    exercise.id,
                    entry.day.isoformat(),
                    entry.weight,
                    entry.reps,
                    None if at else entry.rest,
                    int(entry.warmup),
                ),
            ).lastrowid
            for at in range(entry.sets)
        ]
        conn.executemany(
            "INSERT INTO sets (exercise_id, session_date, weight, reps, is_drop) VALUES (?, ?, ?, ?, 1)",
            [(exercise.id, entry.day.isoformat(), weight, reps) for weight, reps in entry.drops],
        )
    e1rm = estimated_1rm(entry.weight, entry.reps)
    is_record = not entry.warmup and prior_best is not None and e1rm > prior_best + 1e-9
    return AddResult(exercise, entry.sets, e1rm, is_record, equipment_changed, ids[0], ids[-1])


def link_superset(conn: sqlite3.Connection, results: Sequence[AddResult]) -> None:
    """Mark the sets just added as one superset."""
    with conn:
        for result in results:
            conn.execute(
                "UPDATE sets SET superset = ? WHERE exercise_id = ? AND id BETWEEN ? AND ?",
                (results[0].first_id, result.exercise.id, result.first_id, result.last_id),
            )


def superset_partners(conn: sqlite3.Connection, user_id: int, exercise_id: int) -> Dict[date, List[str]]:
    """What an exercise was done in a superset with, for each day it was."""
    rows = conn.execute(
        "SELECT DISTINCT mine.session_date, e.name FROM sets mine JOIN sets other ON other.superset = mine.superset "
        "AND other.exercise_id <> mine.exercise_id JOIN exercises e ON e.id = other.exercise_id "
        "WHERE mine.exercise_id = ? AND mine.superset IS NOT NULL AND e.user_id = ? ORDER BY e.name",
        (exercise_id, user_id),
    )
    found: Dict[date, List[str]] = {}
    for row in rows:
        found.setdefault(date.fromisoformat(row[0]), []).append(row[1])
    return found


def bulk_insert(
    conn: sqlite3.Connection,
    user_id: int,
    rows: Iterable[Row],
    *,
    sample: bool = False,
    equipment: Optional[Mapping[str, str]] = None,
) -> int:
    """Insert many sets in one transaction. Returns how many were added.

    ``equipment`` maps exercise names to their equipment; others are barbell lifts.
    """
    equipment = equipment or {}
    count = 0
    with conn:
        ids: Dict[str, int] = {}
        for name, day, weight, reps in rows:
            key = name_key(name)
            if key not in ids:
                ids[key] = _find_or_create_exercise(conn, user_id, name, equipment.get(name))[0].id
            conn.execute(
                "INSERT INTO sets (exercise_id, session_date, weight, reps, is_sample) VALUES (?, ?, ?, ?, ?)",
                (ids[key], day.isoformat(), weight, reps, int(sample)),
            )
            count += 1
    return count


def get_exercise(conn: sqlite3.Connection, user_id: int, exercise_id: int) -> Optional[Exercise]:
    row = conn.execute(
        "SELECT id, name, equipment FROM exercises WHERE id = ? AND user_id = ?", (exercise_id, user_id)
    ).fetchone()
    return _to_exercise(row) if row else None


def list_exercises(conn: sqlite3.Connection, user_id: int) -> List[Exercise]:
    rows = conn.execute(
        "SELECT id, name, equipment FROM exercises WHERE user_id = ? ORDER BY name COLLATE NOCASE", (user_id,)
    ).fetchall()
    return [_to_exercise(row) for row in rows]


def set_equipment(conn: sqlite3.Connection, user_id: int, exercise_id: int, equipment: str) -> Optional[Exercise]:
    """Change an exercise's equipment. Returns the updated exercise, or None if it isn't yours."""
    with conn:
        conn.execute(
            "UPDATE exercises SET equipment = ? WHERE id = ? AND user_id = ?",
            (_check_equipment(equipment), exercise_id, user_id),
        )
    return get_exercise(conn, user_id, exercise_id)


def _sample_filter(include_sample: bool) -> str:
    return "" if include_sample else " AND s.is_sample = 0"


def sets_for_exercise(
    conn: sqlite3.Connection, user_id: int, exercise_id: int, *, include_sample: bool = True
) -> List[SetRecord]:
    rows = conn.execute(
        "SELECT s.id, s.session_date, s.weight, s.reps, s.rest, s.is_drop, s.is_warmup, s.superset FROM sets s "
        "JOIN exercises e ON e.id = s.exercise_id WHERE s.exercise_id = ? AND e.user_id = ?"
        + _sample_filter(include_sample)
        + " ORDER BY s.session_date, s.id",
        (exercise_id, user_id),
    ).fetchall()
    return [_to_set(row) for row in rows]


def sets_by_exercise(
    conn: sqlite3.Connection, user_id: int, *, include_sample: bool = True
) -> Dict[int, List[SetRecord]]:
    """Every set of an account, grouped by exercise id.

    Other people only ever see sets you logged yourself, never sample ones.
    """
    grouped: Dict[int, List[SetRecord]] = {}
    rows = conn.execute(
        "SELECT s.id, s.exercise_id, s.session_date, s.weight, s.reps, s.rest, s.is_drop, s.is_warmup, s.superset "
        "FROM sets s JOIN exercises e ON e.id = s.exercise_id WHERE e.user_id = ?"
        + _sample_filter(include_sample)
        + " ORDER BY s.session_date, s.id",
        (user_id,),
    ).fetchall()
    for row in rows:
        grouped.setdefault(row["exercise_id"], []).append(_to_set(row))
    return grouped


def workout_days(conn: sqlite3.Connection, user_id: int, *, include_sample: bool = True) -> List[date]:
    """Every day an account logged a set, oldest first."""
    rows = conn.execute(
        "SELECT DISTINCT s.session_date FROM sets s JOIN exercises e ON e.id = s.exercise_id WHERE e.user_id = ?"
        + _sample_filter(include_sample)
        + " ORDER BY s.session_date",
        (user_id,),
    ).fetchall()
    return [date.fromisoformat(row[0]) for row in rows]


def active_days(conn: sqlite3.Connection, user_id: int, *, include_sample: bool = True) -> List[date]:
    """Every day an account trained, with weights or cardio, oldest first. What streaks go by."""
    lifted = workout_days(conn, user_id, include_sample=include_sample)
    return sorted({*lifted, *cardio_days(conn, user_id)})


def set_times(conn: sqlite3.Connection, user_id: int, day: date) -> List[str]:
    """When each of an account's sets for one workout day was logged, as UTC timestamps, earliest first."""
    rows = conn.execute(
        "SELECT s.created_at FROM sets s JOIN exercises e ON e.id = s.exercise_id"
        " WHERE e.user_id = ? AND s.session_date = ? ORDER BY s.created_at",
        (user_id, day.isoformat()),
    ).fetchall()
    return [row[0] for row in rows]


def delete_set(conn: sqlite3.Connection, user_id: int, set_id: int) -> Optional[Tuple[Exercise, bool]]:
    """Delete one of your sets. Returns (its exercise, whether that exercise still has sets).

    An exercise left with no sets is removed too, so it drops off the
    dashboard. Returns None if there was no such set of yours.
    """
    with conn:
        row = conn.execute(
            "SELECT e.id, e.name, e.equipment, s.session_date, s.is_drop FROM sets s "
            "JOIN exercises e ON e.id = s.exercise_id WHERE s.id = ? AND e.user_id = ?",
            (set_id, user_id),
        ).fetchone()
        if row is None:
            return None
        exercise = _to_exercise(row)
        conn.execute("DELETE FROM sets WHERE id = ?", (set_id,))
        if not row["is_drop"]:  # its first drop becomes a set of its own, not a drop of the set before
            conn.execute(
                "UPDATE sets SET is_drop = 0 WHERE id = "
                "(SELECT MIN(id) FROM sets WHERE exercise_id = ? AND session_date = ? AND id > ?)",
                (exercise.id, row["session_date"], set_id),
            )
        remaining = conn.execute("SELECT COUNT(*) FROM sets WHERE exercise_id = ?", (exercise.id,)).fetchone()[0]
        if remaining == 0:
            conn.execute("DELETE FROM exercises WHERE id = ?", (exercise.id,))
    return exercise, remaining > 0


def sets_on(conn: sqlite3.Connection, user_id: int, day: date) -> List[Tuple[Exercise, List[SetRecord]]]:
    """Everything an account logged for one day: each exercise with its sets, in the order they were logged."""
    rows = conn.execute(
        "SELECT s.id, s.session_date, s.weight, s.reps, s.rest, s.is_drop, s.is_warmup, s.superset, "
        "e.id AS exercise_id, e.name, e.equipment "
        "FROM sets s JOIN exercises e ON e.id = s.exercise_id "
        "WHERE e.user_id = ? AND s.session_date = ? ORDER BY s.id",
        (user_id, day.isoformat()),
    ).fetchall()
    found: Dict[int, Tuple[Exercise, List[SetRecord]]] = {}
    for row in rows:
        exercise = Exercise(row["exercise_id"], row["name"], row["equipment"])
        found.setdefault(exercise.id, (exercise, []))[1].append(_to_set(row))
    return list(found.values())


def edit_workout(conn: sqlite3.Connection, user_id: int, day: date, edits: Iterable[SetEdit]) -> int:
    """Change or delete sets from one of an account's workouts, all at once. Returns how many it changed.

    Sets that aren't this account's, or aren't from that day, are left alone.
    An exercise left with no sets is removed, as when deleting a set.
    """
    changed = 0
    with conn:
        for edit in edits:
            row = conn.execute(
                "SELECT s.exercise_id, s.session_date, s.weight, s.reps, s.is_drop, s.is_warmup, e.key, e.name "
                "FROM sets s JOIN exercises e ON e.id = s.exercise_id "
                "WHERE s.id = ? AND e.user_id = ? AND s.session_date = ?",
                (edit.set_id, user_id, day.isoformat()),
            ).fetchone()
            if row is None:
                continue
            if edit.delete:
                conn.execute("DELETE FROM sets WHERE id = ?", (edit.set_id,))
                changed += 1
                continue
            exercise_id = row["exercise_id"]
            if name_key(edit.exercise) != row["key"]:
                exercise_id = _find_or_create_exercise(conn, user_id, edit.exercise, edit.equipment)[0].id
            elif edit.exercise != row["name"]:  # only its capitals changed
                conn.execute("UPDATE exercises SET name = ? WHERE id = ?", (edit.exercise, exercise_id))
                changed += 1
            warmup = row["is_warmup"] if edit.warmup is None else int(edit.warmup)
            new = (exercise_id, edit.day.isoformat(), edit.weight, edit.reps, int(edit.drop), warmup)
            old = ("exercise_id", "session_date", "weight", "reps", "is_drop", "is_warmup")
            if new != tuple(row[name] for name in old):
                conn.execute(
                    "UPDATE sets SET exercise_id = ?, session_date = ?, weight = ?, reps = ?, is_drop = ?, "
                    "is_warmup = ? WHERE id = ?",
                    (*new, edit.set_id),
                )
                conn.execute("DELETE FROM record_news WHERE set_id = ?", (edit.set_id,))  # it may not be one now
                changed += 1
        conn.execute(
            "DELETE FROM exercises WHERE user_id = ? "
            "AND NOT EXISTS (SELECT 1 FROM sets WHERE exercise_id = exercises.id)",
            (user_id,),
        )
    return changed


def has_data(conn: sqlite3.Connection, user_id: int) -> bool:
    return (
        conn.execute(
            "SELECT EXISTS (SELECT 1 FROM sets s JOIN exercises e ON e.id = s.exercise_id WHERE e.user_id = ?)",
            (user_id,),
        ).fetchone()[0]
        == 1
    )


def has_sample_data(conn: sqlite3.Connection, user_id: int) -> bool:
    return (
        conn.execute(
            "SELECT EXISTS (SELECT 1 FROM sets s JOIN exercises e ON e.id = s.exercise_id "
            "WHERE e.user_id = ? AND s.is_sample = 1)",
            (user_id,),
        ).fetchone()[0]
        == 1
    )


def remove_sample_data(conn: sqlite3.Connection, user_id: int) -> int:
    """Delete your sample sets, keeping anything you logged yourself. Returns how many went."""
    with conn:
        removed = conn.execute(
            "DELETE FROM sets WHERE is_sample = 1 AND exercise_id IN (SELECT id FROM exercises WHERE user_id = ?)",
            (user_id,),
        ).rowcount
        conn.execute(
            "DELETE FROM exercises WHERE user_id = ? AND id NOT IN (SELECT DISTINCT exercise_id FROM sets)", (user_id,)
        )
    return removed


# ---------- Bringing workouts over from other apps ----------


def keep_import(conn: sqlite3.Connection, user_id: int, rows: str, at: float) -> None:
    """Hold on to what a file had in it until they say to save it. Only the latest file is kept."""
    with conn:
        conn.execute("DELETE FROM imports WHERE at < ?", (at - 24 * 3600,))
        conn.execute("INSERT OR REPLACE INTO imports (user_id, rows, at) VALUES (?, ?, ?)", (user_id, rows, at))


def take_import(conn: sqlite3.Connection, user_id: int, since: float) -> Optional[str]:
    """What's waiting to be saved, which is then forgotten. None if there's nothing, or it's from before ``since``."""
    row = conn.execute("SELECT rows, at FROM imports WHERE user_id = ?", (user_id,)).fetchone()
    with conn:
        conn.execute("DELETE FROM imports WHERE user_id = ?", (user_id,))
    return row["rows"] if row and row["at"] >= since else None


def own_sets(conn: sqlite3.Connection, user_id: int) -> List[Tuple[str, str, float, int]]:
    """Exercise key, date, weight and reps of every set they logged, without the samples."""
    rows = conn.execute(
        "SELECT e.key, s.session_date, s.weight, s.reps FROM sets s JOIN exercises e ON e.id = s.exercise_id "
        "WHERE e.user_id = ? AND s.is_sample = 0",
        (user_id,),
    )
    return [tuple(row) for row in rows]


def import_sets(conn: sqlite3.Connection, user_id: int, rows: Iterable[Sequence]) -> int:
    """Save sets as [exercise, equipment, day, weight, reps, warm-up, drop, superset]. Returns how many.

    They're all marked as logged at midday, so a workout from another app doesn't seem to have a length.
    """
    ids: Dict[str, int] = {}
    supersets: Dict[Tuple[str, str], int] = {}
    count = 0
    with conn:
        for name, equipment, day, weight, reps, warmup, drop, superset in rows:
            key = name_key(name)
            if key not in ids:
                ids[key] = _find_or_create_exercise(conn, user_id, name, equipment)[0].id
            added = conn.execute(
                "INSERT INTO sets (exercise_id, session_date, weight, reps, is_warmup, is_drop, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (ids[key], day, weight, reps, int(warmup), int(drop and not warmup), f"{day} 12:00:00"),
            ).lastrowid
            if superset:
                first = supersets.setdefault((day, superset), added)
                conn.execute("UPDATE sets SET superset = ? WHERE id = ?", (first, added))
            count += 1
    return count


def export_rows(
    conn: sqlite3.Connection, user_id: int
) -> List[Tuple[str, str, date, float, int, bool, Optional[int], bool, Optional[int]]]:
    """Every set of an account, oldest first: exercise, equipment, date, weight, reps, drop, rest, warm-up, superset."""
    rows = conn.execute(
        "SELECT e.name, e.equipment, s.session_date, s.weight, s.reps, s.is_drop, s.rest, s.is_warmup, s.superset "
        "FROM sets s JOIN exercises e ON e.id = s.exercise_id WHERE e.user_id = ? "
        "ORDER BY s.session_date, s.id",
        (user_id,),
    ).fetchall()
    return [
        (
            row["name"],
            row["equipment"],
            date.fromisoformat(row["session_date"]),
            row["weight"],
            row["reps"],
            bool(row["is_drop"]),
            row["rest"],
            bool(row["is_warmup"]),
            row["superset"],
        )
        for row in rows
    ]


# ---------- Averages ----------

# A lift is matched across accounts by its name key and equipment, so dumbbell
# curls (per dumbbell) are never averaged with barbell curls (the whole bar).
LiftKey = Tuple[str, str]


def others_best_lifts(conn: sqlite3.Connection, viewer_id: int) -> Dict[LiftKey, Dict[int, float]]:
    """Everyone else's best estimated max for each lift, from sets they logged themselves.

    Only people who count in averages are included, and sample sets never are.
    The heaviest weight for each number of reps is enough to find the best
    estimate, so SQLite does most of the work.
    """
    rows = conn.execute(
        "SELECT e.user_id, e.key, e.equipment, s.reps, MAX(s.weight) AS weight FROM sets s "
        "JOIN exercises e ON e.id = s.exercise_id JOIN users u ON u.id = e.user_id "
        "WHERE s.is_sample = 0 AND s.is_drop = 0 AND s.is_warmup = 0 AND u.in_averages = 1 AND u.id <> ? "
        "GROUP BY e.user_id, e.key, e.equipment, s.reps",
        (viewer_id,),
    ).fetchall()
    best: Dict[LiftKey, Dict[int, float]] = {}
    for row in rows:
        people = best.setdefault((row["key"], row["equipment"]), {})
        value = estimated_1rm(row["weight"], row["reps"])
        if value > people.get(row["user_id"], 0.0):
            people[row["user_id"]] = value
    return best


def averages_people(conn: sqlite3.Connection, viewer_id: int) -> Dict[int, User]:
    """Everyone else who counts in averages, by id."""
    rows = conn.execute(f"SELECT {USER_COLUMNS} FROM users WHERE in_averages = 1 AND id <> ?", (viewer_id,)).fetchall()
    return {row["id"]: _to_user(row) for row in rows}
