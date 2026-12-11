import pytest

from gym_tracker import db
from gym_tracker.web import create_app


@pytest.fixture
def client(tmp_path):
    app = create_app(str(tmp_path / "test.db"))
    app.config["TESTING"] = True
    return app.test_client()


def log(client, **overrides):
    data = {
        "exercise": "Back Squat",
        "session_date": "2026-01-01",
        "weight": "100",
        "reps": "5",
    }
    data.update(overrides)
    return client.post("/log", data=data, follow_redirects=True)


def test_logging_a_set_shows_confirmation_and_exercise(client):
    response = log(client)
    assert b"Set logged." in response.data
    assert b"Back Squat" in response.data


def test_invalid_input_shows_error(client):
    response = log(client, weight="abc")
    assert b"weight and reps must be numbers" in response.data


def test_exercise_page_renders_chart_data(client):
    log(client, session_date="2026-01-01", weight="100", reps="5")
    log(client, session_date="2026-01-08", weight="105", reps="5")
    response = client.get("/exercise/back%20squat")
    assert response.status_code == 200
    assert b"Estimated 1RM" in response.data
    assert b"2026-01-08" in response.data


def test_unknown_exercise_returns_404(client):
    assert client.get("/exercise/nothing-here").status_code == 404


def test_storage_normalises_exercise_names(tmp_path):
    conn = db.connect(str(tmp_path / "norm.db"))
    db.add_set(conn, "  Back   Squat ", "2026-01-01", "100", "5")
    db.add_set(conn, "back squat", "2026-01-02", "100", "5")
    assert db.list_exercises(conn) == ["back squat"]
    assert len(db.get_sets(conn, "BACK SQUAT")) == 2
