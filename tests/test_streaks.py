from datetime import timedelta

import pytest
from conftest import TODAY

from gym_tracker import badges, streaks
from gym_tracker.streaks import Run, calendar, celebration, reached, runs, streak


def text(response):
    return response.get_data(as_text=True)


def days_ago(*offsets):
    return [TODAY - timedelta(days=offset) for offset in offsets]


def every_day(count, end=TODAY):
    return [end - timedelta(days=offset) for offset in range(count)]


# How streaks are counted


def test_no_workouts_no_streak():
    now = streak([], TODAY)
    assert now.state == "none"
    assert now.days == now.best_days == 0
    assert now.current is None and now.best is None
    assert now.headline == "Start a streak"
    assert now.message == "Log a workout to start your first streak."
    assert now.next_milestone == 3


def test_training_every_day():
    now = streak(every_day(5), TODAY)
    assert now.state == "trained"
    assert now.days == 5
    assert now.current == Run(TODAY - timedelta(days=4), TODAY, 5)
    assert now.message == "You've trained today. Nice work."
    assert now.headline == "5-day streak"


def test_rest_days_in_between_count():
    # Monday, Wednesday, Friday: two rests, then one, still a single streak
    now = streak(days_ago(4, 2, 0), TODAY)
    assert now.days == 5
    assert now.current.workouts == 3


def test_three_rest_days_in_a_row_are_fine_but_four_end_it():
    assert len(runs(days_ago(4, 0))) == 1  # rested 3 days
    assert len(runs(days_ago(5, 0))) == 2  # rested 4 days
    assert streak(days_ago(5, 0), TODAY).days == 1


@pytest.mark.parametrize(
    "rested, state, message",
    [
        (0, "trained", "You've trained today. Nice work."),
        (1, "resting", "Rest day. Train by Monday to keep it going."),
        (2, "resting", "Rest day. Train by Sunday to keep it going."),
        (3, "resting", "Rest day. Train tomorrow to keep it going."),
        (4, "last_chance", "Last chance: train today to keep your 4-day streak."),
        (5, "ended", "Your 4-day streak ended. Log a workout to start a new one."),
    ],
)
def test_where_the_streak_stands_after_resting(rested, state, message):
    last = TODAY - timedelta(days=rested)
    now = streak(every_day(4, end=last), TODAY)
    assert now.state == state
    assert now.message == message
    assert now.days == (0 if state == "ended" else 4)


def test_rest_days_left():
    assert streak(days_ago(0), TODAY).rest_days_left == 3
    assert streak(days_ago(1), TODAY).rest_days_left == 3
    assert streak(days_ago(2), TODAY).rest_days_left == 2
    assert streak(days_ago(3), TODAY).rest_days_left == 1
    assert streak(days_ago(4), TODAY).rest_days_left == 0
    assert streak(days_ago(9), TODAY).rest_days_left == 0


def test_the_first_day_of_a_streak():
    now = streak([TODAY], TODAY)
    assert now.days == 1
    assert "Day one done" in now.message


def test_best_streak_is_remembered_after_it_ends():
    old = every_day(10, end=TODAY - timedelta(days=30))
    now = streak(old + every_day(3), TODAY)
    assert now.days == 3
    assert now.best_days == 10
    assert not now.is_best
    assert len(now.runs) == 2


def test_the_current_streak_can_be_the_best():
    now = streak(every_day(3, end=TODAY - timedelta(days=30)) + every_day(6), TODAY)
    assert now.is_best and now.best_days == 6


def test_workouts_after_today_and_repeats_are_ignored():
    now = streak([TODAY, TODAY, TODAY + timedelta(days=1)], TODAY)
    assert now.days == 1 and now.current.workouts == 1


def test_milestones_and_progress():
    now = streak(every_day(10), TODAY)
    assert now.previous_milestone == 7
    assert now.next_milestone == 14
    assert now.progress == pytest.approx(3 / 7)
    done = streak(every_day(400), TODAY)
    assert done.next_milestone is None and done.progress == 1.0


def test_when_a_streak_length_was_first_reached():
    days = every_day(8)
    assert reached(days, 7) == TODAY - timedelta(days=1)
    assert reached(days, 9) is None
    assert reached(days_ago(6, 3, 0), 7) == TODAY  # rest days count towards the length
    assert reached([], 1) is None


# The calendar


def test_calendar_marks_workouts_and_rest_days_inside_streaks():
    grid = calendar(days_ago(9, 4, 2, 0), TODAY, weeks=3)
    assert len(grid) == 3 and all(len(week) == 7 for week in grid)
    assert grid[0][0].day.weekday() == 0  # starts on a Monday
    cells = {cell.day: cell for week in grid for cell in week}
    assert cells[TODAY].kind == "trained" and cells[TODAY].is_today
    assert cells[TODAY - timedelta(days=1)].kind == "rest"
    assert cells[TODAY - timedelta(days=3)].kind == "rest"
    assert cells[TODAY - timedelta(days=5)].kind == "off"  # 9 days ago to 4 days ago is too long a rest
    assert cells[TODAY + timedelta(days=1)].kind == "future"


def test_calendar_counts_rest_days_since_the_last_workout_while_the_streak_lasts():
    cells = {cell.day: cell for cell in streaks.this_week(days_ago(2), TODAY)}
    assert cells[TODAY].kind == "rest"
    gone = {cell.day: cell for cell in streaks.this_week(days_ago(5), TODAY)}
    assert gone[TODAY].kind == "off"


