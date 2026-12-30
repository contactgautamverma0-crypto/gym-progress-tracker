import sqlite3
import threading
from datetime import date

import pytest

from gym_tracker import db
from gym_tracker.forms import SetEntry

TODAY = date(2026, 12, 11)


@pytest.fixture
def conn(tmp_path):
    connection = db.connect(str(tmp_path / "nested" / "gym.db"))
    yield connection
    connection.close()


@pytest.fixture
def me(conn):
    return db.create_user(conn, "lifter", "hash", TODAY)[0]


def add(
    conn, user, name="Back squat", day=date(2026, 12, 1), weight=100.0, reps=5, sets=1, equipment=None, chosen=False
):
    return db.add_sets(conn, user.id, SetEntry(name, day, weight, reps, sets, equipment, chosen))


def test_connect_creates_the_folder_and_tables(tmp_path):
    path = tmp_path / "new" / "folder" / "gym.db"
    connection = db.connect(str(path))
    assert path.exists()
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"users", "exercises", "sets", "shares", "login_failures"} <= tables
    assert connection.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    connection.close()


def test_add_sets_saves_several_identical_sets(conn, me):
    result = add(conn, me, sets=3)
    assert result.count == 3
    assert len(db.sets_for_exercise(conn, me.id, result.exercise.id)) == 3


def test_names_match_whatever_the_capitals_and_spacing(conn, me):
    first = add(conn, me, name="Back squat")
    second = add(conn, me, name="  BACK   SQUAT ")
    assert first.exercise.id == second.exercise.id
    assert second.exercise.name == "Back squat"  # the first spelling is kept
    assert [e.name for e in db.list_exercises(conn, me.id)] == ["Back squat"]


def test_acronyms_keep_their_capitals(conn, me):
    assert add(conn, me, name="RDL").exercise.name == "RDL"


def test_records_are_reported_when_beating_every_earlier_set(conn, me):
    assert add(conn, me, weight=100).is_record is False  # first ever set
    assert add(conn, me, weight=100).is_record is False  # only matches
    assert add(conn, me, weight=95, reps=8).is_record is True  # 95 x 8 beats 100 x 5
    assert add(conn, me, name="Deadlift", weight=200).is_record is False


def test_the_database_refuses_impossible_values(conn, me):
    exercise = add(conn, me).exercise
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (?, ?, ?, ?)",
            (exercise.id, "2026-12-01", 0, 5),
        )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (?, ?, ?, ?)",
            (9999, "2026-12-01", 100, 5),
        )
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE users SET bodyweight = 12 WHERE id = ?", (me.id,))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE users SET height = 200 WHERE id = ?", (me.id,))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO shares (owner_id, viewer_id, created_on) VALUES (?, ?, '2026-12-11')", (me.id, me.id))


def test_delete_set_keeps_the_exercise_while_it_has_sets(conn, me):
    exercise = add(conn, me, sets=2).exercise
    first, second = db.sets_for_exercise(conn, me.id, exercise.id)
    assert db.delete_set(conn, me.id, first.id) == (exercise, True)
    assert db.delete_set(conn, me.id, second.id) == (exercise, False)
    assert db.get_exercise(conn, me.id, exercise.id) is None
    assert db.delete_set(conn, me.id, second.id) is None


def test_sample_data_can_be_removed_without_touching_your_own_sets(conn, me):
    db.bulk_insert(
        conn, me.id, [("Back squat", date(2026, 12, 1), 80.0, 5), ("Curl", date(2026, 12, 1), 12.0, 10)], sample=True
    )
    add(conn, me, name="Back squat", weight=90)
    assert db.has_sample_data(conn, me.id)
    assert db.remove_sample_data(conn, me.id) == 2
    assert not db.has_sample_data(conn, me.id)
    assert [e.name for e in db.list_exercises(conn, me.id)] == ["Back squat"]
    assert len(db.sets_for_exercise(conn, me.id, db.list_exercises(conn, me.id)[0].id)) == 1


