import csv
import io
import json
import re
from datetime import timedelta

import pytest
from conftest import TODAY

from gym_tracker import db
from gym_tracker.demo_people import DEMO_PEOPLE, add_demo_people


def text(response):
    return response.get_data(as_text=True)


def race(page):
    return json.loads(re.search(r'<script type="application/json" id="race-data">(.*?)</script>', page, re.S).group(1))


def profile(person, bodyweight="", feet="", inches="", in_averages=True):
    form = {"bodyweight": bodyweight, "height_feet": feet, "height_inches": inches}
    if in_averages:
        form["in_averages"] = "1"
    assert person.post("/about-you", form).status_code == 303


# --- one person's lifts stay theirs ---


def test_nobody_can_see_or_change_someone_elses_lifts(browser, make_browser):
    browser.log(exercise="Secret squat", weight="140", sets="2")
    other = make_browser("other")
    assert "set up your workouts" in text(other.get("/"))
    assert "Secret squat" not in text(other.get("/log"))
    assert other.get("/exercises/1").status_code == 404
    assert other.post("/exercises/1/equipment", {"equipment": "dumbbell"}).status_code == 404
    assert "That set had already been deleted." in text(other.post("/sets/1/delete", follow_redirects=True))
    assert "Secret squat" not in other.get("/export.csv").get_data().decode("utf-8-sig")
    assert other.post("/sample/remove").status_code == 303
    page = text(browser.get("/exercises/1"))
    assert page.count('class="sets__lift"') == 2  # untouched
    assert 'id="settings-equipment-barbell" name="equipment" value="barbell" checked' in page


def test_the_same_lift_name_is_separate_for_each_person(browser, make_browser):
    browser.log(weight="100")
    other = make_browser("other")
    response = other.log(follow=False, weight="200")
    assert response.headers["Location"].endswith("/exercises/2")
    assert "Logged 1 set of Back squat." in text(other.get("/exercises/2"))
    # Someone else's 200 kg doesn't stop 101 kg being your record.
    assert "New record on Back squat" in text(browser.log(weight="101", session_date="2026-12-02"))


def test_sample_workouts_are_per_person(browser, make_browser):
    browser.post("/sample")
    other = make_browser("other")
    assert "Add sample workouts" in text(other.get("/"))
    page = text(other.post("/sample", follow_redirects=True))
    assert "Sample workouts added." in page
    other.post("/sample/remove")
    assert "Sample workouts. Only you see them." in text(browser.get("/"))


def test_csv_export_has_only_your_sets(browser, make_browser):
    browser.log(weight="100")
    other = make_browser("other")
    other.log(exercise="Curl", weight="12", reps="10")
    rows = list(csv.reader(io.StringIO(other.get("/export.csv").get_data().decode("utf-8-sig"))))
    assert [row[1] for row in rows[1:]] == ["Curl"]


# --- sharing ---


def test_sharing_with_someone(browser, make_browser):
    friend = make_browser("friend")
    page = text(browser.post("/sharing", {"username": "FRIEND"}, follow_redirects=True))
    assert "friend can now see your progress and compare it with theirs." in page
    assert '<span class="person-row__name">friend</span>' in page
    page = text(browser.post("/sharing", {"username": "friend"}, follow_redirects=True))
    assert "You already share your progress with friend." in page
    page = text(friend.get("/sharing"))
    assert 'href="/people/lifter">lifter</a>' in page
    assert "No workouts yet" in page


@pytest.mark.parametrize(
    "username, message",
    [
        ("", "Enter the username of the person to share with."),
        ("nobody", "There&#39;s no account called nobody. Check the spelling."),
        ("LIFTER", "That&#39;s you. Enter someone else&#39;s username."),
        ("x" * 500, "There&#39;s no account called"),
    ],
)
def test_sharing_problems_are_explained(browser, username, message):
    response = browser.post("/sharing", {"username": username})
    assert response.status_code == 200
    assert message in text(response)


