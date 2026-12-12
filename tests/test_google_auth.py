import json
import os
import stat
import sys
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from conftest import CLIENT_ID, CLIENT_SECRET, make_id_token

from gym_tracker import google_auth

SETTINGS = google_auth.Settings(CLIENT_ID, CLIENT_SECRET)
NOW = 1_800_000_000.0


def good_claims(**changes):
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "1234567890",
        "email": "sam@example.com",
        "email_verified": True,
        "nonce": "the-nonce",
        "exp": NOW + 3600,
        "given_name": "Sam",
    }
    claims.update(changes)
    return {key: value for key, value in claims.items() if value is not None}


# --- settings ---


@pytest.fixture
def no_environment(monkeypatch):
    for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GYM_PUBLIC_URL"):
        monkeypatch.delenv(name, raising=False)


def test_without_settings_google_is_off(tmp_path, no_environment):
    assert google_auth.load_settings(str(tmp_path)) is None


def test_settings_are_saved_and_read_back(tmp_path, no_environment):
    saved = google_auth.Settings(CLIENT_ID, CLIENT_SECRET, "https://you.pythonanywhere.com")
    path = google_auth.save_settings(str(tmp_path), saved)
    assert path == tmp_path / "google.json"
    assert json.loads(path.read_text()) == {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "public_url": "https://you.pythonanywhere.com",
    }
    assert google_auth.load_settings(str(tmp_path)) == saved


@pytest.mark.skipif(sys.platform == "win32", reason="Windows doesn't use these permissions")
def test_the_settings_file_is_only_readable_by_you(tmp_path):
    path = tmp_path / "google.json"
    path.write_text("{}")
    path.chmod(0o644)  # an older, readable file is tightened when it's replaced
    google_auth.save_settings(str(tmp_path), SETTINGS)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_environment_variables_win(tmp_path, monkeypatch):
    google_auth.save_settings(str(tmp_path), SETTINGS)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "env.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "env-secret")
    monkeypatch.setenv("GYM_PUBLIC_URL", "https://env.example.com/")
    assert google_auth.load_settings(str(tmp_path)) == google_auth.Settings(
        "env.apps.googleusercontent.com", "env-secret", "https://env.example.com"
    )


def test_the_site_address_can_come_from_the_environment(tmp_path, monkeypatch, no_environment):
    google_auth.save_settings(str(tmp_path), SETTINGS)
    monkeypatch.setenv("GYM_PUBLIC_URL", "https://gym.example.com")
    assert google_auth.load_settings(str(tmp_path)).public_url == "https://gym.example.com"


@pytest.mark.parametrize(
    "contents, message",
    [
        ("not json", "Couldn't read"),
        ("[]", "should hold a JSON object"),
        (json.dumps({"client_id": "nope", "client_secret": "s"}), "A client ID ends in .apps.googleusercontent.com"),
        (json.dumps({"client_id": CLIENT_ID}), "Enter the client secret."),
        (
            json.dumps({"client_id": CLIENT_ID, "client_secret": "s", "public_url": "http://you.example.com"}),
            "https://",
        ),
    ],
)
def test_broken_settings_say_how_to_fix_them(tmp_path, no_environment, contents, message):
    (tmp_path / "google.json").write_text(contents)
    with pytest.raises(google_auth.SettingsError) as error:
        google_auth.load_settings(str(tmp_path))
    assert message in str(error.value)
    assert "python -m gym_tracker --setup-google" in str(error.value)


def test_half_set_environment_variables_are_an_error(tmp_path, monkeypatch, no_environment):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    with pytest.raises(google_auth.SettingsError, match="Enter the client secret."):
        google_auth.load_settings(str(tmp_path))


@pytest.mark.parametrize(
    "value, expected",
    [
        ("", None),
        ("https://You.PythonAnywhere.com/", "https://you.pythonanywhere.com"),
        ("  https://gym.example.com  ", "https://gym.example.com"),
        ("https://gym.example.com:8443", "https://gym.example.com:8443"),
        ("http://127.0.0.1:8000", "http://127.0.0.1:8000"),
        ("http://localhost:8000", "http://localhost:8000"),
        ("http://[::1]:8000", "http://[::1]:8000"),
    ],
)
def test_site_addresses_that_work(value, expected):
    assert google_auth.normalize_public_url(value) == (expected, None)


