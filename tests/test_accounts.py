import re
import sqlite3
from datetime import date
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from conftest import CLIENT_ID, CLIENT_SECRET, FAST_HASH, PASSWORD, TODAY, Browser, google_email

from gym_tracker import accounts, auth, csrf, db, google_auth
from gym_tracker.web import create_app, is_loopback_host


def text(response):
    return response.get_data(as_text=True)


def database(app):
    return db.connect(app.config["DATABASE"])


def flashed(browser, response):
    """The page a redirect lands on, with its messages."""
    assert response.status_code in (302, 303), text(response)
    return text(browser.get(response.headers["Location"]))


def logged_in(browser):
    return browser.get("/").status_code == 200


def add_password_account(app, username="gautam", password=PASSWORD):
    """An account made with a password, before Google sign-in, with one set logged."""
    conn = database(app)
    user, _ = db.create_user(conn, username, auth.hash_password(password, FAST_HASH), TODAY)
    conn.execute("INSERT INTO exercises (user_id, key, name) VALUES (?, 'deadlift', 'Deadlift')", (user.id,))
    conn.execute(
        "INSERT INTO sets (exercise_id, session_date, weight, reps) VALUES (last_insert_rowid(), '2026-12-01', 140, 5)"
    )
    conn.commit()
    conn.close()
    return user


# --- getting in ---


def test_logged_out_visitors_go_to_the_login_page(guest, make_browser):
    assert guest.get("/").headers["Location"] == "/login"
    make_browser("first")
    assert guest.get("/").headers["Location"] == "/login"


def test_the_login_page_offers_google_and_asks_for_no_password(guest):
    page = text(guest.get("/login"))
    assert 'href="/login/google"' in page and "Continue with Google" in page
    assert "New here? The same button makes your account" in page
    assert "never shows your email to anyone" in page
    assert 'type="password"' not in page and "<form" not in page.split("<main", 1)[1].split("</main>")[0]


def test_the_old_sign_up_address_goes_to_the_login_page(guest):
    response = guest.get("/signup?next=/averages")
    assert response.status_code == 301
    assert response.headers["Location"] == "/login?next=/averages"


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


def test_account_pages_need_an_account_too(guest):
    for path in ("/account",):
        assert guest.get(path).headers["Location"].startswith("/login")
    for path in ("/about-you", "/account/username", "/account/logout-everywhere", "/account/delete"):
        response = guest.post(path, {"username": "x", "confirm_username": "x"})
        assert response.status_code == 303 and response.headers["Location"].startswith("/login"), path


def test_a_form_sent_after_logging_out_explains_nothing_was_saved(browser):
    token = browser.token()
    browser.logout()
    response = browser.client.post("/log", data={"csrf_token": browser.token(), "exercise": "Curl"})
    page = text(browser.get(response.headers["Location"]))
    assert "You&#39;re logged out, so nothing was saved." in page
    assert token != browser.token()


def test_pages_say_where_you_were_going(guest):
    assert guest.get("/averages").headers["Location"] == "/login?next=/averages"
    assert guest.get("/log?exercise=Curl").headers["Location"] == "/login?next=/log?exercise%3DCurl"
    assert guest.get("/").headers["Location"] == "/login"
    page = text(guest.get("/login?next=/sharing"))
    assert 'href="/login/google?next=/sharing"' in page


def test_logged_in_people_skip_the_login_pages(browser):
    assert browser.get("/login").headers["Location"] == "/"
    assert browser.get("/login?next=/averages").headers["Location"] == "/averages"
    assert browser.get("/login/google").headers["Location"] == "/"
    assert browser.get("/welcome").headers["Location"] == "/"


# --- signing in with Google for the first time ---


def test_a_new_google_account_chooses_a_username_and_is_logged_in(app, guest):
    callback = guest.google_login("g-123", "gautam.verma@example.com", name="Gautam")
    assert callback.status_code == 303 and callback.headers["Location"] == "/welcome"
    assert not logged_in(guest)  # not until a username is chosen
    page = text(guest.get("/welcome"))
    assert "Welcome, Gautam" in page
    assert "gautam.verma@example.com" in page
    assert 'value="Gautam"' in page  # suggested from their first name, never their email
    response = guest.post("/welcome", {"username": "Gautam"}, follow_redirects=True)
    page = text(response)
    assert "Welcome, Gautam. Your account is ready." in page
    assert "What are you training for?" in page  # asked once, and can be skipped
    assert "set up your workouts" in text(guest.get("/"))
    assert '<span class="account-menu__name">Gautam</span>' in page
    conn = database(app)
    row = conn.execute("SELECT username, google_sub, email, password_hash FROM users").fetchone()
    conn.close()
    assert tuple(row) == ("Gautam", "g-123", "gautam.verma@example.com", db.NO_PASSWORD)


