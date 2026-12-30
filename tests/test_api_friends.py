"""Friends, going head to head, stories and posts, as the iPhone app uses them."""

import io

import pytest
from conftest import TODAY
from phone import NOW, connect
from test_feed import jpeg

from gym_tracker import api, db, feed


@pytest.fixture
def now(monkeypatch):
    """The time for signing in and for posts, which tests can move on."""
    at = [NOW]
    monkeypatch.setattr(api, "clock", lambda: at[0])
    monkeypatch.setattr(feed, "clock", lambda: at[0])
    return at


@pytest.fixture
def friend(app, make_browser, now):
    return connect(app, make_browser("friend"))


@pytest.fixture
def pair(phone, friend):
    """You and a friend who share with each other, both with stories and posts on."""
    for one, name in ((phone, "friend"), (friend, "lifter")):
        assert one.send("POST", "/friends", {"username": name}).status_code == 200
        assert one.send("POST", "/feed/join", {"answer": "yes", "age": 25, "agree": True}).get_json() == {"state": "on"}
    return phone, friend


def share(person, picture=None, **form):
    data = {"post": "1", "title": "Leg day", "caption": "Quads are gone", **form}
    data["picture"] = (io.BytesIO(picture if picture is not None else jpeg()), "photo.jpg")
    return person.client.post(
        "/api/v1/feed/share", data=data, headers=person.headers, content_type="multipart/form-data"
    )


def test_every_address_needs_a_key(app):
    rules = [rule for rule in app.url_map.iter_rules() if rule.endpoint.startswith("api.")]
    asked = 0
    for rule in rules:
        path = rule.rule.replace("<username>", "friend").replace("<what>", "sets").replace("<food_id>", "sr-05064")
        path = path.replace("<slug>", "x").replace("<day>", "2026-12-01")
        for part in ("post_id", "comment_id", "set_id", "session_id", "entry_id", "lift_id", "weekday"):
            path = path.replace(f"<int:{part}>", "1")
        assert "<" not in path, path
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            answer = app.test_client().open(path, method=method, json={})
            assert answer.status_code == (400 if path == "/api/v1/session" and method == "POST" else 401), (
                method,
                path,
            )
            asked += 1
    assert asked > 60


# --- friends ---


def test_sharing_and_stopping(phone, friend):
    assert phone.get("/friends") == {
        "state": "ask",
        "age": 16,
        "username": "lifter",
        "theirs": [],
        "mine": [],
        "blocked": [],
    }
    found = phone.send("POST", "/friends", {"username": " Friend "}).get_json()
    assert [(each["person"]["username"], each["both"]) for each in found["mine"]] == [("friend", False)] and found[
        "theirs"
    ] == []
    theirs = friend.get("/friends")["theirs"]
    assert theirs[0]["person"]["username"] == "lifter" and theirs[0]["score"]["verdict"] == "No workouts yet"
    friend.send("POST", "/friends", {"username": "lifter"})
    assert phone.get("/friends")["mine"][0]["both"]
    for wrong, words in (("", "Enter the username"), ("nobody", "no account called nobody"), ("lifter", "That's you")):
        answer = phone.send("POST", "/friends", {"username": wrong})
        assert answer.status_code == 422 and words in answer.get_json()["error"]
    assert phone.send("DELETE", "/friends/friend").get_json()["mine"] == []
    assert phone.send("DELETE", "/friends/friend").status_code == 404
    assert phone.send("DELETE", "/friends/friend?theirs=1").get_json()["theirs"] == []
    assert friend.get("/friends")["mine"] == []


