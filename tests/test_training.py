"""The weekly plan, doing a planned workout, and cardio."""

import json
import re
import sqlite3
from datetime import timedelta
from types import SimpleNamespace

import pytest
from conftest import TODAY

from gym_tracker import cardio, db
from gym_tracker.exercise_library import GUIDES
from gym_tracker.plan import GEAR, suggestions
from gym_tracker.week import PlanDay
from gym_tracker.workouts import set_words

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
    assert 'data-gear-pick="smith"' in text(browser.get("/plan/0")) and 'data-gear="smith"' in chest
    assert "Show all" in chest and "Decline chest press machine" in chest
    sent = browser.post("/plan/0", {"parts": ["forearms"], "exercise": ["Barbell wrist curl"]})
    assert sent.status_code == 303 and "Forearms" in text(browser.get("/plan"))


def test_your_own_exercises_are_suggested_first(browser):
    browser.log(exercise="T bar row", session_date=TODAY.isoformat())
    page = text(browser.get("/plan/0"))
    back = page.split('data-plan-group="back"')[1].split("</fieldset>")[0]
    assert re.search(r'value="([^"]+)"', back).group(1) == "T bar row" and "You do this" in back


def test_setting_up_the_week_goes_day_by_day(app, browser):
    assert "Make them for me" in text(browser.get("/plan"))
    assert "What do you train on Monday?" in text(browser.get("/plan/0?setup=1"))
    assert browser.post("/plan/0", {**PULL, "setup": "1"}).headers["Location"] == "/plan/1?setup=1"
    page = text(browser.get("/plan/1?setup=1"))
    assert "Tuesday?" in page and 'href="/plan/1?copy=0&setup=1"' in page.replace("&amp;", "&")
    for day in range(1, 6):
        browser.post(f"/plan/{day}", {"rest": "1", "setup": "1"})
    assert browser.post("/plan/6", {"rest": "1", "setup": "1"}).headers["Location"] == "/whats-inside?first=1"
    saved = week(app)
    assert len(saved) == 7 and saved[1].rest
    assert saved[0] == PlanDay(0, ("back", "biceps"), ("Lat pulldown", "Barbell row", "Dumbbell curl"))
    page = text(browser.get("/plan"))
    assert "Back and biceps" in page and page.count(">Rest</span>") == 6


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
    assert "What are you training?" in text(browser.get("/today"))


# --- doing it ---


def test_todays_workout_is_lined_up_and_logged_one_at_a_time(app, browser):
    browser.log(exercise="Lat pulldown", weight="50", reps="8", sets="4", session_date=str(TODAY - timedelta(days=7)))
    browser.post(f"/plan/{FRIDAY}", PULL)
    home = text(browser.get("/"))
    assert "Back and biceps" in home and "Start workout" in home
    assert "Lat pulldown" not in home.split('class="recent"')[0]  # only the workout's name, not everything in it
    page = text(browser.get("/today"))
    assert "1 of 3" in page and "Last time 50 kg &times; 8" in page and "Set 1 of 4" in page
    assert re.search(r'name="sets"[^>]*value="1"', page)  # one at a time, however many last time

    form = {"day": FRIDAY, "exercise": "Lat pulldown", "weight": "52,5", "reps": "8"}
    for _ in range(3):  # it stays put until there are as many sets as last time
        assert browser.post("/today", form).headers["Location"] == "/today?lift=Lat+pulldown"
    assert browser.post("/today", form).headers["Location"] == "/today?lift=Barbell+row"
    page = text(browser.get("/today"))
    assert "Barbell row</h1>" in page and "4 × 8 at 52.5 kg" in page
    for name in ("Barbell row", "Dumbbell curl"):
        response = browser.post("/today", {"day": FRIDAY, "exercise": name, "weight": "20", "reps": "10", "sets": "3"})
    assert response.headers["Location"] == "/today?finish=1"
    page = text(browser.get("/today"))
    assert "Nice work, bro" in page and "Warm up first" not in page and "For your goals" not in page
    home = text(browser.get("/"))
    assert "Done for today" in home and "3 exercises, 10 sets" in home and "Start workout" not in home
    conn = db.connect(app.config["DATABASE"])
    kinds = dict(conn.execute("SELECT name, equipment FROM exercises").fetchall())
    conn.close()
    assert kinds["Dumbbell curl"] == "dumbbell"  # the library knows


