import re
from datetime import date

import pytest

from gym_tracker.web import create_app

TODAY = date(2026, 12, 11)  # a Friday
PASSWORD = "correct horse battery"
# Real accounts use 600,000 rounds. The tests don't need to be slow to be right.
FAST_HASH = "pbkdf2:sha256:1000"


@pytest.fixture
def app(tmp_path):
    return create_app(
        {
            "DATABASE": str(tmp_path / "test.db"),
            "SECRET_KEY": "test-secret",
            "TESTING": True,
            "TODAY": TODAY,
            "PASSWORD_HASH_METHOD": FAST_HASH,
        }
    )


class Browser:
    """A test client that sends the CSRF token with every form, like a real browser would."""

    def __init__(self, client):
        self.client = client
        self._token = None

    def token(self):
        if self._token is None:
            # Logged out, this lands on the login or sign-up page, which has a form too.
            page = self.client.get("/log", follow_redirects=True)
            self._token = re.search(r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)).group(1)
        return self._token

    def get(self, path, **kwargs):
        return self.client.get(path, **kwargs)

    def post(self, path, data=None, **kwargs):
        form = {"csrf_token": self.token()}
        form.update(data or {})
        response = self.client.post(path, data=form, **kwargs)
        if path in ("/signup", "/login", "/logout", "/account/password", "/account/delete"):
            self._token = None  # these can start a new session, with a new token
        return response

    def log(self, follow=True, **fields):
        form = {
            "exercise": "Back squat",
            "session_date": "2026-12-01",
            "weight": "100",
            "reps": "5",
            "sets": "1",
        }
        form.update(fields)
        return self.post("/log", form, follow_redirects=follow)

    def signup(self, username="lifter", password=PASSWORD, confirm=None, follow=False, **extra):
        form = {"username": username, "password": password, "confirm": password if confirm is None else confirm}
        form.update(extra)
        return self.post("/signup", form, follow_redirects=follow)

    def login(self, username="lifter", password=PASSWORD, follow=False, **extra):
        form = {"username": username, "password": password}
        form.update(extra)
        return self.post("/login", form, follow_redirects=follow)

    def logout(self, follow=False):
        return self.post("/logout", follow_redirects=follow)


@pytest.fixture
def guest(app):
    """Someone who isn't logged in."""
    return Browser(app.test_client())


@pytest.fixture
def browser(guest):
    """Someone logged in to a new account called "lifter"."""
    response = guest.signup()
    assert response.status_code == 303, response.get_data(as_text=True)
    return guest


@pytest.fixture
def make_browser(app):
    """More people, each in their own browser."""

    def make(username=None, password=PASSWORD):
        person = Browser(app.test_client())
        if username:
            assert person.signup(username, password).status_code == 303
        return person

    return make