@pytest.mark.parametrize(
    "value",
    [
        "http://gym.example.com",
        "https://gym.example.com/tracker",
        "https://gym.example.com/?x=1",
        "https://gym.example.com#top",
        "ftp://gym.example.com",
        "gym.example.com",
        "https://",
        "https://user:pass@gym.example.com",
        "https://gym.example.com:99999",
        "https://gym.example.com:port",
    ],
)
def test_site_addresses_that_dont(value):
    address, problem = google_auth.normalize_public_url(value)
    assert address is None and problem


def test_client_details_are_checked():
    assert google_auth.check_client_id(CLIENT_ID) is None
    assert google_auth.check_client_id("") == "Enter the client ID."
    assert google_auth.check_client_id("123.apps.googleusercontent.com extra")
    assert google_auth.check_client_secret("GOCSPX-abc") is None
    assert google_auth.check_client_secret("")
    assert google_auth.check_client_secret("has space")


def test_the_redirect_address():
    assert SETTINGS.redirect_uri("http://127.0.0.1:8000/") == "http://127.0.0.1:8000/login/google/callback"
    online = google_auth.Settings(CLIENT_ID, CLIENT_SECRET, "https://you.pythonanywhere.com")
    assert online.redirect_uri("http://10.0.0.5/") == "https://you.pythonanywhere.com/login/google/callback"


# --- starting ---


def test_pkce_matches_the_example_in_rfc_7636():
    assert google_auth.pkce_challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk") == (
        "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"
    )


