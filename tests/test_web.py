import csv
import io
import json
import re
from datetime import date, datetime, timezone
from html.parser import HTMLParser

import pytest

from gym_tracker import auth, context, db
from gym_tracker.web import create_app

TODAY = date(2026, 12, 11)


def text(response):
    return response.get_data(as_text=True)


def chart_points(html):
    match = re.search(r'<script type="application/json" id="chart-data">(.*?)</script>', html, re.S)
    return json.loads(match.group(1))["points"]


class AssetCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = set()
        self.ids = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for name in ("src", "href"):
            value = attrs.get(name) or ""
            if value.startswith("/static/"):
                self.urls.add(value.split("#")[0])
        if attrs.get("id"):
            self.ids.append(attrs["id"])


# --- pages ---


def test_empty_dashboard_invites_you_to_start(browser):
    page = text(browser.get("/"))
    assert "Start with your first set" in page
    assert "Add sample workouts" in page
    assert "You're looking at sample workouts" not in page


def test_logging_a_set_goes_to_the_exercise_page(browser):
    response = browser.log(follow=False, sets="3")
    assert response.status_code == 303
    assert response.headers["Location"].endswith("/exercises/1")
    page = text(browser.get("/exercises/1"))
    assert "Logged 3 sets of Back squat." in page
    assert page.count('class="sets__lift"') == 3


def test_a_new_record_is_celebrated(browser):
    browser.log(weight="100")
    page = text(browser.log(weight="105", session_date="2026-12-04"))
    assert "New record on Back squat: estimated max 122.5 kg." in page
    assert 'data-toast="record"' in page


def test_the_first_set_is_not_called_a_record(browser):
    page = text(browser.log())
    assert "Logged 1 set of Back squat." in page
    assert 'data-toast="record"' not in page


def test_invalid_form_keeps_what_you_typed(browser):
    response = browser.log(follow=False, exercise="Front squat", weight="lots", reps="5")
    page = text(response)
    assert response.status_code == 200
    assert "Nothing was saved." in page
    assert "Enter the weight as a number, like 60 or 62.5." in page
    assert 'value="Front squat"' in page
    assert 'aria-invalid="true"' in page


def test_home_shows_lifts_records_and_volume(browser):
    browser.log(weight="100", session_date="2026-12-01")
    browser.log(weight="110", session_date="2026-12-08")
    browser.log(exercise="Bench press", weight="70", reps="8", session_date="2026-12-08")
    page = text(browser.get("/"))
    tile = re.search(r'<a class="tile tile--record".*?</a>', page, re.S).group(0)
    assert "Latest record" in tile and "110<" in tile and "Back squat, 3 days ago" in tile
    # 110 x 5 and 70 x 8 this week, 100 x 5 last week.
    volume = re.search(r'<a class="tile tile--volume".*?</a>', page, re.S).group(0)
    assert "1.1<" in volume and "tonnes" in volume
    assert re.findall(r"--share: (\d+)%", volume) == ["0"] * 6 + ["45", "100"]
    assert ">Back squat</a>" in page
    assert ">Bench press</a>" in page
    assert "Recent workouts" in page
    # Every lift has a unique view-transition name for the page animation.
    names = re.findall(r"view-transition-name: (lift-\d+)", page)
    assert len(names) == len(set(names)) == 2


def test_exercise_page_has_chart_data_coach_and_history(browser):
    browser.log(weight="100", session_date="2026-11-01")
    browser.log(weight="105", session_date="2026-11-08")
    page = text(browser.get("/exercises/1"))
    points = chart_points(page)
    assert [p["record"] for p in points] == [False, True]
    assert points[1]["e1rm"] == pytest.approx(122.5)
    assert "Time to add weight" in page
    assert "weight=107.5" in page and "reps=5" in page
    assert page.count('class="session"') == 2
    assert "data-confirm=" in page


def test_unknown_pages_get_a_friendly_404(browser):
    for path in ("/exercises/999", "/no-such-page"):
        response = browser.get(path)
        assert response.status_code == 404
        assert "Page not found" in text(response)


def test_delete_needs_a_post(browser):
    browser.log()
    assert browser.get("/sets/1/delete").status_code == 405


def test_deleting_sets(browser):
    browser.log(sets="2")
    response = browser.post("/sets/1/delete", follow_redirects=True)
    assert "Set deleted." in text(response)
    response = browser.post("/sets/2/delete", follow_redirects=True)
    assert "That was the last set of Back squat" in text(response)
    assert browser.get("/exercises/1").status_code == 404
    response = browser.post("/sets/2/delete", follow_redirects=True)
    assert "That set had already been deleted." in text(response)