def test_has_data(conn, me):
    assert not db.has_data(conn, me.id)
    add(conn, me)
    assert db.has_data(conn, me.id)


def test_sets_by_exercise_and_export_rows_are_in_date_order(conn, me):
    add(conn, me, name="Deadlift", day=date(2026, 12, 3), weight=140)
    add(conn, me, name="Back squat", day=date(2026, 12, 1), weight=100)
    grouped = db.sets_by_exercise(conn, me.id)
    assert sorted(len(sets) for sets in grouped.values()) == [1, 1]
    rows = db.export_rows(conn, me.id)
    assert [row[0] for row in rows] == ["Back squat", "Deadlift"]
    assert rows[0] == ("Back squat", "barbell", date(2026, 12, 1), 100.0, 5, False, None, False, None)


def test_new_exercises_take_the_equipment_from_the_form(conn, me):
    assert add(conn, me, name="Dumbbell row", equipment="dumbbell").exercise.equipment == "dumbbell"
    assert add(conn, me, name="Lat pulldown", equipment="other").exercise.equipment == "other"
    assert add(conn, me, name="Front squat").exercise.equipment == "barbell"


def test_equipment_only_changes_when_you_choose_it(conn, me):
    add(conn, me, name="Curl", equipment="dumbbell")
    unchanged = add(conn, me, name="Curl", equipment="barbell", chosen=False)
    assert unchanged.exercise.equipment == "dumbbell" and not unchanged.equipment_changed
    changed = add(conn, me, name="Curl", equipment="barbell", chosen=True)
    assert changed.exercise.equipment == "barbell" and changed.equipment_changed
    same = add(conn, me, name="Curl", equipment="barbell", chosen=True)
    assert not same.equipment_changed


def test_set_equipment(conn, me):
    exercise = add(conn, me).exercise
    assert db.set_equipment(conn, me.id, exercise.id, "dumbbell").equipment == "dumbbell"
    assert db.set_equipment(conn, me.id, 999, "dumbbell") is None
    with pytest.raises(ValueError):
        db.set_equipment(conn, me.id, exercise.id, "kettlebell")


def test_the_database_refuses_unknown_equipment(conn, me):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO exercises (user_id, key, name, equipment) VALUES (?, 'x', 'X', 'trampoline')", (me.id,)
        )


def test_bulk_insert_sets_equipment_by_name(conn, me):
    rows = [("Dumbbell row", date(2026, 12, 1), 30.0, 10), ("Deadlift", date(2026, 12, 1), 140.0, 5)]
    db.bulk_insert(conn, me.id, rows, equipment={"Dumbbell row": "dumbbell"})
    assert {e.name: e.equipment for e in db.list_exercises(conn, me.id)} == {
        "Deadlift": "barbell",
        "Dumbbell row": "dumbbell",
    }


# --- accounts ---


def test_usernames_are_unique_whatever_their_capitals(conn, me):
    with pytest.raises(db.UsernameTaken):
        db.create_user(conn, "LIFTER", "hash", TODAY)
    assert db.find_user(conn, "Lifter") == me
    assert db.find_user(conn, " lifter ") == me
    assert db.find_user(conn, "nobody") is None


def test_the_password_hash_is_kept_out_of_the_user(conn, me):
    assert "hash" not in repr(me)
    assert db.password_hash(conn, me.id) == "hash"


def test_changing_the_password_changes_the_session_key(conn, me):
    changed = db.set_password(conn, me.id, "new hash")
    assert db.password_hash(conn, me.id) == "new hash"
    assert changed.session_key != me.session_key
    kept = db.set_password(conn, me.id, "newer hash", sign_out_others=False)
    assert kept.session_key == changed.session_key


def test_profile(conn, me):
    assert (me.bodyweight, me.height, me.in_averages) == (None, None, True)
    updated = db.update_profile(conn, me.id, 80.5, 69, False)
    assert (updated.bodyweight, updated.height, updated.in_averages) == (80.5, 69, False)


