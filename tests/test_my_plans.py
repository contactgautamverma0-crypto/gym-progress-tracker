"""Several plans each, sending one to a friend, and supersets in a plan."""

import re

import pytest
from conftest import TODAY

from gym_tracker import coach, db, my_plans, supersets
from gym_tracker.week import PlanDay

AT = TODAY.weekday()
ARMS = {
    "parts": ["biceps", "triceps"],
    "exercise": ["Dumbbell curl", "Hammer curl", "Triceps pushdown"],
    "superset_a": ["Dumbbell curl"],
    "superset_b": ["Triceps pushdown"],
}


def text(response):
    return response.get_data(as_text=True)


@pytest.fixture
def conn(app):
    conn = db.connect(app.config["DATABASE"])
    yield conn
    conn.close()


def who(conn, name="lifter"):
    return db.find_user(conn, name).id


# --- supersets ---


def test_suggested_supersets_pair_opposite_muscles():
    names = ["Bench press", "Barbell row", "Dumbbell curl", "Triceps pushdown", "Hammer curl"]
    assert supersets.suggest(names) == [("Dumbbell curl", "Triceps pushdown")]  # heavy barbell lifts stay alone
    assert supersets.suggest(["Leg extension", "Seated leg curl"]) == [("Leg extension", "Seated leg curl")]
    assert supersets.suggest(["Dumbbell curl", "Hammer curl"]) == []
    for a, b in supersets.OPPOSITE.items():
        assert supersets.OPPOSITE[b] == a


def test_tidying_keeps_pairs_together_and_drops_broken_ones():
    names, pairs = supersets.tidy(["A", "B", "C", "D"], [["a", "D"], ["D", "B"], ["B", "B"], ["C", "gone"], ["C"]])
    assert names == ("A", "D", "B", "C") and pairs == (("A", "D"),)


@pytest.mark.parametrize("days", range(2, 7))
def test_made_plans_have_supersets_once_youve_been_lifting_a_while(days):
    new, old = (coach.make_week(coach.Wish(days, "gym", ("muscle",), (), months)) for months in (1, 24))
    assert not any(day.supersets for day in new)
    if days in (3, 4):
        assert any(day.supersets for day in old)
    for day in old:
        assert {name for pair in day.supersets for name in pair} <= set(day.exercises)


def test_a_planned_superset_is_logged_together(browser, conn):
    browser.post(f"/plan/{AT}", ARMS)
    assert "Dumbbell curl + Triceps pushdown, Hammer curl" in text(browser.get("/plan"))
    page = text(browser.get("/today"))
    assert "Superset: both, then rest" in page and 'name="partner_exercise" value="Triceps pushdown"' in page
    both = {"weight": "12", "reps": "10", "partner_exercise": "Triceps pushdown", "partner_weight": "25"}
    form = {"exercise": "Dumbbell curl", "both": "1", "partner_reps": "12", **both}
    for _ in range(2):
        assert browser.post("/today", form).headers["Location"] == "/today?lift=Dumbbell+curl"
    assert browser.post("/today", form).headers["Location"] == "/today?lift=Hammer+curl"
    assert conn.execute("SELECT COUNT(*), COUNT(superset) FROM sets").fetchone()[:] == (6, 6)
    wrong = text(browser.post("/today", {**form, "partner_weight": ""}))
    assert "Enter the weight in kg." in wrong and "Superset: both, then rest" in wrong


def test_supersets_can_be_split_up_or_made_on_the_day(browser):
    browser.post(f"/plan/{AT}", ARMS)
    alone = text(browser.get("/today?lift=Dumbbell+curl&solo=1"))
    assert "both, then rest" not in alone and 'name="solo" value="1"' in alone
    made = text(browser.get("/today?lift=Hammer+curl&pair=Triceps+pushdown"))
    assert re.findall(r'class="wk__name">([^<]+)', made) == ["Hammer curl", "Triceps pushdown"]
    assert "Good match" in text(browser.get("/today?lift=Hammer+curl"))
    skip = {"exercise": "Dumbbell curl", "partner_exercise": "Triceps pushdown", "both": "1"}
    assert browser.post("/today/skip", skip).headers["Location"] == "/today?lift=Hammer+curl&skipped=Dumbbell+curl"


# --- several plans ---


def test_switching_plans_keeps_both(browser, conn):
    browser.post(f"/plan/{AT}", ARMS)
    browser.post("/plans/new", {"name": "Cutting"})
    assert "Make them for me" in text(browser.get("/plan"))
    browser.post("/plan/cycle", {"length": "3"})
    browser.post("/plan/0", {"parts": ["chest"], "exercise": ["Bench press"]})
    plans = my_plans.everything(conn, who(conn))
    assert [(each.name, each.in_use, each.length) for each in plans] == [
        ("Cutting", True, 3),
        ("My workouts", False, 7),
    ]
    browser.post("/plans/use", {"plan": plans[1].id})
    assert db.cycle(conn, who(conn)).weekly
    assert db.plan_week(conn, who(conn))[AT].supersets == (("Dumbbell curl", "Triceps pushdown"),)
    back = my_plans.everything(conn, who(conn))[1]
    assert back.name == "Cutting" and back.length == 3 and back.days[0].exercises == ("Bench press",)


