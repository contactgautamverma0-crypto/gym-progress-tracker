"""Photos with nothing on them, and the ones people keep just for themselves."""

import io
import re

from conftest import TODAY
from test_feed import jpeg

from gym_tracker import db, own_photos, posts


def text(response):
    return response.get_data(as_text=True)


def set_age(app, age, name="lifter"):
    conn = db.connect(app.config["DATABASE"])
    with conn:
        conn.execute("UPDATE users SET age = ?, age_on = ? WHERE username = ?", (age, TODAY.isoformat(), name))
    conn.close()


def keep(browser, data=None):
    page = text(browser.get("/photo/plain"))
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    body = {"csrf_token": token, "picture": (io.BytesIO(data or jpeg()), "photo.jpg")}
    return browser.client.post("/photos", data=body, content_type="multipart/form-data")


def test_a_plain_photo_needs_no_workout_and_says_nothing_about_one(browser):
    page = text(browser.get("/photo/plain"))
    assert "data-studio" in page and '"kind": "plain"' in page.replace('":"', '": "')
    assert "data-photo-style>" not in page and "data-photo-look" not in page and "data-photo-title" not in page
    for path in ("/photo", "/food/photo"):
        assert 'href="/photo/plain"' in text(browser.get(path))


def test_keeping_a_photo_is_for_people_old_enough(app, browser):
    assert "add your age" in text(browser.get("/photo/plain"))
    set_age(app, 15)
    assert "data-photo-keep" not in text(browser.get("/photo/plain"))
    assert keep(browser).status_code == 400
    set_age(app, 25)
    assert "data-photo-keep" in text(browser.get("/photo/plain"))
    assert keep(browser).get_json() == {"next": "/photos"}


def test_only_you_can_see_or_delete_it(app, browser, make_browser):
    other_browser = make_browser("divesh")
    set_age(app, 25)
    keep(browser)
    found = re.search(r'src="(/photos/\d+)"', text(browser.get("/photos"))).group(1)
    picture = browser.get(found)
    assert picture.status_code == 200 and "private" in picture.headers["Cache-Control"]
    assert "Cookie" in picture.headers["Vary"]
    assert other_browser.get(found).status_code == 404
    other_browser.post(f"{found}/delete")
    assert browser.get(found).status_code == 200
    browser.post(f"{found}/delete")
    assert browser.get(found).status_code == 404


def test_bad_files_and_full_albums_are_turned_away(app, browser, monkeypatch):
    set_age(app, 25)
    assert keep(browser, b"not a photo").status_code == 400
    monkeypatch.setattr(own_photos, "MOST", 1)
    assert keep(browser).status_code == 200
    assert "the most" in keep(browser).get_json()["error"]
    monkeypatch.setattr(own_photos, "MOST", 5)
    monkeypatch.setattr(posts, "ROOM", 10)
    assert "no room" in keep(browser).get_json()["error"]


def test_they_go_with_the_account(app, browser):
    set_age(app, 25)
    keep(browser)
    conn = db.connect(app.config["DATABASE"])
    with conn:
        conn.execute("DELETE FROM users WHERE username = 'lifter'")
    assert conn.execute("SELECT COUNT(*) FROM own_photos").fetchone()[0] == 0
    conn.close()
