import io
import re
from datetime import date
from pathlib import Path

import pytest
from conftest import TODAY

from gym_tracker import badges, db
from gym_tracker.analytics import SetRecord, summarize
from gym_tracker.lifts import Lift, record_board


def text(response):
    return response.get_data(as_text=True)


def make_lift(name, sessions, exercise_id=1, equipment="barbell"):
    sets = [SetRecord(index, day, float(weight), reps) for index, (day, weight, reps) in enumerate(sessions, 1)]
    return Lift(db.Exercise(exercise_id, name, equipment), summarize(sets, equipment))


def set_bodyweight(person, bodyweight):
    form = {"bodyweight": bodyweight, "height_feet": "", "height_inches": "", "in_averages": "1"}
    assert person.post("/about-you", form).status_code == 303


# --- record history ---


def test_record_board_lists_every_record_newest_first():
    squat = make_lift(
        "Back squat",
        [
            (date(2026, 11, 1), 100, 5),  # the baseline
            (date(2026, 11, 4), 105, 5),  # a record
            (date(2026, 11, 8), 100, 5),  # not a record
            (date(2026, 11, 11), 110, 3),  # an estimated 121 kg doesn't beat 122.5 kg
            (date(2026, 11, 15), 107.5, 5),  # a record
        ],
        exercise_id=1,
    )
    bench = make_lift("Bench press", [(date(2026, 11, 20), 80, 5)], exercise_id=2)
    boards = record_board([squat, bench])

    assert [board.lift.exercise.name for board in boards] == ["Bench press", "Back squat"]  # latest first
    history = boards[1].history
    assert [entry.day for entry in history] == [date(2026, 11, 15), date(2026, 11, 4), date(2026, 11, 1)]
    assert round(history[0].gain, 2) == 2.92  # 125.42 - 122.5
    assert history[-1].gain is None
    assert boards[1].best.best_set.weight == 107.5
    assert boards[1].count == 2
    assert boards[0].count == 0


# --- what other people see ---


def test_shared_badges_leave_out_bodyweight_badges():
    lift = make_lift("Deadlift", [(date(2026, 12, 1), 300, 1)])
    shared = badges.shared_collection([lift], TODAY)
    assert shared.total == len(badges.CATALOGUE) - len(
        [badge for badge in badges.CATALOGUE if badge.group in badges.PRIVATE_GROUPS]
    )
    assert all(status.badge.group != "bodyweight" for status in shared.statuses)
    assert "deadlift-220" in shared.earned_ids


def test_showcase_puts_the_hardest_badges_first():
    days = [date(2026, 12, 1), date(2026, 12, 3)]
    lift = make_lift("Deadlift", [(days[0], 140, 5), (days[1], 220, 1)])
    names = [status.badge.id for status in badges.showcase(badges.shared_collection([lift], TODAY))]
    assert names[0] == "deadlift-220"  # red
    assert names.index("deadlift-180") < names.index("deadlift-140")  # blue before yellow
    assert names[-1] == "workouts-1"  # green, and the oldest


# --- your own profile ---


def test_your_profile_shows_your_badges_and_records(browser):
    browser.log(exercise="Back squat", weight="100", reps="5", session_date="2026-12-01")
    browser.log(exercise="Back squat", weight="105", reps="5", session_date="2026-12-03")
    response = browser.get("/people/lifter")
    page = text(response)
    assert response.status_code == 200
    assert '<h1 class="me__name" id="me-name">lifter</h1>' in page
    assert "Two-plate squat" in page
    assert "First PR" in page
    assert "Back squat" in page
    assert "+5.8 in 2 days" in page  # 122.5 kg beat 116.7 kg
    assert "First workout" in page
    assert "Next record: 105 kg &times; 6" in " ".join(page.replace("&nbsp;", " ").split())
    assert 'href="/exercises/1"' in page  # your own lifts link to their pages
    assert "Only you can see this for now." in page


def test_profile_links(browser):
    assert browser.get("/profile").headers["Location"].endswith("/people/lifter")
    assert browser.get("/people/LIFTER").headers["Location"].endswith("/people/lifter")
    assert 'href="/people/lifter"' in text(browser.get("/"))  # in the account menu