def test_home_shows_any_day_and_lets_you_do_it_today(browser):
    browser.post(f"/plan/{FRIDAY}", PULL)
    browser.post("/plan/0", {"parts": ["chest"], "exercise": ["Bench press"]})
    page = text(browser.get("/?day=0"))
    assert "Do this one today" in page and 'href="/today?day=0"' in page and "Barbell row" not in page
    assert "Nothing on this day" in text(browser.get("/?day=1"))
    for wrong in ("99", "-1", "x"):
        assert "Start workout" in text(browser.get(f"/?day={wrong}"))
    browser.post("/today", {"day": "0", "exercise": "Bench press", "weight": "60", "reps": "8", "sets": "3"})
    page = text(browser.get("/"))  # Monday's, done on a Friday, still counts as today's
    assert "Done for today" in page and "3 × 8 at 60 kg" in page


def test_sets_in_a_few_words():
    def item(weight, reps, **more):
        return SimpleNamespace(**{"weight": weight, "reps": reps, "drop": 0, "warmup": 0, **more})

    assert set_words([item(20, 10)] * 3) == "3 × 10 at 20 kg"
    assert set_words([item(20, 10), item(20, 8)]) == "10, 8 at 20 kg"
    assert set_words([item(20, 10), item(22.5, 8)]) == "2 sets, up to 22.5 kg"
    assert set_words([item(10, 8, warmup=1), item(20, 10), item(15, 6, drop=1)]) == "1 × 10 at 20 kg + drop"
    assert set_words([item(10, 8, warmup=1)]) == "1 warm-up set"


def test_problems_logging_from_the_plan_save_nothing(browser):
    browser.post(f"/plan/{FRIDAY}", PULL)
    form = {"day": FRIDAY, "exercise": "Barbell row", "weight": "", "reps": "8", "sets": "3"}
    page = text(browser.post("/today", form))
    assert "Nothing was saved. Enter the weight in kg." in page and "Set 1 of 3" in page
    assert "Barbell row</h1>" in page


def test_doing_another_days_workout(browser):
    browser.post("/plan/0", PULL)
    page = text(browser.get("/today"))
    assert "Rest day" in page and "Next is back and biceps, on Monday." in page and 'href="/today?day=0"' in page
    assert "Lat pulldown</h1>" in text(browser.get("/today?day=0"))
    form = {"day": 0, "exercise": "Barbell row", "weight": "40", "reps": "8", "sets": "3"}
    assert browser.post("/today", form).headers["Location"] == "/today?day=0&lift=Lat+pulldown"


def test_bodyweight_moves_start_with_your_bodyweight(browser):
    browser.post("/about-you", {"bodyweight": "80"})
    browser.post(f"/plan/{FRIDAY}", {"parts": "back", "exercise": ["Pull-up", "Barbell row"]})
    for name, weight in (("Pull-up", "80"), ("Barbell+row", "")):
        page = text(browser.get(f"/today?lift={name}"))
        assert re.search(r'name="weight"[^>]*value="([^"]*)"', page).group(1) == weight


def test_plans_are_private(app, browser, make_browser):
    browser.post(f"/plan/{FRIDAY}", PULL)
    friend = make_browser("friend")
    assert "Lat pulldown" not in text(friend.get("/today")).split("picker-data")[0]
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
    assert "Treadmill" in page and f"/cardio?kind=rope&amp;day={TODAY.weekday()}" in page
    form = {"kind": "treadmill", "minutes": "20", "speed": "6", "incline": "12", "session_date": TODAY.isoformat()}
    answer = browser.post("/cardio", {**form, "day": str(TODAY.weekday())})
    assert answer.headers["Location"].endswith("#workout-list")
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


