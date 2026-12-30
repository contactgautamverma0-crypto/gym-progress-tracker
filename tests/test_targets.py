"""The suggested daily target, what people like you usually lift, and editing a workout."""

import re
from datetime import date, timedelta

import pytest
from conftest import TODAY

from gym_tracker import db
from gym_tracker.formatting import time_lifting
from gym_tracker.standards import competitors_lift, level, typical
from gym_tracker.targets import ACTIVITIES, GOALS, SEXES, suggest

ME = {"bodyweight": 80.0, "height": 69, "age": 23, "sex": "male", "activity": "moderate", "goals": ("muscle",)}
FORM = {
    "bodyweight": "80",
    "height_feet": "5",
    "height_inches": "9",
    "age": "23",
    "sex": "male",
    "activity": "moderate",
    "goal": "muscle",
    "in_averages": "1",
}


def text(response):
    return response.get_data(as_text=True)


def account(app, name="lifter"):
    conn = db.connect(app.config["DATABASE"])
    user = db.find_user(conn, name)
    targets = db.food_targets(conn, user.id)
    conn.close()
    return user, targets


# --- the sums ---


def test_a_target_worked_out_by_hand():
    # Rest: 800 + 6.25 x 175.26 - 115 + 5 = 1,785.4. Active: x 1.55 = 2,767.3. Build muscle: + 276.7 = 3,044.
    plan = suggest(**ME)
    assert (plan.resting, plan.used, plan.kcal) == (1790, 2770, 3040)
    assert (plan.protein, plan.fat) == (145, 85)  # 1.8 g per kg, and a quarter of the calories
    assert plan.carbs == round((3040 - 145 * 4 - 85 * 9) / 4)


def test_each_goal_moves_the_calories_the_right_way():
    by_goal = {goal: suggest(**{**ME, "goals": (goal,)}) for goal in GOALS}
    assert by_goal["maintain"].change == 0
    assert by_goal["lose"].change == -500  # never more than this
    assert 0 < by_goal["strength"].change < by_goal["muscle"].change < by_goal["gain"].change <= 500


def test_without_a_sex_its_halfway_between():
    male, female, neither = (suggest(**{**ME, "sex": sex}).resting for sex in ("male", "female", None))
    assert female < neither < male and abs((male + female) / 2 - neither) <= 10


def test_something_missing_or_under_18_means_no_target():
    for missing in ("bodyweight", "height", "age", "activity", "goals"):
        assert suggest(**{**ME, missing: () if missing == "goals" else None}) is None, missing
    assert suggest(**{**ME, "age": 17}) is None
    assert suggest(**{**ME, "age": 18}) is not None


def test_nobody_underweight_is_told_to_lose_weight():
    plan = suggest(**{**ME, "bodyweight": 52.0, "goals": ("lose", "muscle")})  # a BMI of 16.9
    assert plan.underweight and plan.change == 0
    assert not suggest(**{**ME, "bodyweight": 52.0, "goals": ("gain",)}).underweight


def test_every_target_is_sensible():
    for goal in GOALS:
        for sex in [*SEXES, None]:
            for activity in ACTIVITIES:
                for age in (18, 40, 90):
                    for height in (48, 60, 69, 83):
                        for bodyweight in (30, 45, 60, 80, 120, 300):
                            plan = suggest(
                                bodyweight=bodyweight, height=height, age=age, sex=sex, activity=activity, goals=(goal,)
                            )
                            assert plan.kcal >= plan.resting - 10
                            assert plan.kcal >= min(plan.used, 1200)
                            assert -510 <= plan.change <= 510
                            assert min(plan.protein, plan.carbs, plan.fat) > 0
                            total = plan.protein * 4 + plan.carbs * 4 + plan.fat * 9
                            assert abs(total - plan.kcal) <= 2


# --- the pages ---


def test_new_accounts_are_asked_then_shown_their_target(app, make_browser):
    person = make_browser()
    assert person.signup("newbie").headers["Location"] == "/about-you?first=1"
    page = text(person.get("/about-you?first=1"))
    assert "What are you training for?" in page and "Skip for now" in page
    response = person.post("/about-you", {**FORM, "first": "1"})
    assert response.headers["Location"] == "/about-you/food?first=1"
    response = person.post("/about-you/food", {"first": "1", "diet": "veg"})
    assert response.headers["Location"] == "/about-you/injuries?first=1"
    response = person.post("/about-you/injuries", {"first": "1", "hurts": "no"})
    assert response.headers["Location"] == "/your-target?first=1"
    page = text(person.get("/your-target?first=1"))
    assert "<strong>3,040</strong>" in page and "Start training" in page
    user, targets = account(app, "newbie")
    assert user.in_averages and user.goal == "muscle" and user.age(TODAY) == 23
    assert targets == {"kcal": 3040, "protein": 145, "carbs": 424, "fat": 85}  # in use on the Food page
    assert "3,040" in text(person.get("/food"))


