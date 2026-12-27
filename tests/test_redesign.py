"""The frame and Home: the phone tab bar, menus, the next lift, food, muscles, the progress page,
and last time on the log page."""

import json
import re
from datetime import date, timedelta

import pytest

TODAY = date(2026, 12, 11)  # a Friday


def text(response):
    return response.get_data(as_text=True)


def ago(days):
    return (TODAY - timedelta(days=days)).isoformat()


def section(page, cls):
    """The HTML of the first <section> with this class."""
    match = re.search(rf'<section class="{cls}[^"]*".*?</section>', page, re.S)
    assert match, cls
    return match.group(0)


def next_up(browser):
    return section(text(browser.get("/")), "next-up")


def lift_name(html):
    return re.search(r'class="next-up__lift"[^>]*>(?:<a [^>]*>)?([^<]+)<', html).group(1)


# The phone tab bar and the menus


def test_tab_bar_has_the_four_main_pages_and_log(browser):
    page = text(browser.get("/food"))
    bar = re.search(r'<nav class="tabbar".*?</nav>', page, re.S).group(0)
    labels = re.findall(r'class="tabbar__label">([^<]+)<', bar)
    assert labels == ["Home", "Exercises", "Log", "Food", "Photo"]
    assert 'href="/log" aria-label="Log a set"' in bar
    current = re.findall(r'<a class="tabbar__item[^"]*"[^>]*aria-current="page"[^>]*>', bar)
    assert len(current) == 1 and 'href="/food"' in current[0] and "is-current" in current[0]


def test_tab_bar_marks_the_log_page(browser):
    bar = re.search(r'<nav class="tabbar".*?</nav>', text(browser.get("/log")), re.S).group(0)
    assert re.search(r'tabbar__item--log" href="/log" aria-label="Log a set" aria-current="page"', bar)


def test_no_tab_bar_when_logged_out(guest):
    assert 'class="tabbar"' not in text(guest.get("/login"))


def test_header_and_menu_links(browser):
    page = text(browser.get("/"))
    topnav = re.search(r'<nav class="topnav".*?<details', page, re.S).group(0)
    assert re.findall(r'topnav__link--wide[^"]*" href="([^"]+)"', topnav) == [
        "/",
        "/library",
        "/food",
        "/photo",
        "/progress",
        "/badges",
    ]
    menu = re.search(r'<ul class="account-menu__list">.*?</ul>', page, re.S).group(0)
    # Sharing is always in the menu; the tab bar's pages are hidden there on phones.
    assert '<li><a class="account-menu__item" href="/sharing"' in menu
    assert menu.count("account-menu__tabbed") == 4
    assert "/averages" not in menu  # nobody else is here yet


def test_averages_show_up_once_there_are_people_to_average(browser, make_browser):
    make_browser("friend")
    assert 'href="/averages"' not in text(browser.get("/"))
    make_browser("another")
    assert '<li><a class="account-menu__item" href="/averages"' in text(browser.get("/"))


def test_the_ai_coach_is_gone(browser):
    assert browser.get("/coach").status_code == 404
    assert "coach" not in text(browser.get("/")).lower()


def test_today_and_progress_share_the_home_tab(browser):
    browser.log(session_date=ago(1))
    for path, here in (("/", "Today"), ("/progress", "Progress")):
        page = text(browser.get(path))
        switch = re.search(r'<nav class="switch".*?</nav>', page, re.S).group(0)
        assert re.findall(r'aria-current="page">([^<]+)<', switch) == [here]
        bar = re.search(r'<nav class="tabbar".*?</nav>', page, re.S).group(0)
        assert re.search(r'<a class="tabbar__item is-current" href="/"', bar)


def test_the_name_is_spot_me_bro_everywhere(browser):
    for path in ("/", "/library", "/photo", "/app"):
        page = text(browser.get(path))
        assert "Spot Me Bro</title>" in page
        assert "Gym Progress" not in page
    manifest = browser.get("/manifest.webmanifest").get_json()
    assert manifest["name"] == manifest["short_name"] == "Spot Me Bro"
    assert {"name": "Workout photo", "url": "/photo"} in manifest["shortcuts"]


