"""Food, badges, averages, the profile and editing workouts, for the iPhone app."""

import hashlib

import pytest
from conftest import TODAY
from phone import connect
from test_feed import jpeg
from test_food import model_dir  # noqa: F401 - a fixture
from test_medals_and_photos import ago, photo_data, text

from gym_tracker import db, pictures

BREAST = "sr-05064"  # chicken breast, cooked


def add(phone, sent_id="a" * 12, **more):
    body = {"id": sent_id, "food": BREAST, "portion": 0, "count": 1, "meal": "lunch", **more}
    return phone.send("POST", "/food/entries", body)


# --- the food log ---


def test_an_empty_day_of_food(phone):
    food = phone.get("/food")
    assert food["day"] == str(TODAY) and len(food["week"]) == 7 and food["cover"].startswith("/static/img/meals/")
    assert [meal["name"] for meal in food["meals"]] == ["Breakfast", "Lunch", "Dinner", "Snacks"]
    assert (
        food["totals"]["kcal"] == 0
        and food["nutrients"][0]["amount"] is None
        and food["targets"]["kcal"] is None
        and food["plan"] is None
    )
    assert [each["key"] for each in food["nutrients"]][:4] == ["kcal", "protein", "carbs", "fat"]
    # A day that hasn't happened yet is today.
    assert phone.get("/food?day=2099-01-01")["day"] == str(TODAY)


def test_logging_food_once(phone):
    first = add(phone, count=1.5)
    assert first.status_code == 200 and first.get_json()["name"] == "Chicken breast, cooked"
    assert add(phone, count=1.5).get_json() == first.get_json()
    food = phone.get("/food")
    (entry,) = food["meals"][1]["entries"]
    assert entry["portion"] == "1.5 breasts (no skin or bone) (258 g)" or "258 g" in entry["portion"]
    assert entry["kcal"] == pytest.approx(258 * 1.65, abs=8) and entry["picture"].startswith("/static/img/foods/")
    assert round(food["totals"]["kcal"]) == first.get_json()["kcal"]
    assert phone.send("DELETE", f"/food/entries/{entry['id']}").status_code == 200
    assert phone.send("DELETE", f"/food/entries/{entry['id']}").status_code == 404


def test_food_by_the_gram_on_another_day(phone):
    assert add(phone, portion=None, grams=80, day="2026-12-09", meal="nope").get_json()["meal"] == "Snacks"
    food = phone.get("/food?day=2026-12-09")
    assert food["meals"][3]["entries"][0]["portion"] == "80 g"
    assert phone.get("/food")["totals"]["kcal"] == 0


@pytest.mark.parametrize(
    "change, status",
    [
        ({"food": "nope"}, 404),
        ({"count": 0}, 422),
        ({"count": "2"}, 422),
        ({"count": True}, 422),
        ({"portion": 99}, 422),
        ({"portion": None, "grams": -5}, 422),
        ({"portion": None, "grams": 9999}, 422),
        ({"sent_id": "x"}, 400),
    ],
)
def test_food_that_makes_no_sense(phone, change, status):
    assert add(phone, **change).status_code == status
    assert phone.get("/food")["totals"]["kcal"] == 0


def test_finding_food(phone):
    assert phone.get("/food/search")["foods"][0]["name"] == "Chicken breast, cooked"
    hit = phone.get("/food/search?q=schnitzel")["foods"][0]
    assert hit["dish"] == "schnitzel" and hit["kcal"] > 100
    item = phone.get(f"/food/item/{hit['food']}?dish=schnitzel")
    assert (
        item["name"] == hit["name"]
        and item["portions"][item["portion"]]["grams"] > 0
        and item["nutrients"][0]["amount"] > 0
    )
    plain = phone.get(f"/food/item/{BREAST}?dish=schnitzel")  # a dish that isn't this food
    assert plain["dish"] is None and plain["name"] == "Chicken breast, cooked"
    assert plain["portions"][-1]["grams"] == 100
    assert phone.send("GET", "/food/item/zzz").status_code == 404
    add(phone, food=hit["food"], dish="schnitzel", scanned=True)
    entry = phone.get("/food")["meals"][1]["entries"][0]
    assert entry["name"] == hit["name"] and entry["dish"] == "schnitzel" and entry["scanned"]


