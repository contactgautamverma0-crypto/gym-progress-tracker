import sqlite3
from datetime import date

import pytest

from gym_tracker import db
from gym_tracker.forms import SetEntry


@pytest.fixture
def conn(tmp_path):
    connection = db.connect(str(tmp_path / "nested" / "gym.db"))
    yield connection
    connection.close()


def add(conn, name="Back squat", day=date(2026, 12, 1), weight=100.0, reps=5, sets=1, equipment=None, chosen=False):
    return db.add_sets(conn, SetEntry(name, day, weight, reps, sets, equipment, chosen))


def test_connect_creates_the_folder_and_tables(tmp_path):
    path = tmp_path / "new" / "folder" / "gym.db"
    connection = db.connect(str(path))
    assert path.exists()
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"exercises", "sets"} <= tables
    assert connection.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    connection.close()


def test_add_sets_saves_several_identical_sets(conn):
    result = add(conn, sets=3)
    assert result.count == 3
    assert len(db.sets_for_exercise(conn, result.exercise.id)) == 3


def test_names_match_whatever_the_capitals_and_spacing(conn):
    first = add(conn, name="Back squat")
    second = add(conn, name="  BACK   SQUAT ")
    assert first.exercise.id == second.exercise.id
    assert second.exercise.name == "Back squat"  # the first spelling is kept
    assert [e.name for e in db.list_exercises(conn)] == ["Back squat"]


def test_acronyms_keep_their_capitals(conn):
    assert add(conn, name="RDL").exercise.name == "RDL"


def test_records_are_reported_when_beating_every_earlier_set(conn):
    assert add(conn, weight=100).is_record is False  # first ever set
    assert add(conn, weight=100).is_record is False  # only matches
    assert add(conn, weight=95, reps=8).is_record is True  # 95 x 8 beats 100 x 5
    assert add(conn, name="Deadlift", weight=200).is_record is False


def test_the_database_refuses_impossible_values(conn):
    exercise = add(conn).exercise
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


def test_delete_set_keeps_the_exercise_while_it_has_sets(conn):
    exercise = add(conn, sets=2).exercise
    first, second = db.sets_for_exercise(conn, exercise.id)
    assert db.delete_set(conn, first.id) == (exercise, True)
    assert db.delete_set(conn, second.id) == (exercise, False)
    assert db.get_exercise(conn, exercise.id) is None
    assert db.delete_set(conn, second.id) is None


def test_sample_data_can_be_removed_without_touching_your_own_sets(conn):
    db.bulk_insert(
        conn, [("Back squat", date(2026, 12, 1), 80.0, 5), ("Curl", date(2026, 12, 1), 12.0, 10)], sample=True
    )
    add(conn, name="Back squat", weight=90)
    assert db.has_sample_data(conn)
    assert db.remove_sample_data(conn) == 2
    assert not db.has_sample_data(conn)
    assert [e.name for e in db.list_exercises(conn)] == ["Back squat"]
    assert len(db.sets_for_exercise(conn, db.list_exercises(conn)[0].id)) == 1


def test_has_data(conn):
    assert not db.has_data(conn)
    add(conn)
    assert db.has_data(conn)


def test_sets_by_exercise_and_export_rows_are_in_date_order(conn):
    add(conn, name="Deadlift", day=date(2026, 12, 3), weight=140)
    add(conn, name="Back squat", day=date(2026, 12, 1), weight=100)
    grouped = db.sets_by_exercise(conn)
    assert sorted(len(sets) for sets in grouped.values()) == [1, 1]
    rows = db.export_rows(conn)
    assert [row[0] for row in rows] == ["Back squat", "Deadlift"]
    assert rows[0] == ("Back squat", "barbell", date(2026, 12, 1), 100.0, 5)


def test_new_exercises_take_the_equipment_from_the_form(conn):
    assert add(conn, name="Dumbbell row", equipment="dumbbell").exercise.equipment == "dumbbell"
    assert add(conn, name="Lat pulldown", equipment="other").exercise.equipment == "other"
    assert add(conn, name="Front squat").exercise.equipment == "barbell"


def test_equipment_only_changes_when_you_choose_it(conn):
    add(conn, name="Curl", equipment="dumbbell")
    unchanged = add(conn, name="Curl", equipment="barbell", chosen=False)
    assert unchanged.exercise.equipment == "dumbbell" and not unchanged.equipment_changed
    changed = add(conn, name="Curl", equipment="barbell", chosen=True)
    assert changed.exercise.equipment == "barbell" and changed.equipment_changed
    same = add(conn, name="Curl", equipment="barbell", chosen=True)
    assert not same.equipment_changed


def test_set_equipment(conn):
    exercise = add(conn).exercise
    assert db.set_equipment(conn, exercise.id, "dumbbell").equipment == "dumbbell"
    assert db.set_equipment(conn, 999, "dumbbell") is None
    with pytest.raises(ValueError):
        db.set_equipment(conn, exercise.id, "kettlebell")


def test_the_database_refuses_unknown_equipment(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO exercises (key, name, equipment) VALUES ('x', 'X', 'trampoline')")


def test_bulk_insert_sets_equipment_by_name(conn):
    rows = [("Dumbbell row", date(2026, 12, 1), 30.0, 10), ("Deadlift", date(2026, 12, 1), 140.0, 5)]
    db.bulk_insert(conn, rows, equipment={"Dumbbell row": "dumbbell"})
    assert {e.name: e.equipment for e in db.list_exercises(conn)} == {"Deadlift": "barbell", "Dumbbell row": "dumbbell"}


def test_version_1_databases_are_upgraded_and_keep_their_sets(tmp_path):
    path = str(tmp_path / "old.db")
    old = sqlite3.connect(path)
    old.executescript(
        """
        CREATE TABLE exercises (id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, name TEXT NOT NULL);
        CREATE TABLE sets (
            id INTEGER PRIMARY KEY,
            exercise_id INTEGER NOT NULL REFERENCES exercises (id) ON DELETE CASCADE,
            session_date TEXT NOT NULL,
            weight REAL NOT NULL CHECK (weight > 0),
            reps INTEGER NOT NULL CHECK (reps > 0),
            is_sample INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        INSERT INTO exercises (key, name) VALUES ('deadlift', 'Deadlift');
        INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (1, '2026-11-01', 140, 5);
        PRAGMA user_version = 1;
        """
    )
    old.close()

    upgraded = db.connect(path)
    assert upgraded.execute("PRAGMA user_version").fetchone()[0] == db.SCHEMA_VERSION
    assert db.list_exercises(upgraded) == [db.Exercise(1, "Deadlift", "barbell")]
    assert len(db.sets_for_exercise(upgraded, 1)) == 1
    upgraded.close()
    db.connect(path).close()  # opening again is harmless
