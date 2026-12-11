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


def add(conn, name="Back squat", day=date(2026, 12, 1), weight=100.0, reps=5, sets=1):
    return db.add_sets(conn, SetEntry(name, day, weight, reps, sets))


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
    assert rows[0] == ("Back squat", date(2026, 12, 1), 100.0, 5)
