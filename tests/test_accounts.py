import re
import sqlite3
from datetime import date

import pytest
from conftest import PASSWORD, TODAY, Browser

from gym_tracker import accounts, auth, db


def text(response):
    return response.get_data(as_text=True)


def database(app):
    return db.connect(app.config["DATABASE"])


# --- getting in ---


def test_first_visit_goes_to_sign_up_then_to_log_in_once_accounts_exist(guest, make_browser):
    assert guest.get("/").headers["Location"] == "/signup"
    make_browser("first")
    assert guest.get("/").headers["Location"] == "/login"


def test_every_workout_page_needs_an_account(app, guest, make_browser):
    owner = make_browser("owner")
    owner.log()
    for rule in app.url_map.iter_rules():
        if rule.endpoint.split(".")[0] not in ("main", "social"):
            continue
        path = rule.rule.replace("<int:exercise_id>", "1").replace("<int:set_id>", "1").replace("<username>", "owner")
        if "GET" in rule.methods:
            response = guest.get(path)
            assert response.status_code == 302, path
            assert response.headers["Location"].startswith("/login"), path
        if "POST" in rule.methods:
            response = guest.post(path, {"exercise": "Hack", "username": "owner", "equipment": "other"})
            assert response.status_code == 303, path
            assert response.headers["Location"].startswith("/login"), path
    # Nothing was changed by any of those.
    conn = database(app)
    owner_id = db.find_user(conn, "owner").id
    assert len(db.export_rows(conn, owner_id)) == 1
    assert db.list_exercises(conn, owner_id)[0].equipment == "barbell"
    conn.close()


def test_a_form_sent_after_logging_out_explains_nothing_was_saved(browser):
    token = browser.token()
    browser.logout()
    response = browser.client.post("/log", data={"csrf_token": browser.token(), "exercise": "Curl"})
    page = text(browser.get(response.headers["Location"]))
    assert "You&#39;re logged out, so nothing was saved." in page
    assert token != browser.token()


def test_pages_say_where_you_were_going(guest, make_browser):
    make_browser("someone")
    assert guest.get("/averages").headers["Location"] == "/login?next=/averages"
    assert guest.get("/log?exercise=Curl").headers["Location"] == "/login?next=/log?exercise%3DCurl"
    assert guest.get("/").headers["Location"] == "/login"


# --- signing up ---


def test_signing_up_logs_you_in(guest):
    response = guest.signup("Gautam", follow=True)
    page = text(response)
    assert "Welcome, Gautam. Your account is ready." in page
    assert "Start with your first set" in page
    assert '<span class="account-menu__name">Gautam</span>' in page


@pytest.mark.parametrize(
    "username, password, confirm, field, message",
    [
        ("", PASSWORD, PASSWORD, "username", "Choose a username."),
        ("a b", PASSWORD, PASSWORD, "username", "Use only letters"),
        ("sam", "short", "short", "password", "Use at least 8 characters."),
        ("sam", "password1", "password1", "password", "That password is too easy to guess."),
        ("sam", PASSWORD, "something else", "confirm", "The passwords don"),
        ("sam", "zzzzzzzzzz", "zzzzzzzzzz", "password", "That password is too easy to guess."),
        ("samsamsam", "samsamsam", "samsamsam", "password", "Don&#39;t use your username"),
        ("sam12345", "SAM12345", "SAM12345", "password", "Don&#39;t use your username"),
    ],
)
def test_sign_up_problems_are_explained(app, guest, username, password, confirm, field, message):
    response = guest.signup(username, password, confirm)
    page = text(response)
    assert response.status_code == 200
    assert message in re.search(rf'id="{field}-error">.*?<span>(.*?)</span>', page, re.S).group(1)
    assert f'value="{username}"' in page if username else True
    for box in re.findall(r'<input[^>]*type="password"[^>]*>', page):
        assert "value=" not in box  # passwords are never sent back
    conn = database(app)
    assert not db.has_real_users(conn)
    conn.close()


def test_usernames_are_taken_whatever_their_capitals(browser, make_browser):
    other = make_browser()
    page = text(other.signup("LIFTER"))
    assert "That username is taken. Try another." in page