def test_meal_ideas(phone):
    ideas = phone.get("/food/ideas")
    assert len(ideas["ideas"]) >= 20 and [want["key"] for want in ideas["wants"]] == ["protein", "light", "veggie"]
    idea = ideas["ideas"][0]
    assert all(item["food"] for item in idea["items"]) and "credit" in idea
    first = idea["items"][0]
    alone = phone.get(f"/food/item/{first['food']}?dish={first['dish'] or ''}")
    assert alone["food"] == first["food"] and alone["portions"]
    body = {"id": "i" * 12, "meal": "dinner"}
    answer = phone.send("POST", f"/food/ideas/{idea['slug']}", body).get_json()
    assert answer == {"name": idea["name"], "meal": "Dinner", "kcal": idea["kcal"]}
    phone.send("POST", f"/food/ideas/{idea['slug']}", body)
    assert len(phone.get("/food")["meals"][2]["entries"]) == len(idea["items"])
    assert phone.send("POST", "/food/ideas/nope", {"id": "j" * 12}).status_code == 404


def test_daily_targets(phone):
    targets = {"kcal": 2500, "protein": 160, "carbs": None, "fat": 0}
    assert phone.send("PUT", "/food/targets", targets).get_json() == {"targets": targets}
    assert phone.get("/home")["food"]["targets"]["kcal"] == 2500
    for wrong in ({"kcal": 5}, {"kcal": "2500"}, {"protein": 900}, {"fat": -1}, {"suggested": True}):
        assert phone.send("PUT", "/food/targets", wrong).status_code == 422, wrong
    details = {"bodyweight": 82, "heightFeet": 5, "heightInches": 11, "age": 25, "sex": "male"}
    phone.send("PUT", "/me/details", {**details, "activity": "moderate", "goal": "muscle"})
    plan = phone.get("/food")["plan"]
    assert plan["goal"] == "Build muscle" and not plan["inUse"]
    phone.send("PUT", "/food/targets", {"suggested": True})
    assert phone.get("/food")["plan"]["inUse"] and phone.get("/food")["targets"]["kcal"] == plan["kcal"]


# --- badges, the streak and averages ---


def test_a_workouts_photo_is_the_same_as_the_websites(browser, phone):
    assert phone.send("GET", "/photo").status_code == 404
    browser.log(exercise="Back squat", session_date=ago(3), weight="100")
    browser.log(exercise="Back squat", session_date=ago(1), weight="105", sets="3")
    found = phone.get("/photo")
    assert found["photo"] == photo_data(text(browser.get("/photo"))) and found["photo"]["records"]
    assert found["chosen"] == "2026-12-10"
    assert [each["label"] for each in found["choices"]] == ["Yesterday", "Tue 8 Dec"]
    assert phone.get("/photo?day=2026-12-08")["photo"]["top"]["best"] == "100 kg \u00d7 5"
    assert phone.get("/photo?day=nope")["chosen"] == "2026-12-10"


def test_a_meals_photo_is_the_same_as_the_websites(browser, phone):
    assert phone.send("GET", "/food/photo").status_code == 404
    add(phone)
    add(phone, "b" * 12, meal="dinner", count=2)
    found = phone.get("/food/photo")
    assert found["photo"] == photo_data(text(browser.get("/food/photo"))) and found["photo"]["kind"] == "meal"
    assert [each["label"] for each in found["choices"]] == ["Today, dinner", "Today, lunch", "Today, everything"]
    dinner = phone.get(f"/food/photo?of={TODAY}:dinner")
    assert dinner["photo"]["title"] == "Dinner" and dinner["chosen"] == f"{TODAY}:dinner"
    assert phone.get(f"/food/photo?of={TODAY}")["photo"]["title"] == "Day of eating"


