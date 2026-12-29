"""A signed-in phone, for the tests of what the iPhone app uses."""

import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest

from gym_tracker import api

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