def test_head_to_head(browser, make_browser, phone, friend):
    browser.log(exercise="Bench press", weight="80", reps="5", session_date="2026-12-01")
    browser.log(exercise="Bench press", weight="82.5", reps="5", session_date="2026-12-08")
    assert phone.send("GET", "/people/friend").status_code == 404  # not until they share
    friend.send(
        "POST", "/sets", {"id": "a" * 12, "exercise": "Bench press", "weight": 90, "reps": 5, "day": str(TODAY)}
    )
    friend.send("POST", "/friends", {"username": "lifter"})
    found = phone.get("/people/friend")
    assert found["person"]["username"] == "friend" and not found["you"] and not found["sharesBack"]
    against = found["versus"]
    assert against["score"] == {"verdict": "You're winning", "started": True, "mine": 3, "theirs": 1}
    assert [tally["name"] for tally in against["tallies"]] == ["Workouts", "Day streak", "Badges", "Records broken"]
    (duel,) = against["duels"]
    assert duel["gap"] == -8.8 and not duel["level"] and duel["mine"]["best"] == {"weight": 82.5, "reps": 5}
    assert duel["aim"]["weight"] >= 82.5 and len(duel["mine"]["line"]) == 2 and len(duel["theirs"]["line"]) == 1
    assert next(part for part in against["muscles"] if part["name"] == "Chest") == {
        "name": "Chest",
        "mine": 2,
        "theirs": 1,
    }
    assert against["days"][-1] == {"day": str(TODAY), "mine": False, "theirs": True} and len(against["days"]) == 14
    assert found["records"][0]["best"] == {"weight": 90, "reps": 5} and found["posts"] == [] and not found["story"]
    assert (found["workoutCount"], found["postCount"]) == (1, 0) and "recordCount" in found
    assert "bodyweight" not in str(found)
    # yours, the way they'd see it
    mine = phone.get("/people/lifter")
    assert mine["you"] and mine["records"][0]["max"] == 96.2 and "versus" not in mine and mine["badgeCount"] == 3


def test_home_shows_who_youre_up_against(browser, phone, friend):
    browser.log(exercise="Bench press", weight="80", reps="5", session_date="2026-12-01")
    empty = phone.get("/feed/home")
    assert empty["rivals"] == [] and empty["stories"] == [] and empty["state"] == "ask"
    friend.send("POST", "/friends", {"username": "lifter"})
    found = phone.get("/feed/home")
    assert [(rival["person"]["username"], rival["score"]["started"]) for rival in found["rivals"]] == [
        ("friend", False)
    ]
    phone.send("POST", "/friends", {"username": "friend"})
    assert phone.get("/feed/home")["friends"] == ["friend"] and phone.get("/feed/home")["waiting"] == []


# --- turning stories and posts on ---


def test_you_have_to_be_16_and_agree(phone):
    assert phone.send("GET", "/feed").get_json()["state"] == "ask"
    for body, words in (
        ({"answer": "yes", "age": 20}, "Tick the box"),
        ({"answer": "yes", "agree": True}, "Enter your age"),
        ({"answer": "yes", "age": "20", "agree": True}, "Enter your age"),
    ):
        answer = phone.send("POST", "/feed/join", body)
        assert answer.status_code == 422 and words in answer.get_json()["error"], body
    young = phone.send("POST", "/feed/join", {"answer": "yes", "age": 15, "agree": True})
    assert young.status_code == 422 and young.get_json()["state"] == "young"
    assert phone.send("POST", "/feed/join", {"answer": "yes", "age": 30, "agree": True}).status_code == 422
    assert share(phone).status_code == 403


def test_no_thanks_and_turning_it_off(pair):
    phone, friend = pair
    share(phone)
    assert len(friend.get("/feed")["posts"]) == 1
    assert phone.send("POST", "/feed/off").get_json() == {"state": "no"}
    assert friend.get("/feed")["posts"] == [] and phone.send("GET", "/feed").status_code == 403
    assert phone.send("POST", "/feed/join", {"answer": "no"}).get_json() == {"state": "no"}
    assert phone.get("/friends")["state"] == "no"


# --- posts ---