def test_your_profile_leaves_out_bodyweight_badges_and_sample_workouts(browser, make_browser):
    set_bodyweight(browser, "80")
    browser.log(exercise="Deadlift", weight="160", reps="1")
    page = text(browser.get("/people/lifter"))
    assert "Three-plate deadlift" in page
    assert "2× bodyweight deadlift" not in page
    assert re.search(r"<dt>Badges</dt><dd[^>]*>\d+</dd>", page)
    assert "2× bodyweight deadlift" in text(browser.get("/badges"))  # still yours to see

    sampler = make_browser("sampler")
    sampler.post("/sample")
    page = text(sampler.get("/people/sampler"))
    assert "Sample workouts only show for you" in page
    assert "Personal records" not in page


# --- someone else's profile ---


def test_friends_see_your_badges_and_records(browser, make_browser):
    friend = make_browser("friend")
    set_bodyweight(browser, "80")
    browser.log(exercise="Deadlift", weight="150", reps="5", session_date="2026-12-01")
    browser.log(exercise="Deadlift", weight="160", reps="3", session_date="2026-12-04")
    assert friend.get("/people/lifter").status_code == 404  # not shared yet
    browser.post("/sharing", {"username": "friend"})

    page = text(friend.get("/people/lifter"))
    assert "lifter's badges" in page
    assert "Three-plate deadlift" in page
    assert "2× bodyweight deadlift" not in page  # it would give away their bodyweight
    assert "lifter's records" in page
    assert "160&nbsp;kg &times;&nbsp;3" in page and "+1.0 in 3 days" in page  # 175 to 176
    assert "Next record" not in page and "All workouts" not in page  # those are for your own lifts
    assert "First workout" in page
    assert 'href="/exercises/' not in page.split("lifter's records")[1].split("lifter's badges")[0]
    assert "You have 0." in page

    assert "Shared with friend." in text(browser.get("/people/lifter"))


def test_sharing_says_badges_are_shared(browser):
    shared = "They'll see your lifts, records, badges, progress charts and the days you trained."
    assert shared in text(browser.get("/sharing"))


# --- profile pictures ---


def jpeg(width=400, height=400, extra=0):
    """The parts of a JPEG that matter here: what it is and how big."""
    size = height.to_bytes(2, "big") + width.to_bytes(2, "big")
    start = b"\xff\xd8\xff\xe0\x00\x10JFIF" + bytes(10)
    return start + b"\xff\xc0\x00\x11\x08" + size + bytes(10 + extra) + b"\xff\xd9"


def upload(browser, data):
    form = {"picture": (io.BytesIO(data), "me.jpg")}
    return browser.post("/account/picture", form, content_type="multipart/form-data")


def test_a_picture_shows_everywhere_and_can_be_removed(browser):
    assert "avatar--photo" not in text(browser.get("/"))
    response = upload(browser, jpeg())
    page = text(browser.get(response.headers["Location"]))
    assert (
        "your new picture" in page and "avatar--photo" in page and page.count("data-crop-input") == 2
    )  # one for the picture and one for the banner
    address = re.search(r'src="(/people/lifter/picture\?v=\w+)"', page).group(1)
    picture = browser.get(address)
    assert picture.data == jpeg() and picture.mimetype == "image/jpeg"
    assert "private" in picture.headers["Cache-Control"] and "immutable" in picture.headers["Cache-Control"]
    upload(browser, jpeg(320, 320))
    assert address not in text(browser.get("/people/lifter"))  # a new picture has a new address
    browser.post("/account/picture", {"remove": "1"})
    assert "avatar--photo" not in text(browser.get("/people/lifter"))
    assert browser.get(address).status_code == 404


@pytest.mark.parametrize(
    "data",
    [b"", b"<svg onload=alert(1)>", b"\xff\xd8\xff", jpeg(4000, 4000), jpeg(400, 300), jpeg(extra=60 * 1024)],
    ids=["nothing", "svg", "cut short", "huge", "not square", "too many bytes"],
)
def test_only_small_square_jpegs_are_kept(browser, data):
    response = upload(browser, data)
    assert "avatar--photo" not in text(browser.get(response.headers["Location"]))
    assert browser.get("/people/lifter/picture").status_code == 404