def test_badges_and_the_streak(browser, phone):
    browser.log(exercise="Bench press", weight="60", reps="5", session_date="2026-12-09")
    browser.log(exercise="Bench press", weight="62.5", reps="5", session_date=str(TODAY))
    found = phone.get("/badges")
    every = {badge["id"]: badge for group in found["groups"] for badge in group["badges"]}
    assert found["total"] == len(every) and every["workouts-1"]["earned"] == "2026-12-09"
    assert every["workouts-10"]["percent"] == 20 and every["workouts-10"]["earned"] is None
    assert every["bench-60"]["shape"] == "plate" and every["bench-60"]["label"] == "60"
    assert every["bw-bench-1"]["needsBodyweight"] and set(found["next"]) <= set(every)
    streak = phone.get("/streak")
    assert streak["days"] == 3 and streak["since"] == "2026-12-09" and streak["next"] == 7
    kinds = {cell["day"]: cell["kind"] for week in streak["calendar"] for cell in week}
    assert [kinds[day] for day in ("2026-12-08", "2026-12-09", "2026-12-10", str(TODAY))] == [
        "off",
        "trained",
        "rest",
        "trained",
    ]


def test_averages(browser, phone, make_browser):
    found = phone.get("/averages")
    assert found["usual"] == [] and "age" in found["missing"] and found["lifts"] == []
    assert phone.get("/home")["usual"] == {"rows": [], "missing": found["missing"], "underAge": False, "time": None}
    details = {"bodyweight": 82, "heightFeet": 5, "heightInches": 11, "age": 25, "sex": "male", "inAverages": True}
    phone.send("PUT", "/me/details", {**details, "liftingYears": 2})
    browser.log(exercise="Bench press", weight="80", reps="5", session_date="2026-12-01")
    for name in ("one", "two"):
        make_browser(name).log(exercise="Bench press", weight="60", reps="5", session_date="2026-12-01")
    found = phone.get("/averages")
    assert [row["lift"] for row in found["usual"]] == ["squat", "bench", "deadlift"] and found["time"] == "1 to 3 years"
    home = phone.get("/home")["usual"]
    assert home["rows"] == found["usual"] and home["missing"] == [] and home["time"] == "1 to 3 years"
    (lift,) = found["lifts"]
    assert lift["everyone"] == {"people": 2, "value": pytest.approx(70)} and lift["weight"] is None


# --- home, lifts and workouts ---


def test_home_has_the_rest_of_the_website(browser, phone):
    browser.log(exercise="Bench press", weight="80", reps="5", session_date="2026-12-01")
    browser.log(exercise="Bench press", weight="82.5", reps="5", session_date="2026-12-08")
    home = phone.get("/home")
    assert home["nextUp"]["name"] == "Bench press" and home["nextUp"]["last"] == {"weight": 82.5, "reps": 5}
    assert home["record"]["weight"] == 82.5 and home["volume"]["week"] == 412.5 and len(home["volume"]["bars"]) == 8
    chest = next(area for area in home["muscles"]["areas"] if area["key"] == "chest")
    assert chest == {"key": "chest", "name": "Chest", "sets": 1, "level": 2}
    assert home["user"]["letter"] == "L" and home["nextBadge"]["id"] and home["sample"] is False


def test_one_lift(browser, phone):
    browser.log(exercise="Bench press", weight="80", reps="5", session_date="2026-12-01", sets="2")
    browser.log(exercise="Bench press", weight="82.5", reps="5", session_date="2026-12-08")
    (row,) = phone.get("/lifts")["lifts"]
    lift = phone.get(f"/lifts/{row['id']}")
    assert lift["advice"]["headline"] == "Time to add weight" and "85 kg for 5 reps" in lift["advice"]["detail"]
    assert [workout["record"] for workout in lift["workouts"]] == [True, False] and lift["hasGuide"]
    assert lift["toBeat"]["weight"] >= 82.5 and lift["volume"] == 80 * 10 + 412.5 and lift["sets"] == 3
    assert phone.send("PUT", f"/lifts/{row['id']}/equipment", {"equipment": "other"}).status_code == 200
    assert phone.get(f"/lifts/{row['id']}")["equipment"] == "other"
    assert phone.send("PUT", f"/lifts/{row['id']}/equipment", {"equipment": "crane"}).status_code == 422
    assert (
        phone.send("GET", "/lifts/999").status_code
        == phone.send("PUT", "/lifts/999/equipment", {"equipment": "other"}).status_code
        == 404
    )