def test_invalid_values_are_not_put_back_into_date_and_number_inputs(browser):
    page = text(browser.log(follow=False, session_date="soon", weight="heavy", reps="5x", sets="2"))
    assert 'name="session_date" type="date" value=""' in page
    assert 'name="weight" type="number"' in page and 'value="heavy"' not in page
    assert 'value="5x"' not in page
    assert 'name="sets" type="number" inputmode="numeric" step="1" min="1" max="20" value="2"' in page


def test_log_form_prefills_from_the_address(browser):
    page = text(browser.get("/log?exercise=Deadlift&weight=160&reps=5"))
    assert 'value="Deadlift"' in page
    assert 'value="160"' in page
    assert "Each side: 25 + 25 + 20 kg." in page
    assert f'max="{TODAY.isoformat()}"' in page


@pytest.mark.parametrize("weight", ["1e12", "nan", "-5", "inf", "abc"])
def test_log_form_survives_odd_prefill(browser, weight):
    response = browser.get(f"/log?weight={weight}")
    assert response.status_code == 200
    assert "Enter a weight to see the plates." in text(response)


# --- sample workouts ---


def test_sample_workouts_can_be_added_and_removed(browser):
    page = text(browser.post("/sample", follow_redirects=True))
    assert "Sample workouts added." in page
    assert "Sample workouts. Only you see them." in page
    assert "Deadlift" in page and "New record" in page

    page = text(browser.post("/sample", follow_redirects=True))
    assert "only be added when you haven&#39;t logged anything yet" in page

    page = text(browser.post("/sample/remove", follow_redirects=True))
    assert "Sample workouts removed." in page
    assert "Start with your first set" in page

    page = text(browser.post("/sample/remove", follow_redirects=True))
    assert "There were no sample workouts to remove." in page


def test_every_sample_page_renders(browser):
    browser.post("/sample")
    for exercise_id in range(1, 7):
        assert browser.get(f"/exercises/{exercise_id}").status_code == 200
    assert browser.get("/log").status_code == 200


# --- export ---


def test_export_csv(browser):
    browser.log(weight="102.5", sets="2")
    browser.log(exercise="=HYPERLINK(1)", weight="60", reps="1")
    response = browser.get("/export.csv")
    assert response.mimetype == "text/csv"
    assert 'filename="spot-me-bro-lifter-2026-12-11.csv"' in response.headers["Content-Disposition"]
    rows = list(csv.reader(io.StringIO(response.get_data().decode("utf-8-sig"))))
    names = "date,exercise,equipment,weight_kg,reps,estimated_max_kg,drop_set,rest_seconds,warmup,superset"
    assert rows[0] == names.split(",")
    assert rows[1] == ["2026-12-01", "Back squat", "barbell", "102.5", "5", "119.6", "", "", "", ""]
    assert rows[3][1] == "'=HYPERLINK(1)"  # not run as a spreadsheet formula
    assert len(rows) == 4


# --- security ---


def test_forms_without_the_token_are_refused(browser):
    response = browser.client.post(
        "/log",
        data={"exercise": "Back squat", "session_date": "2026-12-01", "weight": "100", "reps": "5"},
    )
    assert response.status_code == 303
    page = text(browser.get("/"))
    assert "That form had expired" in page
    assert "Start with your first set" in page


def test_a_wrong_or_unusual_token_is_refused(browser):
    browser.token()
    for bad in ("wrong", "ünïcode"):
        response = browser.client.post("/sample", data={"csrf_token": bad})
        assert response.status_code == 303
    assert "Start with your first set" in text(browser.get("/"))


def test_expired_form_returns_to_the_same_page(app):
    client = app.test_client()
    response = client.post("/log", data={}, headers={"Referer": "http://localhost/log?exercise=Curl"})
    assert response.headers["Location"] == "/log?exercise=Curl"
    response = client.post("/log", data={}, headers={"Referer": "https://evil.example/phish"})
    assert response.headers["Location"] == "/"


def test_security_headers(browser):
    response = browser.get("/")
    policy = response.headers["Content-Security-Policy"]
    assert "script-src 'self'" in policy and "frame-ancestors 'none'" in policy
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


# Every kind of page, for the checks that should hold on all of them.
PAGES = (
    "/",
    "/log",
    "/exercises/1",
    "/exercises/2",
    "/averages",
    "/sharing",
    "/people/friend",
    "/account",
    "/no-such-page",
)


@pytest.fixture
def auth_pages(guest, make_browser, local_app):
    """The pages people see before they're logged in, in every form they take."""
    pages = [text(guest.get("/login"))]
    conn = db.connect(guest.client.application.config["DATABASE"])
    db.create_user(conn, "oldie", auth.hash_password("old password here", "pbkdf2:sha256:1000"), TODAY)
    conn.close()
    newcomer = make_browser()
    newcomer.google_login("g-new", "new@example.com", name="New")
    pages.append(text(newcomer.get("/welcome")))
    pages.append(text(newcomer.post("/welcome", {"username": "a b"})))
    local = local_app.test_client()
    pages.append(text(local.get("/login")))
    return pages


