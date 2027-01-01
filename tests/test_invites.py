"""Invite links."""

import re

import pytest

from gym_tracker import db, posts


def text(response):
    return response.get_data(as_text=True)


def path(browser):
    return re.search(r'value="http://localhost(/join/[^"]+)"', text(browser.get("/invite"))).group(1)


def friends(app, one=1, two=2):
    conn = db.connect(app.config["DATABASE"])
    try:
        return bool(db.shared_since(conn, one, two)), bool(db.shared_since(conn, two, one))
    finally:
        conn.close()


def test_saying_yes_makes_you_both_friends(app, browser, make_browser):
    link, other = path(browser), make_browser("other")
    assert path(browser) == link  # it stays the same
    assert "lifter wants to train with you" in text(other.get(link))
    assert friends(app) == (False, False)  # only opening it does nothing
    assert "You and lifter are friends now." in text(other.post(link, follow_redirects=True))
    assert friends(app) == (True, True)
    assert other.get(link).headers["Location"].endswith("/people/lifter")


def test_someone_new_signs_up_and_comes_back(app, browser, guest, make_browser):
    owner_link = path(browser)
    new = make_browser()
    page = text(new.get(owner_link))
    assert "lifter wants to train with you" in page and "/login?next=/join/" in page
    welcomed = new.signup("fresh", next_page=owner_link)
    assert welcomed.headers["Location"] == "/start"
    assert f'class="about-form__skip" href="{owner_link}"' in text(new.get("/start/goal"))
    assert "Become friends" in text(new.get(owner_link))


def test_a_new_link_stops_the_old_one(app, browser, make_browser):
    old, other = path(browser), make_browser("other")
    browser.post("/invite/new")
    assert path(browser) != old
    assert other.get(old).status_code == 404
    assert "work any more" in text(other.post(old, follow_redirects=True))
    assert friends(app) == (False, False)


@pytest.mark.parametrize("blocker,blocked", [(1, 2), (2, 1)])
def test_not_if_either_blocked_the_other(app, browser, make_browser, blocker, blocked):
    link, other = path(browser), make_browser("other")
    conn = db.connect(app.config["DATABASE"])
    posts.block(conn, blocker, blocked, 0)
    conn.close()
    assert other.get(link).status_code == 404
    other.post(link)
    assert friends(app) == (False, False)


def test_your_own_link(browser):
    link = path(browser)
    assert browser.get(link).headers["Location"].endswith("/invite")
    assert "work any more" in text(browser.post(link, follow_redirects=True))


@pytest.mark.parametrize("key", ["x", "a" * 16, "a" * 200, "%00%00%00%00%00%00%00%00"])
def test_made_up_keys(browser, key):
    assert browser.get(f"/join/{key}").status_code == 404


def test_your_code_page_has_both_codes_and_a_scanner(browser):
    page = text(browser.get("/invite"))
    assert re.findall(r'data-qr="http://localhost(/[a-z]*)', page) == ["/join", "/"]  # one adds you, one is the website
    assert 'href="/invite/scan"' in page
    scan = browser.get("/invite/scan")
    assert "data-code-scan" in text(scan) and "'wasm-unsafe-eval'" in scan.headers["Content-Security-Policy"]
    assert "wasm-unsafe-eval" not in browser.get("/invite").headers["Content-Security-Policy"]
    for path_ in ("/people/lifter", "/sharing"):
        assert 'href="/invite"' in text(browser.get(path_))


def test_becoming_friends_gets_the_party_popper(browser, make_browser):
    page = text(make_browser("other").post(path(browser), follow_redirects=True))
    assert 'data-toast="friend"' in page and "are friends now" in page