def test_pictures_are_only_for_people_you_share_with(browser, make_browser):
    upload(browser, jpeg())
    friend, stranger = make_browser("friend"), make_browser("stranger")
    assert friend.get("/people/lifter/picture").status_code == 404
    browser.post("/sharing", {"username": "friend"})
    assert friend.get("/people/lifter/picture").status_code == 200
    assert "/people/lifter/picture?v=" in text(friend.get("/people/lifter"))
    assert stranger.get("/people/lifter/picture").status_code == 404
    assert make_browser().get("/people/lifter/picture").status_code in (302, 303)


# --- the tour ---


def test_the_tour_shows_until_its_closed(browser, make_browser):
    page = text(browser.get("/"))
    assert 'data-tour="/tour/done"' in page and page.count('class="tour__slide"') == 5
    for name in re.findall(r'data-src="/static/(img/tour/\w+\.webp)', page):
        assert (Path(db.__file__).parent / "static" / name).is_file()
    assert "data-tour" not in text(browser.get("/food"))  # only on Home
    assert browser.post("/tour/done").status_code == 204
    assert "data-tour" not in text(browser.get("/"))
    assert "data-tour" in text(browser.get("/?tour=1"))  # to see it again
    assert "data-tour" in text(make_browser("newcomer").get("/"))


# --- banners ---


def upload_banner(browser, data):
    return browser.post("/account/banner", {"banner": (io.BytesIO(data), "b.jpg")}, content_type="multipart/form-data")


def test_a_banner_replaces_the_usual_background_until_removed(browser):
    page = text(browser.get("/people/lifter"))
    assert "gym-rack" in page and "Add banner" in page
    page = text(browser.get(upload_banner(browser, jpeg(1200, 600, extra=90 * 1024)).headers["Location"]))
    assert "gym-rack" not in page and "Change banner" in page
    address = re.search(r'src="(/people/lifter/banner\?v=\w+)"', page).group(1)
    assert browser.get(address).mimetype == "image/jpeg"
    browser.post("/account/banner", {"remove": "1"})
    assert "gym-rack" in text(browser.get("/people/lifter"))
    assert browser.get(address).status_code == 404


@pytest.mark.parametrize("data", [b"", b"<svg>", jpeg(600, 600), jpeg(4000, 2000), jpeg(1200, 600, extra=130 * 1024)])
def test_only_small_wide_jpegs_become_banners(browser, data):
    upload_banner(browser, data)
    assert browser.get("/people/lifter/banner").status_code == 404


def test_banners_are_only_for_people_you_share_with(browser, make_browser):
    upload_banner(browser, jpeg(1200, 600))
    friend, stranger = make_browser("friend"), make_browser("stranger")
    assert friend.get("/people/lifter/banner").status_code == 404
    browser.post("/sharing", {"username": "friend"})
    assert friend.get("/people/lifter/banner").status_code == 200
    assert "/people/lifter/banner?v=" in text(friend.get("/people/lifter"))
    assert stranger.get("/people/lifter/banner").status_code == 404


def test_your_profile_comes_first_in_the_account_menu(browser):
    menu = text(browser.get("/")).split('class="account-menu__list"')[1]
    assert re.search(r'href="([^"]+)"', menu).group(1) == "/people/lifter"


def test_settings_are_behind_the_gear_not_in_a_long_list(browser):
    profile = text(browser.get("/people/lifter"))
    assert 'class="topbar__gear" href="/account"' in profile and "Take the tour" not in profile
    assert "topbar__gear" not in text(browser.get("/"))
    page = text(browser.get("/account"))
    for link in ("/about-you", "/app", "/whats-inside", "/import", "/export.csv", "/logout"):
        assert f'"{link}"' in page, link
    wrong = text(browser.post("/account/delete", {"confirm_username": "nope"}))
    assert re.search(r'id="delete" open>', wrong)  # so the mistake can be seen


def test_phones_are_asked_to_use_it_as_an_app(browser):
    assert "data-app-ask" not in text(browser.get("/"))  # not before they've tried it
    browser.log(exercise="Bench press", weight="60", reps="8", session_date="2026-12-09")
    for path in ("/", "/library", "/today", "/food", "/people/lifter"):
        assert "data-app-ask" in text(browser.get(path)), path
    for path in ("/app", "/account", "/photo"):
        assert "data-app-ask" not in text(browser.get(path)), path