def test_older_workouts(browser, phone):
    for day in (1, 3, 5):
        browser.log(exercise="Row", weight="50", reps="5", session_date=f"2026-12-0{day}")
    assert [item["day"] for item in phone.get("/workouts")["workouts"]] == ["2026-12-05", "2026-12-03", "2026-12-01"]
    assert [item["day"] for item in phone.get("/workouts?before=2026-12-03")["workouts"]] == ["2026-12-01"]


def test_fixing_a_workout(browser, phone):
    browser.log(exercise="Row", weight="50", reps="5", sets="3", session_date="2026-12-05")
    workout = phone.get("/workouts/2026-12-05")["exercises"][0]
    one, two, three = (item["id"] for item in workout["sets"])
    sets = [{"id": one, "weight": 55, "reps": 6}, {"id": two, "weight": 40, "reps": 8, "drop": True}]
    body = {"day": "2026-12-04", "exercises": [{"id": workout["id"], "name": "Barbell row", "sets": sets}]}
    body["exercises"][0]["sets"].append({"id": three, "weight": 50, "reps": 5, "delete": True})
    answer = phone.send("PUT", "/workouts/2026-12-05", body).get_json()
    assert answer["changed"] == 3 and answer["left"] and answer["day"] == "2026-12-04"
    (row,) = phone.get("/workouts/2026-12-04")["exercises"]
    assert row["name"] == "Barbell row"
    assert [(item["weight"], item["reps"], item["drop"]) for item in row["sets"]] == [(55, 6, False), (40, 8, True)]
    assert phone.send("GET", "/workouts/2026-12-05").status_code == 404
    wrong = {"day": "2030-01-01", "exercises": [{"id": row["id"], "name": "", "sets": [{"id": one, "weight": 0}]}]}
    assert phone.send("PUT", "/workouts/2026-12-04", wrong).status_code == 422
    for nonsense in (None, [], {"exercises": 4}, {"day": "2026-12-04", "exercises": [1, {"sets": [2]}]}):
        assert phone.send("PUT", "/workouts/2026-12-04", nonsense).status_code in (200, 422)
    assert phone.send("PUT", "/workouts/2026-12-01", body).status_code == 404
    gone = [{"id": item["id"], "weight": 1, "reps": 1, "delete": True} for item in row["sets"]]
    body = {"day": "2026-12-04", "exercises": [{"id": row["id"], "name": row["name"], "sets": gone}]}
    assert phone.send("PUT", "/workouts/2026-12-04", body).get_json()["left"] is False


# --- your profile ---


def test_your_details(phone):
    me = phone.get("/me")
    assert me["username"] == "lifter" and me["empty"] and me["details"]["age"] is None and me["plan"] is None
    details = {"bodyweight": 82.5, "heightFeet": 5, "heightInches": 11, "age": 25, "sex": "male", "goal": "muscle"}
    details.update(activity="high", liftingYears=2, liftingMonths=6, inAverages=False)
    me = phone.send("PUT", "/me/details", details).get_json()
    assert me["details"] == {**details, "goals": ["muscle"]} and me["plan"]["inUse"]
    wrong = phone.send("PUT", "/me/details", {**details, "age": 5})
    assert wrong.status_code == 422 and "age" in wrong.get_json()["fields"]
    assert phone.get("/me")["details"]["age"] == 25
    assert phone.send("PUT", "/me/details", {}).get_json()["details"]["age"] is None


def test_the_app_keeps_goals_it_cannot_show(app, phone):
    details = {"bodyweight": 82.5, "heightFeet": 5, "heightInches": 11, "age": 25, "goal": "lose"}
    phone.send("PUT", "/me/details", details)
    conn = db.connect(app.config["DATABASE"])
    conn.execute("UPDATE users SET goals = 'lose,muscle' WHERE id = 1")
    conn.commit()
    conn.close()
    assert phone.send("PUT", "/me/details", details).get_json()["details"]["goals"] == ["lose", "muscle"]
    changed = phone.send("PUT", "/me/details", {**details, "goal": "gain"}).get_json()
    assert changed["details"]["goals"] == ["gain"]


