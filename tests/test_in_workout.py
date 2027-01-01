"""The workout on its own screen: going between exercises, any number of sets, and changing things on the way."""

import re

import pytest
from conftest import TODAY

from gym_tracker import db, swaps
from gym_tracker import exercise_library as library

DAY = TODAY.weekday()
NAMES = ["Lat pulldown", "Barbell row", "Dumbbell curl"]


def text(response):
    return response.get_data(as_text=True)


@pytest.fixture
def lifter(browser):
    browser.post(f"/plan/{DAY}", {"parts": ["back", "biceps"], "exercise": NAMES})
    return browser


def log(browser, name="Lat pulldown", **more):
    return browser.post("/today", {"exercise": name, "weight": "50", "reps": "8", **more})


def title(browser, address="/today"):
    return re.search(r'<h1 class="[^"]+"[^>]*>([^<]+)', text(browser.get(address))).group(1)


def planned(app):
    conn = db.connect(app.config["DATABASE"])
    found = list(db.plan_week(conn, db.find_user(conn, "lifter").id)[DAY].exercises)
    conn.close()
    return found


def test_the_screen_has_nothing_else_on_it(lifter):
    page = text(lifter.get("/today"))
    for part in ('class="tabbar"', 'class="topbar"', 'class="footer"'):
        assert part not in page
    assert 'data-live="/today?lift=Lat+pulldown"' in page and "Leave your workout?" in page
    page = text(lifter.get("/today?list=1"))
    assert 'class="tabbar"' in page and "data-live=" not in page and "Start workout" in page
    assert "data-live=" not in text(lifter.get("/today?on=2026-12-09&lift=Squat"))  # an old one doesn't lock you in


def test_finishing_lets_them_out(lifter):
    log(lifter)
    assert "Carry on" in text(lifter.get("/today?list=1"))
    page = text(lifter.post("/today/finish", follow_redirects=True))
    assert "data-live-over" in page and 'class="tabbar"' in page


def test_swiping_goes_to_the_exercises_either_side(lifter):
    def beside(name):
        page = text(lifter.get(f"/today?lift={name}"))
        return re.findall(r'href="/today\?lift=([^"]+)" aria-label="[^"]+" data-beside="(-?1)"', page)

    assert beside("Lat+pulldown") == [("Barbell+row", "1")]
    assert beside("Barbell+row") == [("Lat+pulldown", "-1"), ("Dumbbell+curl", "1")]
    assert beside("Dumbbell+curl") == [("Barbell+row", "-1")]


def test_a_superset_is_one_stop(browser):
    form = {"parts": ["back"], "exercise": NAMES, "superset_a": "Lat pulldown", "superset_b": "Barbell row"}
    browser.post(f"/plan/{DAY}", form)
    page = text(browser.get("/today"))
    assert re.findall(r'aria-label="([^"]+)" data-beside', page) == ["Next exercise: Dumbbell curl"]


def test_done_after_one_set_then_back_for_another(lifter):
    assert log(lifter).headers["Location"] == "/today?lift=Lat+pulldown"
    page = text(lifter.get("/today"))
    assert "Set 2 of 3" in page and 'Done<span class="wk__done-next">. Next: barbell row<' in page
    assert lifter.post("/today/skip", {"exercise": "Lat pulldown"}).headers["Location"] == "/today?lift=Barbell+row"
    assert title(lifter) == "Barbell row"
    page = text(lifter.get("/today?lift=Lat+pulldown"))
    assert "1 set done" in page and ">Skipped<" not in page and "Log set 2" in page.replace("both, ", "")
    log(lifter)
    assert "2 sets done" in text(lifter.get("/today?lift=Lat+pulldown"))


def test_going_on_to_another_exercise_is_enough(lifter):
    log(lifter)
    log(lifter, "Barbell row")
    assert title(lifter) == "Barbell row"  # not back to the first for its other two sets


def test_as_many_sets_as_they_like(lifter):
    response = lifter.post("/today/sets", {"exercise": "Lat pulldown", "want": "2"}, headers={"X-In-Place": "1"})
    assert response.json == {"sets": 2}
    assert "Set 1 of 2" in text(lifter.get("/today"))
    log(lifter)
    assert log(lifter).headers["Location"] == "/today?lift=Barbell+row"  # two is all of them
    assert lifter.post("/today/sets", {"exercise": "Barbell row", "want": "5"}).status_code == 303
    assert "Set 1 of 5" in text(lifter.get("/today"))
    for want in ("0", "999", "x"):
        assert lifter.post("/today/sets", {"exercise": "Barbell row", "want": want}).status_code == 400


