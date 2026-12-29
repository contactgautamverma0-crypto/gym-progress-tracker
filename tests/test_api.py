"""The iPhone app's sign-in and data."""

import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest
from conftest import TODAY

from gym_tracker import api, db

VERIFIER = "v" * 50
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=").decode()
STATE = "s" * 32
NOW = 1_800_000_000.0


@pytest.fixture
def now(monkeypatch):
    at = [NOW]
    monkeypatch.setattr(api, "clock", lambda: at[0])
    return at


class Phone:
    """The app: no cookies, just its key."""

    def __init__(self, app, key=""):
        self.client = app.test_client(use_cookies=False)
        self.headers = {"Authorization": f"Bearer {key}"} if key else {}

    def send(self, method, path, body=None, **headers):
        return self.client.open(api.PREFIX + path, method=method, json=body, headers={**self.headers, **headers})

    def get(self, path, **headers):
        answer = self.send("GET", path, **headers)
        assert answer.status_code == 200, answer.get_data(as_text=True)
        return answer.get_json()


def code_for(person):
    answer = person.post("/app/connect", {"challenge": CHALLENGE, "state": STATE})
    assert answer.status_code == 303
    where = urlsplit(answer.headers["Location"])
    assert (where.scheme, where.netloc) == ("spotmebro", "connected")
    sent = parse_qs(where.query)
    assert sent["state"] == [STATE]
    return sent["code"][0]


def connect(app, person):
    answer = Phone(app).send("POST", "/session", {"code": code_for(person), "verifier": VERIFIER, "device": "My phone"})
    assert answer.status_code == 200
    return Phone(app, answer.get_json()["key"])


@pytest.fixture
def phone(app, browser, now):
    return connect(app, browser)


# --- signing in ---


def test_you_have_to_say_yes_on_the_website(browser, app):
    asked = f"/app/connect?challenge={CHALLENGE}&state={STATE}"
    page = browser.get(asked)
    assert "will use the account <strong>lifter</strong>" in page.get_data(as_text=True)
    assert "form-action 'self' spotmebro:" in page.headers["Content-Security-Policy"]
    assert app.test_client().get(asked).headers["Location"].startswith("/login?next=/app/connect")
    for wrong in ("", "?challenge=short&state=" + STATE, f"?challenge={CHALLENGE}&state=%3Cb%3E"):
        assert browser.get("/app/connect" + wrong).status_code == 400
    # Another website can't press the button for you.
    forged = browser.client.post("/app/connect", data={"challenge": CHALLENGE, "state": STATE})
    assert "spotmebro" not in forged.headers["Location"]


def test_a_code_works_once_for_whoever_asked(app, browser, now):
    code = code_for(browser)
    assert Phone(app).send("POST", "/session", {"code": code, "verifier": "x" * 50}).status_code == 400
    # A wrong try uses it up.
    assert Phone(app).send("POST", "/session", {"code": code, "verifier": VERIFIER}).status_code == 400
    code = code_for(browser)
    now[0] += api.CODE_LASTS
    assert Phone(app).send("POST", "/session", {"code": code, "verifier": VERIFIER}).status_code == 400
    for body in (None, [], {}, {"code": None, "verifier": 3}):
        assert Phone(app).send("POST", "/session", body).status_code == 400


def test_the_website_cookie_isnt_enough(browser):
    assert browser.client.get(api.PREFIX + "/home").status_code == 401
    assert browser.client.post(api.PREFIX + "/sets", json={"id": "a" * 10}).status_code == 401


@pytest.mark.parametrize("header", ["Bearer", "Bearer nope", "Basic abc", ""])
def test_a_wrong_key_gets_nothing(app, header):
    answer = app.test_client().get(api.PREFIX + "/home", headers={"Authorization": header})
    assert answer.status_code == 401 and answer.get_json() == {"error": "Sign in again."}


