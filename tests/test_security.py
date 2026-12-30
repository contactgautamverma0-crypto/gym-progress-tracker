"""Nobody gets at anyone else's things by changing an address or sending a form.

These go through every address the app has, so a new page is checked as soon as
it's added: it has to be on the short list of public ones or need an account.
"""

import re
import time

import pytest
from conftest import TODAY, google_email

from gym_tracker import api, db, posts

# What anyone can open: signing in, the installable app's files and the credits.
PUBLIC = {
    "accounts.google_callback",
    "accounts.google_start",
    "accounts.local_login",
    "accounts.login",
    "accounts.logout",
    "accounts.signup",
    "accounts.welcome",
    "accounts.link_account",
    "pwa.barcode_reader",
    "pwa.credits",
    "pwa.get_app",
    "pwa.manifest",
    "pwa.model_file",
    "pwa.offline",
    "pwa.privacy",
    "pwa.runtime",
    "pwa.service_worker",
    "pwa.terms",
    "static",
}
VALUES = {
    "username": "alice",
    "day": TODAY.isoformat(),
    "slug": "bench-press",
    "food_id": "1",
    "name": "x",
    "filename": "x",
    "weekday": "4",
    "kind": "post",
}


def text(response):
    return response.get_data(as_text=True)


def addresses(app, method):
    """Every address that takes this method, filled in with someone else's things."""
    found = []
    for rule in app.url_map.iter_rules():
        if method in rule.methods and rule.endpoint not in PUBLIC:
            path = re.sub(r"<(?:\w+:)?(\w+)>", lambda match: VALUES.get(match.group(1), "1"), rule.rule)
            found.append(path)
    assert len(found) > 15
    return found


def everything(app, name):
    """All that's stored about someone."""
    conn = db.connect(app.config["DATABASE"])
    user = conn.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()
    found = {"user": tuple(user)}
    for table in (
        "exercises",
        "food_entries",
        "food_targets",
        "pictures",
        "banners",
        "cardio",
        "plan_days",
        "posts",
        "comments",
        "blocks",
    ):
        rows = conn.execute(f"SELECT * FROM {table} WHERE user_id = ?", (user["id"],)).fetchall()
        found[table] = [tuple(row) for row in rows]
    found["sets"] = [
        tuple(row)
        for row in conn.execute(
            "SELECT s.* FROM sets s JOIN exercises e ON e.id = s.exercise_id WHERE e.user_id = ?", (user["id"],)
        )
    ]
    found["shares"] = [tuple(row) for row in conn.execute("SELECT * FROM shares WHERE owner_id = ?", (user["id"],))]
    conn.close()
    return found


@pytest.fixture
def alice(app, make_browser):
    """Someone with a bit of everything."""
    browser = make_browser("alice")
    browser.log(exercise="Alices secret lift", weight="123.5", session_date=TODAY.isoformat())
    browser.post("/about-you", {"bodyweight": "91.37", "height_feet": "5", "height_inches": "11", "age": "31"})
    browser.post("/plan/4", {"parts": "back", "exercise": "Alices planned lift"})
    browser.post("/cardio", {"kind": "run", "minutes": "47", "session_date": TODAY.isoformat()})
    browser.post("/food/targets", {"kcal": "2345", "protein": "150", "carbs": "", "fat": ""})
    conn = db.connect(app.config["DATABASE"])
    user = db.find_user(conn, "alice")
    db.set_picture(conn, user.id, b"alices picture")
    db.add_food_entry(
        conn,
        user.id,
        eaten_on=TODAY,
        meal="lunch",
        food_id="x",
        name="Alices lunch",
        grams=100,
        portion="",
        nutrients={"kcal": 100},
    )
    with conn:
        conn.execute("UPDATE users SET feed_joined = ? WHERE username = 'alice'", (TODAY.isoformat(),))
    post_id = posts.add(conn, user.id, time.time(), caption="Alices post", picture=b"alices picture")
    posts.add(conn, user.id, time.time(), story=True, caption="Alices story", picture=b"alices picture")
    posts.add_comment(conn, user.id, post_id, "Alices comment", time.time())
    conn.close()
    return browser