def test_every_account_has_its_own_lifts(conn, me):
    other = db.create_user(conn, "friend", "hash", TODAY)[0]
    mine = add(conn, me, weight=100).exercise
    theirs = add(conn, other, weight=140).exercise
    assert mine.id != theirs.id  # same name, different accounts
    assert db.get_exercise(conn, other.id, mine.id) is None
    assert db.sets_for_exercise(conn, other.id, mine.id) == []
    assert db.delete_set(conn, other.id, db.sets_for_exercise(conn, me.id, mine.id)[0].id) is None
    assert db.set_equipment(conn, other.id, mine.id, "dumbbell") is None
    assert db.get_exercise(conn, me.id, mine.id).equipment == "barbell"
    assert [row[3] for row in db.export_rows(conn, me.id)] == [100.0]
    assert list(db.sets_by_exercise(conn, other.id)) == [theirs.id]
    db.bulk_insert(conn, other.id, [("Curl", TODAY, 10.0, 10)], sample=True)
    assert db.has_sample_data(conn, other.id) and not db.has_sample_data(conn, me.id)
    assert db.remove_sample_data(conn, me.id) == 0
    assert db.has_sample_data(conn, other.id)


def test_sample_sets_can_be_left_out(conn, me):
    db.bulk_insert(conn, me.id, [("Curl", TODAY, 10.0, 10)], sample=True)
    exercise = db.list_exercises(conn, me.id)[0]
    assert db.sets_by_exercise(conn, me.id, include_sample=False) == {}
    assert db.sets_for_exercise(conn, me.id, exercise.id, include_sample=False) == []


def test_deleting_an_account_deletes_its_workouts_and_shares(conn, me):
    other = db.create_user(conn, "friend", "hash", TODAY)[0]
    add(conn, me, sets=3)
    add(conn, other)
    db.share(conn, me.id, other.id, TODAY)
    db.share(conn, other.id, me.id, TODAY)
    assert db.delete_user(conn, me.id)
    assert db.get_user(conn, me.id) is None
    assert conn.execute("SELECT COUNT(*) FROM sets").fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM shares").fetchone()[0] == 0
    assert db.delete_user(conn, me.id) is False


def test_account_summary(conn, me):
    assert db.account_summary(conn, me.id) == (0, 0, 0)
    add(conn, me, sets=3)
    add(conn, me, name="Deadlift", day=date(2026, 12, 3))
    assert db.account_summary(conn, me.id) == (2, 2, 4)


def test_login_failures_are_counted_per_username_and_forgotten(conn):
    db.record_login_failure(conn, "sam", 100.0, forget_before=0)
    db.record_login_failure(conn, "sam", 200.0, forget_before=0)
    db.record_login_failure(conn, "alex", 250.0, forget_before=0)
    assert db.login_failures(conn, "sam", since=0) == [100.0, 200.0]
    assert db.login_failures(conn, "sam", since=150) == [200.0]
    db.record_login_failure(conn, "sam", 1000.0, forget_before=150)  # drops the one at 100
    assert db.login_failures(conn, "sam", since=0) == [200.0, 1000.0]
    db.clear_login_failures(conn, "sam")
    assert db.login_failures(conn, "sam", since=0) == []
    assert db.login_failures(conn, "alex", since=0) == [250.0]


# --- sharing ---


def test_sharing_goes_one_way(conn, me):
    other = db.create_user(conn, "friend", "hash", TODAY)[0]
    assert db.share(conn, me.id, other.id, TODAY) is True
    assert db.share(conn, me.id, other.id, TODAY) is False  # already shared
    assert db.shared_since(conn, me.id, other.id) == TODAY
    assert db.shared_since(conn, other.id, me.id) is None
    assert [s.user.username for s in db.people_i_share_with(conn, me.id)] == ["friend"]
    assert [s.user.username for s in db.people_sharing_with_me(conn, other.id)] == ["lifter"]
    assert db.people_sharing_with_me(conn, me.id) == []
    assert db.unshare(conn, me.id, other.id) is True
    assert db.unshare(conn, me.id, other.id) is False


