"""The weekly plan, doing a planned workout, and cardio."""

import json
import re
import sqlite3
from datetime import timedelta

import pytest
from conftest import TODAY

from gym_tracker import cardio, db
from gym_tracker.exercise_library import GUIDES
from gym_tracker.plan import GEAR, suggestions
from gym_tracker.week import PlanDay

FRIDAY = 4  # what TODAY is
PULL = {"parts": ["back", "biceps"], "exercise": ["Lat pulldown", "Barbell row", "Dumbbell curl"]}


def text(response):
    return response.get_data(as_text=True)


def week(app, name="lifter"):
    conn = db.connect(app.config["DATABASE"])
    found = db.plan_week(conn, db.find_user(conn, name).id)
    conn.close()
    return found


# --- the plan ---


def test_a_day_reads_like_you_would_say_it():
    assert PlanDay(0, ("back", "biceps"), ("Lat pulldown",)).title == "Back and biceps"
    assert PlanDay(0, ("chest", "shoulders", "triceps"), ("Dips",)).title == "Chest, shoulders and triceps"
    assert PlanDay(0, (), ("Dips",)).title == "Workout"
    assert PlanDay(0).title == "Rest day" and PlanDay(0).rest


def test_suggestions_are_the_common_exercises_for_that_muscle():
    options = {part: [option.name for option in found] for part, found in suggestions([]).items()}
    assert options["back"][:4] == ["Deadlift", "Lat pulldown", "Pull-up", "Barbell row"]
    assert options["biceps"][:3] == ["Barbell curl", "Dumbbell curl", "Hammer curl"]
    assert options["triceps"][0] == "Triceps pushdown"
    assert not set(options["biceps"]) & set(options["triceps"])
    assert options["legs"][:6] == [
        "Back squat",
        "Leg press",
        "Romanian deadlift",
        "Walking lunge",
        "Standing calf raise",
        "Hip thrust",  # the last of the six that start ticked
    ]
    assert {"Hip abduction", "Hip adduction", "Leg extension", "Seated leg curl"} <= set(options["legs"])
    assert "Seated calf raise" in options["legs"]


def test_every_exercise_can_be_planned():
    options = suggestions([])
    assert {option.name for found in options.values() for option in found} == {guide.name for guide in GUIDES}
    assert all(sum(option.first for option in found) <= 20 for found in options.values())
    assert [option.name for option in options["forearms"]][:2] == ["Barbell wrist curl", "Dumbbell wrist curl"]


def test_presses_come_flat_incline_and_decline():
    chest = {gear: set() for gear, _ in GEAR}
    for option in suggestions([])["chest"]:
        chest[option.gear].add(option.name)
    assert {"Bench press", "Incline bench press", "Decline bench press"} <= chest["barbell"]
    assert {"Dumbbell bench press", "Incline dumbbell press", "Decline dumbbell press"} <= chest["dumbbell"]
    assert chest["smith"] == {"Smith machine bench press", "Smith machine incline press", "Smith machine decline press"}
    assert {"Machine chest press", "Incline chest press machine", "Decline chest press machine"} <= chest["machine"]


def test_the_plan_page_filters_by_equipment(browser):
    chest = text(browser.get("/plan/0")).split('data-plan-group="chest"')[1].split("</fieldset>")[0]
    assert 'data-gear-pick="smith"' in chest and 'data-gear="smith"' in chest
    assert "Show all" in chest and "Decline chest press machine" in chest
    sent = browser.post("/plan/0", {"parts": ["forearms"], "exercise": ["Barbell wrist curl"]})
    assert sent.status_code == 303 and "Forearms" in text(browser.get("/plan"))


def test_your_own_exercises_are_suggested_first(browser):
    browser.log(exercise="T bar row", session_date=TODAY.isoformat())
    page = text(browser.get("/plan/0"))
    back = page.split('data-plan-group="back"')[1].split("</fieldset>")[0]
    assert re.search(r'value="([^"]+)"', back).group(1) == "T bar row" and "You do this" in back