def test_a_post_reaches_friends_and_nobody_else(pair, app, make_browser):
    phone, friend = pair
    assert share(phone).get_json() == {"done": True}
    (post,) = friend.get("/feed")["posts"]
    assert post["person"]["username"] == "lifter" and not post["yours"] and post["when"] == "Just now"
    assert (post["title"], post["caption"], post["width"], post["height"]) == ("Leg day", "Quads are gone", 900, 1125)
    picture = friend.client.get(post["picture"], headers=friend.headers)
    assert picture.status_code == 200 and picture.mimetype == "image/jpeg" and picture.data == jpeg()
    assert picture.headers["Cache-Control"].startswith("private")
    assert friend.client.get(post["picture"]).status_code == 401
    stranger = connect(app, make_browser("stranger"))
    stranger.send("POST", "/feed/join", {"answer": "yes", "age": 25, "agree": True})
    assert stranger.client.get(post["picture"], headers=stranger.headers).status_code == 404
    for path in (f"/posts/{post['id']}", "/people/lifter"):
        assert stranger.send("GET", path).status_code == 404
    assert stranger.send("POST", f"/posts/{post['id']}/react", {"kind": "fire"}).status_code == 404
    assert stranger.get("/feed")["posts"] == []
    assert friend.get("/people/lifter")["posts"][0]["id"] == post["id"]


def test_what_can_be_shared(pair):
    phone, _ = pair
    for wrong, words in (
        ({"post": ""}, "Pick your story"),
        ({"picture": b"nope"}, "That picture didn't work"),
        ({"picture": jpeg(width=4000)}, "That picture didn't work"),
    ):
        answer = share(phone, **wrong)
        assert answer.status_code == 422 and words in answer.get_json()["error"]
    share(phone, caption="  lots \n of   space  ")
    assert phone.get("/feed")["posts"][0]["caption"] == "lots of space"


def test_older_posts_and_one_persons(pair):
    phone, friend = pair
    for at in range(22):
        assert share(phone if at % 2 else friend, title=f"Day {at}").status_code == 200
    found = phone.get("/feed")
    assert len(found["posts"]) == 20 and found["more"]
    rest = phone.get(f"/feed?before={found['posts'][-1]['id']}")
    assert [post["title"] for post in rest["posts"]] == ["Day 1", "Day 0"] and not rest["more"]
    assert {post["person"]["username"] for post in phone.get("/feed?by=friend")["posts"]} == {"friend"}


def test_reacting_and_commenting(pair, now):
    phone, friend = pair
    share(phone)
    post = friend.get("/feed")["posts"][0]["id"]
    assert friend.send("POST", f"/posts/{post}/react", {"kind": "fire"}).get_json() == {
        "mine": "fire",
        "counts": {"fire": 1},
    }
    assert friend.send("POST", f"/posts/{post}/react", {"kind": "clap"}).get_json()["counts"] == {"clap": 1}
    assert friend.send("POST", f"/posts/{post}/react", {"kind": "clap"}).get_json() == {"mine": None, "counts": {}}
    assert friend.send("POST", f"/posts/{post}/react", {"kind": "nope"}).status_code == 404
    friend.send("POST", f"/posts/{post}/react", {"kind": "strong"})
    assert friend.send("POST", f"/posts/{post}/comments", {"words": "  "}).status_code == 422
    talk = friend.send("POST", f"/posts/{post}/comments", {"words": "Big legs"}).get_json()
    assert [(each["words"], each["yours"], each["canDelete"]) for each in talk["comments"]] == [
        ("Big legs", True, True)
    ]
    seen = phone.get(f"/posts/{post}")
    assert seen["post"]["comments"] == 1 and seen["comments"][0]["canDelete"] and not seen["comments"][0]["yours"]
    home = phone.get("/feed/home")
    assert home["news"] == 2 and home["newsLine"] == "friend reacted and commented"
    now[0] += 60
    news = phone.get("/feed/news")["news"]
    assert {item["reaction"] or item["words"] for item in news} == {"strong", "Big legs"} and all(
        item["new"] for item in news
    )
    assert phone.get("/feed/home")["news"] == 0
    assert phone.send("DELETE", f"/comments/{talk['comments'][0]['id']}").status_code == 200
    assert phone.get(f"/posts/{post}")["comments"] == []
    assert friend.send("DELETE", f"/posts/{post}").status_code == 404
    assert phone.send("DELETE", f"/posts/{post}").status_code == 200