def test_demo_people_share_with_real_accounts(conn, me):
    demo = db.create_user(conn, "demo-x", db.NO_PASSWORD, TODAY, is_demo=True)[0]
    assert db.has_real_users(conn)
    assert db.real_user_ids(conn) == [me.id]
    assert db.share_demo_people(conn, me.id, TODAY) == 1
    assert db.share_demo_people(conn, me.id, TODAY) == 0
    assert db.shared_since(conn, demo.id, me.id) == TODAY
    assert db.usernames(conn) == ["lifter"]
    assert db.usernames(conn, include_demo=True) == ["demo-x", "lifter"]
    assert db.count_demo_people(conn) == 1
    assert db.delete_demo_people(conn) == 1
    assert db.get_user(conn, me.id) is not None


# --- averages ---


def test_others_best_lifts_skip_you_sample_sets_and_people_who_opt_out(conn, me):
    friend = db.create_user(conn, "friend", "hash", TODAY)[0]
    shy = db.create_user(conn, "shy", "hash", TODAY)[0]
    add(conn, me, weight=200)
    add(conn, friend, weight=100, reps=5)
    add(conn, friend, name="back squat", weight=110, reps=1, day=date(2026, 12, 2))
    add(conn, friend, name="Curl", weight=20, reps=10, equipment="dumbbell")
    db.bulk_insert(conn, friend.id, [("Back squat", TODAY, 300.0, 5)], sample=True)
    add(conn, shy, weight=150)
    db.update_profile(conn, shy.id, None, None, False)

    best = db.others_best_lifts(conn, me.id)
    assert best[("back squat", "barbell")] == {friend.id: pytest.approx(100 * (1 + 5 / 30))}
    assert best[("curl", "dumbbell")] == {friend.id: pytest.approx(20 * (1 + 10 / 30))}
    assert set(db.averages_people(conn, me.id)) == {friend.id}


# --- older databases ---

V1_SCHEMA = """
    CREATE TABLE exercises (id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, name TEXT NOT NULL);
"""
V2_SCHEMA = """
    CREATE TABLE exercises (
        id INTEGER PRIMARY KEY,
        key TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        equipment TEXT NOT NULL DEFAULT 'barbell' CHECK (equipment IN ('barbell', 'dumbbell', 'other'))
    );
"""
OLD_SETS = """
    CREATE TABLE sets (
        id INTEGER PRIMARY KEY,
        exercise_id INTEGER NOT NULL REFERENCES exercises (id) ON DELETE CASCADE,
        session_date TEXT NOT NULL,
        weight REAL NOT NULL CHECK (weight > 0),
        reps INTEGER NOT NULL CHECK (reps > 0),
        is_sample INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE INDEX idx_sets_exercise_day ON sets (exercise_id, session_date);
    INSERT INTO exercises (key, name) VALUES ('deadlift', 'Deadlift');
    INSERT INTO exercises (key, name) VALUES ('curl', 'Curl');
    INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (1, '2026-11-01', 140, 5);
    INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (2, '2026-11-02', 15, 10);
"""


def make_old_database(path, version):
    old = sqlite3.connect(path)
    old.executescript((V1_SCHEMA if version == 1 else V2_SCHEMA) + OLD_SETS + f"PRAGMA user_version = {version};")
    if version == 2:
        old.execute("UPDATE exercises SET equipment = 'dumbbell' WHERE key = 'curl'")
        old.commit()
    old.close()