@pytest.mark.parametrize(
    "name, suggestion",
    [
        ("Gautam", "Gautam"),
        ("Kim Lee", "KimLee"),
        ("José", "Jose"),
        ("प्रिया", "lifter"),
        ("Jo", "lifter"),
        ("", "lifter"),
        ("__.Sam", "Sam"),
        ("demo-alex", "lifter"),
        ("A" * 50, "A" * 30),
    ],
)
def test_username_suggestions(app, name, suggestion):
    conn = database(app)
    assert accounts.suggest_username(conn, name) == suggestion
    conn.close()


def test_suggestions_skip_names_that_are_taken(app, make_browser):
    make_browser("sam")
    make_browser("sam2")
    conn = database(app)
    assert accounts.suggest_username(conn, "SAM") == "SAM3"
    conn.close()


def test_suggestions_never_use_the_email_address(guest):
    guest.google_login("g-1", "secret.handle+gym@example.com")
    page = text(guest.get("/welcome"))
    assert 'value="lifter"' in page
    assert page.count("secret.handle") == 1  # only where it says who signed in


@pytest.mark.parametrize(
    "username, message",
    [
        ("", "Choose a username."),
        ("ab", "Use at least 3 characters."),
        ("x" * 31, "Use 30 characters or fewer."),
        ("a b", "Use only letters"),
        ("-sam", "Use only letters"),
        ("demo-me", "Names starting with demo- are kept for the demo lifters."),
    ],
)
def test_username_problems_are_explained(app, guest, username, message):
    guest.google_login("g-1", "someone@example.com")
    response = guest.post("/welcome", {"username": username})
    page = text(response)
    assert response.status_code == 200
    assert message in re.search(r'id="username-error">.*?<span>(.*?)</span>', page, re.S).group(1)
    assert not logged_in(guest)
    conn = database(app)
    assert not db.has_real_users(conn)
    conn.close()


def test_usernames_are_taken_whatever_their_capitals(browser, make_browser):
    other = make_browser()
    other.google_login("g-other", "other@example.com")
    page = text(other.post("/welcome", {"username": "LIFTER"}))
    assert "That username is taken. Try another." in page


def test_the_welcome_page_needs_a_google_sign_in_first(guest):
    page = flashed(guest, guest.get("/welcome"))
    assert "That took too long, so sign in with Google again." in page
    page = flashed(guest, guest.post("/welcome", {"username": "sneaky"}))
    assert "That took too long" in page
    assert not logged_in(guest)


def test_choosing_a_username_has_a_time_limit(guest, monkeypatch):
    clock = [2_000_000.0]
    monkeypatch.setattr(accounts, "_now", lambda: clock[0])
    guest.google_login("g-slow", "slow@example.com")
    clock[0] += 31 * 60
    page = flashed(guest, guest.post("/welcome", {"username": "slowpoke"}))
    assert "That took too long" in page
    assert not logged_in(guest)


def test_sending_the_welcome_form_from_two_tabs_makes_one_account(app, guest, google):
    guest.google_login("g-twice", "twice@example.com")
    with guest.client.session_transaction() as session:
        pending = dict(session[accounts.SESSION_NEW])
    second_tab = Browser(app.test_client(), google)
    with second_tab.client.session_transaction() as session:
        session[accounts.SESSION_NEW] = pending
    assert guest.post("/welcome", {"username": "first"}).status_code == 303
    page = flashed(second_tab, second_tab.post("/welcome", {"username": "second"}))
    assert "Welcome back, first." in page
    conn = database(app)
    assert db.usernames(conn) == ["first"]
    conn.close()


def test_new_accounts_store_no_password(app, browser):
    conn = database(app)
    stored = conn.execute("SELECT password_hash FROM users").fetchone()[0]
    conn.close()
    assert stored == db.NO_PASSWORD
    assert not auth.check_password(stored, "!")