def test_sharing_works_one_way(browser, make_browser):
    friend = make_browser("friend")
    friend.log(weight="120")
    friend.post("/sharing", {"username": "lifter"})
    assert browser.get("/people/friend").status_code == 200
    assert friend.get("/people/lifter").status_code == 404
    assert friend.get("/people/nobody").status_code == 404  # the same answer as for someone who doesn't share


def test_stopping_sharing(browser, make_browser):
    friend = make_browser("friend")
    browser.post("/sharing", {"username": "friend"})
    page = text(browser.post("/sharing/stop", {"username": "friend"}, follow_redirects=True))
    assert "Stopped sharing with friend." in page
    assert "You aren't sharing with anyone yet." in page
    assert friend.get("/people/lifter").status_code == 404
    page = text(browser.post("/sharing/stop", {"username": "friend"}, follow_redirects=True))
    assert "You weren&#39;t sharing with that person" in page


def test_removing_someone_who_shares_with_you(browser, make_browser):
    friend = make_browser("friend")
    friend.post("/sharing", {"username": "lifter"})
    page = text(browser.post("/sharing/remove", {"username": "friend"}, follow_redirects=True))
    assert "Removed friend." in page
    assert browser.get("/people/friend").status_code == 404
    assert "Nobody has shared their progress with you yet." in page
    assert "wasn&#39;t sharing with you" in text(
        browser.post("/sharing/remove", {"username": "friend"}, follow_redirects=True)
    )


# --- comparing with one person ---


@pytest.fixture
def pair(browser, make_browser):
    """lifter and friend, where friend shares with lifter."""
    browser.log(weight="100", session_date="2026-11-24")
    browser.log(weight="105", session_date="2026-12-01")
    browser.log(exercise="Curl", equipment="dumbbell", weight="14", reps="10")
    friend = make_browser("friend")
    friend.log(weight="120", session_date="2026-11-30")
    friend.log(exercise="Deadlift", weight="180")
    friend.log(exercise="Curl", equipment="barbell", weight="30", reps="10")  # not the same as dumbbell curls
    friend.post("/sharing", {"username": "lifter"})
    return browser, friend


def test_the_comparison_page(pair):
    browser, friend = pair
    page = text(browser.get("/people/friend"))
    assert '<h1 class="me__name" id="me-name">friend</h1>' in page
    assert "Sharing with you since 11 Dec" in page
    assert re.findall(r'data-tab-panel="(\w+)"', page) == ["Records", "Badges", "Compare"]
    assert re.findall(r"<dt>(\w+)</dt><dd>(\d+)</dd>", page)[0] == ("Workouts", "2")
    assert page.count('class="duel h2h-card"') == 1
    assert "friend +17.5 kg" in page  # 140.0 against 122.5
    assert "<strong>105 kg &times; 11</strong> would put you in front." in page  # 143.5
    assert "122.5 kg" in page and "140.0 kg" in page
    assert "Deadlift" in page.split("friend's records")[1]
    data = race(page)
    assert data["names"] == {"mine": "You", "theirs": "friend"}
    assert [lift["name"] for lift in data["lifts"]] == ["Back squat"]
    assert [point["weight"] for point in data["lifts"][0]["mine"]] == [100.0, 105.0]
    assert [point["weight"] for point in data["lifts"][0]["theirs"]] == [120.0]
    tallies = re.findall(r'class="tally__num">(\d+)<', page)
    assert tallies[:2] == ["2", "2"]  # workouts: yours, then theirs
    assert "race-chart.js" in page


def test_sharing_back_from_the_comparison_page(pair):
    browser, friend = pair
    page = text(browser.get("/people/friend"))
    assert "Share yours with friend" in page
    response = browser.post("/sharing", {"username": "friend", "back": "person"})
    assert response.headers["Location"] == "/people/friend"
    page = text(browser.get("/people/friend"))
    assert "Share yours with friend" not in page
    assert "You share yours with them too." in page
    assert friend.get("/people/lifter").status_code == 200


def test_the_comparison_page_address_ignores_capitals(pair):
    browser, _ = pair
    assert browser.get("/people/FRIEND").headers["Location"] == "/people/friend"