def test_a_few_blanks_are_fine(app, make_browser):
    person = make_browser()
    person.signup("newbie")
    response = person.post("/about-you", {"goal": "lose", "first": "1", "in_averages": "1"})
    assert response.headers["Location"] == "/about-you/food?first=1"
    assert person.post("/about-you/food", {"first": "1"}).headers["Location"] == "/about-you/injuries?first=1"
    assert person.post("/about-you/injuries", {"first": "1", "hurts": "no"}).headers["Location"] == "/"
    assert account(app, "newbie")[1]["kcal"] is None
    assert person.get("/your-target").headers["Location"] == "/about-you"


def test_your_own_target_is_never_overwritten(app, browser):
    browser.post("/food/targets", {"kcal": "2500", "protein": "150", "carbs": "", "fat": ""})
    browser.post("/about-you", FORM)
    assert account(app)[1]["kcal"] == 2500
    page = text(browser.get("/food"))
    assert "Suggested for you: <strong>3,040 kcal</strong>" in page
    assert "Use this target" in text(browser.get("/your-target"))
    browser.post("/your-target")
    assert account(app)[1]["kcal"] == 3040
    browser.post("/about-you", {**FORM, "goal": "maintain"})  # and from then on it keeps up
    assert account(app)[1]["kcal"] == 2770


def test_under_18s_get_no_calorie_target(app, browser):
    response = browser.post("/about-you", {**FORM, "age": "16"})
    assert response.headers["Location"] == "/your-target"
    page = text(browser.get("/your-target"))
    assert "18 and over" in page and "kcal" not in page
    assert account(app)[1]["kcal"] is None
    browser.post("/your-target")
    assert account(app)[1]["kcal"] is None


@pytest.mark.parametrize("age", ["12", "101", "old", "23.5", "-4"])
def test_ages_that_cant_be_right(app, browser, age):
    page = text(browser.post("/about-you", {**FORM, "age": age}))
    assert "Enter your age in years, from 13 to 100." in page and "Nothing was saved" in page
    assert 'value="muscle" checked' in page  # what they picked stays picked
    assert account(app)[0].bodyweight is None


def test_age_goes_up_with_the_years(app, browser):
    browser.post("/about-you", FORM)
    user = account(app)[0]
    assert user.age(date(2027, 12, 10)) == 23 and user.age(date(2027, 12, 11)) == 24
    assert user.age(date(2020, 1, 1)) == 23


def test_your_profile_shows_your_details_only_to_you(browser, make_browser):
    browser.post("/about-you", FORM)
    browser.log()
    browser.post("/sharing", {"username": "friend"})
    friend = make_browser("friend")
    browser.post("/sharing", {"username": "friend"})
    page = text(browser.get("/people/lifter"))
    assert "Build muscle" in page and "80 kg" in page and "3,040 kcal" in page
    theirs = text(friend.get("/people/lifter"))
    assert "goal-card" not in theirs and "80 kg" not in theirs and "Build muscle" not in theirs


# --- what people like you usually lift ---

LIFTER = {"bodyweight": 80.0, "height": 69, "age": 23, "sex": "male", "months": 24, "bests": {}}


def ranges(**changes):
    return {row.lift: (row.low, row.high) for row in typical(**{**LIFTER, **changes})}


def test_the_usual_range_goes_by_time_lifting():
    assert ranges(months=1)["bench"] == (0, pytest.approx(48))
    assert ranges(months=6)["bench"] == (pytest.approx(48), pytest.approx(80))
    assert ranges(months=24) == {
        "squat": (pytest.approx(96), pytest.approx(120)),
        "bench": (pytest.approx(80), pytest.approx(96)),
        "deadlift": (pytest.approx(120), pytest.approx(144)),
    }
    assert ranges(months=60)["bench"] == (pytest.approx(96), None)
    assert [level(months) for months in (0, 1, 2, 11, 12, 35, 36, 600)] == [0, 0, 1, 1, 2, 2, 3, 3]


def test_the_usual_range_goes_by_sex_and_bodyweight():
    assert ranges(sex="female")["squat"] == (pytest.approx(80), pytest.approx(104))
    assert ranges(bodyweight=60.0)["squat"] == (pytest.approx(72), pytest.approx(90))
    # At 5'9" a BMI of 30 is 92 kg, so past that the range stops going up.
    assert ranges(bodyweight=120.0) == ranges(bodyweight=150.0)
    assert ranges(bodyweight=120.0, height=80)["squat"][0] > ranges(bodyweight=120.0)["squat"][0]