def test_making_a_new_plan_keeps_the_old_one(browser, conn):
    browser.post(f"/plan/{AT}", ARMS)
    browser.post("/plan/make", {"days": "3", "place": "gym"})
    assert [each.name for each in my_plans.everything(conn, who(conn))] == ["3 days, gym", "My workouts"]


def test_naming_and_deleting(browser, conn):
    browser.post(f"/plan/{AT}", ARMS)
    browser.post("/plans/0/name", {"name": "  Arms   day "})
    (arms,) = my_plans.everything(conn, who(conn))
    assert arms.name == "Arms day" and arms.id
    browser.post(f"/plans/{arms.id}/delete")
    assert len(my_plans.everything(conn, who(conn))) == 1  # not while it's in use
    browser.post("/plans/new", {"name": "Arms day"})
    browser.post("/plan/0", {"parts": ["chest"], "exercise": ["Bench press"]})
    assert [each.name for each in my_plans.everything(conn, who(conn))] == ["Arms day 2", "Arms day"]
    browser.post(f"/plans/{arms.id}/delete")
    assert [each.name for each in my_plans.everything(conn, who(conn))] == ["Arms day 2"]


def test_theres_a_most(browser, conn, monkeypatch):
    monkeypatch.setattr(my_plans, "MOST", 1)
    browser.post(f"/plan/{AT}", ARMS)
    assert browser.post("/plans/new", {"name": "Two"}).headers["Location"] == "/plans"
    assert browser.post("/plan/make", {"days": "3", "place": "gym"}).headers["Location"] == "/plans"
    assert len(my_plans.everything(conn, who(conn))) == 1


# --- friends ---


@pytest.fixture
def friend(browser, make_browser, conn):
    other = make_browser("divesh")
    db.share(conn, who(conn), who(conn, "divesh"), TODAY)
    db.share(conn, who(conn, "divesh"), who(conn), TODAY)
    browser.post(f"/plan/{AT}", ARMS)
    return other


def test_a_friend_can_use_your_plan(browser, friend, conn):
    friend.post("/plan/0", {"parts": ["chest"], "exercise": ["Bench press"]})
    assert "divesh" in text(browser.get("/plans/0/send"))
    browser.post("/plans/0/send", {"to": ["divesh"]})
    link = re.search(r"/plans/from/\d+", text(friend.get("/plan"))).group(0)
    assert link in text(friend.get("/notifications")) and "Dumbbell curl + Triceps pushdown" in text(friend.get(link))
    friend.post(link, {"answer": "use"})
    plans = my_plans.everything(conn, who(conn, "divesh"))
    assert [(each.name, each.made_by, each.in_use) for each in plans] == [
        ("My workouts 2", "lifter", True),
        ("My workouts", "", False),
    ]
    friend.post(f"/plan/{AT}", {"rest": "1"})  # their copy is their own
    assert not db.plan_week(conn, who(conn))[AT].rest
    assert friend.get(link).status_code == 303  # answered


def test_keeping_it_or_saying_no(browser, friend, conn):
    for answer, count in (("no", 0), ("keep", 1)):
        browser.post("/plans/0/send", {"to": ["divesh"]})
        browser.post("/plans/0/send", {"to": ["divesh"]})  # twice is still one
        (gift,) = my_plans.gifts(conn, who(conn, "divesh"))
        friend.post(f"/plans/from/{gift.id}", {"answer": answer})
        assert len(my_plans.everything(conn, who(conn, "divesh"))) == count
    assert db.plan_week(conn, who(conn, "divesh")) == {}


def test_plans_only_go_between_friends(browser, friend, make_browser, conn):
    stranger = make_browser("stranger")
    browser.post("/plans/0/send", {"to": ["stranger"]})
    assert my_plans.gifts(conn, who(conn, "stranger")) == []
    browser.post("/plans/0/send", {"to": ["divesh"]})
    (gift,) = my_plans.gifts(conn, who(conn, "divesh"))
    assert "Dumbbell curl" not in text(stranger.get(f"/plans/from/{gift.id}", follow_redirects=True))
    browser.post("/plans/0/name", {"name": "Mine"})
    (mine,) = my_plans.everything(conn, who(conn))
    assert stranger.get(f"/plans/{mine.id}/send").status_code == 404
    assert stranger.post("/plans/use", {"plan": mine.id}).status_code == 404
    friend.post("/people/lifter/block")
    assert my_plans.gifts(conn, who(conn, "divesh")) == []


def test_an_older_database_gets_supersets(tmp_path):
    path = str(tmp_path / "old.db")
    conn = db.connect(path)
    user, _ = db.create_user(conn, "lifter", "!", TODAY)
    db.save_plan_day(conn, user.id, PlanDay(2, ("back",), ("Pull-up",)))
    conn.execute("ALTER TABLE plan_days DROP COLUMN supersets")
    conn.execute("DROP TABLE plans")
    conn.execute("PRAGMA user_version = 21")
    conn.commit()
    conn.close()
    conn = db.connect(path)
    assert db.plan_week(conn, user.id) == {2: PlanDay(2, ("back",), ("Pull-up",))}
    assert len(my_plans.everything(conn, user.id)) == 1
    conn.close()