def test_shared_links_have_a_picture(guest):
    page = text(guest.get("/login"))
    picture = re.search(r'<meta property="og:image" content="([^"]+)">', page).group(1)
    assert picture.startswith("http://localhost/static/img/share.jpg")
    assert guest.get(picture[len("http://localhost") :]).mimetype == "image/jpeg"


def test_theme_colour_is_midnight(browser):
    assert '<meta name="theme-color" content="#0b0f14">' in text(browser.get("/"))
    manifest = browser.get("/manifest.webmanifest").get_json()
    assert manifest["theme_color"] == manifest["background_color"] == "#0b0f14"


# Home: next up


def test_greets_you_by_name(browser):
    page = text(browser.get("/"))
    assert "Hi, lifter" not in page  # nothing logged yet: the welcome screen instead
    browser.log(session_date=ago(1))
    page = text(browser.get("/"))
    assert '<h1 class="hello__title">Hi, Lifter</h1>' in page
    assert "Friday 11 December" in page


def test_next_up_is_the_lift_most_due(browser):
    # Bench twice a week, last done 3 days ago; squat weekly, done 2 days ago.
    for days in (10, 7, 3):
        browser.log(exercise="Bench press", session_date=ago(days), weight="80")
    for days in (9, 2):
        browser.log(exercise="Back squat", session_date=ago(days))
    assert lift_name(next_up(browser)) == "Bench press"


def test_next_up_leaves_out_lifts_done_today(browser):
    browser.log(exercise="Bench press", session_date=ago(3), weight="80")
    browser.log(exercise="Back squat", session_date=ago(2))
    browser.log(exercise="Bench press", session_date=TODAY.isoformat(), weight="80")
    assert lift_name(next_up(browser)) == "Back squat"


def test_next_up_when_everything_is_done_today(browser):
    browser.log(exercise="Bench press", session_date=TODAY.isoformat(), weight="80")
    html = next_up(browser)
    assert "Every lift done" in html and "Log another set" in html


def test_next_up_skips_lifts_outside_your_routine(browser):
    browser.log(exercise="Deadlift", session_date=ago(60))
    browser.log(exercise="Back squat", session_date=ago(5))
    assert lift_name(next_up(browser)) == "Back squat"


def test_next_up_after_a_break_is_your_most_trained_lift(browser):
    for days in (90, 80, 70):
        browser.log(exercise="Deadlift", session_date=ago(days))
    browser.log(exercise="Back squat", session_date=ago(40))
    assert lift_name(next_up(browser)) == "Deadlift"


def test_next_up_shows_the_advice_and_prefills_the_log(browser):
    browser.log(exercise="Back squat", session_date=ago(7), weight="100")
    browser.log(exercise="Back squat", session_date=ago(4), weight="105")  # a record: add weight next
    html = next_up(browser)
    assert "Time to add weight." in html
    assert "Last time 105 kg &times;&nbsp;5, 4 days ago." in html
    assert '<span class="next-up__number">107.5</span>' in html
    assert ">+2.5 kg</span>" in html
    assert 'href="/log?exercise=Back+squat&amp;weight=107.5&amp;reps=5"' in html
    assert "Each side: 25 + 15 + 2.5 + 1.25 kg." in html  # what to load


@pytest.mark.parametrize(
    "weights, change",
    [
        (("100", "100"), "+2.5 kg"),  # matched the best: add weight
        (("100", "95"), "+1 rep"),  # below the best: same weight, one more rep
    ],
)
def test_next_up_change_chip(browser, weights, change):
    browser.log(exercise="Back squat", session_date=ago(7), weight=weights[0])
    browser.log(exercise="Back squat", session_date=ago(4), weight=weights[1])
    assert f">{change}</span>" in next_up(browser)


def test_next_up_for_dumbbells_says_each(browser):
    browser.log(exercise="Dumbbell curl", equipment="dumbbell", session_date=ago(3), weight="12.5")
    html = next_up(browser)
    assert "kg each &times;&nbsp;6" in html
    assert "Each side" not in html