def test_competitors_come_from_the_public_results():
    assert competitors_lift("squat", "male", 23, 80) == 185
    assert competitors_lift("squat", "male", 23, 82.5) == pytest.approx((185 + 192.5) / 2)
    assert competitors_lift("squat", "male", 65, 80) < competitors_lift("squat", "male", 45, 80) < 185
    assert competitors_lift("bench", "female", 30, 60) == 57.5
    assert competitors_lift("bench", "female", 30, 300) is None  # nobody like that to compare with


def test_no_range_without_your_details_or_under_18():
    for missing in ("bodyweight", "age", "sex", "months"):
        assert typical(**{**LIFTER, missing: None}) == [], missing
    assert typical(**{**LIFTER, "age": 17}) == []
    assert len(typical(**{**LIFTER, "height": None})) == 3


def test_where_you_are_next_to_the_range():
    squat, bench, deadlift = typical(**{**LIFTER, "bests": {"squat": 90.0, "bench": 100.0}})
    assert squat.gap == pytest.approx(-6) and bench.gap == pytest.approx(4) and deadlift.gap is None


def test_the_averages_page_shows_your_range(app, browser):
    page = text(browser.get("/averages"))
    assert "Add your weight, age, sex and time lifting to see" in page
    browser.log(exercise="Bench press", weight="60", reps="5", session_date=str(TODAY))
    browser.post("/about-you", {**FORM, "lifting_years": "2", "lifting_months": "3"})
    page = text(browser.get("/averages"))
    assert "For 1 to 3 years of lifting at 80 kg" in page and "<strong>80&ndash;96</strong> kg" in page
    assert "10.0 kg to go" in page and "about 185 kg" in page
    assert page.count("Log one</a>") == 2
    assert "2 yrs" in text(browser.get("/people/lifter"))
    assert account(app)[0].months_lifting(TODAY) == 27
    assert account(app)[0].months_lifting(date(2027, 12, 11)) == 39  # it goes up by itself
    browser.post("/about-you", {**FORM, "lifting_years": "2", "age": "16"})
    assert "once you&#39;re 18" in text(browser.get("/averages")).replace("'", "&#39;")


def test_your_range_is_on_home_and_the_lifts_page(browser):
    browser.log(exercise="Bench press", weight="60", reps="5", session_date=str(TODAY))
    browser.log(exercise="Curl", weight="20", session_date=str(TODAY))
    for path in ("/", "/exercises/1"):
        assert "weight, age, sex and time lifting" in text(browser.get(path)), path
    browser.post("/about-you", {**FORM, "lifting_years": "2"})
    home = text(browser.get("/"))
    assert "80&ndash;96 kg" in home and "You: 70" in home
    assert "<strong>80&ndash;96</strong> kg" in text(browser.get("/exercises/1"))
    assert "usual-lift" not in text(browser.get("/exercises/2"))  # there are no numbers for a curl


@pytest.mark.parametrize(
    "form, message",
    [
        ({"lifting_years": "two"}, "Enter whole years, like 2."),
        ({"lifting_years": "30"}, "That&#39;s longer than you&#39;ve been alive."),
        ({"lifting_months": "12"}, "Months must be a whole number from 0 to 11."),
    ],
)
def test_time_lifting_that_cant_be_right(browser, form, message):
    assert message in text(browser.post("/about-you", {**FORM, **form}))


def test_time_lifting_in_a_small_box():
    shown = [time_lifting(months) for months in (None, 0, 8, 12, 27, 30, 120)]
    assert shown == ["–", "New", "8 mo", "1 yr", "2 yrs", "2.5 yrs", "10 yrs"]


# --- editing a workout ---


def edit_form(browser, day=TODAY, **changes):
    page = text(browser.get(f"/workouts/{day}/edit"))
    form = dict(re.findall(r'name="((?:weight|reps|exercise)-\d+)" type="\w+"[^>]*? value="([^"]*)"', page))
    return {**form, "session_date": str(day), **changes}


def sets(app):
    conn = db.connect(app.config["DATABASE"])
    rows = conn.execute(
        "SELECT e.name, s.session_date, s.weight, s.reps "
        "FROM sets s JOIN exercises e ON e.id = s.exercise_id ORDER BY s.id"
    ).fetchall()
    conn.close()
    return [tuple(row) for row in rows]