def test_signing_out_and_logging_out_everywhere(app, browser, now):
    one, two = connect(app, browser), connect(app, browser)
    assert one.send("DELETE", "/session").status_code == 200
    assert one.send("GET", "/home").status_code == 401
    assert two.get("/home")["user"]["username"] == "lifter"
    browser.post("/account/logout-everywhere", {})
    assert two.send("GET", "/home").status_code == 401


def test_only_a_hash_of_the_key_is_kept(app, phone):
    conn = db.connect(app.config["DATABASE"])
    kept = [value for row in conn.execute("SELECT * FROM app_devices") for value in tuple(row)]
    conn.close()
    assert phone.headers["Authorization"].partition(" ")[2] not in kept and "My phone" in kept


def test_the_oldest_phone_goes_when_there_are_too_many(app, browser, now):
    phones = []
    for _ in range(db.MAX_DEVICES + 1):
        now[0] += 1
        phones.append(connect(app, browser))
    assert phones[0].send("GET", "/home").status_code == 401
    assert phones[1].send("GET", "/home").status_code == phones[-1].send("GET", "/home").status_code == 200


# --- what it shows ---


def test_home_for_someone_new(phone):
    home = phone.get("/home")
    assert home["plan"] is None and home["workouts"] == home["week"] == home["today"] == []
    assert home["streak"] == {
        "days": 0,
        "best": 0,
        "trainedToday": False,
        "deadline": None,
        "week": [False] * 7,
    }


def test_home_has_the_plan_and_what_to_lift(browser, phone):
    browser.log(exercise="Bench press", weight="80", reps="8", sets="3", session_date="2026-12-01")
    day = TODAY.weekday()
    browser.post(
        f"/plan/{day}", {"parts": ["chest", "cardio"], "exercise": ["Bench press", "Cable fly"], "cardio": "run"}
    )
    home = phone.get("/home")
    plan = home["plan"]
    assert plan["weekday"] == day and plan["title"].startswith("Chest")
    bench, fly = plan["exercises"]
    assert bench["last"] == {"weight": 80, "reps": 8} and bench["sets"] == 3 and bench["weight"] >= 80
    assert bench["picture"].startswith("/static/") and bench["done"] == []
    assert fly["last"] is None and fly["weight"] is None and fly["reps"] is None
    assert home["week"] == [{"weekday": day, "title": plan["title"], "count": 2 + len(plan["cardio"])}]
    assert phone.get(f"/home?day={(day + 1) % 7}")["plan"] is None
    phone.send("POST", "/sets", {"id": "a" * 10, "exercise": "Bench press", "weight": 82.5, "reps": 8})
    assert [item["weight"] for item in phone.get("/home")["plan"]["exercises"][0]["done"]] == [82.5]


def test_the_exercise_list_has_yours_first(browser, phone):
    browser.log(exercise="Bench press", weight="80", reps="8", session_date="2026-12-01")
    browser.log(exercise="Sled thing", weight="50", reps="8", session_date="2026-12-02")
    found = phone.get("/exercises")["exercises"]
    assert [item["name"] for item in found[:2]] == ["Sled thing", "Bench press"]
    assert found[0]["picture"] is None and found[1]["last"] == {"weight": 80, "reps": 8}
    assert len(found) > 250 and not found[2]["yours"]
    assert sum(item["name"] == "Bench press" for item in found) == 1


def test_lifts_and_workouts(browser, phone):
    browser.log(exercise="Bench press", weight="80", reps="10", session_date="2026-12-01")
    browser.log(exercise="Bench press", weight="90", reps="10", session_date="2026-12-05")
    (lift,) = phone.get("/lifts")["lifts"]
    assert lift["best"] == 120 and lift["bestDay"] == "2026-12-05"
    assert [(point["max"], point["record"]) for point in lift["points"]] == [(106.7, False), (120, True)]
    day = phone.get("/workouts/2026-12-05")
    assert day["exercises"][0]["record"] and day["exercises"][0]["sets"][0]["weight"] == 90
    for wrong in ("2026-12-06", "nope"):
        assert phone.send("GET", f"/workouts/{wrong}").status_code == 404