def test_demo_lifters_are_shared_with_new_accounts(app, make_browser):
    conn = database(app)
    db.create_user(conn, "demo-x", db.NO_PASSWORD, TODAY, is_demo=True)
    conn.close()
    person = make_browser("newbie")
    assert "demo-x" in text(person.get("/sharing"))


# --- signing in again ---


def test_logging_out_and_in(browser):
    page = text(browser.logout(follow=True))
    assert "You&#39;ve logged out." in page
    assert not logged_in(browser)
    page = text(browser.login(follow=True))
    assert "Welcome back, lifter." in page
    assert logged_in(browser)


def test_people_are_known_by_their_google_id_not_their_email(app, browser, make_browser):
    browser.logout()
    # The same Google account with a new address is the same person...
    assert browser.login(email="new.address@example.com").headers["Location"] == "/"
    conn = database(app)
    assert db.find_user(conn, "lifter").email == "new.address@example.com"
    conn.close()
    assert "new.address@example.com" in text(browser.get("/account"))
    # ...and a different Google account with the old address is someone new.
    stranger = make_browser()
    callback = stranger.google_login("g-someone-else", google_email("lifter"))
    assert callback.headers["Location"] == "/welcome"


def test_logging_out_needs_a_form_with_the_token(browser):
    assert browser.get("/logout").status_code == 405
    browser.client.post("/logout", data={})  # no token: refused
    assert logged_in(browser)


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
    assert "Secure" not in cookie  # plain http on this computer
    assert "Strict-Transport-Security" not in response.headers


def test_after_signing_in_you_go_where_you_were_going(browser, make_browser):
    browser.logout()
    assert browser.login(next_page="/averages").headers["Location"] == "/averages"
    newcomer = make_browser()
    assert newcomer.signup("newcomer", next_page="/sharing").headers["Location"] == "/about-you?first=1&next=/sharing"
    assert '<a class="about-form__skip" href="/sharing">' in text(newcomer.get("/about-you?first=1&next=/sharing"))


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
        "/login/google",
        "/welcome",
        "/" + "a" * 3000,
        "",
    ],
)
def test_signing_in_never_sends_you_to_another_site(browser, target):
    browser.logout()
    assert browser.login(next_page=target).headers["Location"] == "/"


def test_safe_next():
    assert accounts.safe_next("/exercises/3?x=1") == "/exercises/3?x=1"
    assert accounts.safe_next("/people/sam") == "/people/sam"
    assert accounts.safe_next("/") is None
    assert accounts.safe_next(None) is None
    assert accounts.safe_next(["/averages"]) is None
    assert accounts.safe_next(google_auth.CALLBACK_PATH) is None


# --- the trip to Google and back ---


def query_of(location):
    return {key: values[0] for key, values in parse_qs(urlsplit(location).query).items()}


def test_the_trip_to_google_carries_a_state_a_nonce_and_a_pkce_challenge(guest):
    response = guest.start_google()
    assert response.status_code == 302
    query = query_of(response.headers["Location"])
    assert query["client_id"] == CLIENT_ID
    assert query["redirect_uri"] == "http://localhost/login/google/callback"
    assert query["scope"] == "openid email profile"
    assert query["prompt"] == "select_account"
    assert len(query["state"]) >= 40 and len(query["nonce"]) >= 40
    with guest.client.session_transaction() as session:
        flow = session[accounts.SESSION_FLOW]
    assert flow["state"] == query["state"] and flow["nonce"] == query["nonce"]
    assert 43 <= len(flow["verifier"]) <= 128
    assert google_auth.pkce_challenge(flow["verifier"]) == query["code_challenge"]
    assert "client_secret" not in response.headers["Location"] and CLIENT_SECRET not in response.headers["Location"]


def test_each_trip_to_google_gets_new_secrets(guest):
    first = query_of(guest.start_google().headers["Location"])
    second = query_of(guest.start_google().headers["Location"])
    assert first["state"] != second["state"] and first["nonce"] != second["nonce"]
    assert first["code_challenge"] != second["code_challenge"]