def test_start():
    address, flow = google_auth.start(SETTINGS, "http://127.0.0.1:8000/login/google/callback", NOW)
    parts = urlsplit(address)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == google_auth.AUTH_URL
    query = {key: values[0] for key, values in parse_qs(parts.query).items()}
    assert query == {
        "client_id": CLIENT_ID,
        "redirect_uri": "http://127.0.0.1:8000/login/google/callback",
        "response_type": "code",
        "scope": "openid email profile",
        "state": flow["state"],
        "nonce": flow["nonce"],
        "code_challenge": google_auth.pkce_challenge(flow["verifier"]),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    assert flow["at"] == NOW
    assert len(flow["verifier"]) == 86


# --- finishing ---


def flow(**changes):
    values = {"state": "the-state", "nonce": "the-nonce", "verifier": "v" * 64, "at": NOW - 30}
    values.update(changes)
    return values


@pytest.fixture
def token_endpoint(monkeypatch):
    calls = []
    reply = {"claims": good_claims()}

    def post_token(url, data):
        calls.append((url, dict(data)))
        return {"id_token": make_id_token(reply["claims"])}

    monkeypatch.setattr(google_auth, "post_token", post_token)
    return calls, reply


def finish(args, the_flow=None, now=NOW):
    return google_auth.finish(SETTINGS, flow() if the_flow is None else the_flow, args, "http://x/cb", now)


def test_finish(token_endpoint):
    calls, _ = token_endpoint
    identity = finish({"state": "the-state", "code": "4/abc"})
    assert identity == google_auth.Identity(sub="1234567890", email="sam@example.com", name="Sam")
    ((url, data),) = calls
    assert url == google_auth.TOKEN_URL
    assert data == {
        "code": "4/abc",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "redirect_uri": "http://x/cb",
        "grant_type": "authorization_code",
        "code_verifier": "v" * 64,
    }


@pytest.mark.parametrize(
    "args, the_flow, now, message",
    [
        ({"error": "access_denied"}, None, NOW, "cancelled"),
        ({"error": "anything"}, None, NOW, "Google couldn't sign you in"),
        ({"state": "other", "code": "c"}, None, NOW, "took too long or was already used"),
        ({"state": "", "code": "c"}, None, NOW, "took too long or was already used"),
        ({"state": "the-state", "code": "c"}, {}, NOW, "took too long or was already used"),
        ({"state": "the-state", "code": "c"}, "not a dict", NOW, "took too long or was already used"),
        ({"state": "the-state", "code": "c"}, flow(state=None), NOW, "took too long or was already used"),
        ({"state": "the-state", "code": "c"}, flow(at=NOW - 601), NOW, "took too long"),
        ({"state": "the-state", "code": "c"}, flow(at=NOW + 5), NOW, "took too long"),
        ({"state": "the-state", "code": "c"}, flow(at="yesterday"), NOW, "took too long"),
        ({"state": "the-state"}, None, NOW, "didn't send a sign-in code"),
    ],
)
def test_finish_refuses_before_asking_google(token_endpoint, args, the_flow, now, message):
    calls, _ = token_endpoint
    with pytest.raises(google_auth.SignInError, match=message):
        finish(args, the_flow, now)
    assert calls == []


@pytest.mark.parametrize(
    "changes, message",
    [
        ({"iss": "https://accounts.google.com.evil"}, "couldn't be checked"),
        ({"iss": None}, "couldn't be checked"),
        ({"aud": "other.apps.googleusercontent.com"}, "couldn't be checked"),
        ({"aud": [CLIENT_ID]}, "couldn't be checked"),  # a list needs azp too
        ({"exp": NOW - 61}, "couldn't be checked"),
        ({"exp": True}, "couldn't be checked"),
        ({"exp": "soon"}, "couldn't be checked"),
        ({"nonce": "other"}, "couldn't be checked"),
        ({"nonce": None}, "couldn't be checked"),
        ({"sub": None}, "couldn't be checked"),
        ({"sub": 12345}, "couldn't be checked"),
        ({"sub": "x" * 256}, "couldn't be checked"),
        ({"email": None}, "didn't share an email address"),
        ({"email": "not-an-address"}, "didn't share an email address"),
        ({"email_verified": None}, "isn't verified"),
        ({"email_verified": "false"}, "isn't verified"),
    ],
)
def test_claims_that_fail(changes, message):
    with pytest.raises(google_auth.SignInError, match=message):
        google_auth.check_claims(good_claims(**changes), SETTINGS, "the-nonce", NOW)


def test_claims_that_pass():
    check = google_auth.check_claims
    assert check(good_claims(iss="accounts.google.com"), SETTINGS, "the-nonce", NOW).sub == "1234567890"
    assert check(good_claims(aud=[CLIENT_ID, "x"], azp=CLIENT_ID), SETTINGS, "the-nonce", NOW)
    assert check(good_claims(exp=NOW - 30), SETTINGS, "the-nonce", NOW)  # a little clock difference is fine
    assert check(good_claims(email_verified="true"), SETTINGS, "the-nonce", NOW)
    nameless = check(good_claims(given_name=None, name="  Sam Smith  "), SETTINGS, "the-nonce", NOW)
    assert nameless.name == "Sam Smith"
    assert check(good_claims(given_name=None), SETTINGS, "the-nonce", NOW).name == ""
    assert check(good_claims(given_name=["odd"]), SETTINGS, "the-nonce", NOW).name == ""


@pytest.mark.parametrize(
    "token",
    [None, 42, "", "only.two", "a.b.c.d", "a.!!!.c", "a." + "e30" * 6000 + ".c", "a.WzFd.c", "a.bm90IGpzb24.c"],
)
def test_tokens_that_cant_be_read(token):
    with pytest.raises(google_auth.SignInError, match="unexpected"):
        google_auth.decode_claims(token)


def test_a_token_reply_without_an_id_token(monkeypatch):
    monkeypatch.setattr(google_auth, "post_token", lambda url, data: {"access_token": "x"})
    with pytest.raises(google_auth.SignInError, match="unexpected"):
        finish({"state": "the-state", "code": "c"})


# --- talking to Google ---


class FakeResponse:
    def __init__(self, status, body):
        self.status_code = status
        self.body = body

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


def test_post_token_sends_a_form_with_a_timeout(monkeypatch):
    sent = {}

    def fake_post(url, **kwargs):
        sent.update(kwargs, url=url)
        return FakeResponse(200, {"id_token": "x.y.z"})

    monkeypatch.setattr(requests, "post", fake_post)
    assert google_auth.post_token(google_auth.TOKEN_URL, {"code": "c"}) == {"id_token": "x.y.z"}
    assert sent["url"] == google_auth.TOKEN_URL
    assert sent["data"] == {"code": "c"}
    assert sent["timeout"] == google_auth.TIMEOUT
    assert sent["headers"] == {"Accept": "application/json"}


@pytest.mark.parametrize(
    "outcome, message",
    [
        (requests.ConnectionError("offline"), "Couldn't reach Google"),
        (requests.Timeout("slow"), "Couldn't reach Google"),
        (FakeResponse(400, {"error": "invalid_grant"}), "didn't accept"),
        (FakeResponse(500, ValueError("html")), "didn't accept"),
        (FakeResponse(200, ValueError("html")), "unexpected"),
        (FakeResponse(200, ["list"]), "unexpected"),
    ],
)
def test_post_token_problems(monkeypatch, outcome, message):
    def fake_post(url, **kwargs):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(requests, "post", fake_post)
    with pytest.raises(google_auth.SignInError, match=message):
        google_auth.post_token(google_auth.TOKEN_URL, {"code": "c"})