@pytest.fixture
def full_browser(browser, make_browser):
    """Logged in, with sample workouts and a friend who shares with them."""
    browser.post("/sample")
    friend = make_browser("friend")
    friend.log(weight="120")
    friend.post("/sharing", {"username": "lifter"})
    return browser


def test_no_inline_scripts_so_the_policy_holds(full_browser, auth_pages):
    pages = [text(full_browser.get(path)) for path in PAGES] + auth_pages
    for page in pages:
        for script in re.findall(r"<script([^>]*)>(.*?)</script>", page, re.S):
            attributes, body = script
            assert 'type="application/json"' in attributes or ("src=" in attributes and not body.strip())
        assert " onclick=" not in page and " onsubmit=" not in page


def test_names_are_escaped(browser):
    browser.log(exercise="<script>alert(1)</script>")
    page = text(browser.get("/"))
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


# --- assets ---


def test_every_static_file_a_page_uses_exists(full_browser, auth_pages):
    collector = AssetCollector()
    for path in PAGES:
        collector.feed(text(full_browser.get(path)))
    for page in auth_pages:
        collector.feed(page)
    assert any("chart.umd.min.js" in url for url in collector.urls)
    assert any("race-chart.js" in url for url in collector.urls)
    assert any("icons.svg" in url for url in collector.urls)
    for url in collector.urls:
        assert full_browser.get(url).status_code == 200, url


def test_static_files_have_the_right_types_even_if_the_system_says_otherwise(app):
    import mimetypes

    mimetypes.add_type("text/plain", ".js")  # what a misconfigured Windows registry reports
    mimetypes.add_type("text/plain", ".css")
    create_app({"DATABASE": app.config["DATABASE"], "SECRET_KEY": "x"})
    client = app.test_client()
    assert client.get("/static/js/app.js").mimetype == "text/javascript"
    assert client.get("/static/css/app.css").mimetype == "text/css"
    assert client.get("/static/icons.svg").mimetype == "image/svg+xml"


def test_icons_used_by_templates_are_in_the_sprite(full_browser, auth_pages):
    sprite = text(full_browser.get("/static/icons.svg"))
    pages = "".join(text(full_browser.get(path)) for path in PAGES + ("/exercises/3",))
    pages += "".join(auth_pages)
    used = set(re.findall(r"icons\.svg\?v=[^#\"]+#(i-[a-z0-9-]+)", pages))
    assert used
    for icon in used:
        assert f'id="{icon}"' in sprite


def test_ids_are_unique_on_each_page(full_browser, auth_pages):
    for path in PAGES:
        collector = AssetCollector()
        collector.feed(text(full_browser.get(path)))
        assert len(collector.ids) == len(set(collector.ids)), path
    for page in auth_pages:
        collector = AssetCollector()
        collector.feed(page)
        assert len(collector.ids) == len(set(collector.ids))


# --- app setup ---


def test_database_and_secret_key_default_to_the_instance_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("GYM_DB", raising=False)
    monkeypatch.delenv("SECRET_KEY", raising=False)
    folder = tmp_path / "instance"
    first = create_app({"TESTING": True}, instance_path=str(folder))
    second = create_app({"TESTING": True}, instance_path=str(folder))
    assert first.config["DATABASE"] == str(folder / "gym.db")
    assert len(first.config["SECRET_KEY"]) == 64
    assert second.config["SECRET_KEY"] == first.config["SECRET_KEY"]  # kept between restarts
    assert (folder / "secret_key").exists()


def test_environment_variables_are_respected(tmp_path, monkeypatch):
    monkeypatch.setenv("GYM_DB", str(tmp_path / "other.db"))
    monkeypatch.setenv("SECRET_KEY", "from-env")
    app = create_app()
    assert app.config["DATABASE"] == str(tmp_path / "other.db")
    assert app.config["SECRET_KEY"] == "from-env"


# --- equipment ---


def picture(page):
    """Which picture a page shows for its main lift: barbell, dumbbells or none."""
    if "data-dumbbells " in page:
        return "dumbbells"
    if "data-barbell " in page:
        return "barbell"
    return "none"


def test_dumbbell_lifts_get_dumbbells_and_matching_words(browser):
    browser.log(exercise="Incline dumbbell press", equipment="dumbbell", weight="22.5", reps="10")
    browser.log(
        exercise="Incline dumbbell press", equipment="dumbbell", weight="22.5", reps="12", session_date="2026-12-04"
    )
    page = text(browser.get("/exercises/1"))
    assert picture(page) == "dumbbells"
    assert "Try 25 kg dumbbells for 12 reps next time." in page
    assert 'id="settings-equipment-dumbbell" name="equipment" value="dumbbell" checked' in page
    assert "A pair of 25 kg dumbbells." in page