def test_the_code_is_swapped_with_the_secret_and_the_verifier(guest, google):
    guest.signup("checker")
    (sent,) = google.token_requests
    assert sent["client_id"] == CLIENT_ID and sent["client_secret"] == CLIENT_SECRET
    assert sent["grant_type"] == "authorization_code"
    assert sent["redirect_uri"] == "http://localhost/login/google/callback"
    assert len(sent["code_verifier"]) >= 43


def callback(browser, **params):
    return browser.client.get("/login/google/callback?" + urlencode(params))


def test_a_forged_state_is_refused_before_google_is_asked(guest, google):
    start = guest.start_google()
    code, _ = google.authorize(start.headers["Location"], "g-1", "a@example.com")
    page = flashed(guest, callback(guest, state="forged-state", code=code))
    assert "That sign-in took too long or was already used. Try again." in page
    assert google.token_requests == []
    assert not logged_in(guest)


def test_a_sign_in_started_in_another_browser_is_refused(app, guest, google):
    """Login CSRF: someone else's code, sent to your browser, mustn't log you in as them."""
    attacker = Browser(app.test_client(), google)
    start = attacker.start_google()
    code, state = google.authorize(start.headers["Location"], "g-attacker", "attacker@example.com")
    page = flashed(guest, callback(guest, state=state, code=code))
    assert "That sign-in took too long or was already used." in page
    assert google.token_requests == []
    assert not logged_in(guest)


def test_a_sign_in_link_only_works_once(guest, google):
    start = guest.start_google()
    code, state = google.authorize(start.headers["Location"], "g-1", "a@example.com")
    assert callback(guest, state=state, code=code).headers["Location"] == "/welcome"
    page = flashed(guest, callback(guest, state=state, code=code))
    assert "already used" in page
    assert len(google.token_requests) == 1


def test_a_slow_sign_in_is_refused(guest, google, monkeypatch):
    clock = [3_000_000.0]
    monkeypatch.setattr(accounts, "_now", lambda: clock[0])
    start = guest.start_google()
    code, state = google.authorize(start.headers["Location"], "g-1", "a@example.com")
    clock[0] += 11 * 60
    assert "took too long" in flashed(guest, callback(guest, state=state, code=code))
    assert google.token_requests == []


def test_cancelling_at_google(guest):
    start = guest.start_google()
    state = query_of(start.headers["Location"])["state"]
    page = flashed(guest, callback(guest, state=state, error="access_denied"))
    assert "Signing in with Google was cancelled." in page
    page = flashed(guest, callback(guest, error="server_error"))
    assert "Google couldn&#39;t sign you in. Try again." in page


def test_a_code_google_refuses(guest, google):
    start = guest.start_google()
    state = query_of(start.headers["Location"])["state"]
    page = flashed(guest, callback(guest, state=state, code="4/made-up"))
    assert "Google didn&#39;t accept that sign-in. Try again." in page


def test_missing_and_huge_codes(guest, google):
    state = query_of(guest.start_google().headers["Location"])["state"]
    assert "Google didn&#39;t send a sign-in code." in flashed(guest, callback(guest, state=state))
    state = query_of(guest.start_google().headers["Location"])["state"]
    assert "Google didn&#39;t send a sign-in code." in flashed(guest, callback(guest, state=state, code="x" * 5000))
    assert google.token_requests == []


@pytest.mark.parametrize(
    "claims, message",
    [
        ({"iss": "https://evil.example"}, "That sign-in couldn&#39;t be checked."),
        ({"aud": "someone-else.apps.googleusercontent.com"}, "That sign-in couldn&#39;t be checked."),
        ({"aud": [CLIENT_ID, "other"], "azp": "other"}, "That sign-in couldn&#39;t be checked."),
        ({"exp": 1}, "That sign-in couldn&#39;t be checked."),
        ({"nonce": "replayed"}, "That sign-in couldn&#39;t be checked."),
        ({"sub": ""}, "That sign-in couldn&#39;t be checked."),
        ({"email_verified": False}, "email address isn&#39;t verified yet"),
        ({"email": None}, "Google didn&#39;t share an email address"),
    ],
)
def test_id_tokens_that_fail_a_check_are_refused(app, guest, google, claims, message):
    start = guest.start_google()
    code, state = google.authorize(start.headers["Location"], "g-1", "a@example.com", extra=claims)
    page = flashed(guest, callback(guest, state=state, code=code))
    assert message in page
    assert not logged_in(guest)
    with guest.client.session_transaction() as session:
        assert accounts.SESSION_NEW not in session
    conn = database(app)
    assert not db.has_real_users(conn)
    conn.close()