def test_your_picture_and_banner(app, phone, make_browser, now):
    def put(what, data):
        return phone.client.put(f"/api/v1/me/{what}", data=data, headers=phone.headers)

    assert put("picture", b"nope").status_code == put("picture", jpeg(300, 200)).status_code == 422
    assert put("picture", jpeg(400, 400, pictures.MOST_BYTES + 1)).status_code == 422
    me = put("picture", jpeg(400, 400)).get_json()
    path = me["picture"].removeprefix("/api/v1")
    seen = phone.send("GET", path)
    assert seen.get_data() == jpeg(400, 400) and "private" in seen.headers["Cache-Control"]
    other = connect(app, make_browser("other"))
    assert other.send("GET", path).status_code == 404
    me = put("banner", jpeg(1000, 500)).get_json()
    assert phone.send("GET", me["banner"].removeprefix("/api/v1")).status_code == 200
    assert phone.send("DELETE", "/me/banner").get_json()["banner"] is None
    assert phone.send("DELETE", "/me/picture").get_json()["picture"] is None


def test_a_new_username(phone, make_browser):
    make_browser("taken")
    for wrong in ("", "lifter", "taken", "no spaces", "demo-me"):
        assert phone.send("PUT", "/me/username", {"username": wrong}).status_code == 422, wrong
    assert phone.send("PUT", "/me/username", {"username": "Gautam"}).get_json()["username"] == "Gautam"


def test_signing_out_everywhere_else(app, browser, phone, now):
    other = connect(app, browser)
    assert phone.send("POST", "/me/sign-out-everywhere").status_code == 200
    assert phone.send("GET", "/me").status_code == 200
    assert other.send("GET", "/me").status_code == 401 and browser.get("/account").status_code == 302


def test_deleting_your_account(app, phone):
    assert phone.send("DELETE", "/me", {"username": "someone"}).status_code == 422
    assert phone.send("DELETE", "/me", {"username": "LIFTER"}).status_code == 200
    assert phone.send("GET", "/me").status_code == 401
    conn = db.connect(app.config["DATABASE"])
    assert db.find_user(conn, "lifter") is None
    conn.close()


def test_downloads_and_sample_workouts(phone):
    assert phone.send("POST", "/sample").status_code == 200 and phone.get("/home")["sample"]
    assert phone.send("POST", "/sample").status_code == 422
    phone.send("DELETE", "/sample")
    assert phone.get("/me")["empty"]
    phone.send("POST", "/sets", {"id": "k" * 12, "exercise": "Row", "weight": 50, "reps": 10})
    csv = phone.send("GET", "/export/sets.csv")
    assert csv.mimetype == "text/csv" and "Row" in csv.get_data(as_text=True)
    assert phone.send("GET", "/export/cardio.csv").status_code == 200
    assert phone.send("GET", "/export/passwords.csv").status_code == 404


# --- the food scanner ---


def test_the_scanners_files_for_the_phone_to_keep(app, phone, model_dir):  # noqa: F811
    found = phone.get("/food/scanner")
    assert found["foods"] == 700 and found["photos"] == 7000 and found["first"] == 0.594 and found["firstFive"] == 0.849
    files = {each["name"]: each for each in found["files"]}
    assert {"vision.onnx", "model.onnx", "foods.bin", "foods.json", "labels.json", "choices.json"} < set(files)
    assert {"ort.wasm.min.mjs", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm"} < set(files)
    for each in found["files"]:  # every one can be downloaded, and its version is in the address
        response = app.test_client().get(each["path"])
        assert response.status_code == 200 and each["version"] in each["path"], each["name"]
        assert each["bytes"] <= len(response.data)
        assert hashlib.sha256(response.data).hexdigest().startswith(each["version"]), each["name"]
    assert app.test_client().get(files["choices.json"]["path"]).get_json()["sushi"]["food"] == "fndds-58151100"


def test_a_website_without_the_scanner(app, phone, tmp_path):
    app.config["FOOD_MODEL_DIR"] = str(tmp_path / "nothing")
    assert phone.send("GET", "/food/scanner").status_code == 404
