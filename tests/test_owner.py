"""Backups, and the page for whoever runs the site."""

import gzip
import os
import sqlite3
import time
from datetime import date, timedelta

import pytest
from conftest import FAST_HASH, SETTINGS, TODAY, Browser

from gym_tracker import backups, db, posts
from gym_tracker.__main__ import back_up, make_owner, restore
from gym_tracker.web import create_app


def text(response):
    return response.get_data(as_text=True)


def opened(path, tmp_path):
    copy = tmp_path / "unpacked.db"
    copy.write_bytes(gzip.decompress(path.read_bytes()))
    return sqlite3.connect(copy)


@pytest.fixture
def owner(app, browser):
    assert make_owner(app, "lifter") == 0
    return browser


@pytest.fixture
def report(app, browser):
    conn = db.connect(app.config["DATABASE"])
    other, _ = db.create_user(conn, "rude", "!", TODAY)
    post_id = posts.add(conn, other.id, time.time(), caption="Something nasty", picture=b"\xff\xd8jpeg", size=(3, 4))
    conn.execute(
        "INSERT INTO reports (reporter_id, user_id, post_id, reason, words, jpeg, at) VALUES (1, ?, ?, ?, ?, ?, ?)",
        (other.id, post_id, "mean", "Something nasty", b"\xff\xd8jpeg", time.time()),
    )
    conn.commit()
    conn.close()
    return post_id


# --- who can see it ---


def test_nobody_else_can_tell_the_owner_page_is_there(app, browser, guest, make_browser, report):
    other = make_browser("other")
    for person in (other, browser):
        for path in ("/owner", "/owner/reports/1/picture"):
            assert person.get(path).status_code == 404
    for path in ("/owner/reports/1", "/owner/email", "/owner/backup", "/owner/download"):
        assert other.post(path, {"do": "remove"}).status_code == 404
    assert "Running the site" not in text(browser.get("/account"))
    assert Browser(app.test_client()).get("/owner").headers["Location"].startswith("/login")


def test_there_is_one_owner_at_a_time(app, browser, make_browser):
    other = make_browser("other")
    assert make_owner(app, "nobody") == 1
    assert make_owner(app, "lifter") == 0 and browser.get("/owner").status_code == 200
    assert "Running the site" in text(browser.get("/account"))
    assert make_owner(app, "Other") == 0
    assert browser.get("/owner").status_code == 404 and other.get("/owner").status_code == 200


def test_the_owner_page_leaves_private_things_out(owner, make_browser):
    other = make_browser("other")
    other.post("/about-you", {"bodyweight": "91.37", "height_feet": "5", "height_inches": "11"})
    other.log(exercise="Zercher squat", weight="123.5")
    page = text(owner.get("/owner"))
    assert "2 people" in page
    for private in ("other@example.com", "lifter@example.com", "91.37", "Zercher", "123.5"):
        assert private not in page
    assert owner.get("/owner").headers["Cache-Control"] == "no-store"


# --- reports ---


def test_deleting_what_was_reported(app, owner, report):
    page = text(owner.get("/owner"))
    assert "Something nasty" in page and "rude" in page and "Bullying" in page
    assert owner.get("/owner/reports/1/picture").data == b"\xff\xd8jpeg"
    page = text(owner.post("/owner/reports/1", {"do": "remove"}, follow_redirects=True))
    assert "The report is finished" in page and "Nothing has been reported" in page
    conn = db.connect(app.config["DATABASE"])
    assert conn.execute("SELECT count(*) FROM posts").fetchone()[0] == 0
    assert "already been dealt with" in text(owner.post("/owner/reports/1", {"do": "keep"}, follow_redirects=True))


def test_leaving_it_up(app, owner, report):
    owner.post("/owner/reports/1", {"do": "keep"})
    conn = db.connect(app.config["DATABASE"])
    assert conn.execute("SELECT count(*) FROM posts").fetchone()[0] == 1
    assert posts.count_reports(conn) == 0


# --- the contact email ---


def test_the_contact_email_goes_on_the_privacy_page(owner, guest):
    assert "page on GitHub" in text(guest.get("/privacy"))
    owner.post("/owner/email", {"email": " hello@spotmebro.example "})
    for path in ("/privacy", "/terms"):
        assert 'href="mailto:hello@spotmebro.example"' in text(guest.get(path))
    for wrong in ("hello", "a b@c.com", '"><script>@x.com', "x@y"):
        assert "look like an email" in text(owner.post("/owner/email", {"email": wrong}, follow_redirects=True))
    assert "hello@spotmebro.example" in text(guest.get("/privacy"))
    owner.post("/owner/email", {"email": ""})
    assert "page on GitHub" in text(guest.get("/privacy"))


# --- backups ---