def test_other_peoples_sample_workouts_stay_private(browser, make_browser):
    friend = make_browser("friend")
    friend.post("/sample")
    friend.post("/sharing", {"username": "lifter"})
    page = text(browser.get("/people/friend"))
    assert "friend hasn't logged any workouts yet." in page
    assert "race-data" not in page


def test_no_lifts_in_common(browser, make_browser):
    browser.log(exercise="Curl")
    friend = make_browser("friend")
    friend.log(exercise="Deadlift")
    friend.post("/sharing", {"username": "lifter"})
    page = text(browser.get("/people/friend"))
    assert "You don't do any of the same lifts yet." in page
    assert "race-chart.js" not in page


def test_names_are_escaped_on_the_comparison_page(browser, make_browser):
    browser.log(exercise="<b>Squat</b>")
    friend = make_browser("friend")
    friend.log(exercise="<b>squat</b>")
    friend.post("/sharing", {"username": "lifter"})
    page = text(browser.get("/people/friend"))
    assert "<b>Squat</b>" not in page
    data = race(page)
    assert data["lifts"][0]["name"] == "<b>Squat</b>"
    assert "\\u003cb\\u003e" in page  # escaped inside the JSON too


# --- averages ---


def make_people(make_browser, lifts):
    for name, bodyweight, feet, inches, weight, in_averages in lifts:
        person = make_browser(name)
        profile(person, bodyweight, feet, inches, in_averages)
        if weight:
            person.log(weight=str(weight), reps="1")


def test_averages(browser, make_browser):
    browser.log(weight="100", reps="1")
    profile(browser, "80", "5", "8")
    make_people(
        make_browser,
        [
            ("near1", "78", "5", "7", 110, True),  # weight and height class
            ("near2", "84", "6", "0", 130, True),  # weight class only
            ("tall", "95", "5", "9", 150, True),  # height class only
            ("far", "", "", "", 90, True),  # everyone only
            ("shy", "80", "5", "8", 500, False),  # never counted
            ("idle", "80", "5", "8", None, True),  # in the groups, but no squat
        ],
    )
    page = text(browser.get("/averages"))
    assert "75–85 kg" in page and "5′7″–5′9″" in page
    assert "3 people besides you" in page  # near1, near2 and idle in the weight class
    assert "5 people" in page  # everyone who counts, lifts or not
    values = re.findall(
        r'<dd class="avg__value"><strong>([0-9.,]+)</strong>&nbsp;kg<span class="avg__people">(\d+) people', page
    )
    assert values == [("120.0", "2"), ("130.0", "2"), ("120.0", "4")]  # weight class, height class, everyone
    assert "You're 20.0 kg below" in page and "You're 30.0 kg below" in page


def test_an_average_needs_two_other_people(browser, make_browser):
    browser.log(weight="100", reps="1")
    profile(browser, "80", "5", "8")
    make_people(make_browser, [("only", "80", "5", "8", 150, True)])
    page = text(browser.get("/averages"))
    assert "People on Spot Me Bro" not in page and "avg__group" not in page
    main = page.split("<main")[1].split("</main>")[0]
    assert "150" not in re.sub(r"<script.*?</script>", "", main, flags=re.S)  # their number never appears


def test_sample_workouts_never_count_in_averages(browser, make_browser):
    browser.log(weight="100", reps="1")
    for name in ("one", "two"):
        make_browser(name).post("/sample")
    page = text(browser.get("/averages"))
    assert "People on Spot Me Bro" not in page


def test_averages_without_bodyweight_or_height(browser, make_browser):
    browser.log(weight="100", reps="1")
    make_people(make_browser, [("aaa", "80", "5", "8", 110, True), ("bbb", "80", "5", "8", 130, True)])
    page = text(browser.get("/averages"))
    assert "Add your bodyweight" in page and "Add your height" in page
    assert ">Weight class<" not in page and ">Height class<" not in page
    assert '<strong>120.0</strong>&nbsp;kg<span class="avg__people">2 people' in page