def test_passwords_are_stored_scrambled(app, browser):
    conn = database(app)
    stored = conn.execute("SELECT password_hash FROM users").fetchone()[0]
    conn.close()
    assert stored.startswith("pbkdf2:sha256:1000$")
    assert PASSWORD not in stored


def test_logged_in_people_skip_the_login_and_sign_up_pages(browser):
    assert browser.get("/login").headers["Location"] == "/"
    assert browser.get("/signup").headers["Location"] == "/"
    assert browser.get("/login?next=/averages").headers["Location"] == "/averages"


# --- logging in and out ---


def test_logging_out_and_in(browser):
    page = text(browser.logout(follow=True))
    assert "You&#39;ve logged out." in page
    assert browser.get("/").status_code == 302
    page = text(browser.login(follow=True))
    assert "Welcome back, lifter." in page
    assert browser.get("/").status_code == 200


def test_usernames_are_case_insensitive_when_logging_in(browser):
    browser.logout()
    assert browser.login("  LiFtEr ").headers["Location"] == "/"


def test_logging_out_needs_a_form_with_the_token(browser):
    assert browser.get("/logout").status_code == 405
    browser.client.post("/logout", data={})  # no token: refused
    assert browser.get("/").status_code == 200


def test_wrong_username_and_wrong_password_get_the_same_message(browser):
    browser.logout()
    wrong_password = text(browser.login("lifter", "not my password"))
    wrong_username = text(browser.login("nobody", PASSWORD))
    message = "That username and password don&#39;t match. Check them and try again."
    assert message in wrong_password and message in wrong_username
    assert 'value="lifter"' in wrong_password
    assert browser.get("/").status_code == 302


def test_an_unknown_username_takes_as_much_work_as_a_wrong_password(browser, monkeypatch):
    browser.logout()
    checked = []
    real_check = auth.check_password
    monkeypatch.setattr(
        auth, "check_password", lambda stored, password: checked.append(stored) or real_check(stored, password)
    )
    browser.login("nobody", "a password")
    browser.login("lifter", "a password")
    assert len(checked) == 2
    assert all(stored.startswith("pbkdf2:sha256:1000$") for stored in checked)


def test_empty_login_fields_are_explained(browser):
    browser.logout()
    page = text(browser.login("", ""))
    assert "Enter your username." in page and "Enter your password." in page


def test_five_wrong_passwords_lock_the_username_for_fifteen_minutes(browser, monkeypatch):
    browser.logout()
    clock = [1_000_000.0]
    monkeypatch.setattr(accounts, "_now", lambda: clock[0])
    for _ in range(5):
        browser.login("lifter", "wrong password")
        clock[0] += 10
    page = text(browser.login("lifter", PASSWORD))  # even the right password is refused for now
    assert "Too many wrong passwords for that username. Wait 15 minutes, then try again." in page
    clock[0] += 14 * 60
    assert "Wait 1 minute" in text(browser.login("lifter", PASSWORD))
    clock[0] += 60
    assert browser.login("lifter", PASSWORD).status_code == 303
    browser.logout()
    # A good login clears the count, so one more mistake doesn't lock it again.
    page = text(browser.login("lifter", "wrong password"))
    assert "don&#39;t match" in page


def test_the_lock_is_per_username(browser, make_browser, monkeypatch):
    make_browser("other")
    browser.logout()
    monkeypatch.setattr(accounts, "_now", lambda: 5_000_000.0)
    for _ in range(5):
        browser.login("lifter", "wrong password")
    assert browser.login("other", PASSWORD).status_code == 303


def test_logging_in_starts_a_new_session(browser):
    browser.logout()
    before = browser.token()
    browser.login()
    after = browser.token()
    assert before != after


def test_sessions_last_thirty_days(guest):
    response = guest.signup()
    cookie = response.headers["Set-Cookie"]
    assert "Expires=" in cookie and "HttpOnly" in cookie and "SameSite=Lax" in cookie


def test_after_logging_in_you_go_where_you_were_going(browser):
    browser.logout()
    assert browser.login(next="/averages").headers["Location"] == "/averages"
    browser.logout()
    page = text(browser.get("/login?next=/sharing"))
    assert '<input type="hidden" name="next" value="/sharing">' in page