def test_setting_up_the_week_goes_day_by_day(app, browser):
    assert "Set up my week" in text(browser.get("/plan"))
    assert "What do you train on Monday?" in text(browser.get("/plan/0?setup=1"))
    assert browser.post("/plan/0", {**PULL, "setup": "1"}).headers["Location"] == "/plan/1?setup=1"
    page = text(browser.get("/plan/1?setup=1"))
    assert "Tuesday?" in page and 'href="/plan/1?copy=0&setup=1"' in page.replace("&amp;", "&")
    for day in range(1, 6):
        browser.post(f"/plan/{day}", {"rest": "1", "setup": "1"})
    assert browser.post("/plan/6", {"rest": "1", "setup": "1"}).headers["Location"] == "/"
    saved = week(app)
    assert len(saved) == 7 and saved[1].rest
    assert saved[0] == PlanDay(0, ("back", "biceps"), ("Lat pulldown", "Barbell row", "Dumbbell curl"))
    page = text(browser.get("/plan"))
    assert "Back and biceps" in page and page.count(">Rest day</span>") == 6


def test_adding_your_own_exercise_and_cardio_to_a_day(app, browser):
    form = {**PULL, "extra": "  Cable  thing ", "cardio": ["stairs", "flying"]}
    form["exercise"] = [*PULL["exercise"], "lat PULLDOWN", "x" * 500]
    browser.post("/plan/2", form)
    day = week(app)[2]
    assert day.exercises == ("Lat pulldown", "Barbell row", "Dumbbell curl", "Cable thing")
    assert day.cardio == ("stairs",)
    page = text(browser.get("/plan/2"))
    assert re.search(r'value="Cable thing" checked', page) and re.search(r'value="stairs" checked', page)


def test_plan_days_that_dont_exist(browser):
    assert browser.get("/plan/7").status_code == 404
    assert browser.get("/today").headers["Location"] == "/plan"


# --- doing it ---


def test_todays_workout_is_lined_up_and_logged_one_at_a_time(app, browser):
    browser.log(exercise="Lat pulldown", weight="50", reps="8", sets="4", session_date=str(TODAY - timedelta(days=7)))
    browser.post(f"/plan/{FRIDAY}", PULL)
    home = text(browser.get("/"))
    assert "Back and biceps" in home and "0 of 3 done" in home and "Start workout" in home
    page = text(browser.get("/today"))
    assert "Last time 50 kg &times; 8" in page and "First time" in page
    first = page.split('id="lift-0"')[1].split("</form>")[0]
    assert re.search(r'name="sets"[^>]*value="1"', first)  # one at a time, however many last time

    form = {"day": FRIDAY, "exercise": "Lat pulldown", "weight": "52,5", "reps": "8", "sets": "1"}
    for _ in range(3):  # it stays put until there are as many sets as last time
        assert browser.post("/today", form).headers["Location"] == f"/today?day={FRIDAY}#lift-0"
    assert browser.post("/today", form).headers["Location"] == f"/today?day={FRIDAY}#lift-1"
    page = text(browser.get("/today"))
    assert "1 of 3 done" in page and page.count("52.5 kg &times; 8") == 4
    assert "Logged 1 set of Lat pulldown." in page or "New record on Lat pulldown" in page
    for name in ("Barbell row", "Dumbbell curl"):
        response = browser.post("/today", {"day": FRIDAY, "exercise": name, "weight": "20", "reps": "10", "sets": "3"})
    assert response.headers["Location"].endswith("#after-lifts")
    assert "All done." in text(browser.get("/today")) and "Workout done" in text(browser.get("/"))
    conn = db.connect(app.config["DATABASE"])
    kinds = dict(conn.execute("SELECT name, equipment FROM exercises").fetchall())
    conn.close()
    assert kinds["Dumbbell curl"] == "dumbbell"  # the library knows


