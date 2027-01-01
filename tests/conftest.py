import base64
import json
import re
import secrets
from datetime import date
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from phone import now, phone  # noqa: F401 - fixtures

from gym_tracker import accounts, csrf, google_auth
from gym_tracker.web import create_app

TODAY = date(2026, 12, 11)  # a Friday
PASSWORD = "correct horse battery"
# Real accounts use 600,000 rounds. The tests don't need to be slow to be right.
FAST_HASH = "pbkdf2:sha256:1000"
CLIENT_ID = "test-client.apps.googleusercontent.com"
CLIENT_SECRET = "test-client-secret"
SETTINGS = google_auth.Settings(CLIENT_ID, CLIENT_SECRET)
# Paths after which the session, and so the form token, can change.
NEW_SESSION_PATHS = (
    "/logout",
    "/welcome",
    "/welcome/link",
    "/login/local",
    "/account/logout-everywhere",
    "/account/delete",
)


def make_id_token(claims):
    def part(data):
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'RS256', 'typ': 'JWT'})}.{part(claims)}.c2lnbmF0dXJl"


class FakeGoogle:
    """Stands in for Google's account chooser and token endpoint.

    ``authorize`` plays the person picking their account: it reads the
    address the app sent the browser to and hands back a one-time code.
    ``post_token`` replaces the request to Google and checks everything a
    real token endpoint would: the code, the client, the redirect address
    and the PKCE verifier.
    """

    def __init__(self):
        self.codes = {}
        self.token_requests = []

    def authorize(self, location, sub, email, name="", extra=None):
        query = {key: values[0] for key, values in parse_qs(urlsplit(location).query).items()}
        assert location.startswith(google_auth.AUTH_URL + "?")
        assert query["client_id"] == CLIENT_ID
        assert query["response_type"] == "code"
        assert query["scope"] == "openid email profile"
        assert query["code_challenge_method"] == "S256"
        clock = int(accounts._now())
        token_claims = {
            "iss": "https://accounts.google.com",
            "aud": CLIENT_ID,
            "sub": sub,
            "email": email,
            "email_verified": True,
            "nonce": query["nonce"],
            "iat": clock,
            "exp": clock + 3600,
        }
        if name:
            token_claims["given_name"] = name
        token_claims.update(extra or {})
        token_claims = {key: value for key, value in token_claims.items() if value is not None}
        code = "4/" + secrets.token_urlsafe(16)
        self.codes[code] = (token_claims, query["code_challenge"], query["redirect_uri"])
        return code, query["state"]

    def post_token(self, url, data):
        self.token_requests.append(dict(data))
        assert url == google_auth.TOKEN_URL
        entry = self.codes.pop(data.get("code"), None)  # a code only works once
        if entry is None:
            raise google_auth.SignInError("Google didn't accept that sign-in. Try again.")
        claims, challenge, redirect_uri = entry
        if (
            data.get("client_id") != CLIENT_ID
            or data.get("client_secret") != CLIENT_SECRET
            or data.get("grant_type") != "authorization_code"
            or data.get("redirect_uri") != redirect_uri
            or google_auth.pkce_challenge(data.get("code_verifier", "")) != challenge
        ):
            raise google_auth.SignInError("Google didn't accept that sign-in. Try again.")
        return {"id_token": make_id_token(claims), "access_token": "ya29.test", "token_type": "Bearer"}


@pytest.fixture
def google(monkeypatch):
    fake = FakeGoogle()
    monkeypatch.setattr(google_auth, "post_token", fake.post_token)
    return fake


@pytest.fixture
def app(tmp_path, google):
    return create_app(
        {
            "DATABASE": str(tmp_path / "test.db"),
            "SECRET_KEY": "test-secret",
            "TESTING": True,
            "TODAY": TODAY,
            "PASSWORD_HASH_METHOD": FAST_HASH,
            "GOOGLE": SETTINGS,
            "FOOD_MODEL_DIR": str(tmp_path / "no_food_model"),  # tests add a model when they need one
        }
    )


@pytest.fixture
def local_app(tmp_path):
    """The app run on this computer without Google set up."""
    return create_app(
        {
            "DATABASE": str(tmp_path / "local.db"),
            "SECRET_KEY": "test-secret",
            "TESTING": True,
            "TODAY": TODAY,
            "PASSWORD_HASH_METHOD": FAST_HASH,
            "GOOGLE": None,
            "LOCAL_SIGN_IN": True,
        }
    )


def google_sub(username):
    return f"sub-{username.lower()}"


def google_email(username):
    return f"{username.lower()}@example.com"


class Browser:
    """A test client that sends the CSRF token with every form, like a real browser would."""

    def __init__(self, client, google=None):
        self.client = client
        self.google = google
        self._token = None

    def token(self):
        if self._token is None:
            page = self.client.get("/log", follow_redirects=True)
            match = re.search(r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True))
            if match:
                self._token = match.group(1)
            else:
                # Logged out with Google sign-in, the login page has no form, so the
                # token the next form would get is put in the session directly.
                with self.client.session_transaction() as session:
                    session.setdefault("_csrf_token", secrets.token_urlsafe(16))
                    self._token = csrf.mask_token(session["_csrf_token"])
        return self._token

    def get(self, path, **kwargs):
        return self.client.get(path, **kwargs)

    def post(self, path, data=None, **kwargs):
        form = {"csrf_token": self.token()}
        form.update(data or {})
        response = self.client.post(path, data=form, **kwargs)
        if path in NEW_SESSION_PATHS:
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

    def start_google(self, next_page=None):
        """Press "Continue with Google". Returns the redirect to Google."""
        path = "/login/google" + (f"?{urlencode({'next': next_page})}" if next_page else "")
        return self.client.get(path)

    def google_login(self, sub, email, name="", next_page=None, follow=False, extra=None):
        """Sign in at the fake Google and come back. Returns the callback's response."""
        start = self.start_google(next_page)
        assert start.status_code == 302, start.get_data(as_text=True)
        code, state = self.google.authorize(start.headers["Location"], sub, email, name, extra)
        self._token = None
        return self.client.get(
            "/login/google/callback?" + urlencode({"state": state, "code": code}), follow_redirects=follow
        )

    def signup(self, username="lifter", follow=False, sub=None, email=None, next_page=None):
        """A new Google account called ``username`` signs in. Without a name to go by, they're asked for one."""
        callback = self.google_login(sub or google_sub(username), email or google_email(username), next_page=next_page)
        assert callback.status_code == 303 and callback.headers["Location"].endswith("/welcome"), callback.headers
        return self.post("/welcome", {"username": username}, follow_redirects=follow)

    def login(self, username="lifter", follow=False, sub=None, email=None, next_page=None):
        """Someone who already has an account signs in with Google again."""
        return self.google_login(
            sub or google_sub(username), email or google_email(username), next_page=next_page, follow=follow
        )

    def logout(self, follow=False):
        return self.post("/logout", follow_redirects=follow)


@pytest.fixture
def guest(app, google):
    """Someone who isn't logged in."""
    return Browser(app.test_client(), google)


@pytest.fixture
def browser(guest):
    """Someone logged in to a new account called "lifter"."""
    response = guest.signup()
    assert response.status_code == 303, response.get_data(as_text=True)
    return guest


@pytest.fixture
def make_browser(app, google):
    """More people, each in their own browser."""

    def make(username=None):
        person = Browser(app.test_client(), google)
        if username:
            assert person.signup(username).status_code == 303
        return person

    return make