@pytest.mark.parametrize(
    "target",
    [
        "https://evil.example/",
        "//evil.example/",
        "/\\evil.example",
        "\\\\evil.example",
        "/\t/evil.example",
        "/\n/evil.example",
        "javascript:alert(1)",
        "evil.example",
        "/login",
        "/logout",
        "",
    ],
)
def test_logging_in_never_sends_you_to_another_site(browser, target):
    browser.logout()
    assert browser.login(next=target).headers["Location"] == "/"


def test_safe_next():
    assert accounts.safe_next("/exercises/3?x=1") == "/exercises/3?x=1"
    assert accounts.safe_next("/people/sam") == "/people/sam"
    assert accounts.safe_next("/") is None
    assert accounts.safe_next(None) is None


def test_demo_lifters_cant_log_in(app, guest, make_browser):
    make_browser("real")
    conn = database(app)
    db.create_user(conn, "demo-x", db.NO_PASSWORD, TODAY, is_demo=True)
    conn.close()
    page = text(guest.login("demo-x", "!"))
    assert "don&#39;t match" in page


def test_old_password_hashes_are_upgraded_when_you_log_in(app, browser):
    browser.logout()
    app.config["PASSWORD_HASH_METHOD"] = "pbkdf2:sha256:2000"
    browser.login()
    conn = database(app)
    assert conn.execute("SELECT password_hash FROM users").fetchone()[0].startswith("pbkdf2:sha256:2000$")
    conn.close()
    assert browser.get("/").status_code == 200  # still logged in


def test_odd_and_huge_inputs_are_handled(browser):
    browser.logout()
    page = text(browser.login("x" * 5000, "y" * 5000))
    assert "don&#39;t match" in page
    response = Browser(browser.client).signup("x" * 5000, "y" * 5000)
    assert response.status_code == 200


# --- the account page ---


def test_account_page(browser):
    browser.log(sets="3")
    page = text(browser.get("/account"))
    assert "Member since 11 Dec." in page
    assert "1 workout and 3 sets logged." in page
    assert 'name="in_averages" type="checkbox" value="1" checked' in page


def test_saving_bodyweight_and_height(app, browser):
    page = text(
        browser.post(
            "/account/profile",
            {"bodyweight": "80,5", "height_feet": "5", "height_inches": "9", "in_averages": "1"},
            follow_redirects=True,
        )
    )
    assert "Saved your details." in page
    assert (
        'value="80.5"' in page
        and 'name="height_feet" type="number" inputmode="numeric" step="1" min="4" max="7" value="5"' in page
    )
    assert "175 cm" in page
    conn = database(app)
    user = db.find_user(conn, "lifter")
    assert (user.bodyweight, user.height, user.in_averages) == (80.5, 69, True)
    browser.post("/account/profile", {"bodyweight": "", "height_feet": "", "height_inches": ""})
    user = db.find_user(conn, "lifter")
    assert (user.bodyweight, user.height, user.in_averages) == (None, None, False)
    conn.close()


@pytest.mark.parametrize(
    "form, message",
    [
        ({"bodyweight": "heavy"}, "Enter your bodyweight as a number of kg, like 78.5."),
        ({"bodyweight": "12"}, "Bodyweight must be between 30 and 300 kg."),
        ({"bodyweight": "nan"}, "Enter your bodyweight as a number of kg, like 78.5."),
        ({"height_inches": "9"}, "Enter feet as well, like 5 ft 9 in."),
        ({"height_feet": "9"}, "Feet must be a whole number from 4 to 7."),
        ({"height_feet": "5", "height_inches": "12"}, "Inches must be a whole number from 0 to 11."),
        ({"height_feet": "5.5"}, "Feet must be a whole number from 4 to 7."),
        ({"height_feet": "9" * 5000}, "Feet must be a whole number from 4 to 7."),
    ],
)
def test_profile_problems_are_explained(app, browser, form, message):
    response = browser.post("/account/profile", form)
    page = text(response)
    assert response.status_code == 200
    assert message in page
    assert "Nothing was saved." in page
    assert 'value="heavy"' not in page and 'value="5.5"' not in page
    conn = database(app)
    assert db.find_user(conn, "lifter").bodyweight is None
    conn.close()