def test_problems_logging_from_the_plan_save_nothing(browser):
    browser.post(f"/plan/{FRIDAY}", PULL)
    form = {"day": FRIDAY, "exercise": "Barbell row", "weight": "", "reps": "8", "sets": "3"}
    page = text(browser.post("/today", form))
    assert "Enter the weight in kg." in page and "0 of 3 done" in page
    assert browser.post("/today", {**form, "exercise": "Not planned", "weight": "5"}).status_code == 400


def test_doing_another_days_workout(browser):
    browser.post("/plan/0", PULL)
    page = text(browser.get("/today"))
    assert "Nothing planned for Friday" in page and 'href="/today?day=0"' in page
    assert "done today" in text(browser.get("/today?day=0"))
    form = {"day": 0, "exercise": "Barbell row", "weight": "40", "reps": "8", "sets": "3"}
    assert browser.post("/today", form).headers["Location"].startswith("/today?day=0#")


def test_bodyweight_moves_start_with_your_bodyweight(browser):
    browser.post("/about-you", {"bodyweight": "80"})
    browser.post(f"/plan/{FRIDAY}", {"parts": "back", "exercise": ["Pull-up", "Barbell row"]})
    weights = re.findall(r'name="weight"[^>]*value="([^"]*)"', text(browser.get("/today")))
    assert weights == ["80", ""]


def test_plans_are_private(app, browser, make_browser):
    browser.post(f"/plan/{FRIDAY}", PULL)
    friend = make_browser("friend")
    assert friend.get("/today").headers["Location"] == "/plan"
    assert week(app, "friend") == {}


# --- cardio ---


@pytest.mark.parametrize(
    "name, key",
    [
        ("Trademill", "treadmill"),
        ("stair climber", "stairs"),
        ("Jogging", "jog"),
        ("Spin bike", "bike"),
        ("Curl", None),
    ],
)
def test_cardio_by_any_name(name, key):
    found = cardio.find(name)
    assert (found.key if found else None) == key


def entry(kind, minutes, **answers):
    return cardio.CardioEntry(kind, TODAY, minutes, **answers)


@pytest.mark.parametrize(
    "item, summary, worked_out",
    [
        (entry("treadmill", 30, speed=10.0, incline=2.0), "30 min, 10 km/h, 2% incline", "about 5 km"),
        (entry("treadmill", 25, km=3.2), "25 min, 3.2 km", ""),  # logged before speeds were asked for
        (entry("treadmill", 25, speed=9.5, incline=0.0), "25 min, 9.5 km/h", "about 4 km"),
        (entry("run", 27, km=5.0), "27 min, 5 km", "5:24 per km"),
        (entry("run", 60), "1 h", ""),
        (entry("stairs", 15, level=8, floors=62), "15 min, level 8, 62 floors", ""),
        (entry("bike", 95, level=12, km=40.5), "1 h 35 min, level 12, 40.5 km", ""),
        (entry("cycle", 90, km=36.0), "1 h 30 min, 36 km", "24 km/h on average"),
        (entry("rower", 20, level=5, km=5.0), "20 min, level 5, 5,000 m", "2:00 per 500 m"),
        (entry("rope", 10, jumps=1200), "10 min, 1,200 jumps", ""),
    ],
)
def test_how_cardio_reads(item, summary, worked_out):
    assert cardio.summary(item) == summary
    assert cardio.worked_out(item) == worked_out


def test_each_machine_asks_its_own_questions(browser):
    asked = {
        "treadmill": {"speed", "incline"},
        "incline-walk": {"speed", "incline"},
        "stairs": {"level", "floors"},
        "bike": {"level", "km"},
        "elliptical": {"level", "km"},
        "rower": {"level", "metres"},
        "rope": {"jumps"},
        **{key: {"km"} for key in ("run", "jog", "walk", "cycle")},
    }
    assert set(asked) == set(cardio.BY_KEY)
    for key, boxes in asked.items():
        page = text(browser.get(f"/cardio?kind={key}"))
        named = set(re.findall(r'<input class="field__input[^>]*? name="(\w+)"', page))
        assert named == {"minutes", "session_date", *boxes}, key
    page = text(browser.get("/cardio"))
    assert 'name="minutes"' not in page and page.count('class="cardio-kind"') == len(cardio.KINDS)


