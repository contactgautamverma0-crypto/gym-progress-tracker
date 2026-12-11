import pytest

from gym_tracker import __main__ as cli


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