def test_old_links_to_the_log_page_still_work(browser):
    assert browser.get("/log").headers["Location"] == "/today"
    where = browser.get("/log?exercise=Curl&weight=20&reps=8&day=2026-12-01").headers["Location"]
    assert where == "/today?lift=Curl&on=2026-12-01&weight=20&reps=8"


# --- workouts that don't go by the week ---


@pytest.fixture
def eight(app, browser):
    """An 8-day cycle, with today as day 3."""
    browser.post("/plan/cycle", {"length": "8", "at": "2"})
    for at, name in ((0, "Deadlift"), (2, "Bench press"), (7, "Curl")):
        browser.post(f"/plan/{at}", {"parts": ["back"], "exercise": [name]})
    return browser


def test_a_cycle_comes_round_on_its_own_days(app, eight):
    page = text(eight.get("/"))
    assert "day 3 of 8" in page and "Start workout" in page
    assert "8-day cycle" in text(eight.get("/plan")) and eight.get("/plan/7").status_code == 200
    app.config["TODAY"] = TODAY + timedelta(days=5)
    assert "Curl" in text(eight.get("/today")) and "day 8 of 8" in text(eight.get("/"))
    app.config["TODAY"] = TODAY + timedelta(days=8)  # not the same weekday, but the same workout
    assert "Bench press" in text(eight.get("/today"))


def test_missing_a_day_pushes_the_rest_back(app, eight):
    eight.post("/plan/today", {"at": "1"})
    assert "day 2 of 8" in text(eight.get("/"))
    app.config["TODAY"] = TODAY + timedelta(days=1)
    assert "Bench press" in text(eight.get("/today"))


def test_a_shorter_cycle_drops_the_days_past_its_end(app, eight):
    eight.post("/plan/cycle", {"length": "5"})
    assert set(week(app)) == {0, 2} and "day 3 of 5" in text(eight.get("/"))
    eight.post("/plan/cycle", {"length": "7"})
    assert "Every week" in text(eight.get("/plan")) and "Day 3" not in text(eight.get("/"))
    for wrong in ("1", "15", "many"):
        assert eight.post("/plan/cycle", {"length": wrong}).status_code == 400


def test_moving_days_in_a_longer_cycle(app, eight):
    assert eight.post("/plan/order", {"order": ["2", "1", "0", "3", "4", "5", "6", "7"]}).status_code == 204
    assert week(app)[0].exercises == ("Bench press",) and week(app)[2].exercises == ("Deadlift",)
    assert eight.post("/plan/order", {"order": list("0123456")}).status_code == 400


@pytest.mark.parametrize("length", range(2, 15))
def test_workouts_are_made_for_any_length(app, browser, length):
    browser.post("/plan/cycle", {"length": str(length)})
    days = min(4, length)
    browser.post("/plan/make", {"days": str(days), "place": "gym"})
    made = week(app)
    assert len(made) == length and sum(bool(day.exercises) for day in made.values()) == days
    assert "day 1 of" in text(browser.get("/")) or length == 7


def test_a_week_plan_from_before_cycles_is_kept(tmp_path):
    path = tmp_path / "gym.db"
    conn = db.connect(path)
    user, _ = db.create_user(conn, "lifter", "x", TODAY)
    conn.execute("DROP TABLE plan_days")
    conn.execute(
        "CREATE TABLE plan_days (user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE, "
        "weekday INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6), parts TEXT NOT NULL, exercises TEXT NOT NULL, "
        "cardio TEXT NOT NULL, PRIMARY KEY (user_id, weekday))"
    )
    conn.execute("INSERT INTO plan_days VALUES (1, 4, '[\"back\"]', '[\"Deadlift\"]', '[]')")
    conn.execute("PRAGMA user_version = 18")
    conn.commit()
    conn.close()
    conn = db.connect(path)
    assert db.plan_week(conn, user.id) == {4: PlanDay(4, ("back",), ("Deadlift",))}
    db.save_plan_day(conn, user.id, PlanDay(13, length=14))  # there's room for longer ones now


# --- adding to a workout, and tips ---