SECRETS = ("Alices", "123.5", "91.37", "2345", "alices picture", google_email("alice"))


def test_without_an_account_every_page_sends_you_to_the_login_page(app, guest, alice):
    for path in addresses(app, "GET"):
        response = guest.get(path)
        if path.startswith(api.PREFIX):  # the iPhone app, which can't show a page
            assert response.status_code == 401, path
            continue
        if path.startswith("/join/"):  # an invite opens before you have an account, but only with its real key
            assert response.status_code == 404 and not any(secret in response.text for secret in SECRETS), path
            continue
        assert response.status_code == 302 and response.headers["Location"].startswith("/login"), path
    before = everything(app, "alice")
    for path in addresses(app, "POST"):
        response = guest.post(path, {"username": "alice", "confirm_username": "alice"})
        if path.startswith(api.PREFIX):
            assert response.status_code in (400, 401), path
            continue
        assert response.status_code == 303 and response.headers["Location"].startswith("/login"), path
    assert everything(app, "alice") == before


def test_another_account_never_sees_or_changes_your_things(app, alice, make_browser):
    before = everything(app, "alice")
    assert all(before.values()) or not before["shares"]
    mallory = make_browser("mallory")
    mallory.post("/feed/join", {"answer": "yes", "age": "30", "agree": "1"})
    for path in addresses(app, "GET"):
        page = text(mallory.get(path))
        for secret in SECRETS:
            assert secret not in page, (path, secret)
    for path in ("/people/alice", "/people/alice/picture", "/exercises/1", f"/workouts/{TODAY}/edit"):
        assert mallory.get(path).status_code == 404, path
    form = {
        "username": "alice",
        "confirm_username": "alice",
        "session_date": "2026-12-01",
        "weight-1": "1",
        "reps-1": "1",
        "exercise-1": "Hacked",
        "equipment": "other",
        "user_id": "1",
        "owner_id": "1",
        "id": "1",
        "body": "Hacked",
        "kind": "fire",
        "reason": "mean",
    }
    for path in addresses(app, "POST"):
        if path != "/account/delete":  # only ever deletes whoever is logged in, so it's last
            mallory.post(path, form)
    mallory.post("/account/delete", {**form, "confirm_username": "mallory"})
    assert everything(app, "alice") == before


def test_another_website_cant_send_forms_as_you(app, alice):
    before = everything(app, "alice")
    for path in addresses(app, "POST"):
        response = alice.client.post(path, data={"confirm_username": "alice"}, follow_redirects=True)
        if path.startswith(api.PREFIX):  # takes the app's key, never a cookie, so there's nothing to forge
            assert response.status_code in (400, 401), path
            continue
        assert "nothing was saved" in text(response), path
    assert everything(app, "alice") == before


def test_a_made_up_session_gets_you_nowhere(app, alice):
    client = app.test_client()
    for cookie in ("1", "eyJ1c2VyX2lkIjoxfQ.aaaaaa.bbbbbbbbbbbbbbbbbbbbbbbbbbb", "null"):
        client.set_cookie("session", cookie)
        assert client.get("/account").headers["Location"].startswith("/login")


def test_files_outside_the_app_cant_be_fetched(app, guest):
    for path in (
        "/static/../../instance/gym.db",
        "/static/..%2f..%2finstance/gym.db",
        "/static/%2e%2e/%2e%2e/instance/secret_key",
        "/instance/gym.db",
        "/gym.db",
        "/.git/config",
        "/.env",
        "/food-model/..%2f..%2fgym.db",
        "/runtime/ort/..%2f..%2f..%2fgym.db",
    ):
        assert guest.get(path).status_code in (404, 400, 302, 308), path
