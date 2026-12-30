"""Warm-up sets, which never count, and supersets."""

import pytest

from gym_tracker import db

DAY = "2026-12-01"


@pytest.fixture
def rows(app):
    def read():
        conn = db.connect(app.config["DATABASE"])
        found = conn.execute(
            "SELECT e.name, s.weight, s.reps, s.is_warmup, s.superset, s.id FROM sets s "
            "JOIN exercises e ON e.id = s.exercise_id ORDER BY s.id"
        ).fetchall()
        conn.close()
        return [tuple(row) for row in found]

    return read


def exercise_page(browser, number=1):
    return " ".join(browser.get(f"/exercises/{number}").text.split())


def test_a_warmup_is_kept_but_never_counts(browser, make_browser, rows):
    browser.log(weight="100", reps="5")
    said = browser.log(weight="140", reps="5", sets="2", warmup="1").text  # heavy, to show it's ignored
    assert "Logged 2 warm-up sets of Back squat." in said and "New record" not in said.split("Logged 2")[1][:300]
    page = exercise_page(browser)
    assert page.count(">Warm-up</th>") == 2 and ">Set 1</th>" in page and ">Set 2</th>" not in page
    assert "<dt>Heaviest</dt><dd>100 kg</dd>" in page and "<dt>Volume</dt><dd>500 kg</dd>" in page
    assert "116.7 kg" in page and "163.3" not in page
    # A lift that beats the working sets is still a record, whatever was warmed up with
    assert "New record on Back squat" in browser.log(weight="105", reps="5").text


def test_warmups_stay_out_of_averages(app, browser, make_browser):
    browser.log(weight="100", reps="5")
    browser.log(weight="200", reps="5", warmup="1")
    conn = db.connect(app.config["DATABASE"])
    best = db.others_best_lifts(conn, 999)
    assert round(best[("back squat", "barbell")][1]) == 117


def test_only_warming_up_still_shows_something(browser):
    page = browser.log(weight="60", reps="5", warmup="1").text
    assert "Warm-up" in page and browser.get("/").status_code == 200


def test_changing_what_a_set_was(browser, rows):
    browser.log(weight="100", reps="5", sets="3")
    ids = [row[5] for row in rows()]

    def save(*kinds):
        form = {"session_date": DAY, "exercise-1": "Back squat"}
        for at, kind in zip(ids, kinds):
            form.update({f"weight-{at}": "100", f"reps-{at}": "5", f"kind-{at}": kind})
        return browser.post(f"/workouts/{DAY}/edit", form, follow_redirects=True).text

    assert "Workout updated" in save("warmup", "set", "drop")
    assert [row[3] for row in rows()] == [1, 0, 0]
    page = browser.get(f"/workouts/{DAY}/edit").text
    assert page.count('<option value="warmup" selected>') == 1 and page.count('<option value="drop" selected>') == 1
    save("set", "set", "set")
    assert [row[3] for row in rows()] == [0, 0, 0]


def test_the_iphone_app_keeps_warmups_it_doesnt_know_about(phone, rows):
    phone.send(
        "POST", "/sets", {"id": "a" * 10, "exercise": "Back squat", "weight": 60, "reps": 5, "day": DAY, "warmup": True}
    )
    sets = phone.get(f"/workouts/{DAY}")["exercises"][0]["sets"]
    assert sets[0]["warmup"] is True
    body = {
        "day": DAY,
        "exercises": [{"id": 1, "name": "Back squat", "sets": [{"id": sets[0]["id"], "weight": 62.5, "reps": 5}]}],
    }
    assert phone.send("PUT", f"/workouts/{DAY}", body).status_code == 200
    assert rows()[0][1:4] == (62.5, 5, 1)


def test_a_superset_logs_both_exercises(browser, rows):
    said = browser.log(
        exercise="Barbell curl",
        weight="30",
        reps="10",
        sets="3",
        partner_exercise="Triceps pushdown",
        partner_weight="25",
        partner_reps="12",
    ).text
    assert "Logged 3 sets of Barbell curl. Superset with Triceps pushdown." in said
    found = rows()
    assert [row[:3] for row in found] == [("Barbell curl", 30, 10)] * 3 + [("Triceps pushdown", 25, 12)] * 3
    assert len({row[4] for row in found}) == 1 and found[0][4] == found[0][5]
    assert "Superset with Triceps pushdown" in exercise_page(browser, 1)
    assert "Superset with Barbell curl" in exercise_page(browser, 2)
    browser.log(exercise="Barbell curl", weight="30", session_date="2026-12-05")
    assert exercise_page(browser, 1).count("Superset with") == 1  # only on the day it was one
    csv = browser.get("/export.csv").text
    assert csv.splitlines()[0].endswith("warmup,superset") and csv.splitlines()[1].endswith(",,1")


def test_a_record_in_the_other_half_is_said_too(browser):
    browser.log(exercise="Barbell curl", weight="30")
    page = browser.log(
        exercise="Triceps pushdown", weight="25", partner_exercise="Barbell curl", partner_weight="40", partner_reps="5"
    ).text
    assert "That&#39;s a new record too" in page


@pytest.mark.parametrize(
    "partner, wrong",
    [
        ({"partner_weight": "20", "partner_reps": "10"}, "Enter the other exercise."),
        ({"partner_exercise": "Dips", "partner_reps": "10"}, "Enter the weight in kg."),
        ({"partner_exercise": "Dips", "partner_weight": "20"}, "Enter the number of reps."),
        ({"partner_exercise": "back  SQUAT", "partner_weight": "20", "partner_reps": "5"}, "two different exercises"),
        ({"partner_exercise": "x" * 61, "partner_weight": "20", "partner_reps": "5"}, "60 characters"),
    ],
)
def test_half_a_superset_saves_nothing(browser, rows, partner, wrong):
    page = browser.log(**partner).text
    assert wrong in page and "Nothing was saved" in page and rows() == []
    assert "data-partner open" in page


def test_no_superset_unless_you_ask(browser, rows):
    browser.log(partner_exercise=" ", partner_weight="", partner_reps="")
    assert rows()[0][4] is None and "Superset with" not in exercise_page(browser)


def test_an_older_database_gets_the_new_columns(tmp_path):
    path = str(tmp_path / "old.db")
    conn = db.connect(path)
    conn.execute("ALTER TABLE sets DROP COLUMN is_warmup")
    conn.execute("ALTER TABLE sets DROP COLUMN superset")
    conn.execute("PRAGMA user_version = 15")
    conn.commit()
    conn.close()
    conn = db.connect(path)
    assert {"is_warmup", "superset"} <= {row["name"] for row in conn.execute("PRAGMA table_info(sets)")}