def test_averages_empty_states(browser, make_browser):
    assert "Log a set and it shows up here" in text(browser.get("/averages"))
    browser.log()
    assert "People on Spot Me Bro" not in text(browser.get("/averages"))


def test_the_minimum_group_size_can_be_changed(app, browser, make_browser):
    app.config["AVERAGE_MIN_PEOPLE"] = 1
    browser.log(weight="100", reps="1")
    make_people(make_browser, [("only", "", "", "", 150, True)])
    assert '<strong>150.0</strong>&nbsp;kg<span class="avg__people">1 person' in text(browser.get("/averages"))


# --- demo lifters ---


def test_demo_lifters(app, browser, make_browser):
    browser.post("/sample")
    profile(browser, "80", "5", "8")
    conn = db.connect(app.config["DATABASE"])
    added, shares = add_demo_people(conn, TODAY)
    assert (added, shares) == (len(DEMO_PEOPLE), len(DEMO_PEOPLE))
    assert add_demo_people(conn, TODAY) == (0, 0)  # running it again changes nothing
    conn.close()

    page = text(browser.get("/sharing"))
    assert page.count('class="badge badge--demo"') == len(DEMO_PEOPLE)
    assert "Sharing since 11 Dec" in page
    page = text(browser.get("/averages"))
    assert "Including 12 demo lifters" in page
    assert "People on Spot Me Bro" in page
    page = text(browser.get("/people/demo-alex"))
    assert page.count('class="duel h2h-card"') == 6
    assert "Demo lifter" in page and "Share yours with" not in page
    assert "demo-alex is a demo lifter" in text(browser.post("/sharing", {"username": "demo-alex"}))

    # Accounts made later see them too.
    later = make_browser("later")
    assert text(later.get("/sharing")).count('class="badge badge--demo"') == len(DEMO_PEOPLE)


# --- friends on your profile ---


def friends_card(page):
    return re.search(r'<section class="friends-card".*?</section>', page, re.S).group(0)


def test_your_score_against_a_friend_is_on_your_profile(browser, make_browser):
    friend = make_browser("friend")
    browser.log(exercise="Bench press", weight="80", reps="5", session_date=str(TODAY))
    card = friends_card(text(browser.get("/people/lifter")))
    assert "Compare with a friend" in card and 'href="/sharing"' in card
    assert "friends-card" not in text(browser.get("/"))
    browser.post("/sharing", {"username": "friend"})
    assert "friend can see your progress. Ask them to share theirs" in friends_card(text(browser.get("/people/lifter")))
    friend.log(exercise="Bench press", weight="85", reps="5", session_date=str(TODAY))
    friend.post("/sharing", {"username": "lifter"})
    person = text(browser.get("/people/friend"))
    card = friends_card(text(browser.get("/people/lifter")))
    assert "friend is winning" in card and 'href="/people/friend#show-compare"' in card
    assert re.findall(r"<strong[^>]*>(\d+)</strong>", card) == ["0", "1"]
    assert "friend is winning" in person  # the same score as on the full page
    assert "You&#39;re winning" in friends_card(text(friend.get("/people/friend")))


def test_several_friends_get_a_row_each_and_demo_lifters_dont(browser, make_browser, app):
    browser.log(exercise="Bench press", weight="80", reps="5", session_date=str(TODAY))
    conn = db.connect(app.config["DATABASE"])
    add_demo_people(conn, TODAY)
    conn.close()
    assert "Compare with a friend" in friends_card(text(browser.get("/people/lifter")))
    for number, name in enumerate(("amy", "ben", "cal", "dee")):
        friend = make_browser(name)
        friend.log(exercise="Bench press", weight="60", reps="5", session_date=str(TODAY - timedelta(days=number)))
        friend.post("/sharing", {"username": "lifter"})
    card = friends_card(text(browser.get("/people/lifter")))
    assert re.findall(r'href="/people/(\w+)"', card) == ["amy", "ben", "cal"]  # whoever trained last comes first
    assert "1 more" in card
    page = text(browser.get("/sharing"))
    assert page.count("You&#39;re winning") == 4 and "demo-" in page
