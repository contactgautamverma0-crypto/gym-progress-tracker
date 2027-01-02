"""Notes on an exercise, racing last time's best set, logging yesterday's meals again, and what's tucked away."""

import re

import pytest
from conftest import TODAY

from gym_tracker import db

YESTERDAY = "2026-12-10"


def text(response):
    return response.get_data(as_text=True)


def eat(app, day, meal, name, kcal, username="lifter"):
    conn = db.connect(app.config["DATABASE"])
    user = db.find_user(conn, username)
    nutrients = {"kcal": kcal, "protein": 20.0, "carbs": None}
    db.add_food_entry(
        conn,
        user.id,
        eaten_on=db.date.fromisoformat(day),
        meal=meal,
        food_id="1",
        name=name,
        grams=100,
        portion="1 bowl",
        nutrients=nutrients,
    )
    conn.close()


def eaten(app, day=TODAY):
    conn = db.connect(app.config["DATABASE"])
    found = [
        (each.meal, each.name, each.nutrients) for each in db.food_entries(conn, db.find_user(conn, "lifter").id, day)
    ]
    conn.close()
    return found


def test_a_note_shows_every_time(browser, make_browser):
    browser.log(exercise="Bench press")
    page = text(browser.get("/today?lift=Bench+press"))
    assert "data-note-open" in page
    response = browser.post("/today/note", {"exercise": "bench PRESS", "note": "  Seat on 4,\n <b>narrow</b> grip "})
    assert response.status_code == 303
    page = text(browser.get("/today?lift=Bench+press"))
    assert "Seat on 4, &lt;b&gt;narrow&lt;/b&gt; grip" in page
    assert "Seat on 4, &lt;b&gt;" not in text(make_browser("other").get("/today?lift=Bench+press"))
    browser.post("/today/note", {"exercise": "Bench press", "note": " "})
    assert "data-note-words></span>" in text(browser.get("/today?lift=Bench+press"))
    assert browser.post("/today/note", {"note": "x"}).status_code == 400


def test_a_note_saves_without_leaving_the_page(browser):
    response = browser.post("/today/note", {"exercise": "Bench press", "note": "x" * 500}, headers={"X-Queued": "1"})
    assert response.status_code == 200 and response.json["saved"] is True
    page = text(browser.get("/today?lift=Bench+press"))
    assert "x" * 120 in page and "x" * 121 not in page


def test_racing_last_time(browser):
    page = text(browser.get("/today?lift=Bench+press"))
    assert "data-beat" not in page  # nothing to beat yet
    browser.log(exercise="Bench press", weight="60", reps="8", session_date=YESTERDAY)
    assert 'data-beat data-weight="60" data-reps="8"' in text(browser.get("/today?lift=Bench+press"))


def test_the_same_as_yesterday(app, browser):
    assert "data-again" not in text(browser.get("/food"))
    eat(app, YESTERDAY, "breakfast", "Porridge", 300)
    eat(app, YESTERDAY, "breakfast", "Banana", 105)
    eat(app, YESTERDAY, "lunch", "Curry", 610)
    eat(app, "2026-12-01", "dinner", "Old pizza", 900)
    page = text(browser.get("/food"))
    assert "Same as yesterday?" in page and "Porridge and 1 more" in page and "405 kcal" in page
    assert "Old pizza" not in page
    response = browser.post("/food/again", {"day": TODAY.isoformat(), "meal": "breakfast"})
    assert response.headers["Location"] == "/food"
    browser.post("/food/again", {"day": TODAY.isoformat(), "meal": "breakfast"})  # tapped twice
    assert [each[:2] for each in eaten(app)] == [("breakfast", "Porridge"), ("breakfast", "Banana")]
    assert eaten(app)[0][2] == {"kcal": 300, "protein": 20.0, "carbs": None}
    page = text(browser.get("/food"))
    assert "Added breakfast, 405 kcal." in page and 'value="lunch"' in page and 'value="all"' not in page
    browser.post("/food/again", {"day": TODAY.isoformat(), "meal": "all"})
    assert len(eaten(app)) == 3 and "data-again" not in text(browser.get("/food"))


def test_the_last_day_with_food_counts_if_its_recent(app, browser):
    eat(app, "2026-12-08", "dinner", "Curry", 610)
    assert "Same as Tuesday?" in text(browser.get("/food"))
    assert "data-again" not in text(browser.get("/food?day=2026-12-08"))
    assert browser.post("/food/again", {"meal": "brunch"}).status_code == 400


def test_five_photo_styles_first(browser):
    browser.log(session_date=TODAY.isoformat())
    page = text(browser.get("/photo"))
    styles = re.findall(r'class="look( look--rest)?"[^>]*>\s*<input[^>]*value="(\w+)"', page)
    assert {name for rest, name in styles if not rest} == {"plain", "receipt", "muscles", "big", "movie"}
    assert sum(bool(rest) for rest, _ in styles) == 5 and "data-more-looks" in page


@pytest.mark.parametrize(
    "back, where", [("start", "/start/ready"), ("https://evil.example", "/account"), ("", "/account")]
)
def test_a_new_username_goes_back_to_where_they_were(browser, back, where):
    response = browser.post("/account/username", {"username": "newname", "back": back})
    assert response.headers["Location"] == where


def test_the_first_workout_says_your_username(browser):
    browser.post("/start/goal", {"goal": ["muscle"]})
    browser.post("/start/days", {"days": "3", "place": "gym"})
    browser.post("/start/plan", {"split": "full"})
    browser.post("/start/hurts", {"hurts": "no"})
    page = text(browser.get("/start/ready"))
    assert "Your username is <strong>lifter</strong>" in page and "/account?back=start#name" in page
    assert 'name="back" value="start"' in text(browser.get("/account?back=start"))