# Toasts


def test_celebrations():
    before = streak(every_day(3, end=TODAY - timedelta(days=1)), TODAY)
    after = streak(every_day(4), TODAY)
    assert celebration(before, after) == "4-day streak. Keep it going."
    assert celebration(after, after) is None  # a second workout today doesn't grow it

    six = streak(every_day(6, end=TODAY - timedelta(days=1)), TODAY)
    assert celebration(six, streak(every_day(7), TODAY)) == "7-day streak! That's a new milestone."

    assert "Streak started" in celebration(streak([], TODAY), streak([TODAY], TODAY))
    ended = streak(days_ago(10), TODAY)
    assert "New streak started" in celebration(ended, streak(days_ago(10, 0), TODAY))

    old = every_day(4, end=TODAY - timedelta(days=30))
    best_before = streak(old + every_day(4, end=TODAY - timedelta(days=1)), TODAY)
    assert celebration(best_before, streak(old + every_day(5), TODAY)) == "5-day streak: your longest yet."


def test_backfilling_an_old_workout_isnt_celebrated():
    before = streak(days_ago(20), TODAY)
    after = streak(days_ago(21, 20), TODAY)
    assert celebration(before, after) is None


# Badges


def test_day_streak_badges():
    ids = [badge.id for badge in badges.CATALOGUE if badge.kind == "day_streak"]
    assert ids == ["days-7", "days-30", "days-100", "days-365"]
    assert all(badge.group == "showing-up" for badge in badges.CATALOGUE if badge.kind == "day_streak")


# Pages


def log_days(browser, count, end=TODAY):
    for offset in range(count):
        browser.log(
            exercise="Back squat", weight="100", reps="5", session_date=(end - timedelta(days=offset)).isoformat()
        )


def test_streak_page_needs_login(guest):
    response = guest.get("/streak")
    assert response.status_code in (302, 303)


def test_streak_page_for_someone_new(browser):
    page = text(browser.get("/streak"))
    assert "Start a streak" in page
    assert "Log a workout to start your first streak." in page
    assert "How streaks work" in page
    assert "Week on fire" in page
    assert "0 days with a workout" in page


def test_streak_page_with_a_streak(browser):
    log_days(browser, 8)
    page = text(browser.get("/streak"))
    assert 'data-countup="8"' in page
    assert "You&#39;ve trained today. Nice work." in page
    assert "Started Fri 4 Dec 2026, 8 workouts so far." in page
    assert "8 days with a workout" in page
    assert page.count("milestone is-done") == 2  # 3 and 7
    assert "milestone is-next" in page and "6 to go" in page
    assert page.count("streak-cal__cell--trained") == 8 + 1  # plus the legend
    assert 'class="streak-cal__cell streak-cal__cell--trained is-today"' in page


def test_last_chance_shows_on_the_page(browser):
    log_days(browser, 3, end=TODAY - timedelta(days=4))
    page = text(browser.get("/streak"))
    assert "Last chance: train today to keep your 3-day streak." in page
    assert "Save your streak" in page
    assert "streak-chip--last_chance" in page


def test_header_shows_the_streak_on_every_page(browser):
    assert 'class="streak-chip streak-chip--none"' in text(browser.get("/"))
    log_days(browser, 2)
    for path in ("/", "/badges", "/library", "/log"):
        page = text(browser.get(path))
        assert 'class="streak-chip streak-chip--trained"' in page
        assert '<span class="streak-chip__num">2</span>' in page


def test_guests_get_no_streak_chip(guest):
    assert "streak-chip" not in text(guest.get("/login"))


def test_dashboard_card(browser):
    log_days(browser, 4, end=TODAY - timedelta(days=1))
    page = text(browser.get("/"))
    assert '<section class="week week--resting"' in page
    assert "4-day streak" in page
    assert "Rest day. Train by Monday to keep it going." in page
    assert page.count("streak-week__day--trained") == 4
    assert "Friday (today): rest day" in page


def test_logging_today_celebrates_the_streak(browser):
    log_days(browser, 2, end=TODAY - timedelta(days=1))
    page = text(browser.log(exercise="Bench press", weight="60", reps="5", session_date=TODAY.isoformat()))
    assert "toast--streak" in page
    assert "3-day streak! That&#39;s a new milestone." in page
    again = text(browser.log(exercise="Bench press", weight="60", reps="5", session_date=TODAY.isoformat()))
    assert "toast--streak" not in again


def test_a_week_long_streak_earns_a_badge(browser):
    log_days(browser, 6, end=TODAY - timedelta(days=1))
    page = text(browser.log(exercise="Deadlift", weight="100", reps="5", session_date=TODAY.isoformat()))
    assert "Week on fire" in page
    badges_page = text(browser.get("/badges"))
    assert "Week on fire" in badges_page


def test_profile_and_friends_see_the_day_streak(browser, make_browser):
    friend = make_browser("friend")
    log_days(browser, 3)
    assert "<strong>3</strong><span>day streak</span>" in text(browser.get("/people/lifter"))
    browser.post("/sharing", {"username": "friend"})
    friend.log(exercise="Back squat", weight="80", reps="5", session_date=TODAY.isoformat())
    friend.post("/sharing", {"username": "lifter"})
    page = text(friend.get("/people/lifter"))
    assert "Day streak" in page