@pytest.mark.parametrize("version", [1, 2])
def test_older_databases_are_upgraded_and_the_first_account_gets_their_lifts(tmp_path, version):
    path = str(tmp_path / "old.db")
    make_old_database(path, version)

    upgraded = db.connect(path)
    assert upgraded.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    assert upgraded.execute("PRAGMA foreign_key_check").fetchall() == []
    assert upgraded.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert db.has_unclaimed_lifts(upgraded)

    # Demo lifters don't take them, the first real account does.
    db.create_user(upgraded, "demo-x", db.NO_PASSWORD, TODAY, is_demo=True)
    first, claimed = db.create_user(upgraded, "Gautam", "hash", TODAY)
    assert claimed == 2
    curl = "barbell" if version == 1 else "dumbbell"
    assert db.list_exercises(upgraded, first.id) == [
        db.Exercise(2, "Curl", curl),
        db.Exercise(1, "Deadlift", "barbell"),
    ]
    assert len(db.sets_for_exercise(upgraded, first.id, 1)) == 1
    assert not db.has_unclaimed_lifts(upgraded)

    second, claimed = db.create_user(upgraded, "sam", "hash", TODAY)
    assert claimed == 0 and db.list_exercises(upgraded, second.id) == []
    # The rebuilt table still enforces its links.
    with pytest.raises(sqlite3.IntegrityError):
        upgraded.execute("INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (99, '2026-01-01', 1, 1)")
    upgraded.close()
    db.connect(path).close()  # opening again is harmless