def test_adding_an_exercise_to_workouts(app, eight):
    page = text(eight.get("/workouts/add?exercise=Pec+deck"))
    assert "Add to which day?" in page and page.count('name="day"') == 8 and "checked" not in page
    eight.post("/workouts/add", {"exercise": "Pec deck", "day": ["2", "4"]})
    assert week(app)[2].exercises == ("Bench press", "Pec deck")
    assert week(app)[4].title == "Chest" and week(app)[4].exercises == ("Pec deck",)  # it was a rest day
    eight.post("/workouts/add", {"exercise": "pec DECK", "day": ["2"]})
    assert week(app)[4].rest and week(app)[2].exercises == ("Bench press", "Pec deck")
    assert eight.post("/workouts/add", {"exercise": "Pec deck", "day": ["8"]}).status_code == 400
    assert 'id="add-sheet"' in text(eight.get("/library/pec-deck"))


def test_doing_something_that_isnt_in_the_plan(browser):
    browser.post(f"/plan/{FRIDAY}", PULL)
    form = {"exercise": "Zercher carry", "weight": "60", "reps": "10", "equipment": "other"}
    assert browser.post("/today", form).headers["Location"] == "/today?lift=Zercher+carry"
    assert "Zercher carry" in text(browser.get("/today")) and "of 4" in text(browser.get("/today"))


def test_logging_for_an_earlier_day(browser):
    form = {"exercise": "Bench press", "weight": "60", "reps": "10", "on": "2026-12-01"}
    assert browser.post("/today", form).headers["Location"] == "/today?on=2026-12-01&lift=Bench+press"
    assert re.search(r"For [^<]*\b1 Dec", text(browser.get("/today?on=2026-12-01")))
    assert "2026-12-01,Bench press" in text(browser.get("/export.csv"))
    assert "Bench press</h1>" not in text(browser.get("/today?on=2030-01-01"))  # that's today


def test_tips_show_three_times(browser):
    for _ in range(3):
        assert "Choose a muscle to see what trains it" in text(browser.get("/library"))
        assert browser.post("/tips/library").status_code == 204
    assert "Tap a muscle to see what trains it" not in text(browser.get("/library"))
    assert "Work it out" in text(browser.get("/food"))  # how much to eat comes first
    browser.post("/food/targets", {"kcal": "2500", "protein": "150", "carbs": "", "fat": ""})
    assert "Scan it instead" in text(browser.get("/food"))
    assert browser.post("/tips/food", {"closed": "1", "next": "/food"}).headers["Location"] == "/food"
    assert "Scan it instead" not in text(browser.get("/food"))
    assert browser.post("/tips/nothing").status_code == 404


def test_the_list_of_features_goes_somewhere(browser):
    page = text(browser.get("/whats-inside"))
    links = re.findall(r'class="button button--primary" href="([^"]+)">Try it', page)
    assert len(links) == 8 and all(browser.get(link).status_code in (200, 302) for link in links)


def test_every_feature_has_a_clip_that_phones_can_play(browser):
    page = text(browser.get("/whats-inside"))
    clips = re.findall(r'<video class="feat__clip" src="([^"]+)" data-poster="([^"]+)"', page)
    assert len(clips) == 8
    for clip, poster in clips:
        assert browser.get(poster).status_code == 200
        part = browser.get(clip, headers={"Range": "bytes=0-1"})  # iPhones won't play it without this
        assert part.status_code == 206 and part.mimetype == "video/mp4" and len(part.data) == 2
        assert "immutable" in part.headers["Cache-Control"]


# --- skipping, and finishing early ---