def test_google_being_unreachable_is_explained(guest, monkeypatch):
    def offline(url, data):
        raise google_auth.SignInError("Couldn't reach Google to finish signing in. Try again in a moment.")

    monkeypatch.setattr(google_auth, "post_token", offline)
    start = guest.start_google()
    state = query_of(start.headers["Location"])["state"]
    page = flashed(guest, callback(guest, state=state, code="4/abc"))
    assert "Couldn&#39;t reach Google to finish signing in." in page


def make_app(tmp_path, **config):
    settings = {
        "DATABASE": str(tmp_path / "other.db"),
        "SECRET_KEY": "test-secret",
        "TESTING": True,
        "TODAY": TODAY,
        "PASSWORD_HASH_METHOD": FAST_HASH,
    }
    settings.update(config)
    return create_app(settings)


def test_online_the_site_address_is_used_and_cookies_need_https(tmp_path, google):
    app = make_app(tmp_path, GOOGLE=google_auth.Settings(CLIENT_ID, CLIENT_SECRET, "https://gym.example.com"))
    client = app.test_client()
    client.environ_base.update({"wsgi.url_scheme": "https", "HTTP_HOST": "gym.example.com"})
    person = Browser(client, google)
    start = person.start_google()
    assert query_of(start.headers["Location"])["redirect_uri"] == "https://gym.example.com/login/google/callback"
    assert start.headers["Strict-Transport-Security"] == "max-age=31536000"
    assert "Secure" in start.headers["Set-Cookie"]
    response = person.signup("online")
    assert response.status_code == 303 and "Secure" in response.headers["Set-Cookie"]


def test_without_google_set_up_nobody_can_log_in(tmp_path):
    app = make_app(tmp_path, GOOGLE=None)
    client = app.test_client()
    page = text(client.get("/login"))
    assert "Google sign-in isn&#39;t set up here yet, so nobody can log in." in page
    assert "python -m gym_tracker --setup-google" in page
    response = client.get("/login/google")
    assert response.headers["Location"] == "/login"
    assert "isn&#39;t set up here yet." in text(client.get("/login"))
    assert client.get("/login/google/callback?state=x&code=y").status_code == 404
    with client.session_transaction() as session:
        session["_csrf_token"] = "t"
    assert client.post("/login/local", data={"csrf_token": csrf.mask_token("t"), "username": "sam"}).status_code == 404


def test_local_sign_in_is_off_when_google_is_set_up(guest):
    assert guest.post("/login/local", {"username": "sam"}).status_code == 404


# --- moving an account from before Google sign-in ---


def test_an_old_password_account_can_be_moved_to_google(app, guest):
    add_password_account(app)
    guest.google_login("g-gautam", "gautam@example.com")
    page = text(guest.get("/welcome"))
    assert "Already have an account from before Google sign-in?" in page
    response = guest.post("/welcome/link", {"link_username": "Gautam", "link_password": PASSWORD})
    page = flashed(guest, response)
    assert "Your Google account now signs in to gautam." in page
    assert ">Deadlift</a>" in page
    conn = database(app)
    row = conn.execute("SELECT google_sub, email, password_hash FROM users").fetchone()
    conn.close()
    assert tuple(row) == ("g-gautam", "gautam@example.com", db.NO_PASSWORD)
    guest.logout()
    assert guest.login(sub="g-gautam", email="gautam@example.com").headers["Location"] == "/"
    # Moved accounts are no longer offered.
    stranger = Browser(app.test_client(), guest.google)
    stranger.google_login("g-new", "new@example.com")
    assert "Already have an account" not in text(stranger.get("/welcome"))


def test_moving_isnt_offered_without_old_accounts(guest):
    guest.google_login("g-1", "a@example.com")
    assert "Already have an account" not in text(guest.get("/welcome"))