def test_logging_and_deleting_cardio(browser, make_browser):
    form = {"kind": "treadmill", "minutes": "30", "speed": "10,5", "incline": "2", "session_date": TODAY.isoformat()}
    page = text(browser.post("/cardio", {**form, "km": "99"}, follow_redirects=True))  # it doesn't ask for km
    assert "Logged treadmill: 30 min, 10.5 km/h, 2% incline." in page and "This week: 30 min, 5.2 km." in page
    assert "10.5 km/h, 2% incline, about 5.2 km" in page
    assert "Treadmill,30,5.25,10.5,2,,," in text(browser.get("/cardio.csv"))
    make_browser("other").post("/cardio/1/delete")
    assert "Treadmill,30" in text(browser.get("/cardio.csv"))
    assert "Cardio deleted." in text(browser.post("/cardio/1/delete", follow_redirects=True))
    assert "Treadmill,30" not in text(browser.get("/cardio.csv"))


def test_the_machine_is_set_like_last_time(browser):
    day = {"session_date": TODAY.isoformat()}
    browser.post("/cardio", {"kind": "stairs", "minutes": "15", "level": "8", "floors": "62", **day})
    page = text(browser.get("/cardio?kind=stairs"))
    assert "Last time: 15 min, level 8, 62 floors" in page
    values = dict(re.findall(r'name="(\w+)" type="number"[^>]*? value="([^"]*)"', page))
    assert values == {"minutes": "15", "level": "8", "floors": ""}  # how far you got is new each time
    assert "Last time" not in text(browser.get("/cardio?kind=bike"))


def test_planned_cardio_asks_the_same_questions(browser):
    browser.post(f"/plan/{TODAY.weekday()}", {"parts": ["cardio"], "cardio": ["treadmill", "rope"]})
    page = text(browser.get("/today"))
    for name in ("minutes", "speed", "incline", "jumps"):
        assert f'name="{name}"' in page
    form = {"kind": "treadmill", "minutes": "20", "speed": "6", "incline": "12", "session_date": TODAY.isoformat()}
    answer = browser.post("/cardio", {**form, "day": str(TODAY.weekday())})
    assert answer.headers["Location"].endswith("#after-lifts")
    page = text(browser.post("/cardio", {**form, "speed": "99", "day": str(TODAY.weekday())}))
    assert "The speed needs to be from 0.5 to 30 km/h." in page
    assert f'name="day" value="{TODAY.weekday()}"' in page  # so it still goes back to the plan


@pytest.mark.skipif(sqlite3.sqlite_version_info < (3, 35), reason="this SQLite can't drop columns")
def test_a_version_11_database_gains_the_machine_settings(tmp_path):
    path = tmp_path / "gym.db"
    conn = db.connect(path)
    user, _ = db.create_user(conn, "lifter", "x", TODAY)
    for column in db.CARDIO_COLUMNS:
        conn.execute(f"ALTER TABLE cardio DROP COLUMN {column}")
    conn.execute("INSERT INTO cardio (user_id, kind, done_on, minutes, km) VALUES (1, 'run', '2026-12-01', 30, 5)")
    conn.execute("PRAGMA user_version = 11")
    conn.commit()
    conn.close()
    conn = db.connect(path)
    db.add_cardio(conn, user.id, entry("stairs", 10, level=6))
    assert [cardio.summary(item) for item in db.cardio_sessions(conn, user.id)] == ["10 min, level 6", "30 min, 5 km"]


