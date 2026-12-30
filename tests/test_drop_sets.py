"""Drop sets: the same exercise straight away with less weight."""

import csv
import io
import sqlite3

import pytest

from gym_tracker import db

DAY = "2026-01-05"


def log(browser, weight="120", reps="6", sets="1", drops=(("100", "4"),), **more):
    data = {"exercise": "Bench press", "session_date": DAY, "weight": weight, "reps": reps, "sets": sets, **more}
    data.update(drop_weight=[w for w, _ in drops], drop_reps=[r for _, r in drops])
    return browser.post("/log", data=data)


@pytest.fixture()
def saved(app):
    def rows():
        conn = sqlite3.connect(app.config["DATABASE"])
        found = conn.execute("SELECT weight, reps, is_drop FROM sets ORDER BY id").fetchall()
        conn.close()
        return found

    return rows


def set_ids(app):
    conn = sqlite3.connect(app.config["DATABASE"])
    ids = [row[0] for row in conn.execute("SELECT id FROM sets ORDER BY id")]
    conn.close()
    return ids


def test_a_drop_goes_after_the_last_set(browser, saved):
    assert log(browser, sets="2").status_code == 303
    assert saved() == [(120, 6, 0), (120, 6, 0), (100, 4, 1)]


def test_several_drops_and_empty_rows(browser, saved):
    log(browser, drops=(("100", "4"), ("80", "6"), ("", "")))
    assert saved() == [(120, 6, 0), (100, 4, 1), (80, 6, 1)]


@pytest.mark.parametrize(
    "drops, message",
    [
        ((("120", "4"),), "lighter than the weight before it"),
        ((("100", "4"), ("100", "4")), "lighter than the weight before it"),
        ((("100", ""),), "Enter the number of reps"),
        ((("", "4"),), "Enter the weight in kg"),
    ],
)
def test_mistakes_save_nothing_and_keep_what_you_typed(browser, saved, drops, message):
    page = log(browser, drops=drops)
    assert message in page.text
    assert saved() == []
    assert "data-drops open" in page.text
    assert (
        f'name="drop_reps" type="number" inputmode="numeric" step="1" min="1" max="100" value="{drops[0][1]}"'
        in page.text
    )


def test_a_drop_never_sets_the_max_or_counts_as_a_set(browser):
    log(browser, weight="120", reps="1", drops=(("100", "20"),))  # the drop alone would estimate 166.7 kg
    page = browser.get("/exercises/1").text
    assert "166.7" not in page
    assert ">Drop</th>" in page and ">Set 1</th>" in page and ">Set 2</th>" not in page


def test_deleting_a_set_makes_its_drop_a_set(browser, app, saved):
    log(browser)
    log(browser)
    browser.post(f"/sets/{set_ids(app)[2]}/delete")
    assert saved() == [(120, 6, 0), (100, 4, 1), (100, 4, 0)]


def edit(browser, app, changes):
    ids = set_ids(app)
    data = {"session_date": DAY, "exercise-1": "Bench press"}
    for set_id, (weight, reps, drop, delete) in zip(ids, changes):
        data.update({f"weight-{set_id}": weight, f"reps-{set_id}": reps})
        data.update({f"drop-{set_id}": "1"} if drop else {})
        data.update({f"delete-{set_id}": "1"} if delete else {})
    return browser.post(f"/workouts/{DAY}/edit", data=data)


def test_a_logged_set_can_become_a_drop_and_back(browser, app, saved):
    log(browser, sets="2", drops=())
    edit(browser, app, [("120", "6", False, False), ("100", "4", True, False)])
    assert saved() == [(120, 6, 0), (100, 4, 1)]
    assert '<option value="drop" selected>' in browser.get(f"/workouts/{DAY}/edit").text
    edit(browser, app, [("120", "6", False, False), ("100", "4", False, False)])
    assert saved() == [(120, 6, 0), (100, 4, 0)]


def test_deleting_a_set_while_editing_frees_its_drop(browser, app, saved):
    log(browser, drops=(("100", "4"), ("80", "6")))
    edit(browser, app, [("120", "6", False, True), ("100", "4", True, False), ("80", "6", True, False)])
    assert saved() == [(100, 4, 0), (80, 6, 1)]


def test_a_planned_exercise_takes_a_drop(browser, app, saved, monkeypatch):
    import datetime

    weekday = app.config["TODAY"].weekday() if app.config.get("TODAY") else datetime.date.today().weekday()
    browser.post(f"/plan/{weekday}", data={"part": "chest", "exercise": "Bench press"})
    page = browser.get("/today").text
    assert "Drop set" in page
    form = {"day": weekday, "exercise": "Bench press", "weight": "120", "reps": "6", "sets": "3"}
    browser.post("/today", data={**form, "drop_weight": "100", "drop_reps": "4"})
    assert saved()[-2:] == [(120, 6, 0), (100, 4, 1)]
    page = browser.get("/today?lift=Bench+press").text
    assert "3 × 6 at 120 kg + drop" in page
    assert 'name="weight" type="number" inputmode="decimal" step="any" min="0.25" max="1000" value="120"' in page


def test_the_csv_marks_drops(browser):
    log(browser)
    rows = list(csv.DictReader(io.StringIO(browser.get("/export.csv").get_data().decode("utf-8-sig"))))
    assert [row["drop_set"] for row in rows] == ["", "yes"]


def test_a_version_10_database_gains_drops(tmp_path):
    path = tmp_path / "old.db"
    conn = db.connect(str(path))
    conn.execute("ALTER TABLE sets DROP COLUMN is_drop") if sqlite3.sqlite_version_info >= (3, 35) else pytest.skip()
    conn.execute("PRAGMA user_version = 10")
    conn.commit()
    conn.close()
    again = db.connect(str(path))
    assert "is_drop" in {row["name"] for row in again.execute("PRAGMA table_info(sets)")}
    again.close()


# --- rest times, from the timer ---


@pytest.mark.parametrize("sent, kept", [("125", 125), ("", None), ("9999", None), ("-5", None), ("soon", None)])
def test_rest_is_saved_with_the_first_set(browser, app, sent, kept):
    assert log(browser, sets="2", drops=(), rest=sent).status_code == 303
    conn = sqlite3.connect(app.config["DATABASE"])
    assert [row[0] for row in conn.execute("SELECT rest FROM sets ORDER BY id")] == [kept, None]
    conn.close()
    page = browser.get("/exercises/1").text
    assert ("2:05 rest before" in page) == ("Average rest" in page) == bool(kept)
