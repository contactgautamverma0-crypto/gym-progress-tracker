"""Bringing workouts over from other apps."""

import io
from datetime import date

import pytest
from conftest import TODAY

from gym_tracker import db, importer

STRONG = """Date,Workout Name,Duration,Exercise Name,Set Order,Weight,Reps,Distance,Seconds,Notes,Workout Notes,RPE
2026-11-02 18:01:22,"Push",1h,"Bench Press (Barbell)",W,40,10,0,0,"","",
2026-11-02 18:01:22,"Push",1h,"Bench Press (Barbell)",1,80,8,0,0,"","",8
2026-11-02 18:01:22,"Push",1h,"Bench Press (Barbell)",Rest Timer,0,0,0,120,"","",
2026-11-02 18:01:22,"Push",1h,"Bench Press (Barbell)",D,60,9,0,0,"","",
2026-11-02 18:01:22,"Push",1h,"Triceps Dip (Weighted)",1,10,8,0,0,"","",
2026-11-04 18:01:22,"Pull",1h,"Pull Up",1,0,9,0,0,"","",
2026-11-04 18:01:22,"Pull",1h,"Running",1,0,0,5,1800,"","",
2026-11-04 18:01:22,"Pull",1h,"My Odd Machine",1,35,12,0,0,"","",
"""
HEVY = (
    '"title","start_time","end_time","description","exercise_title","superset_id","exercise_notes","set_index",'
    '"set_type","weight_lbs","reps","distance_miles","duration_seconds","rpe"\n'
    '"Arms","2 Nov 2026, 18:01","2 Nov 2026, 19:01","","Bicep Curl (Dumbbell)","0","","0","warmup",22.05,12,,,\n'
    '"Arms","2 Nov 2026, 18:01","2 Nov 2026, 19:01","","Bicep Curl (Dumbbell)","0","","1","normal",44.09,10,,,\n'
    '"Arms","2 Nov 2026, 18:01","2 Nov 2026, 19:01","","Triceps Pushdown","0","","0","dropset",55.12,10,,,\n'
)


def text(response):
    return response.get_data(as_text=True)


def send(browser, content, **form):
    data = content if isinstance(content, bytes) else content.encode()
    return browser.post("/import", {"file": (io.BytesIO(data), "mine.csv"), **form}, content_type="multipart/form-data")


def saved(app):
    conn = db.connect(app.config["DATABASE"])
    try:
        return [(r[0], r[2].isoformat(), r[3], r[4], r[5], r[7], r[8]) for r in db.export_rows(conn, 1)]
    finally:
        conn.close()


def test_strong(app, browser):
    page = send(browser, STRONG)
    assert page.status_code == 200
    assert "4 sets from 2 workouts" in text(page) and "read as <strong>kg</strong>" in text(page)
    assert "Add your bodyweight" in text(page)
    assert saved(app) == []  # nothing is saved until they say so
    done = browser.post("/import/save", follow_redirects=True)
    assert "Imported 4 sets from 2 workouts." in text(done)
    assert [row[:6] for row in saved(app)] == [
        ("Bench press", "2026-11-02", 40, 10, False, True),
        ("Bench press", "2026-11-02", 80, 8, False, False),
        ("Bench press", "2026-11-02", 60, 9, True, False),
        ("My Odd Machine", "2026-11-04", 35, 12, False, False),
    ]


def test_moves_with_your_own_weight(app, browser):
    conn = db.connect(app.config["DATABASE"])
    db.set_bodyweight(conn, 1, 80)
    conn.close()
    send(browser, STRONG)
    browser.post("/import/save")
    found = {row[0]: row[2] for row in saved(app)}
    assert found["Weighted dips"] == 90 and found["Pull-up"] == 80


def test_hevy_in_pounds_with_a_superset(app, browser):
    page = send(browser, HEVY)
    assert "read as" not in text(page)  # the file says which it is
    browser.post("/import/save")
    curl, curl2, push = saved(app)
    assert curl[:6] == ("Dumbbell curl", "2026-11-02", 10.0, 12, False, True)
    assert curl2[2] == 20.0 and push[0] == "Triceps pushdown" and push[4] is True
    assert curl[6] is not None and curl[6] == curl2[6] == push[6]