def test_skipping_goes_on_and_comes_back_if_done_after_all(browser):
    browser.post(f"/plan/{FRIDAY}", PULL)
    skip = {"day": FRIDAY, "exercise": "Lat pulldown"}
    assert browser.post("/today/skip", skip).headers["Location"] == "/today?lift=Barbell+row&skipped=Lat+pulldown"
    page = text(browser.get("/today"))
    assert "Barbell row</h1>" in page and ">Skipped<" in page
    row = {"day": FRIDAY, "exercise": "Barbell row", "weight": "50", "reps": "8", "sets": "3"}
    assert browser.post("/today", row).headers["Location"] == "/today?lift=Dumbbell+curl"
    assert "1 of 3 done" in text(browser.get("/")) and "Done for today" not in text(browser.get("/"))
    skip["exercise"] = "Dumbbell curl"
    assert browser.post("/today/skip", skip).headers["Location"] == "/today?finish=1&skipped=Dumbbell+curl"
    page = text(browser.get("/today"))
    assert "Nice work, bro" in page and "1 of 3 done, <span data-count-up>3</span> sets" in page
    assert "Done for today" in text(browser.get("/")) and "1 exercise, 3 sets" in text(browser.get("/"))
    browser.post("/today", {**row, "exercise": "Dumbbell curl"})
    assert "2 exercises, 6 sets" in text(browser.get("/"))


def test_finishing_early_marks_the_day_done(app, browser, make_browser):
    browser.post(f"/plan/{FRIDAY}", {**PULL, "cardio": ["stairs"]})
    assert 'form="finish" data-started hidden' in text(browser.get("/today"))  # nothing to finish yet
    browser.post("/today", {"day": FRIDAY, "exercise": "Lat pulldown", "weight": "50", "reps": "8"})
    assert "Finish workout" in text(browser.get("/today")) and "Finish for today" in text(browser.get("/"))
    assert browser.post("/today/finish", {"day": FRIDAY}).headers["Location"] == "/today?finish=1"
    page = text(browser.get("/today"))
    assert (
        "Nice work, bro" in page
        and "1 of 4 done, <span data-count-up>1</span> set." in page
        and page.count("Skipped") == 3
    )
    assert "Done for today" in text(browser.get("/"))
    app.config["TODAY"] = TODAY + timedelta(days=7)  # skipping is only for that day
    assert "Start workout" in text(browser.get("/")) and "Skipped" not in text(browser.get("/today"))


def test_home_waits_for_the_last_exercise(browser):
    browser.post(f"/plan/{FRIDAY}", {"parts": ["chest"], "exercise": ["Bench press"]})
    one = {"day": FRIDAY, "exercise": "Bench press", "weight": "50", "reps": "8"}
    browser.post("/today", one)
    assert "Nearly there" in text(browser.get("/")) and "data-rest-over" not in text(browser.get("/"))
    browser.post("/today", one)
    browser.post("/today", one)
    assert "Done for today" in text(browser.get("/"))


def test_skipping_everything_is_not_a_workout(browser):
    browser.log(exercise="Curl", session_date=str(TODAY - timedelta(days=3)))
    browser.post(f"/plan/{FRIDAY}", PULL)
    for name in PULL["exercise"]:
        browser.post("/today/skip", {"day": FRIDAY, "exercise": name})
    browser.post("/today/skip", {"day": FRIDAY, "exercise": "Something else"})
    assert "Everything&#39;s skipped" in text(browser.get("/today")) or "Everything's skipped" in text(
        browser.get("/today")
    )
    assert "Done for today" not in text(browser.get("/"))


def test_the_finished_page_lights_up_what_was_trained(browser):
    browser.post(f"/plan/{FRIDAY}", {"parts": ["chest"], "exercise": ["Bench press"]})
    browser.post("/today", {"day": FRIDAY, "exercise": "Bench press", "weight": "60", "reps": "8", "sets": "3"})
    page = text(browser.get("/today?finish=1")).split('class="wk-end"')[1].split("</section>")[0]
    assert 'body-figure__area--3" href="/static/body.svg' in page and "#front-chest" in page
    assert "#front-quads" not in page and "data-count-up" in page


def test_the_app_page_has_a_phone_to_practise_on(browser):
    page = text(browser.get("/app"))
    phones = page.split('data-demo="')[1:]
    assert [phone.split('"')[0] for phone in phones] == ["ios", "android", "desktop"]
    assert [phone.count("data-hit") for phone in phones] == [5, 3, 2]
    for phone in phones:  # every tap has its words, and it ends on a home screen with the app on it
        assert phone.count("data-hit data-say=") == phone.count("data-hit") and phone.count("data-landed") == 1
    assert "<ol" in page.split("data-guide-steps")[1]  # the written steps, for anyone without the script
