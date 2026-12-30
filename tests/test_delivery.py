"""Getting pages to the browser quickly: compression, caching, and pages loaded ahead of time."""

import gzip
import re
import time

import pytest

from gym_tracker import __version__, csrf
from gym_tracker.delivery import DAY, YEAR
from gym_tracker.formatting import asset

GZIP = {"Accept-Encoding": "gzip, deflate, br"}
PRELOAD = {"X-Preload": "1"}


def text(response):
    return response.get_data(as_text=True)


# Compression


def test_pages_are_compressed_for_browsers_that_accept_it(browser):
    plain = browser.get("/library")
    packed = browser.get("/library", headers=GZIP)
    assert "Content-Encoding" not in plain.headers
    assert packed.headers["Content-Encoding"] == "gzip"
    assert "Accept-Encoding" in packed.headers["Vary"]
    assert int(packed.headers["Content-Length"]) == len(packed.data) < len(plain.data) / 5
    unpacked = gzip.decompress(packed.data).decode()
    assert re.search(r"<h1[^>]*>Exercises</h1>", unpacked) and unpacked.endswith("</html>")


@pytest.mark.parametrize("path", ["/static/css/app.css", "/static/js/app.js", "/static/body.svg", "/static/icons.svg"])
def test_static_text_files_are_compressed(guest, path):
    plain = guest.get(path).data
    for _ in range(2):  # the second time, it's already packed
        packed = guest.get(path, headers=GZIP)
        assert packed.headers["Content-Encoding"] == "gzip"
        assert gzip.decompress(packed.data) == plain


def test_pictures_and_fonts_are_sent_as_they_are(guest):
    for path in ("/static/icons/icon-192.png", "/static/fonts/photo-tall.woff2", "/static/img/gym-rack.webp"):
        response = guest.get(path, headers=GZIP)
        assert response.status_code == 200 and "Content-Encoding" not in response.headers


# Caching


def test_versioned_files_are_kept_for_a_year(guest):
    response = guest.get("/static/css/app.css?v=7")
    assert response.headers["Cache-Control"] == f"public, max-age={YEAR}, immutable"
    # A file with no version in its address could change, so it's checked now and then.
    assert "immutable" not in guest.get("/static/css/app.css").headers["Cache-Control"]
    etag = guest.get("/static/css/app.css?v=7", headers=GZIP).headers["ETag"]
    assert guest.get("/static/css/app.css?v=7", headers={**GZIP, "If-None-Match": etag}).status_code == 304


def test_pages_are_not_cached_by_the_browser(browser):
    assert "max-age" not in browser.get("/").headers.get("Cache-Control", "")


# Pages loaded ahead of time


def test_only_a_page_you_open_renews_the_session_once_a_day(browser, monkeypatch):
    now = [time.time()]
    monkeypatch.setattr(time, "time", lambda: now[0])
    browser.get("/food")
    assert "Set-Cookie" not in browser.get("/food").headers
    now[0] += DAY
    ahead = browser.get("/food", headers=PRELOAD)
    assert ahead.status_code == 200 and "Set-Cookie" not in ahead.headers
    # These are asked for at the same time as a page. Answering last, they'd undo what the page changed.
    for path in ("/sw.js", "/manifest.webmanifest", "/static/css/app.css", "/people/lifter/picture"):
        assert "Set-Cookie" not in browser.get(path).headers, path
    assert "Expires=" in browser.get("/food").headers["Set-Cookie"]


def test_a_form_still_works_when_something_else_was_asked_for_first(app, browser):
    """Right after signing in, the browser asks for the page and the service worker at once."""
    before = browser.client.get_cookie("session").value
    browser.get("/cardio")  # its form has a token, which is in the cookie from now on
    after = browser.client.get_cookie("session").value
    slow = app.test_client()
    slow.set_cookie("session", before)
    assert slow.get("/sw.js").status_code == 200
    assert slow.get_cookie("session").value == before != after  # so there's nothing for it to put back


def test_a_waiting_message_is_kept_for_the_page_you_open(browser):
    browser.log(follow=False)  # the message about it is waiting
    assert browser.get("/", headers=PRELOAD).status_code == 204
    page = browser.get("/exercises/1")
    assert "Logged 1 set of Back squat." in text(page)
    assert browser.get("/", headers=PRELOAD).status_code == 200


def test_pages_with_news_are_marked_as_only_for_now(browser):
    browser.get("/")  # says your account's been made
    assert "X-One-Time" not in browser.get("/").headers
    assert browser.log().headers["X-One-Time"] == "1"
    assert "X-One-Time" not in browser.get("/exercises/1").headers


def test_signed_out_pages_are_never_loaded_ahead(guest):
    response = guest.get("/food", headers=PRELOAD)
    assert response.status_code == 302 and "Set-Cookie" not in response.headers


def test_the_service_worker_forgets_pages_when_something_changes(guest):
    script = text(guest.get("/sw.js"))
    assert 'request.method !== "GET" || SIGN_IN.test(url.pathname)' in script
    assert "fast-pages.js" in script and "brand.svg" in script
    start = guest.get("/manifest.webmanifest").get_json()["start_url"]
    assert f'const APP_START = "{start}";' in script  # so the app can open on the Home it kept


def test_a_changed_file_gets_a_new_address(app, tmp_path, monkeypatch):
    monkeypatch.setattr(app, "static_folder", str(tmp_path))
    (tmp_path / "a.css").write_text("one")
    with app.test_request_context():
        first = asset("a.css")
        assert re.fullmatch(r"/static/a\.css\?v=[0-9a-f]{10}", first) and asset("a.css") == first
        (tmp_path / "a.css").write_text("two")
        assert asset("a.css") == first  # each file is read once, so pages stay quick
        monkeypatch.setitem(app.config, "DEBUG", True)
        assert asset("a.css") != first  # unless you're working on the app
        assert asset("missing.css") == f"/static/missing.css?v={__version__}"
    with app.test_request_context(environ_overrides={"SCRIPT_NAME": "/gym"}):
        assert asset("a.css").startswith("/gym/static/a.css?v=")


def test_saving_from_any_form_is_noticed(browser):
    # fast-pages.js hears forms being sent, so the pages behind you aren't left with old numbers.
    # A form sent with submit() makes no sound, so nothing should use it when requestSubmit() works.
    for name in ("app", "workout-photo"):
        script = text(browser.get(f"/static/js/{name}.js"))
        for line in script.splitlines():
            if ".submit()" in line:
                assert "requestSubmit" in line or "else" in line, line


# Form tokens


def test_form_tokens_look_different_every_time_but_all_work(browser):
    def token():
        return re.search(r'name="csrf_token" value="([^"]+)"', text(browser.get("/cardio"))).group(1)

    first, second = token(), token()
    assert first != second
    for each in (first, second):
        assert browser.client.post("/sample/remove", data={"csrf_token": each}).headers["Location"] == "/"
    assert not csrf.token_matches(first[:-8] + "AAAAAAA=", "anything")
    assert not csrf.token_matches("not base64!", "anything")
    assert not csrf.token_matches("", "anything")