def test_skipping_can_be_undone(lifter):
    page = text(lifter.post("/today/skip", {"exercise": "Lat pulldown"}, follow_redirects=True))
    assert "Skipped lat pulldown" in page and ">Undo<" in page
    response = lifter.post("/today/unskip", {"exercise": "Lat pulldown"})
    assert response.headers["Location"] == "/today?lift=Lat+pulldown" and title(lifter) == "Lat pulldown"


def test_swapping_just_today(app, lifter):
    page = text(lifter.get("/today/swap?exercise=Lat+pulldown"))
    to = re.search(r'name="to" value="([^"]+)"', page).group(1)
    page = text(lifter.post("/today/swap", {"exercise": "Lat pulldown", "to": to}, follow_redirects=True))
    assert title(lifter) == to and "Instead of lat pulldown, just today" in page
    assert "Swapped lat pulldown, just today" in page
    assert planned(app) == NAMES
    log(lifter, to)
    lifter.post("/today/skip", {"exercise": to})
    assert "1 of 3 done" in text(lifter.get("/"))
    # Another swap stands in for the same one, and going back to it leaves nothing behind.
    lifter.post("/today/swap", {"exercise": "Barbell row", "to": "T-bar row"})
    lifter.post("/today/swap", {"exercise": "T-bar row", "to": "Seated cable row"})
    lifter.post("/today/swap", {"exercise": "Seated cable row", "to": "Barbell row", "undo": "1"})
    assert title(lifter) == "Barbell row" and "Instead of" not in text(lifter.get("/today"))


def test_swapping_every_time(app, lifter):
    form = {"exercise": "Lat pulldown", "other": "Pull-up", "when": "always", "back": "list"}
    page = text(lifter.post("/today/swap", form, follow_redirects=True))
    assert "Swapped lat pulldown, every time" in page and planned(app)[0].lower().startswith("pull-up")
    lifter.post("/today/swap", {"exercise": planned(app)[0], "to": "Lat pulldown", "when": "always", "undo": "1"})
    assert planned(app) == NAMES


def test_swapping_for_one_thats_already_there(app, lifter):
    page = text(lifter.post("/today/swap", {"exercise": "Lat pulldown", "to": "Barbell row"}, follow_redirects=True))
    assert "already in today" in page.replace("&#39;", "'") and planned(app) == NAMES
    assert lifter.get("/today/swap").status_code == 400


def test_removing_and_putting_back(app, lifter):
    page = text(lifter.post("/today/remove", {"exercise": "Barbell row", "back": "list"}, follow_redirects=True))
    assert planned(app) == ["Lat pulldown", "Dumbbell curl"] and "Took out barbell row" in page
    lifter.post("/today/put-back", {"exercise": "Barbell row", "at": "1", "back": "list"})
    assert planned(app) == NAMES


def test_the_last_one_cant_be_removed(app, browser):
    browser.post(f"/plan/{DAY}", {"parts": ["back"], "exercise": ["Lat pulldown"]})
    browser.post("/today/remove", {"exercise": "Lat pulldown"})
    assert planned(app) == ["Lat pulldown"]


def test_what_they_typed_is_never_markup(lifter):
    bad = "<img src=x onerror=alert(1)>"
    for address in ("/today/swap", "/today"):
        page = text(lifter.get(address, query_string={"exercise": bad, "was": bad, "removed": bad, "skipped": bad}))
        assert "<img src=x" not in page


def test_suggestions_train_the_same_and_mix_the_gear():
    for guide in library.GUIDES:
        found = swaps.options(guide)
        assert guide not in found and len({each.slug for each in found}) == len(found) <= swaps.MOST
        assert all(each.group == guide.group and set(each.primary) & set(guide.primary) for each in found)
    assert swaps.options(library.find("Back squat"))[0].equipment != "barbell"


def test_finding_things(browser):
    page = text(browser.get("/find"))
    links = re.findall(r'<li data-words="[^"]+"><a href="([^"]+)"', page)
    assert len(links) >= 15 and "Skip an exercise" in page
    for link in set(links):
        assert browser.get(link.replace("&amp;", "&"), follow_redirects=True).status_code == 200