# --- what it changes ---


def test_logging_a_set(browser, phone):
    browser.log(exercise="Bench press", weight="80", reps="10", session_date="2026-12-01")
    body = {"id": "b" * 12, "exercise": "Bench press", "weight": 85, "reps": 10, "sets": 2, "rest": 90}
    body["drops"] = [{"weight": 60, "reps": 8}]
    answer = phone.send("POST", "/sets", body).get_json()
    assert answer["record"] and answer["sets"] == 2 and answer["max"] == 113.3
    assert [item["drop"] for item in phone.get("/home")["today"][0]["sets"]] == [False, False, True]


def test_the_same_set_sent_twice_is_logged_once(phone):
    body = {"id": "c" * 12, "exercise": "Row", "weight": 50, "reps": 10}
    first = phone.send("POST", "/sets", body).get_json()
    assert phone.send("POST", "/sets", body).get_json() == first
    assert len(phone.get("/home")["today"][0]["sets"]) == 1


@pytest.mark.parametrize(
    "change, field",
    [
        ({"weight": -1}, "weight"),
        ({"weight": None}, "weight"),
        ({"weight": True}, "weight"),
        ({"reps": 2.5}, "reps"),
        ({"exercise": ""}, "exercise"),
        ({"exercise": ["x"]}, "exercise"),
        ({"day": "2030-01-01"}, "session_date"),
        ({"equipment": "crane"}, "equipment"),
        ({"drops": [{"weight": 70, "reps": 5}]}, "drops"),
    ],
)
def test_a_set_that_makes_no_sense(phone, change, field):
    answer = phone.send("POST", "/sets", {"id": "d" * 12, "exercise": "Row", "weight": 50, "reps": 10, **change})
    assert answer.status_code == 422 and field in answer.get_json()["fields"]
    assert phone.get("/home")["today"] == []


def test_a_set_needs_an_id(phone):
    for wrong in ({}, {"id": "x"}, {"id": "../../../etc"}):
        assert phone.send("POST", "/sets", {"exercise": "Row", "weight": 50, "reps": 10, **wrong}).status_code == 400


def test_cardio(browser, phone):
    cardio = phone.get("/cardio")
    treadmill = cardio["kinds"][0]
    assert treadmill["picture"].startswith("/static/cardio/") and treadmill["last"] == {}
    assert [ask["key"] for ask in treadmill["asks"]] == ["speed", "incline"]
    body = {"id": "g" * 12, "kind": "treadmill", "minutes": 30, "speed": 10.5, "incline": 2}
    first = phone.send("POST", "/cardio", body).get_json()
    assert first["words"] == "30 min, 10.5 km/h, 2% incline" and first["streak"] == 1
    assert phone.send("POST", "/cardio", body).get_json() == first
    cardio = phone.get("/cardio")
    assert cardio["kinds"][0]["last"] == {"minutes": 30, "speed": 10.5, "incline": 2}
    assert len(cardio["sessions"]) == 1 and cardio["week"]["minutes"] == 30
    assert cardio["sessions"][0]["more"] == "about 5.2 km"
    wrong = phone.send("POST", "/cardio", {"id": "h" * 12, "kind": "treadmill", "minutes": 0, "speed": 99})
    assert wrong.status_code == 422 and set(wrong.get_json()["fields"]) == {"minutes", "speed"}
    assert phone.send("POST", "/cardio", {"id": "h" * 12, "kind": "swim", "minutes": 5}).status_code == 422
    where = f"/cardio/{cardio['sessions'][0]['id']}"
    assert phone.send("DELETE", where).status_code == 200 and phone.send("DELETE", where).status_code == 404