def test_fixing_a_sets_weight_and_reps(app, browser):
    browser.log(exercise="Bench press", weight="60", reps="5", sets="2", session_date=str(TODAY))
    form = edit_form(browser)
    assert form == {
        "exercise-1": "Bench press",
        "weight-1": "60",
        "reps-1": "5",
        "weight-2": "60",
        "reps-2": "5",
        "session_date": str(TODAY),
    }
    response = browser.post(f"/workouts/{TODAY}/edit", {**form, "weight-2": "62,5", "reps-2": "4"})
    assert response.status_code == 303 and response.headers["Location"] == "/"
    assert "Workout updated." in text(browser.get("/"))
    assert [row[2:] for row in sets(app)] == [(60, 5), (62.5, 4)]


def test_moving_a_workout_and_renaming_an_exercise(app, browser):
    browser.log(exercise="Bench press", weight="60", session_date=str(TODAY))
    browser.log(exercise="Dumbell curl", weight="12", session_date=str(TODAY))
    earlier = TODAY - timedelta(days=2)
    form = edit_form(browser, **{"exercise-2": "Dumbbell curl", "session_date": str(earlier)})
    browser.post(f"/workouts/{TODAY}/edit", form)
    assert [row[:2] for row in sets(app)] == [("Bench press", str(earlier)), ("Dumbbell curl", str(earlier))]
    conn = db.connect(app.config["DATABASE"])
    kinds = dict(conn.execute("SELECT name, equipment FROM exercises").fetchall())
    conn.close()
    assert kinds == {"Bench press": "barbell", "Dumbbell curl": "dumbbell"}  # the misspelt one is gone


def test_renaming_only_changes_this_workout(app, browser):
    for day in (TODAY - timedelta(days=3), TODAY):
        browser.log(exercise="Row", weight="50", session_date=str(day))
    browser.post(f"/workouts/{TODAY}/edit", edit_form(browser, **{"exercise-1": "Seated row"}))
    assert [row[0] for row in sets(app)] == ["Row", "Seated row"]


def test_fixing_capitals_renames_it_everywhere(app, browser):
    browser.log(exercise="bench PRESS", weight="50", session_date=str(TODAY))
    browser.post(f"/workouts/{TODAY}/edit", edit_form(browser, **{"exercise-1": "Bench press"}))
    assert sets(app)[0][0] == "Bench press"


def test_deleting_sets_while_editing(app, browser):
    browser.log(weight="60", sets="2", session_date=str(TODAY))
    back = "/exercises/1"
    form = edit_form(browser, **{"delete-1": "1", "weight-1": "", "back": back})  # a bad box in a deleted set is fine
    assert browser.post(f"/workouts/{TODAY}/edit", form).headers["Location"] == back
    assert len(sets(app)) == 1
    form = edit_form(browser, **{"delete-2": "1", "back": back})
    assert browser.post(f"/workouts/{TODAY}/edit", form).headers["Location"] == "/"  # that page has gone
    assert "Workout deleted." in text(browser.get("/"))
    assert sets(app) == [] and browser.get(f"/workouts/{TODAY}/edit").status_code == 404


@pytest.mark.parametrize(
    "change, message",
    [
        ({"weight-1": "heavy"}, "Enter the weight as a number"),
        ({"weight-1": "0"}, "Weight must be more than 0 kg."),
        ({"reps-1": "101"}, "Reps must be between 1 and 100."),
        ({"exercise-1": " "}, "Enter an exercise name."),
        ({"session_date": str(TODAY + timedelta(days=1))}, "The date can&#39;t be in the future."),
    ],
)
def test_edit_problems_save_nothing(app, browser, change, message):
    browser.log(weight="60", sets="2", session_date=str(TODAY))
    before = sets(app)
    page = text(browser.post(f"/workouts/{TODAY}/edit", {**edit_form(browser), "weight-2": "99", **change}))
    assert message in page and "Nothing was saved" in page and 'value="99"' in page
    assert sets(app) == before


def test_nobody_can_edit_someone_elses_workout(app, browser, make_browser):
    browser.log(weight="60", session_date=str(TODAY))
    other = make_browser("other")
    assert other.get(f"/workouts/{TODAY}/edit").status_code == 404
    other.log(exercise="Curl", weight="10", session_date=str(TODAY))
    form = {"session_date": str(TODAY), "exercise-1": "Hacked", "weight-1": "1", "reps-1": "1"}
    other.post(f"/workouts/{TODAY}/edit", form)
    assert sets(app)[0][2] == 60 and sets(app)[0][0] != "Hacked"


def test_edit_pages_that_dont_exist(browser):
    for day in ("2026-12-01", "yesterday", "2026-13-40"):
        assert browser.get(f"/workouts/{day}/edit").status_code == 404


def test_you_can_get_to_editing(browser):
    browser.log(session_date=str(TODAY))
    assert f'href="/workouts/{TODAY}/edit"' in text(browser.get("/"))
    assert f'href="/workouts/{TODAY}/edit?back=/exercises/1#lift-1"' in text(browser.get("/exercises/1"))
