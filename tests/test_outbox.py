"""Sets sent from a phone's outbox (static/js/outbox.js): saved once, however many times they arrive."""

import re
from datetime import timedelta

import pytest
from conftest import TODAY

from gym_tracker import db

QUEUED = {"X-Queued": "1"}


def text(response):
    return response.get_data(as_text=True)


def sent(browser, path="/today", **fields):
    form = {"exercise": "Lat pulldown", "weight": "50", "reps": "8", "on": TODAY.isoformat(), **fields}
    return browser.post(path, form, headers=QUEUED)


def saved(app, day=TODAY):
    with app.app_context():
        conn = db.connect(app.config["DATABASE"])
        user = conn.execute("SELECT id FROM users ORDER BY id LIMIT 1").fetchone()[0]
        return [(exercise.name, len(sets)) for exercise, sets in db.sets_on(conn, user, day)]


def test_a_set_that_arrives_twice_is_logged_once(app, browser):
    first = sent(browser, key="abc")
    assert first.status_code == 200 and first.json["saved"] is True
    assert sent(browser, key="abc").json["saved"] is True
    assert saved(app) == [("Lat pulldown", 1)]
    sent(browser, key="def")
    assert saved(app) == [("Lat pulldown", 2)]


def test_someone_elses_key_is_nothing_to_do_with_you(app, browser, make_browser):
    sent(browser, key="abc")
    other = make_browser("other")
    assert sent(other, key="abc").json["saved"] is True
    assert "Set 2 of 3" in text(other.get("/today?lift=Lat+pulldown"))


def test_the_page_says_what_it_already_has(browser):
    sent(browser, key="abc")
    sent(browser, "/today/sets", key="def", want="5")
    page = text(browser.get("/today?lift=Lat+pulldown"))
    assert 'data-have="abc def"' in page and "Set 2 of 5" in page


def test_messages_come_with_the_answer(browser):
    answer = sent(browser, key="abc").json
    assert ["success", "Logged 1 set of Lat pulldown."] in answer["messages"]
    assert "Logged 1 set" not in text(browser.get("/"))  # so the next page doesn't say it again
    sent(browser, key="b", on=(TODAY - timedelta(days=3)).isoformat())
    kinds = [kind for kind, _ in sent(browser, key="c", weight="90").json["messages"]]
    assert "record" in kinds


def test_a_mistake_is_told_and_can_be_sent_again(app, browser):
    wrong = sent(browser, key="abc", reps="")
    assert wrong.status_code == 422 and wrong.json["errors"]["reps"]
    assert saved(app) == []
    sent(browser, key="abc")
    assert saved(app) == [("Lat pulldown", 1)]


def test_a_set_sent_the_next_day_counts_for_the_day_it_was_done(app, browser):
    yesterday = TODAY - timedelta(days=1)
    sent(browser, key="abc", on=yesterday.isoformat())
    assert saved(app, yesterday) == [("Lat pulldown", 1)] and saved(app) == []


def test_an_old_token_gets_a_new_one(app, browser):
    form = {"exercise": "Lat pulldown", "weight": "50", "reps": "8", "key": "abc", "csrf_token": "old"}
    answer = browser.client.post("/today", data=form, headers=QUEUED)
    assert answer.status_code == 409 and saved(app) == []
    answer = browser.client.post("/today", data={**form, "csrf_token": answer.json["token"]}, headers=QUEUED)
    assert answer.json["saved"] is True and saved(app) == [("Lat pulldown", 1)]


def test_signed_out_nothing_is_called_saved(guest):
    form = {"exercise": "Lat pulldown", "weight": "50", "reps": "8", "key": "abc"}
    token = guest.client.post("/today", data=form, headers=QUEUED).json["token"]
    answer = guest.client.post("/today", data={**form, "csrf_token": token}, headers=QUEUED)
    assert answer.status_code in (302, 303) and answer.headers["Location"].startswith("/login")  # where it looks


def test_skipping_changing_your_mind_and_finishing(browser):
    browser.post("/log", {"exercise": "Bench press", "weight": "60", "reps": "8"})
    for path in ("/today/skip", "/today/unskip", "/today/finish"):
        assert sent(browser, path, key=path).json["saved"] is True


def test_everything_the_phone_queues_gets_a_plain_answer(browser):
    """Anything else, like being sent to another page, would be tried again and again."""
    sent(browser, key="a")
    for path in ("/today", "/today/sets", "/today/skip", "/today/unskip", "/today/note", "/today/finish"):
        answer = sent(browser, path, key=path, want="3", note="Seat on 4")
        assert answer.status_code == 200 and answer.json["saved"] is True, path


def test_more_sets_open_an_exercise_that_was_done(browser):
    sent(browser, key="a")
    sent(browser, "/today/skip", key="b")
    assert "data-ended" in text(browser.get("/today?lift=Lat+pulldown"))
    sent(browser, "/today/sets", key="c", want="2")
    page = text(browser.get("/today?lift=Lat+pulldown"))
    assert "data-ended" not in page and "Set 2 of 2" in page


@pytest.mark.parametrize("words", ['request.headers.has("X-Queued")', "keepWorkout(pages)", "outbox.js", "sameDay"])
def test_the_service_worker_keeps_the_workout(guest, words):
    assert words in text(guest.get("/sw.js"))


def test_home_says_what_to_keep_for_the_gym(browser):
    browser.post(f"/plan/{TODAY.weekday()}", {"parts": ["back"], "exercise": ["Lat pulldown", "Barbell row"]})
    kept = re.search(r'data-ahead="([^"]+)"', text(browser.get("/"))).group(1)
    assert "/today?lift=Lat+pulldown" in kept and "/today?list=1" in kept


def test_the_swap_search_has_every_exercise(browser):
    page = text(browser.get("/today/swap?exercise=Lat+pulldown"))
    assert "data-swap-find" in page and "datalist" not in page  # iPhones don't show one in the app
    assert "exercise-picker.js" in page and '"library"' in page
