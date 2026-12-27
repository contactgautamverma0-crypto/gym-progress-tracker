"""Badge medals, and workout photos with the stats drawn on."""

import json
import re
from datetime import date, timedelta

import pytest

from gym_tracker import badges, db
from gym_tracker.views import photo_streak, workout_minutes

TODAY = date(2026, 12, 11)  # a Friday


def text(response):
    return response.get_data(as_text=True)


def ago(days):
    return (TODAY - timedelta(days=days)).isoformat()


def photo_data(page):
    return json.loads(re.search(r'<script type="application/json" id="photo-data">(.*?)</script>', page, re.S).group(1))


# Medals


def test_every_badge_has_a_medal():
    for badge in badges.CATALOGUE:
        assert badge.shape in {"coin", "octagon", "hexagon", "burst", "plate", "shield", "tile"}
        assert badge.metal == {1: "Bronze", 2: "Silver", 3: "Gold", 4: "Elite"}[badge.tier]
        assert badge.label or badge.emblem  # something to show in the middle
    by_id = {badge.id: badge for badge in badges.CATALOGUE}
    assert (by_id["workouts-1"].shape, by_id["workouts-1"].emblem) == ("coin", "dumbbell")
    assert (by_id["days-30"].shape, by_id["days-30"].emblem) == ("hexagon", "flame")
    assert (by_id["streak-4"].shape, by_id["streak-4"].emblem) == ("octagon", "calendar")
    assert by_id["plateau-breaker"].emblem == "trending-up"  # its own icon wins
    assert by_id["deadlift-180"].shape == "plate" and by_id["deadlift-180"].emblem == ""
    assert by_id["bw-deadlift-2"].shape == "shield"
    assert by_id["volume-100"].shape == "tile"


def test_badges_page_counts_medals_by_metal(browser):
    page = text(browser.get("/badges"))
    assert "the better the metal: bronze, silver, gold, then elite" in page
    for metal in ("Bronze 0/9", "Silver 0/13", "Gold 0/12", "Elite 0/12"):
        assert metal in page
    browser.log(session_date=ago(1))
    assert "Bronze 1/9" in text(browser.get("/badges"))  # Day one


def test_earned_and_locked_medals(browser):
    browser.log(session_date=ago(1), weight="100")
    page = text(browser.get("/badges"))
    day_one = re.search(r'<li class="award is-earned[^"]*">.*?Day one.*?</li>', page, re.S).group(0)
    assert re.search(r'class="medal medal--medium medal--coin medal--tier-1 is-earned"', day_one)
    assert 'fill="url(#medal-metal-1)"' in day_one and "url(#medal-enamel-showing-up)" in day_one
    assert 'href="#medal-ridges"' in day_one  # a coin's milled edge
    assert "medal__lock" not in day_one
    # A two-plate squat needs 100 kg: 100 x 5 is already there.
    squat = re.search(r'<li class="award[^"]*">(?:(?!</li>).)*?Two-plate squat.*?</li>', page, re.S).group(0)
    assert "is-earned" in squat
    # A three-plate squat needs 140 kg: 100 of 140 is 71.4%, so the face is that full.
    three = re.search(r'<li class="award[^"]*">(?:(?!</li>).)*?Three-plate squat.*?</li>', page, re.S).group(0)
    assert "medal--plate medal--tier-3 is-locked" in three
    assert 'fill="url(#medal-metal-locked)"' in three
    assert '<rect x="0" y="28.6" width="100" height="71.4" fill="url(#medal-enamel-plates-3)"' in three
    assert 'clip-path="url(#medal-clip-plate)"' in three
    assert "medal__lock" in three


def test_medal_art_is_on_every_page_once(browser, guest):
    page = text(browser.get("/"))
    assert page.count('id="medal-metal-1"') == 1 and page.count('id="medal-clip-shield"') == 1
    assert 'id="medal-metal-1"' not in text(guest.get("/login"))


def test_small_medals_leave_out_the_emblem_and_unit(browser):
    browser.log(session_date=ago(1))
    strip = re.search(r'<section class="award-strip".*?</section>', text(browser.get("/")), re.S).group(0)
    smalls = re.findall(r'<svg class="medal medal--small.*?</svg>', strip, re.S)
    assert len(smalls) == 3
    for small in smalls:
        assert "medal__unit" not in small and "medal__lock" not in small
        if "medal__num" in small:
            assert "medal__emblem" not in small


def test_new_badge_toast_shows_the_medal(browser):
    page = text(browser.log(session_date=ago(1)))
    toast = re.search(r'<div class="toast toast--badge".*?</div>', page, re.S).group(0)
    # The hardest of the badges just earned: a two-plate squat (silver) beats day one (bronze).
    assert "medal medal--small medal--plate medal--tier-2 is-earned" in toast


# Workout photos


def test_photo_page_before_any_workouts(browser):
    page = text(browser.get("/photo"))
    assert "Once you've" in page and "logged a workout" in page
    assert "workout-photo.js" not in page


