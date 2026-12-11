from datetime import date

import pytest

from gym_tracker import __main__ as cli
from gym_tracker import auth, db
from gym_tracker.demo_people import DEMO_PEOPLE


def test_defaults_avoid_port_5000_and_stay_on_this_computer():
    args = cli.build_parser().parse_args([])
    assert args.port == 8000
    assert args.host == "127.0.0.1"
    assert args.db is None
    assert args.debug is False


def test_main_starts_the_server_with_the_chosen_options(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("SECRET_KEY", "test")  # so nothing is written to the instance folder
    calls = {}

    def fake_run(self, **kwargs):
        calls.update(kwargs)

    monkeypatch.setattr("flask.Flask.run", fake_run)
    database = tmp_path / "mine.db"
    assert cli.main(["--port", "8123", "--db", str(database)]) == 0
    assert calls == {"host": "127.0.0.1", "port": 8123, "debug": False}
    assert "http://127.0.0.1:8123" in capsys.readouterr().out


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.build_parser().parse_args(["--version"])
    assert exit_info.value.code == 0
    assert "python -m gym_tracker" in capsys.readouterr().out


def test_a_blocked_port_gets_a_helpful_message(monkeypatch, capsys):
    monkeypatch.setenv("SECRET_KEY", "test")

    def blocked(self, **kwargs):
        raise OSError("access forbidden")

    monkeypatch.setattr("flask.Flask.run", blocked)
    assert cli.main(["--port", "8000"]) == 1
    assert "python -m gym_tracker --port 8001" in capsys.readouterr().err


# --- account tools ---


@pytest.fixture
def setup(monkeypatch, tmp_path):
    """An app with one account, and a way to run the command line against its database."""
    monkeypatch.setenv("SECRET_KEY", "test")
    database = str(tmp_path / "gym.db")
    conn = db.connect(database)
    db.create_user(conn, "Gautam", auth.hash_password("old password here", "pbkdf2:sha256:1000"), date(2026, 12, 11))
    conn.close()

    def run(*args):
        def fail_to_start(self, **kwargs):
            raise AssertionError("the account tools should never start the server")

        monkeypatch.setattr("flask.Flask.run", fail_to_start)
        return cli.main(["--db", database, *args])

    return database, run


def test_reset_password(setup, monkeypatch, capsys):
    database, run = setup
    answers = iter(["brand new password", "brand new password"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: next(answers))
    assert run("--reset-password", "gautam") == 0
    assert "Password changed for Gautam." in capsys.readouterr().out
    conn = db.connect(database)
    user = db.find_user(conn, "gautam")
    assert auth.check_password(db.password_hash(conn, user.id), "brand new password")
    conn.close()


def test_reset_password_checks_the_rules(setup, monkeypatch, capsys):
    _, run = setup
    answers = iter(["short", "short"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: next(answers))
    assert run("--reset-password", "Gautam") == 1
    assert "Use at least 8 characters." in capsys.readouterr().err
    answers = iter(["brand new password", "different password"])
    assert run("--reset-password", "Gautam") == 1
    assert "don't match" in capsys.readouterr().err


def test_reset_password_for_an_unknown_account_lists_the_real_ones(setup, capsys):
    _, run = setup
    assert run("--reset-password", "nobody") == 1
    err = capsys.readouterr().err
    assert "There's no account called nobody." in err
    assert "Accounts: Gautam" in err


def test_reset_password_can_be_cancelled(setup, monkeypatch, capsys):
    _, run = setup

    def cancel(prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.getpass, "getpass", cancel)
    assert run("--reset-password", "Gautam") == 1
    assert "Cancelled." in capsys.readouterr().err


def test_demo_people_can_be_added_and_removed(setup, capsys):
    database, run = setup
    assert run("--add-demo-people") == 0
    out = capsys.readouterr().out
    assert f"Added {len(DEMO_PEOPLE)} demo lifters." in out
    assert "They share their progress with: Gautam" in out
    assert run("--add-demo-people") == 0
    assert "were already there" in capsys.readouterr().out
    conn = db.connect(database)
    me = db.find_user(conn, "Gautam")
    assert len(db.people_sharing_with_me(conn, me.id)) == len(DEMO_PEOPLE)
    conn.close()
    assert run("--remove-demo-people") == 0
    assert f"Removed {len(DEMO_PEOPLE)} demo lifters." in capsys.readouterr().out
    assert run("--remove-demo-people") == 0
    assert "There were no demo lifters to remove." in capsys.readouterr().out


def test_only_one_tool_at_a_time(capsys):
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["--add-demo-people", "--remove-demo-people"])