@pytest.mark.parametrize(
    "change, message",
    [
        ({"kind": ""}, "Choose what you did."),
        ({"minutes": "0"}, "Enter the time in whole minutes"),
        ({"km": "nan"}, "The distance needs to be from 0.01 to 300 km."),
        ({"kind": "stairs", "level": "2.5"}, "The speed level needs to be a whole number from 1 to 25."),
        ({"kind": "rower", "metres": "5"}, "The distance needs to be a whole number from 10 to 100,000 metres."),
        ({"session_date": str(TODAY + timedelta(days=1))}, "in the future"),
    ],
)
def test_cardio_problems(browser, change, message):
    form = {"kind": "run", "minutes": "20", "km": "4", "session_date": TODAY.isoformat(), **change}
    assert message in text(browser.post("/cardio", form)).replace("&#39;", "'")
    assert "run" not in text(browser.get("/cardio.csv")).lower()


def test_cardio_counts_for_streaks_and_shows_on_home(browser):
    browser.log(session_date=str(TODAY - timedelta(days=4)))
    browser.post("/cardio", {"kind": "run", "minutes": "20", "session_date": TODAY.isoformat()})
    page = text(browser.get("/"))
    assert "Running 20 min" in page and "5-day streak" in page
    assert browser.get("/photo").status_code == 200  # the photo is still of the last day with weights
    assert browser.get("/people/lifter").status_code == 200 and browser.get("/streak").status_code == 200


def test_only_cardio_logged_so_far(browser):
    browser.post("/cardio", {"kind": "stairs", "minutes": "15", "session_date": TODAY.isoformat()})
    for path in ("/", "/people/lifter", "/progress", "/photo", "/streak", "/badges", "/averages"):
        assert browser.get(path).status_code == 200, path
    assert "Your cardio</a> is saved" in text(browser.get("/"))


def test_cardio_is_in_the_exercise_list(browser):
    page = text(browser.get("/library"))
    assert "Treadmill" in page and "/cardio?kind=treadmill" in page
    data = json.loads(re.search(r'id="finder-data">(.*?)</script>', page, re.S).group(1))
    kinds = [row for row in browser.get(data["library"]).get_json() if row["group"] == "cardio"]
    assert len(kinds) == len(cardio.KINDS)


def test_the_plus_opens_your_plan_once_you_have_one(browser):
    plus = re.compile(r'tabbar__item--log" href="([^"]+)"')
    assert plus.search(text(browser.get("/"))).group(1) == "/log"
    assert "Plan your week" in text(browser.get("/log")) and "My plan" not in text(browser.get("/log"))
    browser.post("/plan/1", {"rest": "1"})
    assert plus.search(text(browser.get("/"))).group(1) == "/log"  # only a rest day so far
    browser.post("/plan/0", PULL)
    assert plus.search(text(browser.get("/"))).group(1) == "/today"
    for path in ("/today", "/log", "/cardio"):
        page = text(browser.get(path))
        assert "My plan" in page and 'href="/log"' in page and 'href="/cardio"' in page, path
    page = text(browser.get("/today"))  # nothing on today, so it offers your days
    assert "Back and biceps" in page and "Lat pulldown, Barbell row" in page


# --- moving workouts between days ---


def test_workouts_can_move_to_other_days(browser, app):
    browser.post("/plan/0", PULL)
    browser.post("/plan/2", {"parts": ["legs"], "exercise": ["Leg press"]})
    before = week(app)
    assert browser.post("/plan/order", {"order": ["1", "2", "0", "3", "4", "5", "6"]}).status_code == 204
    after = week(app)
    assert sorted(after) == [1, 2]
    assert after[1].exercises == before[2].exercises and after[2].exercises == before[0].exercises


@pytest.mark.parametrize("order", [[], ["0"], ["0"] * 7, ["1", "2", "3", "4", "5", "6", "7"], ["a"] * 7])
def test_a_muddled_order_changes_nothing(browser, app, order):
    browser.post("/plan/0", PULL)
    before = week(app)
    assert browser.post("/plan/order", {"order": order}).status_code == 400
    assert week(app) == before
