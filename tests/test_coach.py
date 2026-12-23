from datetime import date

import pytest
import requests
from conftest import TODAY

from gym_tracker import ai_coach, db
from gym_tracker.analytics import SetRecord, summarize
from gym_tracker.lifts import Lift


def text(response):
    return response.get_data(as_text=True)


class FakeClaude:
    """Stands in for the Anthropic API and remembers what it was sent."""

    def __init__(self, answer="Add 2.5 kg to your squat.\n\n- Squat 102.5 kg x 5\n- Bench 80 kg x 6", status=200):
        self.answer = answer
        self.status = status
        self.calls = []
        self.error = None

    def post(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        if self.error:
            raise self.error
        response = requests.Response()
        response.status_code = self.status
        body = {"content": [{"type": "text", "text": self.answer}]}
        response._content = __import__("json").dumps(body).encode()
        return response

    @property
    def sent(self):
        return self.calls[-1]["json"]["messages"][0]["content"]


@pytest.fixture
def claude(monkeypatch, app):
    fake = FakeClaude()
    monkeypatch.setattr(ai_coach.requests, "post", fake.post)
    app.config["AI_API_KEY"] = "test-key"
    return fake


def test_coach_explains_how_to_turn_it_on_without_a_key(browser, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    page = text(browser.get("/coach"))
    assert "isn&#39;t turned on yet" in page or "isn't turned on yet" in page
    assert "ANTHROPIC_API_KEY" in page
    assert browser.post("/coach", {"question": "Hi"}).status_code == 503


def test_coach_needs_an_account(guest):
    response = guest.get("/coach")
    assert response.status_code in (302, 303)


def test_coach_is_in_the_menu(browser):
    assert 'href="/coach"' in text(browser.get("/"))


def test_asking_sends_your_own_lifts_and_shows_the_answer(browser, make_browser, claude):
    browser.log(exercise="Back squat", weight="100", reps="5", sets="3")
    other = make_browser("other")
    other.log(exercise="Secret press", weight="60", reps="5")

    response = browser.post("/coach", {"question": "What should I squat next?"})
    page = text(response)
    assert response.status_code == 200
    assert "Add 2.5 kg to your squat." in page
    assert "<li>Squat 102.5 kg x 5</li>" in page
    assert "What should I squat next?" in page

    call = claude.calls[-1]
    assert call["url"] == ai_coach.API_URL
    assert call["headers"]["x-api-key"] == "test-key"
    assert "Back squat (barbell)" in claude.sent
    assert "100 kg x 5 x 3 sets" in claude.sent
    assert "What should I squat next?" in claude.sent
    # Nobody else's lifts, and nothing that identifies them.
    assert "Secret press" not in claude.sent
    assert "lifter" not in claude.sent


def test_presets_ask_a_ready_made_question(browser, claude):
    browser.log(exercise="Bench press", weight="80", reps="5")
    assert browser.post("/coach", {"preset": "plan"}).status_code == 200
    assert "Plan my next workout" in claude.sent


def test_an_unknown_preset_or_empty_question_asks_nothing(browser, claude):
    assert browser.post("/coach", {"preset": "nope"}).status_code == 400
    assert browser.post("/coach", {"question": "   "}).status_code == 400
    assert claude.calls == []


def test_long_questions_are_turned_away(browser, claude):
    response = browser.post("/coach", {"question": "x" * (ai_coach.MAX_QUESTION_LENGTH + 1)})
    assert response.status_code == 400
    assert claude.calls == []


def test_answers_are_shown_as_text_not_html(browser, claude):
    claude.answer = "<script>alert(1)</script> Lift more."
    page = text(browser.post("/coach", {"question": "Hi"}))
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def test_each_account_has_a_daily_limit(browser, claude, monkeypatch):
    monkeypatch.setattr(ai_coach, "DAILY_LIMIT", 2)
    assert browser.post("/coach", {"question": "One"}).status_code == 200
    assert browser.post("/coach", {"question": "Two"}).status_code == 200
    response = browser.post("/coach", {"question": "Three"})
    assert response.status_code == 429
    assert "daily limit" in text(response)
    assert len(claude.calls) == 2
    assert "0 of 2 questions left today" in text(browser.get("/coach"))


@pytest.mark.parametrize(
    "status, message",
    [(401, "API key was turned down"), (429, "busy right now"), (500, "couldn&#39;t answer just now")],
)
def test_api_errors_are_explained(browser, claude, status, message):
    claude.status = status
    response = browser.post("/coach", {"question": "Hi"})
    assert response.status_code == 502
    assert message in text(response)


def test_a_network_failure_is_explained(browser, claude):
    claude.error = requests.ConnectionError("down")
    response = browser.post("/coach", {"question": "Hi"})
    assert response.status_code == 502
    assert "couldn&#39;t be reached" in text(response)


def test_coach_questions_are_forgotten_after_two_days(app):
    with app.app_context():
        conn = db.connect(app.config["DATABASE"])
        user, _ = db.create_user(conn, "tester", "!", TODAY)
        db.record_coach_question(conn, user.id, 1000.0)
        db.record_coach_question(conn, user.id, 1000.0 + 3 * 86400)
        assert db.coach_questions_since(conn, user.id, 0) == 1


def test_summary_without_lifts():
    assert "haven't logged any sets" in ai_coach.training_summary([], TODAY)


def test_summary_lists_recent_workouts_and_advice():
    sets = [
        SetRecord(1, date(2026, 12, 1), 100.0, 5),
        SetRecord(2, date(2026, 12, 1), 100.0, 5),
        SetRecord(3, date(2026, 12, 8), 105.0, 5),
    ]
    lift = Lift(db.Exercise(1, "Back squat", "barbell"), summarize(sets, "barbell"))
    summary = ai_coach.training_summary([lift], TODAY)
    assert "2026-12-01: 100 kg x 5 x 2 sets" in summary
    assert "2026-12-08: 105 kg x 5 (record)" in summary
    assert "add weight: 107.5 kg for 5 reps" in summary


def test_answer_blocks_split_paragraphs_and_lists():
    answer = ai_coach.Answer("Q", "First line\ncontinues.\n\n- one\n* two\n\nLast.")
    assert answer.blocks == [("p", "First line continues."), ("ul", ["one", "two"]), ("p", "Last.")]
