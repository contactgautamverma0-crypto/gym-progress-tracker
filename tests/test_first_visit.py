"""The first few questions, the workout they end in, and pointing out one new thing at a time."""

import json

import pytest
from conftest import TODAY

from gym_tracker import coach, db, supersets
from gym_tracker import exercise_library as library


def text(response):
    return response.get_data(as_text=True)


ANSWERS = (
    ("goal", {"goal": ["muscle"]}),
    ("level", {"level": "back"}),
    ("days", {"days": "3", "place": "gym"}),
    ("plan", {"split": "full", "focus": ["shoulders", "arms"]}),
    ("hurts", {"hurts": "no"}),
)


def go_through(person, **changes):
    for step, form in ANSWERS:
        response = person.post(f"/start/{step}", {**form, **changes.get(step, {})})
        assert response.status_code == 303, step
    return response


def saved(app, username="lifter"):
    conn = db.connect(app.config["DATABASE"])
    user = db.find_user(conn, username)
    found = user, db.personal(conn, user.id), db.plan_week(conn, user.id)
    conn.close()
    return found


def test_five_questions_then_a_workout_for_today(app, browser):
    for step, _ in ANSWERS[:3]:
        page = text(browser.get(f"/start/{step}"))
        assert 'class="tabbar"' not in page and "data-rest-sheet" not in page
    assert go_through(browser).headers["Location"] == "/start/ready"
    user, answers, plan = saved(app)
    assert user.goals == ("muscle",) and user.seen_tour and user.lifting_since is None
    assert (answers.level, answers.days, answers.split) == ("back", 3, "full") and answers.injuries == ()
    assert len([day for day in plan.values() if not day.rest and day.exercises]) == 3
    today = plan[TODAY.weekday()]
    page = text(browser.get("/start/ready"))
    assert today.exercises and all(name in page for name in today.exercises)
    assert f"{len(today.exercises)} exercises for today" in page and "build back up over a few weeks" in page
    assert today.exercises[0] in text(browser.get("/today"))
    assert browser.get("/start/goal").headers["Location"] == "/plan/make"  # done once


@pytest.mark.parametrize(
    "step, form",
    [
        ("goal", {}),
        ("goal", {"goal": ["lose", "gain"]}),
        ("level", {"level": "expert"}),
        ("days", {"days": "9", "place": "gym"}),
        ("plan", {"split": "bro"}),
        ("hurts", {"hurts": "yes"}),
    ],
)
def test_answers_that_make_no_sense_are_asked_again(browser, step, form):
    browser.post("/start/days", {"days": "3", "place": "gym"})
    response = browser.post(f"/start/{step}", form)
    assert response.status_code == 422 and 'role="alert"' in text(response)


def test_jumping_ahead_goes_back_to_whats_missing(browser):
    assert browser.get("/start/hurts").headers["Location"] == "/start/days"
    assert browser.get("/start/ready").headers["Location"] == "/start"
    assert browser.get("/start/nothing").status_code == 404


def test_it_ends_where_they_were_going(make_browser):
    person = make_browser()
    person.signup("newbie", next_page="/sharing")
    assert go_through(person, hurts={"hurts": "skip"}).headers["Location"] == "/sharing"


def test_the_best_plan_fits_the_days_and_the_level():
    for level in coach.LEVELS:
        assert coach.best(2, level) == coach.best(3, level) == "full"
        assert coach.best(4, level) == "upper"
    assert coach.best(6, "steady") == coach.best(5, "long") == "ppl"
    assert coach.best(6, "new") == coach.best(5, "learning") == "upper"
    for days in coach.WEEKDAYS:
        assert all(coach.best(days, level) in coach.choices(days) for level in coach.LEVELS)


@pytest.mark.parametrize("place", coach.PLACES)
@pytest.mark.parametrize("days", coach.WEEKDAYS)
def test_every_plan_has_the_right_days_and_nothing_twice(days, place):
    for split in coach.choices(days):
        for level in coach.LEVELS:
            for focus in ((), ("arms",), tuple(coach.FOCUS)):
                wish = coach.Wish(days, place, ("muscle",), (), None, level=level, split=split, focus=focus, start=5)
                week = [day for day in coach.make_week(wish) if day.exercises]
                assert len(week) == days and 5 in [day.weekday for day in week]
                for day in week:
                    assert len(set(day.exercises)) == len(day.exercises)
                    assert len(day.exercises) <= (6 if level in coach.GENTLE else 9)
                    assert level not in coach.BEGINNERS or not day.supersets