def test_other_equipment_has_no_picture(browser):
    browser.log(exercise="Lat pulldown", equipment="other", weight="60", reps="10")
    browser.log(exercise="Lat pulldown", equipment="other", weight="62.5", reps="10", session_date="2026-12-04")
    page = text(browser.get("/exercises/1"))
    assert picture(page) == "none"
    assert "coach--plain" in page


def test_changing_equipment_on_the_exercise_page(browser):
    browser.log(exercise="Curl", weight="15", reps="10")
    response = browser.post("/exercises/1/equipment", {"equipment": "dumbbell"}, follow_redirects=True)
    page = text(response)
    assert "Curl is now done with dumbbells." in page
    assert picture(page) == "dumbbells"
    page = text(browser.post("/exercises/1/equipment", {"equipment": "dumbbell"}, follow_redirects=True))
    assert "Curl is already done with dumbbells." in page
    page = text(browser.post("/exercises/1/equipment", {"equipment": "trampoline"}, follow_redirects=True))
    assert "Choose barbell, dumbbells or other." in page
    assert browser.post("/exercises/99/equipment", {"equipment": "other"}).status_code == 404


def test_changing_equipment_needs_the_form_token(app):
    client = app.test_client()
    assert client.post("/exercises/1/equipment", data={"equipment": "other"}).status_code == 303


def test_the_log_form_changes_equipment_only_when_you_pick_it(browser):
    browser.log(exercise="Curl", equipment="dumbbell", weight="15", reps="10")
    page = text(browser.log(exercise="curl", equipment="barbell", weight="15", reps="11"))
    assert "now done with" not in page
    assert picture(text(browser.get("/exercises/1"))) == "dumbbells"
    page = text(browser.log(exercise="Curl", equipment="other", equipment_touched="1", weight="15", reps="12"))
    assert "It&#39;s now done with other equipment." in page
    assert picture(text(browser.get("/exercises/1"))) == "none"


def test_the_log_form_shows_a_known_lifts_equipment(browser):
    browser.log(exercise="Dumbbell row", equipment="dumbbell", weight="30", reps="10")
    page = text(browser.get("/log?exercise=Dumbbell%20row&weight=30&reps=10"))
    assert 'id="equipment-dumbbell" name="equipment" value="dumbbell" checked' in page
    assert "<span data-label-text>Weight per dumbbell</span>" in page
    assert "The weight of one dumbbell." in page
    assert 'data-picture="barbell" hidden' in page
    known = json.loads(re.search(r'id="known-exercises">(.*?)</script>', page, re.S).group(1))
    assert known[0]["equipment"] == "dumbbell"
    page = text(browser.get("/log"))
    assert 'id="equipment-barbell" name="equipment" value="barbell" checked' in page
    assert 'name="equipment_touched" value="0"' in page


def test_known_best_is_sent_with_full_precision(browser):
    browser.log(weight="100", reps="7")  # 123.333... kg
    page = text(browser.get("/log"))
    known = json.loads(re.search(r'id="known-exercises">(.*?)</script>', page, re.S).group(1))
    assert known[0]["best"] == pytest.approx(100 * (1 + 7 / 30), abs=1e-12)


def test_unknown_equipment_in_the_log_form_is_an_error(browser):
    page = text(browser.log(follow=False, equipment="trampoline"))
    assert "Choose barbell, dumbbells or other." in page


def test_choosing_an_exercise_from_the_drop_down(browser):
    browser.log(exercise="My own curl", session_date=TODAY.isoformat())
    for path in ("/log", f"/workouts/{TODAY}/edit"):
        page = browser.get(path).get_data(as_text=True)
        found = json.loads(re.search(r'id="picker-data">(.*?)</script>', page).group(1))
        assert found["yours"] == ["My own curl"] and "js/exercise-picker.js" in page, path
        assert len(browser.get(found["library"]).get_json()) > 250


@pytest.mark.parametrize(
    "offset, day",
    [
        ("480", "2026-12-29"),  # 2 am in Perth, while the server is still on the 28th
        ("0", "2026-12-28"),
        ("-300", "2026-12-28"),
        ("99999", "server"),
        ("soon", "server"),
        (None, "server"),
    ],
)
def test_today_is_the_visitors_date(app, monkeypatch, offset, day):
    monkeypatch.setitem(app.config, "TODAY", None)
    monkeypatch.setattr(context, "now_utc", lambda: datetime(2026, 12, 28, 18, 8, tzinfo=timezone.utc))
    headers = {"Cookie": f"utc_offset={offset}"} if offset else {}
    with app.test_request_context("/", headers=headers):
        assert context.today() == (date.today() if day == "server" else date.fromisoformat(day))