def test_the_plan(phone):
    plan = phone.get("/plan")
    assert [day["title"] for day in plan["days"]] == ["Rest day"] * 7
    chest = plan["parts"][0]
    assert chest["name"] == "Chest" and len(chest["options"]) >= chest["usual"]
    body = {"parts": ["cardio", "chest", "nope"], "exercises": ["Bench press", "bench  press", 3, "Dips"]}
    plan = phone.send("PUT", "/plan/2", {**body, "cardio": ["bike", "hover"]}).get_json()
    assert plan["days"][2] == {
        "weekday": 2,
        "title": "Chest and cardio",
        "parts": ["chest", "cardio"],
        "exercises": ["Bench press", "Dips"],
        "cardio": ["bike"],
    }
    plan = phone.send("PUT", "/plan/order", {"order": [2, 1, 0, 3, 4, 5, 6]}).get_json()
    assert plan["days"][0]["title"] == "Chest and cardio" and plan["days"][2]["title"] == "Rest day"
    for wrong in (None, [0, 1], [0] * 7, ["0", 1, 2, 3, 4, 5, 6], [True, 0, 2, 3, 4, 5, 6]):
        assert phone.send("PUT", "/plan/order", {"order": wrong}).status_code == 422
    assert phone.send("PUT", "/plan/0", {}).get_json()["days"][0]["title"] == "Rest day"
    assert phone.send("PUT", "/plan/7", {}).status_code == 404


def test_a_guide(phone):
    guide = phone.get("/guide?name=barbell%20bench%20press")
    assert guide["name"] == "Bench press" and len(guide["steps"]) == 3 and "Chest" in guide["mainly"]
    assert [picture["label"] for picture in guide["pictures"]] == ["Start", "Finish"]
    assert phone.send("GET", "/guide?name=Sled%20thing").status_code == 404


def test_deleting_a_set(phone):
    phone.send("POST", "/sets", {"id": "e" * 12, "exercise": "Row", "weight": 50, "reps": 10})
    set_id = phone.get("/home")["today"][0]["sets"][0]["id"]
    assert phone.send("DELETE", f"/sets/{set_id}").status_code == 200
    assert phone.send("DELETE", f"/sets/{set_id}").status_code == 404
    assert phone.get("/home")["today"] == []


def test_you_cant_touch_someone_elses(app, phone, make_browser, now):
    other = connect(app, make_browser("other"))
    phone.send("POST", "/sets", {"id": "f" * 12, "exercise": "Row", "weight": 50, "reps": 10})
    set_id = phone.get("/home")["today"][0]["sets"][0]["id"]
    assert other.send("DELETE", f"/sets/{set_id}").status_code == 404
    assert other.get("/home")["today"] == [] and other.send("GET", f"/workouts/{TODAY}").status_code == 404
    # The same id from someone else is a different set, and doesn't show them yours.
    answer = other.send("POST", "/sets", {"id": "f" * 12, "exercise": "Curl", "weight": 10, "reps": 10})
    assert answer.get_json()["exercise"] == "Curl"


def test_bodyweight(app, phone):
    assert phone.send("PUT", "/bodyweight", {"kg": 81.456}).get_json() == {"kg": 81.46}
    assert phone.get("/home")["user"]["bodyweight"] == 81.46
    for wrong in (0, 9999, "80", True, None):
        assert phone.send("PUT", "/bodyweight", {"kg": wrong}).status_code == 422


def test_the_date_is_the_phones(app, phone, monkeypatch):
    from datetime import datetime, timezone

    from gym_tracker import context

    monkeypatch.setitem(app.config, "TODAY", None)
    monkeypatch.setattr(context, "now_utc", lambda: datetime(2026, 12, 28, 22, 0, tzinfo=timezone.utc))
    assert phone.get("/home", **{"Utc-Offset": "480"})["date"] == "2026-12-29"
    assert phone.get("/home", **{"Utc-Offset": "0"})["date"] == "2026-12-28"


def test_problems_are_json(phone):
    answer = phone.send("GET", "/nothing")
    assert answer.status_code == 404 and answer.is_json
    assert phone.send("GET", "/home").headers["Cache-Control"] == "no-store"
