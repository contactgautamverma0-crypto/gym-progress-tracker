"""The privacy policy and the terms, and that what the policy promises is true."""

import re

import pytest

from gym_tracker import db

PAGES = {"/privacy": "Privacy policy", "/terms": "Terms of use"}


@pytest.mark.parametrize("path", PAGES)
def test_anyone_can_read_them(guest, browser, path):
    for visitor in (guest, browser):
        page = visitor.get(path)
        assert page.status_code == 200
        assert f"{PAGES[path]}</h1>" in page.text


def test_they_are_linked_before_you_make_an_account(guest):
    login = guest.get("/login").text
    assert 'href="/privacy"' in login and 'href="/terms"' in login
    guest.google_login("sub-new", "new@example.com", name="New")
    welcome = guest.get("/welcome").text
    assert "By creating an account, you agree" in welcome


def test_they_are_linked_from_your_profile(browser):
    profile = browser.get("/people/lifter").text
    assert profile.count('href="/privacy"') == 2  # under More, and at the foot of the page


def test_every_table_about_you_is_emptied_with_your_account(browser, app):
    """The policy says deleting an account removes everything in it, so every table must point back at users."""
    conn = db.connect(app.config["DATABASE"])
    tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for table in set(tables) - {"users", "login_failures", "site", "sqlite_sequence"}:
        links = conn.execute(f"PRAGMA foreign_key_list({table})").fetchall()
        assert links, f"{table} isn't tied to an account"
        if table == "reports":  # the report stays, so someone can't be made to take it back, but not who made it
            links = [link for link in links if (link["from"], link["on_delete"]) != ("reporter_id", "SET NULL")]
        assert all(link["on_delete"] == "CASCADE" for link in links), table
    conn.close()


def test_only_the_named_cookies_are_set(browser):
    """The policy names two cookies, one set by the browser, and says nothing comes from another site."""
    names = set()
    for path in ("/", "/food", "/people/lifter", "/log", "/privacy"):
        page = browser.get(path)
        names |= {value.split("=")[0] for name, value in page.headers if name.lower() == "set-cookie"}
        assert 'src="http' not in page.text
    assert names <= {"session"}
    script = browser.get("/static/js/page-transitions.js").text
    assert re.findall(r"document\.cookie = `\$\{(\w+)\}", script) == ["wanted"] and "utc_offset=" in script
    assert "two cookies" in browser.get("/privacy").text