def test_photo_page_shows_the_latest_workout(browser):
    browser.log(exercise="Back squat", session_date=ago(3), weight="100")
    browser.log(exercise="Back squat", session_date=ago(1), weight="105", sets="3")
    browser.log(exercise="Bench press", session_date=ago(1), weight="80")
    page = text(browser.get("/photo"))
    data = photo_data(page)
    assert data["date"] == "Thu 10 Dec 2026"
    assert data["title"] == "Back squat, Bench press"
    assert data["sets"] == 4
    assert data["volume"] == 105 * 5 * 3 + 80 * 5
    assert data["records"] == [{"name": "Back squat", "best": "105 kg \u00d7 5"}]
    assert data["exercises"][1] == {"name": "Bench press", "sets": 1, "best": "80 kg \u00d7 5"}
    assert data["streak"] == 3  # 8 Dec to 10 Dec
    assert data["minutes"] is None  # logged all at once
    assert '<option value="2026-12-10" selected>Thu 10 Dec 2026 (yesterday)</option>' in page
    assert '<option value="2026-12-08">Tue 8 Dec 2026</option>' in page
    assert "workout-photo.js" in page
    assert 'data-photo-show="records">' in page.replace(" checked", "")  # records can be shown


def test_photo_page_picks_a_day(browser):
    browser.log(exercise="Back squat", session_date=ago(3), weight="100")
    browser.log(exercise="Deadlift", session_date=ago(1), weight="140")
    assert photo_data(text(browser.get(f"/photo?day={ago(3)}")))["title"] == "Back squat"
    # A day without a workout, or nonsense, shows the latest one.
    assert photo_data(text(browser.get(f"/photo?day={ago(2)}")))["title"] == "Deadlift"
    assert photo_data(text(browser.get("/photo?day=soon")))["title"] == "Deadlift"


def test_photo_page_without_records_or_streak(browser):
    browser.log(exercise="Back squat", session_date=ago(30), weight="100")
    browser.log(exercise="Back squat", session_date=ago(20), weight="90")
    page = text(browser.get("/photo"))
    data = photo_data(page)
    assert data["records"] == [] and data["streak"] == 0
    assert "(none this time)" in page and "(not on one)" in page


def test_photo_time_comes_from_when_sets_were_logged(app, browser):
    browser.log(exercise="Back squat", session_date=TODAY.isoformat(), sets="3")
    with app.app_context():
        conn = db.connect(app.config["DATABASE"])
        ids = [row[0] for row in conn.execute("SELECT id FROM sets ORDER BY id")]
        for index, set_id in enumerate(ids):
            conn.execute(
                "UPDATE sets SET created_at = datetime('2026-12-11 06:00:00', ?) WHERE id = ?",
                (f"+{index * 20} minutes", set_id),
            )
        conn.commit()
        user_id = conn.execute("SELECT id FROM users").fetchone()[0]
        assert db.set_times(conn, user_id, TODAY) == [
            "2026-12-11 06:00:00",
            "2026-12-11 06:20:00",
            "2026-12-11 06:40:00",
        ]
    page = text(browser.get("/photo"))
    assert photo_data(page)["minutes"] == 45
    assert 'value="45"' in page and "Worked out from when you logged your first and last set." in page


@pytest.mark.parametrize(
    "times, minutes",
    [
        ([], None),
        (["2026-12-11 06:00:00"], None),
        (["2026-12-11 06:00:00", "2026-12-11 06:05:00"], None),  # typed in afterwards
        (["2026-12-11 06:00:00", "2026-12-11 06:30:00", "2026-12-11 07:04:00"], 69),
        (["2026-12-11 06:00:00", "2026-12-11 11:00:00"], None),  # not one workout
        (["yesterday", "today"], None),
    ],
)
def test_workout_minutes(times, minutes):
    assert workout_minutes(times) == minutes


def test_photo_streak():
    days = [TODAY - timedelta(days=n) for n in (10, 6, 5, 3, 1)]
    assert photo_streak(days, TODAY - timedelta(days=1)) == 6  # 5 Dec to 10 Dec
    assert photo_streak(days, TODAY - timedelta(days=5)) == 2  # 5 and 6 days ago
    assert photo_streak(days, TODAY - timedelta(days=6)) == 0  # one workout on its own isn't a streak
    assert photo_streak(days, TODAY - timedelta(days=10)) == 0


def test_home_screen_links_to_workout_photos(browser):
    browser.log(exercise="Back squat", session_date=ago(1))
    page = text(browser.get("/"))
    assert f'class="recent-photo" href="/photo?day={ago(1)}"' in page
    browser.log(exercise="Back squat", session_date=TODAY.isoformat())
    next_up = re.search(r'<section class="next-up.*?</section>', text(browser.get("/")), re.S).group(0)
    assert f'href="/photo?day={TODAY.isoformat()}"' in next_up and "Share today's workout" in next_up


def test_photo_page_needs_login(guest):
    assert guest.get("/photo").status_code in (302, 303)