# Home: food today


def test_food_card_with_nothing_logged(browser):
    browser.log(session_date=ago(1))
    card = section(text(browser.get("/")), "food-card")
    assert "Nothing logged yet today." in card
    assert "Set a calorie target" in card
    assert 'href="/food/search"' in card and ">Add<" in card  # no scanner model in the tests
    assert 'class="food-ring__value">0<' in card


def test_food_card_counts_down_to_the_target(browser):
    browser.log(session_date=ago(1))
    browser.post("/food/targets", {"kcal": "2500", "protein": "160", "carbs": "", "fat": "70", "day": ""})
    browser.post("/food/add/sr-09040", {"portion": "4", "count": "2", "meal": "breakfast", "day": TODAY.isoformat()})
    card = section(text(browser.get("/")), "food-card")
    assert 'class="food-ring__value">2,290<' in card and "kcal left" in card  # 2 bananas: 210 kcal
    assert "<strong>3</strong> / 160 g" in card
    assert "Nothing logged yet" not in card and "Set a calorie target" not in card


def test_food_card_shows_kcal_over(browser):
    browser.log(session_date=ago(1))
    browser.post("/food/targets", {"kcal": "500", "protein": "", "carbs": "", "fat": "", "day": ""})
    browser.post("/food/add/sr-04053", {"portion": "grams", "grams": "100", "meal": "lunch", "day": TODAY.isoformat()})
    card = section(text(browser.get("/")), "food-card")
    assert "is-over" in card and "kcal over" in card


# Home: muscles


def test_home_shows_what_the_last_week_trained(browser):
    browser.log(exercise="Bench press", session_date=ago(8), weight="80", sets="4")  # too long ago to count
    browser.log(exercise="Back squat", session_date=ago(6), sets="5")
    browser.log(exercise="Zercher carry", session_date=ago(1))
    card = section(text(browser.get("/")), "muscle-card")
    assert re.findall(r"<li><span>([^<]+)</span><strong>([^<]+)</strong></li>", card) == [
        ("Quads", "5 sets"),
        ("Glutes", "5 sets"),
    ]
    assert 'class="body-figure__area body-figure__area--3" href="/static/body.svg?v=' in card  # 5 sets: bright
    assert 'body-figure__area--1" href' in card  # hamstrings only helped
    assert 'href="/library?muscle=chest">Chest</a>' in card  # still to train, with a way to find something
    assert "count Zercher carry" in card


# Progress


def test_progress_page_before_any_workouts(browser):
    page = text(browser.get("/progress"))
    assert '<h1 class="page-title">Progress</h1>' in page
    assert "Your progress shows up here once you" in page
    assert "progress-chart.js" not in page


def test_progress_page_shows_your_most_trained_lift_first(browser):
    for days in (30, 20, 10):
        browser.log(exercise="Deadlift", session_date=ago(days), weight=str(140 + days))
    browser.log(exercise="Bench press", session_date=ago(2), weight="80")
    page = text(browser.get("/progress"))
    chips = re.findall(r'class="lift-picker__chip[^"]*" href="/progress\?lift=\d+"[^>]*>([^<]+)<', page)
    assert chips == ["Deadlift", "Bench press"]
    assert re.search(r'lift-picker__chip is-current" href="/progress\?lift=\d+" aria-current="true">Deadlift<', page)
    assert '<h2 class="progress-summary__lift" id="progress-lift">Deadlift</h2>' in page
    assert len(json.loads(re.search(r'id="chart-data">(.*?)</script>', page, re.S).group(1))["points"]) == 3
    assert "vendor/chart.umd.min.js" in page and "js/progress-chart.js" in page
    assert re.search(r"Every workout is listed on the lift(&#39;|')s own page\.", page)