def test_changing_the_password(browser, make_browser):
    other_browser = Browser(browser.client.application.test_client())
    other_browser.login()
    assert other_browser.get("/").status_code == 200

    def change(current, new, confirm=None):
        return text(
            browser.post(
                "/account/password",
                {
                    "current_password": current,
                    "new_password": new,
                    "confirm_password": new if confirm is None else confirm,
                },
                follow_redirects=True,
            )
        )

    assert "That isn&#39;t your current password." in change("wrong one", "new long password")
    assert "Choose a password that&#39;s different" in change(PASSWORD, PASSWORD)
    assert "The passwords don&#39;t match" in change(PASSWORD, "new long password", "new long passwort")
    assert "Enter your current password." in change("", "new long password")
    assert "Use at least 8 characters." in change(PASSWORD, "short")
    page = change(PASSWORD, "new long password")
    assert "Password changed." in page
    assert browser.get("/").status_code == 200  # this browser stays logged in
    assert other_browser.get("/").status_code == 302  # the other one doesn't
    browser.logout()
    assert "don&#39;t match" in text(browser.login(password=PASSWORD))
    assert browser.login(password="new long password").status_code == 303


def test_deleting_the_account(app, browser, make_browser):
    browser.log(sets="2")
    friend = make_browser("friend")
    friend.post("/sharing", {"username": "lifter"})
    browser.post("/sharing", {"username": "friend"})

    page = text(browser.post("/account/delete", {"delete_password": "wrong"}))
    assert "That isn&#39;t your current password." in page
    page = text(browser.post("/account/delete", {"delete_password": ""}))
    assert "Enter your password to delete your account." in page

    page = text(browser.post("/account/delete", {"delete_password": PASSWORD}, follow_redirects=True))
    assert "Deleted the account lifter and all its workouts." in page
    assert browser.get("/").status_code == 302
    conn = database(app)
    assert db.find_user(conn, "lifter") is None
    assert conn.execute("SELECT COUNT(*) FROM sets").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM shares").fetchone()[0] == 0
    conn.close()
    assert "Nobody has shared their progress with you yet." in text(friend.get("/sharing"))
    assert browser.signup().status_code == 303  # the name is free again


def test_a_deleted_account_is_logged_out_everywhere(app, browser):
    other = Browser(browser.client.application.test_client())
    other.login()
    browser.post("/account/delete", {"delete_password": PASSWORD})
    assert other.get("/").status_code == 302


def test_wrong_passwords_on_the_account_page_count_towards_the_lock(browser, monkeypatch):
    monkeypatch.setattr(accounts, "_now", lambda: 9_000_000.0)
    for _ in range(5):
        browser.post("/account/delete", {"delete_password": "wrong"})
    page = text(browser.post("/account/delete", {"delete_password": PASSWORD}))
    assert "Too many wrong passwords. Wait 15 minutes, then try again." in page
    assert browser.get("/").status_code == 200  # not deleted


# --- databases from before accounts ---


def test_the_first_account_gets_the_workouts_from_before_accounts(app, guest, make_browser):
    old = sqlite3.connect(app.config["DATABASE"])
    old.executescript(
        """
        CREATE TABLE exercises (id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
            equipment TEXT NOT NULL DEFAULT 'barbell' CHECK (equipment IN ('barbell', 'dumbbell', 'other')));
        CREATE TABLE sets (id INTEGER PRIMARY KEY,
            exercise_id INTEGER NOT NULL REFERENCES exercises (id) ON DELETE CASCADE,
            session_date TEXT NOT NULL, weight REAL NOT NULL CHECK (weight > 0), reps INTEGER NOT NULL CHECK (reps > 0),
            is_sample INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT (datetime('now')));
        INSERT INTO exercises (key, name) VALUES ('deadlift', 'Deadlift');
        INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (1, '2026-12-01', 140, 5);
        PRAGMA user_version = 2;
        """
    )
    old.close()
    assert "This tracker already has workouts from before accounts were added." in text(guest.get("/signup"))
    page = text(guest.signup("Gautam", follow=True))
    assert "The workouts you logged before accounts existed are in it." in page
    assert ">Deadlift</a>" in page
    second = make_browser("second")
    assert "Start with your first set" in text(second.get("/"))


def test_today_is_used_for_the_join_date(app, browser):
    conn = database(app)
    assert db.find_user(conn, "lifter").created_on == date(2026, 12, 11)
    conn.close()