def test_extra_work_adds_to_that_muscle():
    for part, group in (("chest", "chest"), ("glutes", "legs"), ("arms", "arms"), ("abs", "core")):
        for split in ("full", "upper", "ppl"):
            days = 3 if split == "full" else 6
            count = []
            for focus in ((), (part,)):
                week = coach.make_week(coach.Wish(days, "gym", (), (), 30, split=split, focus=focus))
                found = [library.find(name) for day in week for name in day.exercises]
                count.append(sum(each.group == group for each in found))
            assert count[1] > count[0], (part, split)


def test_sore_spots_still_come_first():
    wish = coach.Wish(3, "gym", (), ("shoulder",), None, level="back", focus=("shoulders", "chest"))
    from gym_tracker import injuries

    for day in coach.make_week(wish):
        assert not any(injuries.strains(library.find(name), ("shoulder",)) for name in day.exercises)


def test_making_another_plan_asks_the_same(app, browser):
    browser.post("/about-you", {"goal": "muscle", "lifting_years": "4", "lifting_months": "0"})
    page = text(browser.get("/plan/make"))
    assert '<option value="long" selected>' in page
    page = text(browser.get("/plan/make?days=6&place=gym&level=long"))
    assert "Push, pull, legs" in page and "Full body" not in page and "Best for you" in page
    form = {"days": "6", "place": "gym", "level": "long", "split": "ppl", "focus": ["glutes"]}
    assert browser.post("/plan/make", form).headers["Location"] == "/plan"
    _, answers, plan = saved(app)
    assert answers.focus == ("glutes",) and plan[0].parts[:3] == ("chest", "shoulders", "triceps")
    assert any(day.supersets for day in plan.values()) == any(supersets.suggest(day.exercises) for day in plan.values())


def test_the_first_workout_is_simple_then_one_new_thing_at_a_time(browser):
    go_through(browser)
    page = text(browser.get("/today"))
    assert "wk-ask" not in page and "wk-extras" not in page and "data-app-ask" not in page
    name = page.split('name="exercise" value="')[1].split('"')[0]
    browser.post("/today", {"exercise": name, "weight": "20", "reps": "10", "sets": "1"})
    browser.post("/today/finish")
    page = text(browser.get("/today?finish=1"))
    assert "One new thing" in page and "Track your food" in page and "After your next workout: warm-ups" in page
    assert "data-app-ask" in text(browser.get("/"))


def test_after_a_few_workouts_everything_shows(browser):
    go_through(browser)
    for day in ("2026-12-05", "2026-12-07"):
        browser.log(exercise="Bench press", weight="60", reps="8", session_date=day)
    assert "wk-extras" in text(browser.get("/today"))
    browser.log(exercise="Bench press", weight="60", reps="8", session_date=TODAY.isoformat())
    browser.post("/today/finish")
    page = text(browser.get("/today?finish=1"))
    assert 'id="new-thing">Supersets' in page


def test_people_already_here_dont_get_any_of_it(app, browser):
    conn = db.connect(app.config["DATABASE"])
    with conn:
        conn.execute("DELETE FROM tips")
    conn.close()
    assert "data-app-ask" in text(browser.get("/"))
    browser.post("/plan/make", {"days": "3", "place": "gym", "level": "new"})
    assert "wk-extras" in text(browser.get("/today?lift=Bench+press"))
    browser.log(exercise="Bench press", weight="60", reps="8", session_date=TODAY.isoformat())
    browser.post("/today/finish")
    assert "One new thing" not in text(browser.get("/today?finish=1"))


def test_answers_saved_before_these_questions_still_open(app, browser):
    conn = db.connect(app.config["DATABASE"])
    user = db.find_user(conn, "lifter")
    with conn:
        old = json.dumps({"diet": "veg", "injuries": ["knee"]})
        conn.execute("INSERT INTO personal (user_id, answers) VALUES (?, ?)", (user.id, old))
    assert db.personal(conn, user.id).level == "" and db.personal(conn, user.id).sore == ("knee",)
    conn.close()
    browser.post("/about-you/food", {"diet": "vegan"})
    assert saved(app)[1].injuries == ("knee",)


def test_a_link_opens_the_right_feature(browser):
    page = text(browser.get("/whats-inside?show=warmup"))
    assert page.count("data-feature open") == 1