def test_progress_page_picks_a_lift(browser):
    browser.log(exercise="Deadlift", session_date=ago(20), weight="150")
    browser.log(exercise="Deadlift", session_date=ago(10), weight="150")
    browser.log(exercise="Bench press", session_date=ago(2), weight="80")
    bench = re.search(r'href="/progress\?lift=(\d+)"[^>]*>Bench press<', text(browser.get("/progress"))).group(1)
    page = text(browser.get(f"/progress?lift={bench}"))
    assert '<h2 class="progress-summary__lift" id="progress-lift">Bench press</h2>' in page
    assert f'href="/exercises/{bench}"' in page
    # An unknown lift falls back to the first one.
    assert 'progress-lift">Deadlift<' in text(browser.get("/progress?lift=99999"))
    assert 'progress-lift">Deadlift<' in text(browser.get("/progress?lift=nope"))


def test_progress_gain_for_a_new_lift_counts_from_your_first_workout(browser):
    browser.log(exercise="Deadlift", session_date=ago(20), weight="150")
    browser.log(exercise="Deadlift", session_date=ago(10), weight="160")
    page = text(browser.get("/progress"))
    # 150 x 5 = 175.0 estimated; 160 x 5 = 186.7.
    assert "+11.7 kg since 21 Nov" in page
    assert "From 160 kg &times;&nbsp;5, on 1 Dec." in page


def test_progress_gain_over_three_months(browser):
    browser.log(exercise="Deadlift", session_date=ago(120), weight="150")
    browser.log(exercise="Deadlift", session_date=ago(10), weight="150")
    assert "No change in 3 months" in text(browser.get("/progress"))
    browser.log(exercise="Deadlift", session_date=ago(5), weight="155")
    assert "+5.8 kg in 3 months" in text(browser.get("/progress"))


def test_progress_records_are_newest_first(browser):
    browser.log(exercise="Deadlift", session_date=ago(20), weight="150")
    browser.log(exercise="Bench press", session_date=ago(5), weight="80")
    browser.log(exercise="Back squat", session_date=ago(10), weight="100")
    records = section(text(browser.get("/progress")), "progress-records")
    assert re.findall(r'class="pr-row__name"[^>]*>([^<]+)<', records) == ["Bench press", "Back squat", "Deadlift"]
    assert records.count("is-newest") == 1
    assert "80 kg &times;&nbsp;5" in records


def test_progress_lists_the_closest_badges(browser):
    browser.log(exercise="Deadlift", session_date=ago(2), weight="150")
    badges = section(text(browser.get("/progress")), "progress-badges")
    assert "Closest badges" in badges and "earned" in badges
    assert badges.count('<li class="award is-locked award--compact">') == 3


def test_progress_needs_login(guest):
    assert guest.get("/progress").status_code in (302, 303)


# Log page: last time and your best


def test_log_page_shows_last_time_and_best(browser):
    browser.log(exercise="Back squat", session_date=ago(10), weight="110", reps="3")
    browser.log(exercise="Back squat", session_date=ago(3), weight="100", reps="5")
    page = text(browser.get("/log?exercise=back+squat"))
    facts = re.search(r'<div class="lift-facts".*?</div>', page, re.S).group(0)
    assert "hidden" not in facts.split(">")[0]
    assert "Last time<span data-fact-when> · 3 days ago</span>" in facts
    assert "100 kg &times; 5" in facts
    # Your best is the set with the highest estimated max: 110 x 3 = 121, 100 x 5 = 116.7.
    assert "110 kg &times; 3" in facts
    known = json.loads(re.search(r'id="known-exercises">(.*?)</script>', page, re.S).group(1))
    assert known[0]["when"] == "3 days ago"
    assert (known[0]["bestWeight"], known[0]["bestReps"]) == (110, 3)


def test_log_page_hides_the_facts_for_a_new_lift(browser):
    page = text(browser.get("/log?exercise=Zercher+squat"))
    assert re.search(r'<div class="lift-facts" data-lift-facts aria-live="polite" hidden>', page)


def test_the_app_icon_is_a_bright_logo_on_a_dark_background(browser):
    # iPhones set to dark icons swap a bright background for black, so a dark logo on lime disappears.
    icon = text(browser.get("/static/favicon.svg"))
    background, bubble, barbell = re.findall(r'fill="(#[0-9a-f]{6})"', icon)
    assert background == barbell == "#0b0f14" and bubble == "#c8f53d"