def test_moving_an_account_needs_its_password(app, guest):
    add_password_account(app)
    guest.google_login("g-1", "a@example.com")
    wrong = text(guest.post("/welcome/link", {"link_username": "gautam", "link_password": "wrong password"}))
    unknown = text(guest.post("/welcome/link", {"link_username": "nobody", "link_password": PASSWORD}))
    message = "That username and password don&#39;t match an account from before Google sign-in."
    assert message in wrong and message in unknown
    assert '<details class="auth__help auth__link" open>' in wrong
    assert 'value="gautam"' in wrong
    for box in re.findall(r'<input[^>]*type="password"[^>]*>', wrong):
        assert "value=" not in box  # passwords are never sent back
    empty = text(guest.post("/welcome/link", {"link_username": "", "link_password": ""}))
    assert "Enter the username of your old account." in empty and "Enter its password." in empty
    assert not logged_in(guest)


def test_an_unknown_username_takes_as_much_work_as_a_wrong_password(app, guest, monkeypatch):
    add_password_account(app)
    guest.google_login("g-1", "a@example.com")
    checked = []
    real_check = auth.check_password
    monkeypatch.setattr(
        auth, "check_password", lambda stored, password: checked.append(stored) or real_check(stored, password)
    )
    guest.post("/welcome/link", {"link_username": "nobody", "link_password": "a password"})
    guest.post("/welcome/link", {"link_username": "gautam", "link_password": "a password"})
    assert len(checked) == 2
    assert all(stored.startswith("pbkdf2:sha256:1000$") for stored in checked)


def test_five_wrong_passwords_lock_the_old_account_for_fifteen_minutes(app, guest, monkeypatch):
    add_password_account(app)
    clock = [1_000_000.0]
    monkeypatch.setattr(accounts, "_now", lambda: clock[0])
    guest.google_login("g-1", "a@example.com")
    for _ in range(5):
        guest.post("/welcome/link", {"link_username": "gautam", "link_password": "wrong password"})
        clock[0] += 10
    page = text(guest.post("/welcome/link", {"link_username": "gautam", "link_password": PASSWORD}))
    assert "Too many wrong passwords for that username. Wait 15 minutes, then try again." in page
    clock[0] += 15 * 60
    guest.google_login("g-1", "a@example.com")  # the sign-in itself only lasts 30 minutes
    assert guest.post("/welcome/link", {"link_username": "gautam", "link_password": PASSWORD}).status_code == 303


def test_demo_and_google_accounts_cant_be_taken_over(app, guest, make_browser):
    make_browser("taken")
    conn = database(app)
    db.create_user(conn, "demo-x", db.NO_PASSWORD, TODAY, is_demo=True)
    conn.close()
    add_password_account(app, "oldie")
    guest.google_login("g-thief", "thief@example.com")
    for username in ("demo-x", "taken"):
        page = text(guest.post("/welcome/link", {"link_username": username, "link_password": "!"}))
        assert "don&#39;t match" in page
    assert not logged_in(guest)


def test_a_google_account_that_already_has_an_account_cant_move_another(app, guest, google):
    add_password_account(app)
    guest.google_login("g-dup", "dup@example.com")
    other_tab = Browser(app.test_client(), google)
    other_tab.signup("already", sub="g-dup", email="dup@example.com")
    page = flashed(guest, guest.post("/welcome/link", {"link_username": "gautam", "link_password": PASSWORD}))
    assert "That took too long, so sign in with Google again." in page
    conn = database(app)
    assert db.find_user(conn, "gautam").email is None
    conn.close()


def test_the_reset_password_tool_still_works_for_old_accounts(app):
    user = add_password_account(app)
    conn = database(app)
    assert db.has_password_accounts(conn)
    db.set_password(conn, user.id, auth.hash_password("brand new password", FAST_HASH))
    assert auth.check_password(db.password_hash(conn, user.id), "brand new password")
    conn.close()


# --- signing in on this computer, without Google ---


@pytest.fixture
def local(local_app):
    return Browser(local_app.test_client())


def test_local_sign_in_with_just_a_username(local_app, local):
    page = text(local.get("/login"))
    assert 'action="/login/local"' in page and "Continue with Google" not in page
    assert "on this computer a username is all you need" in page
    page = text(local.post("/login/local", {"username": "Gautam"}, follow_redirects=True))
    assert "Welcome, Gautam. Your account is ready." in page
    assert "This account signs in on this computer with just its username." in text(local.get("/account"))
    local.logout()
    assert "Type yours to carry on" in text(local.get("/login"))
    page = text(local.post("/login/local", {"username": "  GAUTAM "}, follow_redirects=True))
    assert "Welcome back, Gautam." in page
    conn = database(local_app)
    assert db.usernames(conn) == ["Gautam"]
    conn.close()


