"""Notifications."""

from datetime import timedelta

import pytest
from conftest import TODAY

from gym_tracker import db


def text(response):
    return response.get_data(as_text=True)


def bell(browser):
    page = text(browser.get("/"))
    assert 'href="/notifications">Notifications' in page
    return int(page.split('class="home-links__new">')[1].split("<")[0]) if "home-links__new" in page else 0


@pytest.fixture
def pair(browser, make_browser):
    """You, and a friend who shares with you. You've both logged a squat."""
    friend = make_browser("friend")
    for person in (browser, friend):
        person.log(session_date=(TODAY - timedelta(days=5)).isoformat())
    friend.post("/sharing", {"username": "lifter"})
    browser.post("/notifications/seen")
    return browser, friend


def test_a_friends_record(pair):
    you, friend = pair
    assert bell(you) == 0
    friend.log(weight="110", session_date=TODAY.isoformat())
    friend.log(weight="120", session_date=TODAY.isoformat())
    assert bell(you) == 1  # one a day for each exercise
    page = text(you.get("/notifications"))
    assert "set a new record on Back squat: 120 kg × 5" in page and "110 kg" not in page
    assert bell(you) == 1  # loading it isn't reading it
    assert you.post("/notifications/seen").status_code == 204
    assert bell(you) == 0 and "120 kg" in text(you.get("/notifications"))
    assert "new record on" not in text(friend.get("/notifications"))  # your own isn't news, and you don't share back


@pytest.mark.parametrize(
    "fields",
    [
        {"weight": "90"},
        {"weight": "200", "warmup": "1"},
        {"weight": "200", "session_date": (TODAY - timedelta(days=4)).isoformat()},
        {"weight": "200", "exercise": "Something new"},
    ],
)
def test_what_is_not_news(pair, fields):
    you, friend = pair
    friend.log(**{"session_date": TODAY.isoformat(), **fields})
    assert bell(you) == 0


def test_it_goes_when_the_set_or_sharing_does(app, pair):
    you, friend = pair
    friend.log(weight="120", session_date=TODAY.isoformat())
    conn = db.connect(app.config["DATABASE"])
    set_id = conn.execute("SELECT set_id FROM record_news").fetchone()[0]
    friend.post(f"/sets/{set_id}/delete")
    assert conn.execute("SELECT COUNT(*) FROM record_news").fetchone()[0] == 0 and bell(you) == 0
    friend.log(weight="125", session_date=TODAY.isoformat())
    assert bell(you) == 1
    friend.post("/sharing/remove", {"username": "lifter"})
    conn.execute("DELETE FROM shares")
    conn.commit()
    conn.close()
    assert bell(you) == 0 and "125 kg" not in text(you.get("/notifications"))


def test_records_from_before_they_shared_stay_quiet(browser, make_browser):
    browser.log()
    friend = make_browser("friend")
    friend.log(session_date=(TODAY - timedelta(days=5)).isoformat())
    friend.log(weight="120", session_date=TODAY.isoformat())
    friend.post("/sharing", {"username": "lifter"})
    page = text(browser.get("/notifications"))
    assert "started sharing their progress with you" in page and "new record" not in page


def test_accepting_an_invite_tells_only_the_other(browser, make_browser):
    browser.log()
    link = text(browser.get("/invite")).split('value="http://localhost')[1].split('"')[0]
    friend = make_browser("friend")
    friend.log()
    friend.post(link)
    assert bell(browser) == 1 and bell(friend) == 0


def test_the_last_day_of_a_streak(browser):
    for days in (10, 7, 4):
        browser.log(session_date=(TODAY - timedelta(days=days)).isoformat())
    assert "Train today to keep your 7-day streak" in text(browser.get("/notifications"))
    assert bell(browser) == 1
    browser.log(session_date=TODAY.isoformat())
    assert bell(browser) == 0


def test_nothing_yet(browser):
    assert "Nothing yet" in text(browser.get("/notifications"))
