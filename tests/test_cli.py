import json
from datetime import date

import pytest
from conftest import CLIENT_ID

from gym_tracker import __main__ as cli
from gym_tracker import auth, db, google_auth
from gym_tracker.demo_people import DEMO_PEOPLE


@pytest.fixture(autouse=True)
def instance(monkeypatch, tmp_path):
    """Keep every run's instance folder, and its Google settings, inside the test's own folder."""
    folder = tmp_path / "instance"
    real_create_app = cli.create_app
    monkeypatch.setattr(cli, "create_app", lambda config=None: real_create_app(config, instance_path=str(folder)))
    for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GYM_PUBLIC_URL"):
        monkeypatch.delenv(name, raising=False)
    return folder


@pytest.fixture
def started(monkeypatch):
    """Runs the command line without starting a server. Returns what the server would have been."""
    monkeypatch.setenv("SECRET_KEY", "test")
    seen = {}

    def fake_run(self, **kwargs):
        seen.update(kwargs, app=self)

    monkeypatch.setattr("flask.Flask.run", fake_run)
    return seen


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


# --- Google sign-in ---


def answer(monkeypatch, typed, secret="GOCSPX-test-secret"):
    answers = iter(typed)

    def ask(prompt):
        value = next(answers)
        if isinstance(value, BaseException):
            raise value
        return value

    monkeypatch.setattr("builtins.input", ask)
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: secret)


def test_without_google_the_server_offers_a_username_sign_in_on_this_computer(started, capsys):
    assert cli.main(["--port", "8123"]) == 0
    assert started["app"].config["LOCAL_SIGN_IN"] is True
    out = capsys.readouterr().out
    assert "on this computer you log in with just a username" in out
    assert "python -m gym_tracker --setup-google" in out


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.5", "::"])
def test_without_google_a_server_on_the_network_lets_nobody_in(started, capsys, host):
    assert cli.main(["--host", host]) == 0
    assert started["app"].config["LOCAL_SIGN_IN"] is False
    assert "nobody can log in" in capsys.readouterr().out


def test_with_google_set_up_only_google_signs_in(started, instance, capsys):
    google_auth.save_settings(str(instance), google_auth.Settings(CLIENT_ID, "secret"))
    assert cli.main([]) == 0
    assert started["app"].config["LOCAL_SIGN_IN"] is False
    assert started["app"].config["GOOGLE"].client_id == CLIENT_ID
    out = capsys.readouterr().out
    assert "Google sign-in is on. Google sends people back to http://127.0.0.1:8000/login/google/callback" in out


def test_broken_google_settings_stop_the_server_with_a_fix(started, instance, capsys):
    instance.mkdir()
    (instance / "google.json").write_text("{oops")
    assert cli.main([]) == 1
    assert "app" not in started
    err = capsys.readouterr().err
    assert "Couldn't read" in err and "--setup-google" in err


def test_setup_google_saves_the_settings(started, instance, monkeypatch, capsys):
    answer(monkeypatch, [CLIENT_ID, "https://You.PythonAnywhere.com/"])
    assert cli.main(["--setup-google"]) == 0
    assert "app" not in started  # a tool, not the server
    saved = json.loads((instance / "google.json").read_text())
    assert saved == {
        "client_id": CLIENT_ID,
        "client_secret": "GOCSPX-test-secret",
        "public_url": "https://you.pythonanywhere.com",
    }
    out = capsys.readouterr().out
    assert "  https://you.pythonanywhere.com/login/google/callback" in out
    assert "press Reload on the Web tab" in out


def test_setup_google_for_this_computer_only(started, instance, monkeypatch, capsys):
    answer(monkeypatch, [CLIENT_ID, ""])
    assert cli.main(["--setup-google", "--port", "8080"]) == 0
    assert "public_url" not in json.loads((instance / "google.json").read_text())
    out = capsys.readouterr().out
    assert "  http://127.0.0.1:8080/login/google/callback" in out
    assert "python -m gym_tracker" in out


def test_setup_google_asks_again_after_a_mistake(started, instance, monkeypatch, capsys):
    answer(monkeypatch, ["not-a-client-id", CLIENT_ID, "http://gym.example.com", "https://gym.example.com/app", ""])
    assert cli.main(["--setup-google"]) == 0
    err = capsys.readouterr().err
    assert "A client ID ends in .apps.googleusercontent.com" in err
    assert "Online, the address must start with https://" in err
    assert "with nothing after it" in err


def test_setup_google_can_be_cancelled(started, instance, monkeypatch, capsys):
    answer(monkeypatch, [CLIENT_ID, EOFError()])
    assert cli.main(["--setup-google"]) == 1
    assert "Cancelled. Nothing was saved." in capsys.readouterr().err
    assert not (instance / "google.json").exists()


def test_setup_google_gives_up_after_five_wrong_answers(started, instance, monkeypatch, capsys):
    answer(monkeypatch, ["wrong"] * 5)
    assert cli.main(["--setup-google"]) == 1
    assert not (instance / "google.json").exists()


def test_setup_google_can_replace_broken_settings(started, instance, monkeypatch):
    instance.mkdir()
    (instance / "google.json").write_text("{oops")
    answer(monkeypatch, [CLIENT_ID, ""])
    assert cli.main(["--setup-google"]) == 0
    assert google_auth.load_settings(str(instance)).client_id == CLIENT_ID


def test_setup_google_mentions_environment_variables_that_win(started, monkeypatch, capsys):
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "env.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "env-secret")
    answer(monkeypatch, [CLIENT_ID, ""])
    assert cli.main(["--setup-google"]) == 0
    assert "environment variables are set, and they win" in capsys.readouterr().out


def test_only_one_tool_at_a_time(capsys):
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["--add-demo-people", "--remove-demo-people"])