@pytest.mark.parametrize(
    "username, message",
    [("", "Choose a username."), ("a b", "Use only letters"), ("demo-alex", "kept for the demo lifters")],
)
def test_local_sign_in_problems(local, username, message):
    page = text(local.post("/login/local", {"username": username}))
    assert message in page
    assert local.get("/").status_code == 302


def test_local_sign_in_doesnt_let_you_in_as_a_demo_lifter(local_app, local):
    conn = database(local_app)
    db.create_user(conn, "demo-x", db.NO_PASSWORD, TODAY, is_demo=True)
    conn.close()
    assert "kept for the demo lifters" in text(local.post("/login/local", {"username": "demo-x"}))
    assert local.get("/").status_code == 302


def test_local_sign_in_keeps_where_you_were_going(local):
    page = text(local.get("/login?next=/averages"))
    assert '<input type="hidden" name="next" value="/averages">' in page
    form = {"username": "sam", "next": "/averages"}
    assert local.post("/login/local", form).headers["Location"] == "/about-you?first=1&next=/averages"
    local.logout()
    assert local.post("/login/local", form).headers["Location"] == "/averages"


def test_local_sign_in_only_answers_this_computer(local_app):
    """Stops another website reaching it through a domain that points at 127.0.0.1."""
    client = local_app.test_client()
    for host in ("127.0.0.1:8000", "localhost:8000", "LOCALHOST", "[::1]:8000", "127.0.0.1"):
        assert client.get("/login", headers={"Host": host}).status_code == 200, host
    for host in ("evil.example", "evil.example:8000", "127.0.0.1.evil.example", "[::2]:8000", "192.168.1.5:8000"):
        assert client.get("/login", headers={"Host": host}).status_code == 400, host
    # Turned away before anything else looks at the request, even a form.
    response = client.post("/login/local", data={"username": "sam"}, headers={"Host": "evil.example"})
    assert response.status_code == 400
    conn = database(local_app)
    assert not db.has_real_users(conn)
    conn.close()


def test_servers_answer_any_host(guest):
    assert guest.get("/login", headers={"Host": "you.pythonanywhere.com"}).status_code == 200


def test_is_loopback_host():
    assert is_loopback_host("localhost") and is_loopback_host("127.0.0.1:5000") and is_loopback_host("[::1]")
    assert not is_loopback_host("") and not is_loopback_host("[::1") and not is_loopback_host("::1:80:90")


# --- the account page ---


def test_account_page(browser):
    browser.log(sets="3")
    page = text(browser.get("/account"))
    assert "Settings</h1>" in page and "Your details and goal" in page
    assert "1 workout and 3 sets logged." in page
    assert 'href="/about-you"' in page
    assert 'name="in_averages" type="checkbox" value="1" checked' in text(browser.get("/about-you"))
    assert "You sign in with Google as" in page and google_email("lifter") in page
    assert 'type="password"' not in page


def test_your_email_is_never_shown_to_other_people(app, browser, make_browser):
    friend = make_browser("friend")
    browser.post("/sharing", {"username": "friend"})
    for path in ("/", "/sharing", "/averages", "/people/lifter"):
        assert google_email("lifter") not in text(friend.get(path)), path


def test_saving_bodyweight_and_height(app, browser):
    page = text(
        browser.post(
            "/about-you",
            {"bodyweight": "80,5", "height_feet": "5", "height_inches": "9", "in_averages": "1"},
            follow_redirects=True,
        )
    )
    assert "Saved your details." in page and "80.5 kg" in page
    page = text(browser.get("/about-you"))
    assert (
        'value="80.5"' in page
        and 'name="height_feet" type="number" inputmode="numeric" step="1" min="4" max="7" value="5"' in page
    )
    assert "175 cm" in page
    conn = database(app)
    user = db.find_user(conn, "lifter")
    assert (user.bodyweight, user.height, user.in_averages) == (80.5, 69, True)
    browser.post("/about-you", {"bodyweight": "", "height_feet": "", "height_inches": ""})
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
    response = browser.post("/about-you", form)
    page = text(response)
    assert response.status_code == 200
    assert message in page
    assert "Nothing was saved." in page
    assert 'value="heavy"' not in page and 'value="5.5"' not in page
    conn = database(app)
    assert db.find_user(conn, "lifter").bodyweight is None
    conn.close()