def test_the_same_file_twice_adds_nothing(app, browser):
    send(browser, STRONG)
    browser.post("/import/save")
    before = saved(app)
    page = text(send(browser, STRONG))
    assert "nothing new in that file" in page and "already have all 4 sets" in page
    browser.post("/import/save")
    assert saved(app) == before


def test_our_own_export_comes_back(app, browser, make_browser):
    browser.log(weight="102.5", sets="3")
    export = browser.get("/export.csv").data
    other = make_browser("other")
    send(other, export)
    other.post("/import/save")
    conn = db.connect(app.config["DATABASE"])
    assert db.own_sets(conn, 2) == db.own_sets(conn, 1)
    conn.close()


def test_your_own_name_for_it_is_kept(app, browser):
    browser.log(exercise="Bench", session_date="2026-10-01")
    send(browser, STRONG)
    browser.post("/import/save")
    assert {row[0] for row in saved(app)} == {"Bench", "My Odd Machine"}


def test_samples_go_and_do_not_count_as_yours(app, browser):
    browser.post("/sample")
    send(browser, STRONG)
    browser.post("/import/save")
    assert len(saved(app)) == 4


def test_nothing_waiting(browser):
    assert "choose the file again" in text(browser.post("/import/save", follow_redirects=True))


@pytest.mark.parametrize(
    "content", [b"", b"\x00\x01\x02", b"hello", b"a,b\n1,2\n", b"Date,Exercise,Reps\n2026-01-01,Squat,5\n"]
)
def test_files_that_will_not_do(browser, content):
    page = send(browser, content)
    assert page.status_code == 400 and 'role="alert"' in text(page)


def test_a_big_file_is_let_in_here_only(app, browser):
    many = "Date,Exercise,Weight,Reps\n" + "".join(
        f"2025-01-{1 + n % 28:02},Squat,{n % 200 + 1},5\n" for n in range(20_000)
    )
    assert len(many) > app.config["MAX_CONTENT_LENGTH"]
    assert "20,000 sets" in text(send(browser, many))
    assert browser.post("/account", {"x": "y" * 400_000}).status_code == 413


@pytest.mark.parametrize(
    "days,expected",
    [
        (("03/12/2026", "25/11/2026"), date(2026, 12, 3)),
        (("11/03/2026", "11/25/2026"), date(2026, 11, 3)),
        (("3 Dec 2026, 18:00", ""), date(2026, 12, 3)),
        (("2026-12-03T18:00:00Z", ""), date(2026, 12, 3)),
    ],
)
def test_dates(days, expected):
    rows = "".join(f'"{day}",Squat,100,5\n' for day in days)
    found = importer.read(f"Date,Exercise,Weight,Reps\n{rows}".encode(), False, TODAY)
    assert found.rows[0].day == expected


def test_what_cannot_be_right_is_left_out():
    rows = (
        "2026-12-25,Squat,100,5\n2026-12-01,Squat,100000,5\n2026-12-01,Squat,100,5.5\n"
        "never,Squat,100,5\n2026-12-01,Squat,nan,5\n"
    )
    found = importer.read(f"Date,Exercise,Weight,Reps\n{rows}".encode(), False, TODAY)
    assert [row.weight for row in found.rows] == [None] and sum(found.skipped.values()) == 4


def test_semicolons_and_commas_for_decimals():
    found = importer.read(b"Date;Exercise;Weight (kg);Reps\n2026-12-01;Squat;102,5;5\n", True, TODAY)
    assert found.rows[0].weight == 102.5 and not found.needs_unit


def test_every_name_it_knows_is_in_the_library():
    for name, ours in importer.SAME.items():
        guide = importer.match(name)
        assert guide is not None and guide.name == ours, name


def test_nobody_can_fill_the_disk(app, browser, monkeypatch):
    monkeypatch.setattr(importer, "MOST_IN_ALL", 5)
    send(browser, STRONG)
    browser.post("/import/save")
    page = send(browser, STRONG.replace("2026-11", "2026-10"))
    assert page.status_code == 400 and "the most an account can import" in text(page)
    assert len(saved(app)) == 4