def test_two_connections_upgrading_at_once_do_it_once(tmp_path):
    path = str(tmp_path / "old.db")
    make_old_database(path, 2)
    errors = []

    def open_it():
        try:
            db.connect(path).close()
        except Exception as error:  # pragma: no cover - only on failure
            errors.append(error)

    threads = [threading.Thread(target=open_it) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    check = db.connect(path)
    assert check.execute("SELECT COUNT(*) FROM exercises").fetchone()[0] == 2
    assert check.execute("SELECT COUNT(*) FROM sets").fetchone()[0] == 2
    check.close()


# The tables as version 3 made them, before Google sign-in.
V3_SCHEMA = """
    CREATE TABLE users (
        id INTEGER PRIMARY KEY,
        username TEXT NOT NULL,
        username_key TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        session_key TEXT NOT NULL,
        created_on TEXT NOT NULL,
        bodyweight REAL CHECK (bodyweight IS NULL OR bodyweight BETWEEN 30 AND 300),
        height INTEGER CHECK (height IS NULL OR height BETWEEN 48 AND 95),
        in_averages INTEGER NOT NULL DEFAULT 1 CHECK (in_averages IN (0, 1)),
        is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1))
    );
    CREATE TABLE exercises (
        id INTEGER PRIMARY KEY,
        user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
        key TEXT NOT NULL,
        name TEXT NOT NULL,
        equipment TEXT NOT NULL DEFAULT 'barbell' CHECK (equipment IN ('barbell', 'dumbbell', 'other')),
        UNIQUE (user_id, key)
    );
    CREATE TABLE sets (
        id INTEGER PRIMARY KEY,
        exercise_id INTEGER NOT NULL REFERENCES exercises (id) ON DELETE CASCADE,
        session_date TEXT NOT NULL,
        weight REAL NOT NULL CHECK (weight > 0),
        reps INTEGER NOT NULL CHECK (reps > 0),
        is_sample INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
    );
    CREATE TABLE shares (
        owner_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        viewer_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
        created_on TEXT NOT NULL,
        PRIMARY KEY (owner_id, viewer_id),
        CHECK (owner_id <> viewer_id)
    );
    CREATE TABLE login_failures (id INTEGER PRIMARY KEY, username_key TEXT NOT NULL, failed_at REAL NOT NULL);
    INSERT INTO users (username, username_key, password_hash, session_key, created_on, bodyweight)
        VALUES ('Gautam', 'gautam', 'pbkdf2:sha256:1000$salt$hash', 'key-1', '2026-12-10', 80);
    INSERT INTO users (username, username_key, password_hash, session_key, created_on, is_demo)
        VALUES ('demo-x', 'demo-x', '!', 'key-2', '2026-12-10', 1);
    INSERT INTO exercises (user_id, key, name) VALUES (1, 'deadlift', 'Deadlift');
    INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (1, '2026-11-01', 140, 5);
    INSERT INTO shares (owner_id, viewer_id, created_on) VALUES (2, 1, '2026-12-10');
    PRAGMA user_version = 3;
"""


def test_version_3_databases_get_google_sign_in_and_keep_everything(tmp_path):
    path = str(tmp_path / "v3.db")
    old = sqlite3.connect(path)
    old.executescript(V3_SCHEMA)
    old.close()

    upgraded = db.connect(path)
    assert upgraded.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    assert upgraded.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    gautam = db.find_user(upgraded, "gautam")
    assert (gautam.username, gautam.bodyweight, gautam.session_key, gautam.email) == ("Gautam", 80, "key-1", None)
    assert db.password_hash(upgraded, gautam.id) == "pbkdf2:sha256:1000$salt$hash"
    assert len(db.sets_for_exercise(upgraded, gautam.id, 1)) == 1
    assert len(db.people_sharing_with_me(upgraded, gautam.id)) == 1
    assert db.has_password_accounts(upgraded)
    assert gautam.picture is None and not gautam.seen_tour  # version 7's columns
    assert gautam.age(TODAY) is None and gautam.goal is None  # version 8's
    assert db.plan_week(upgraded, gautam.id) == {} and db.cardio_days(upgraded, gautam.id) == []  # version 10's
    db.set_picture(upgraded, gautam.id, b"jpeg")
    assert db.picture(upgraded, gautam.id) == b"jpeg" and db.get_user(upgraded, gautam.id).picture

    linked = db.link_google(upgraded, gautam.id, "g-1", "gautam@example.com")
    assert linked.email == "gautam@example.com" and linked.session_key != "key-1"
    assert not db.has_password_accounts(upgraded)
    with pytest.raises(db.GoogleAccountTaken):
        db.create_user(upgraded, "copycat", db.NO_PASSWORD, TODAY, google_sub="g-1")
    upgraded.close()
    db.connect(path).close()  # opening again is harmless


def test_google_accounts(conn, me):
    user, _ = db.create_user(conn, "sam", db.NO_PASSWORD, TODAY, google_sub="g-sam", email="sam@example.com")
    assert user.email == "sam@example.com"
    assert db.find_google_user(conn, "g-sam") == user
    assert db.find_google_user(conn, "g-nobody") is None
    db.update_email(conn, user.id, "sam.new@example.com")
    assert db.get_user(conn, user.id).email == "sam.new@example.com"
    with pytest.raises(db.GoogleAccountTaken):
        db.create_user(conn, "sam2", db.NO_PASSWORD, TODAY, google_sub="g-sam")
    # Accounts without Google sign-in don't clash with each other.
    db.create_user(conn, "local1", db.NO_PASSWORD, TODAY)
    db.create_user(conn, "local2", db.NO_PASSWORD, TODAY)


def test_has_password_accounts(conn):
    assert not db.has_password_accounts(conn)
    db.create_user(conn, "demo-x", db.NO_PASSWORD, TODAY, is_demo=True)
    db.create_user(conn, "google", db.NO_PASSWORD, TODAY, google_sub="g-1")
    db.create_user(conn, "local", db.NO_PASSWORD, TODAY)
    assert not db.has_password_accounts(conn)
    user, _ = db.create_user(conn, "old", "pbkdf2:sha256:1000$x$y", TODAY)
    assert db.has_password_accounts(conn)
    db.link_google(conn, user.id, "g-2", "old@example.com")
    assert not db.has_password_accounts(conn)
    assert db.password_hash(conn, user.id) == db.NO_PASSWORD


def test_demo_lifters_cant_be_linked(conn):
    demo, _ = db.create_user(conn, "demo-x", db.NO_PASSWORD, TODAY, is_demo=True)
    db.link_google(conn, demo.id, "g-1", "x@example.com")
    assert db.find_google_user(conn, "g-1") is None


def test_rename_user(conn, me):
    db.create_user(conn, "taken", "hash", TODAY)
    renamed = db.rename_user(conn, me.id, "New.Name")
    assert renamed.username == "New.Name" and db.find_user(conn, "new.name") == renamed
    assert db.find_user(conn, "lifter") is None
    with pytest.raises(db.UsernameTaken):
        db.rename_user(conn, me.id, "TAKEN")


def test_new_session_key(conn, me):
    assert db.new_session_key(conn, me.id).session_key != me.session_key