def test_sharing_a_record_you_just_set(browser, pair):
    phone, friend = pair
    browser.log(exercise="Bench press", weight="80", reps="5", session_date="2026-12-01")
    answer = phone.send(
        "POST", "/sets", {"id": "b" * 12, "exercise": "Bench press", "weight": 85, "reps": 5}
    ).get_json()
    assert answer["record"] and phone.send("POST", "/feed/records", {"lifts": [999]}).status_code == 422
    assert phone.send("POST", "/feed/records", {"lifts": "all"}).status_code == 422
    assert phone.send("POST", "/feed/records", {"lifts": [answer["lift"]]}).status_code == 200
    (post,) = friend.get("/feed")["posts"]
    (record,) = post["records"]
    assert post["title"] == "New record" and post["picture"] is None
    assert (record["name"], record["best"], record["gain"]) == ("Bench press", "85 kg × 5", "5.8") and record["picture"]


# --- stories ---


def test_stories(pair, now):
    phone, friend = pair
    share(phone, post="", story="1", caption="Pump")
    now[0] += 60
    share(phone, post="", story="1")
    (yours,) = phone.get("/stories")["stories"]
    assert yours["yours"] and len(yours["items"]) == 2 and yours["items"][0]["post"]["left"] == "23 hours left"
    (theirs,) = friend.get("/feed/home")["stories"]
    assert theirs["person"]["username"] == "lifter" and not theirs["seen"] and theirs["items"][0]["viewers"] == []
    for item in theirs["items"]:
        friend.send("POST", f"/posts/{item['post']['id']}/seen")
    assert friend.get("/stories")["stories"][0]["seen"] and friend.get("/people/lifter")["storySeen"]
    first = theirs["items"][0]["post"]["id"]
    friend.send("POST", f"/posts/{first}/react", {"kind": "fire"})
    friend.send("POST", f"/posts/{first}/comments", {"words": "Nice"})
    item = phone.get("/stories")["stories"][0]["items"][0]
    assert [(each["person"]["username"], each["reaction"]) for each in item["viewers"]] == [("friend", "fire")]
    assert [each["words"] for each in item["replies"]] == ["Nice"]
    now[0] += 25 * 3600
    assert phone.get("/stories") == {"stories": []} and friend.send("GET", f"/posts/{first}").status_code == 404


# --- keeping it friendly ---


def test_blocking(pair):
    phone, friend = pair
    share(friend)
    found = phone.send("PUT", "/people/friend/block").get_json()
    assert [each["username"] for each in found["blocked"]] == ["friend"] and found["mine"] == found["theirs"] == []
    assert phone.get("/feed")["posts"] == [] and friend.get("/friends")["mine"] == []
    assert "can't share with lifter" in friend.send("POST", "/friends", {"username": "lifter"}).get_json()["error"]
    assert "Unblock them" in phone.send("POST", "/friends", {"username": "friend"}).get_json()["error"]
    assert phone.send("DELETE", "/people/friend/block").get_json()["blocked"] == []
    assert phone.send("DELETE", "/people/friend/block").status_code == 404
    for nobody in ("lifter", "nobody"):
        assert phone.send("PUT", f"/people/{nobody}/block").status_code == 404


def test_reporting(pair, app):
    phone, friend = pair
    share(phone)
    post = friend.get("/feed")["posts"][0]["id"]
    comment = phone.send("POST", f"/posts/{post}/comments", {"words": "Rude"}).get_json()["comments"][0]["id"]
    assert friend.send("POST", "/report", {"kind": "post", "id": post, "reason": "nah"}).status_code == 422
    for wrong in (
        {"kind": "user", "id": 1},
        {"kind": "post", "id": "1"},
        {"kind": "post", "id": 999, "reason": "mean"},
    ):
        assert friend.send("POST", "/report", wrong).status_code == 404
    assert phone.send("POST", "/report", {"kind": "post", "id": post, "reason": "mean"}).status_code == 404  # your own
    assert friend.send("POST", "/report", {"kind": "comment", "id": comment, "reason": "mean"}).status_code == 200
    assert (
        friend.send("POST", "/report", {"kind": "post", "id": post, "reason": "fake", "block": True}).status_code == 200
    )
    conn = db.connect(app.config["DATABASE"])
    assert conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 2
    conn.close()
    assert [each["username"] for each in friend.get("/friends")["blocked"]] == ["lifter"]