def test_changing_your_username(app, browser, make_browser):
    friend = make_browser("friend")
    browser.post("/sharing", {"username": "friend"})

    def change(username):
        return text(browser.post("/account/username", {"username": username}, follow_redirects=True))

    assert "That username is taken. Try another." in change("FRIEND")
    assert "That&#39;s already your username." in change("lifter")
    assert "Use only letters" in change("bad name")
    assert 'value="bad name"' in change("bad name")
    assert "kept for the demo lifters" in change("demo-lifter")
    page = change("Lifter.Two")
    assert "Your username is now Lifter.Two." in page
    assert '<span class="account-menu__name">Lifter.Two</span>' in page
    # Sharing follows the account, not the name.
    assert "Lifter.Two" in text(friend.get("/sharing"))
    assert friend.get("/people/lifter.two").status_code in (200, 302)
    assert friend.get("/people/lifter").status_code == 404
    # Changing only the capitals is allowed.
    assert "Your username is now LIFTER.TWO." in change("LIFTER.TWO")


def test_logging_out_everywhere_else(app, browser, google):
    phone = Browser(app.test_client(), google)
    phone.login()
    assert logged_in(phone)
    page = flashed(browser, browser.post("/account/logout-everywhere"))
    assert "Logged out of every other browser and device." in page
    assert logged_in(browser)
    assert not logged_in(phone)


def test_deleting_the_account(app, browser, make_browser):
    browser.log(sets="2")
    friend = make_browser("friend")
    friend.post("/sharing", {"username": "lifter"})
    browser.post("/sharing", {"username": "friend"})

    page = text(browser.post("/account/delete", {"confirm_username": "friend"}))
    assert "That isn&#39;t your username. Type lifter to delete your account." in page
    page = text(browser.post("/account/delete", {"confirm_username": ""}))
    assert "Type your username to delete your account." in page
    assert logged_in(browser)

    page = text(browser.post("/account/delete", {"confirm_username": " LIFTER "}, follow_redirects=True))
    assert "Deleted the account lifter and all its workouts." in page
    assert not logged_in(browser)
    conn = database(app)
    assert db.find_user(conn, "lifter") is None
    assert conn.execute("SELECT COUNT(*) FROM sets").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM shares").fetchone()[0] == 0
    conn.close()
    assert "Nobody has shared their progress with you yet." in text(friend.get("/sharing"))
    # The same Google account can start again with a fresh account.
    assert browser.signup().status_code == 303


def test_a_deleted_account_is_logged_out_everywhere(app, browser, google):
    other = Browser(app.test_client(), google)
    other.login()
    browser.post("/account/delete", {"confirm_username": "lifter"})
    assert not logged_in(other)


def test_odd_and_huge_inputs_are_handled(browser, make_browser):
    assert browser.post("/account/username", {"username": "x" * 5000}).status_code == 200
    assert browser.post("/account/delete", {"confirm_username": "x" * 5000}).status_code == 200
    person = make_browser()
    person.google_login("g-odd", "odd@example.com")
    assert person.post("/welcome", {"username": "x" * 5000}).status_code == 200
    page = text(person.post("/welcome/link", {"link_username": "x" * 5000, "link_password": "y" * 5000}))
    assert "don&#39;t match" in page and "x" * 61 not in page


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
    assert "There are already workouts here from before accounts were added." in text(guest.get("/login"))
    guest.google_login("g-first", "first@example.com")
    assert "They'll move into the account you make now." in text(guest.get("/welcome"))
    page = text(guest.post("/welcome", {"username": "Gautam"}, follow_redirects=True))
    assert "The workouts logged before accounts existed are in it." in page
    assert ">Deadlift</a>" in text(guest.get("/"))
    second = make_browser("second")
    assert "set up your workouts" in text(second.get("/"))


def test_today_is_used_for_the_join_date(app, browser):
    conn = database(app)
    assert db.find_user(conn, "lifter").created_on == date(2026, 12, 11)
    conn.close()