def test_downloading_everything(app, owner, report, tmp_path):
    owner.log(exercise="Back squat", weight="100")
    response = owner.post("/owner/download")
    assert "attachment" in response.headers["Content-Disposition"]
    file = tmp_path / "download.db"
    file.write_bytes(response.data)
    copy = sqlite3.connect(file)
    assert copy.execute("SELECT weight FROM sets").fetchall() == [(100.0,)]
    assert copy.execute("SELECT count(*) FROM post_pictures").fetchone()[0] == 1


def test_a_copy_is_made_the_first_time_someone_opens_the_site_each_day(tmp_path, google):
    app = create_app(
        {
            "DATABASE": str(tmp_path / "gym.db"),
            "SECRET_KEY": "x",
            "TODAY": TODAY,
            "PASSWORD_HASH_METHOD": FAST_HASH,
            "GOOGLE": SETTINGS,
            "BACKUPS": True,
        }
    )
    person = Browser(app.test_client(), google)
    person.get("/login").close()  # the copy is made once the page has been sent, which closes it
    assert person.signup("lifter").status_code == 303
    copies = backups.listed(app.config["DATABASE"])
    assert [copy.day for copy in copies] == [date.today()]
    assert copies[0].path.stat().st_mode & 0o077 == 0 or os.name == "nt"
    before = copies[0].path.stat().st_mtime_ns
    person.log()
    assert backups.listed(app.config["DATABASE"])[0].path.stat().st_mtime_ns == before  # one is enough


def test_tests_and_tools_dont_make_copies(app, browser):
    assert app.config["BACKUPS"] is False and backups.listed(app.config["DATABASE"]) == []


def test_only_the_newest_copies_are_kept(app, browser, monkeypatch):
    database = app.config["DATABASE"]
    for days in range(10):
        made = backups.make(database, TODAY + timedelta(days=days))
        stamp = 1_700_000_000 + days
        os.utime(made.path, (stamp, stamp))
    assert len(backups.listed(database)) <= backups.KEEP + 1
    assert backups.listed(database)[0].day == TODAY + timedelta(days=9)
    monkeypatch.setattr(backups, "ROOM", 1)
    newest = backups.make(database, TODAY + timedelta(days=10))
    assert [copy.path for copy in backups.listed(database)] == [newest.path]


def test_a_big_database_is_copied_without_post_pictures(app, browser, report, monkeypatch, tmp_path):
    monkeypatch.setattr(backups, "ROOM_FOR_ONE", 1)
    copy = opened(backups.make(app.config["DATABASE"], TODAY).path, tmp_path)
    assert copy.execute("SELECT count(*) FROM post_pictures").fetchone()[0] == 0
    assert copy.execute("SELECT count(*) FROM posts").fetchone()[0] == 1


def test_putting_a_copy_back(app, browser, capsys):
    database = app.config["DATABASE"]
    browser.log(weight="100")
    made = backups.make(database, TODAY)
    browser.log(weight="150")
    assert restore(app, made.path.name, ask=lambda _: "no") == 1
    assert restore(app, made.path.name, ask=lambda _: "yes") == 0
    conn = db.connect(database)
    assert [row["weight"] for row in conn.execute("SELECT weight FROM sets")] == [100.0]
    # What was there before can be brought back too
    before = next(copy for copy in backups.listed(database) if copy.label == "before restore")
    assert restore(app, str(before.path), ask=lambda _: "yes") == 0
    assert conn.execute("SELECT count(*) FROM sets").fetchone()[0] == 2


def test_a_file_that_isnt_a_copy_changes_nothing(app, browser, tmp_path, capsys):
    browser.log()
    for name, body in (("junk.db", b"not a database" * 100), ("junk.db.gz", b"not packed")):
        (tmp_path / name).write_bytes(body)
        assert restore(app, str(tmp_path / name), ask=lambda _: "yes") == 1
    assert restore(app, "missing.db", ask=lambda _: "yes") == 1
    assert "Back squat" in text(browser.get("/"))


def test_a_copy_is_made_before_an_update_changes_the_database(app, browser, tmp_path):
    database = app.config["DATABASE"]
    backups.before_update(database, db.SCHEMA_VERSION)
    assert backups.listed(database) == []  # nothing's changing
    backups.before_update(database, db.SCHEMA_VERSION + 1)
    assert [copy.label for copy in backups.listed(database)] == ["before update"]
    backups.before_update(str(tmp_path / "none.db"), 99)
    assert not (tmp_path / "none.db").exists()


def test_a_copy_by_hand(app, browser, owner, capsys):
    assert back_up(app) == 0
    assert "by hand" in text(owner.get("/owner"))
    owner.post("/owner/backup")
    assert len(backups.listed(app.config["DATABASE"])) == 1
