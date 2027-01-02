"""Doing today's exercises in another order, for today or for good."""

import re
from datetime import timedelta

import pytest
from conftest import TODAY

NAMES = ["Lat pulldown", "Barbell row", "Dumbbell curl"]
DAY = TODAY.weekday()


@pytest.fixture
def lifter(browser):
    browser.post(f"/plan/{DAY}", {"parts": ["back", "biceps"], "exercise": NAMES})
    return browser


def text(response):
    return response.get_data(as_text=True)


def listed(browser, address="/today?list=1"):
    return re.findall(r'<li class="wk-item" data-exercise="([^"]+)"', text(browser.get(address)))


def move(browser, *names, **more):
    answer = browser.post("/today/order", {"order": list(names), **more}, headers={"X-Queued": "1"})
    assert answer.status_code == 200 and answer.json["saved"] is True


def test_a_new_order_is_for_today(lifter):
    move(lifter, "Dumbbell curl", "Lat pulldown", "Barbell row")
    assert listed(lifter) == ["Dumbbell curl", "Lat pulldown", "Barbell row"]
    page = text(lifter.get("/today"))
    assert ">Dumbbell curl</h1>" in page and "Next exercise: Lat pulldown" in page
    assert listed(lifter, f"/today?list=1&on={(TODAY - timedelta(days=7)).isoformat()}") == NAMES


def test_it_can_be_kept_in_the_plan(lifter):
    order = ["Barbell row", "Dumbbell curl", "Lat pulldown"]
    move(lifter, *order, keep="1")
    assert listed(lifter, f"/today?list=1&on={(TODAY - timedelta(days=7)).isoformat()}") == order


def test_a_swapped_one_keeps_its_place_and_the_plan_keeps_its_own(lifter):
    lifter.post("/today/swap", {"exercise": "Lat pulldown", "to": "Pull-up"})
    move(lifter, "Barbell row", "Pull-up", "Dumbbell curl", keep="1")
    assert listed(lifter) == ["Barbell row", "Pull-up", "Dumbbell curl"]
    last_week = f"/today?list=1&on={(TODAY - timedelta(days=7)).isoformat()}"
    assert listed(lifter, last_week) == ["Barbell row", "Lat pulldown", "Dumbbell curl"]


def test_one_added_since_goes_last(lifter):
    move(lifter, "Dumbbell curl", "Barbell row", "Lat pulldown")
    lifter.post("/today", {"exercise": "Face pull", "weight": "20", "reps": "12"})
    assert listed(lifter) == ["Dumbbell curl", "Barbell row", "Lat pulldown", "Face pull"]


def test_names_that_are_missing_or_made_up_change_nothing_else(lifter):
    move(lifter, "Dumbbell curl", "Nope", "Dumbbell curl")
    assert listed(lifter) == ["Dumbbell curl", "Lat pulldown", "Barbell row"]


def test_home_starts_with_the_first_one(lifter):
    move(lifter, "Dumbbell curl", "Lat pulldown", "Barbell row")
    ahead = re.search(r'data-ahead="([^"]+)"', text(lifter.get("/"))).group(1)
    assert ahead.index("Dumbbell") < ahead.index("Lat+pulldown")


def test_one_exercise_has_nothing_to_reorder(browser):
    browser.post(f"/plan/{DAY}", {"parts": ["back"], "exercise": ["Lat pulldown"]})
    assert "data-order-open" not in text(browser.get("/today?list=1"))
