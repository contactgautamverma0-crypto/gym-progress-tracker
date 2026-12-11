import re
from datetime import date

import pytest

from gym_tracker.web import create_app

TODAY = date(2026, 12, 11)  # a Friday


@pytest.fixture
def app(tmp_path):
    return create_app(
        {
            "DATABASE": str(tmp_path / "test.db"),
            "SECRET_KEY": "test-secret",
            "TESTING": True,
            "TODAY": TODAY,
        }
    )


class Browser:
    """A test client that sends the CSRF token with every form, like a real browser would."""

    def __init__(self, client):
        self.client = client
        self._token = None

    def token(self):
        if self._token is None:
            page = self.client.get("/log")
            self._token = re.search(r'name="csrf_token" value="([^"]+)"', page.get_data(as_text=True)).group(1)
        return self._token

    def get(self, path, **kwargs):
        return self.client.get(path, **kwargs)

    def post(self, path, data=None, **kwargs):
        form = {"csrf_token": self.token()}
        form.update(data or {})
        return self.client.post(path, data=form, **kwargs)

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


@pytest.fixture
def browser(app):
    return Browser(app.test_client())
