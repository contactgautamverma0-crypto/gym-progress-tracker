from datetime import date, timedelta

import pytest
from conftest import TODAY

from gym_tracker import badges, db
from gym_tracker.analytics import SetRecord, summarize
from gym_tracker.lifts import Lift
from gym_tracker.sample_data import EQUIPMENT, sample_rows

NBSP = " "


def text(response):
    return response.get_data(as_text=True)


def make_lift(name, sessions, equipment="barbell", exercise_id=1):
    """A lift from (day, weight, reps) sets."""
    sets = [SetRecord(index, day, float(weight), reps) for index, (day, weight, reps) in enumerate(sessions, 1)]
    return Lift(db.Exercise(exercise_id, name, equipment), summarize(sets, equipment))


def status(collection, badge_id):
    return next(item for item in collection.statuses if item.badge.id == badge_id)


def days_before(count, gap=1):
    """``count`` dates, oldest first, ending the day before TODAY."""
    return [TODAY - timedelta(days=gap * (count - index)) for index in range(count)]


# --- the catalogue ---


def test_catalogue_ids_are_unique_and_tiers_are_plates():
    ids = [badge.id for badge in badges.CATALOGUE]
    assert len(ids) == len(set(ids)) == 46
    groups = {key for key, _title, _blurb in badges.GROUPS}
    for badge in badges.CATALOGUE:
        assert badge.group in groups
        assert badge.plate in ("10", "15", "20", "25")
        assert badge.label or badge.icon


@pytest.mark.parametrize(
    "name, equipment, family",
    [
        ("Deadlift", "barbell", "deadlift"),
        ("Sumo deadlift", "barbell", "deadlift"),
        ("Deficit deadlift", "barbell", "deadlift"),
        ("Romanian deadlift", "barbell", None),
        ("RDL", "barbell", None),
        ("Stiff-leg deadlift", "barbell", None),
        ("Trap bar deadlift", "barbell", None),
        ("Rack pull deadlift", "barbell", None),
        ("Box squat", "barbell", None),
        ("Pause squat", "barbell", "squat"),
        ("Floor bench press", "barbell", None),
        ("Deadlift", "dumbbell", None),
        ("Back squat", "barbell", "squat"),
        ("Front squat", "barbell", "squat"),
        ("Squats", "barbell", "squat"),
        ("Goblet squat", "barbell", None),
        ("Hack squat", "other", None),
        ("Bulgarian split squat", "barbell", None),
        ("Bench press", "barbell", "bench"),
        ("Bench", "barbell", "bench"),
        ("Close-grip bench press", "barbell", "bench"),
        ("Incline bench press", "barbell", "bench"),
        ("Decline bench press", "barbell", None),
        ("Bench press", "dumbbell", None),
        ("Overhead press", "barbell", "press"),
        ("OHP", "barbell", "press"),
        ("Military press", "barbell", "press"),
        ("Press", "barbell", "press"),
        ("Push press", "barbell", None),
        ("Leg press", "other", None),
        ("Barbell row", "barbell", None),
    ],
)
def test_lifts_are_recognised_by_name(name, equipment, family):
    assert badges.lift_family(name, equipment) == family


# --- working out badges ---


def test_nothing_logged_earns_nothing():
    collection = badges.evaluate([], None, TODAY)
    assert collection.count == 0
    assert collection.total == len(badges.CATALOGUE)
    assert collection.latest is None
    assert all(item.needs_bodyweight for item in collection.group("bodyweight"))
    assert status(collection, "squat-100").note == "Log a barbell squat to start."
    next_up = collection.next_up()
    assert [item.badge.id for item in next_up][0] == "workouts-1"
    assert len({item.badge.ladder for item in next_up}) == 3


def test_workout_badges_are_earned_on_the_day_they_were_reached():
    days = days_before(12)
    collection = badges.evaluate([make_lift("Back squat", [(day, 60, 5) for day in days])], None, TODAY)
    assert status(collection, "workouts-1").earned_on == days[0]
    assert status(collection, "workouts-10").earned_on == days[9]
    later = status(collection, "workouts-25")
    assert not later.earned
    assert later.note == "13 more workouts to go."
    assert later.percent == 48.0


def test_weekly_streak_badges_need_weeks_in_a_row():
    mondays = [date(2026, 11, 16), date(2026, 11, 23), date(2026, 11, 30), date(2026, 12, 7)]
    collection = badges.evaluate([make_lift("Back squat", [(day, 60, 5) for day in mondays])], None, TODAY)
    assert status(collection, "streak-4").earned_on == date(2026, 12, 7)

    broken = [date(2026, 11, 9), date(2026, 11, 16), date(2026, 11, 30), date(2026, 12, 7)]
    collection = badges.evaluate([make_lift("Back squat", [(day, 60, 5) for day in broken])], None, TODAY)
    streak = status(collection, "streak-4")
    assert not streak.earned
    assert streak.note == "Current streak: 2 weeks."


def test_records_and_a_hat_trick():
    first, second = date(2026, 12, 1), date(2026, 12, 3)
    lifts = [
        make_lift("Back squat", [(first, 100, 5), (second, 102.5, 5)], exercise_id=1),
        make_lift("Bench press", [(first, 70, 5), (second, 72.5, 5)], exercise_id=2),
        make_lift("Deadlift", [(first, 120, 5), (second, 125, 5)], exercise_id=3),
    ]
    collection = badges.evaluate(lifts, None, TODAY)
    assert status(collection, "records-1").earned_on == second
    assert status(collection, "hat-trick").earned_on == second
    assert status(collection, "records-10").note == "7 more records to go."

    two = badges.evaluate(lifts[:2], None, TODAY)
    assert not status(two, "hat-trick").earned
    assert status(two, "hat-trick").note == "Best so far: records on 2 lifts in one workout."


def test_plateau_breaker_needs_a_stall_then_a_record():
    days = days_before(7, gap=2)
    stalled = [(days[0], 100, 5), (days[1], 105, 5), (days[2], 100, 5), (days[3], 102.5, 5), (days[4], 105, 5)]
    collection = badges.evaluate([make_lift("Bench press", stalled)], None, TODAY)
    breaker = status(collection, "plateau-breaker")
    assert not breaker.earned
    assert breaker.note == f"Bench press has stalled. Beat an estimated max of 122.5{NBSP}kg to earn this."

    broken = stalled + [(days[5], 107.5, 5)]
    assert (
        status(badges.evaluate([make_lift("Bench press", broken)], None, TODAY), "plateau-breaker").earned_on
        == (days[5])
    )

    # Steady progress never stalls, so it doesn't count.
    steady = [(day, 100 + 2.5 * index, 5) for index, day in enumerate(days)]
    assert not status(badges.evaluate([make_lift("Bench press", steady)], None, TODAY), "plateau-breaker").earned


def test_deadlift_twice_your_bodyweight():
    first, second = date(2026, 12, 2), date(2026, 12, 9)
    close = badges.evaluate([make_lift("Deadlift", [(first, 155, 3)])], 80, TODAY)
    double = status(close, "bw-deadlift-2")
    assert not double.earned
    assert double.note == f"That's 160{NBSP}kg for you. Heaviest so far: 155{NBSP}kg. 5{NBSP}kg to go."
    assert status(close, "bw-deadlift-1-5").earned_on == first

    done = badges.evaluate([make_lift("Deadlift", [(first, 155, 3), (second, 160, 1)])], 80, TODAY)
    assert status(done, "bw-deadlift-2").earned_on == second
    assert not status(done, "bw-deadlift-2-5").earned


def test_easier_variations_and_dumbbells_dont_count():
    lifts = [
        make_lift("Romanian deadlift", [(date(2026, 12, 1), 200, 5)], exercise_id=1),
        make_lift("Deadlift", [(date(2026, 12, 2), 200, 5)], equipment="dumbbell", exercise_id=2),
    ]
    collection = badges.evaluate(lifts, 80, TODAY)
    assert not status(collection, "bw-deadlift-2").earned
    assert not status(collection, "deadlift-140").earned


def test_bodyweight_badges_wait_for_a_bodyweight():
    collection = badges.evaluate([make_lift("Deadlift", [(date(2026, 12, 1), 300, 1)])], None, TODAY)
    for item in collection.group("bodyweight"):
        assert not item.earned
        assert item.needs_bodyweight
        assert item.note == "Add your bodyweight on your account page to track this."
    assert not any(item.needs_bodyweight for item in collection.next_up(10))


def test_plate_badges_use_the_weight_lifted_not_the_estimate():
    # 95 kg for 10 reps is an estimated max of 126.7 kg, but 100 kg was never on the bar.
    collection = badges.evaluate([make_lift("Back squat", [(date(2026, 12, 1), 95, 10)])], None, TODAY)
    two_plates = status(collection, "squat-100")
    assert not two_plates.earned
    assert two_plates.note == f"Heaviest so far: 95{NBSP}kg. 5{NBSP}kg to go."


def test_big_three_total():
    lifts = [
        make_lift("Back squat", [(date(2026, 12, 1), 100, 5)], exercise_id=1),
        make_lift("Bench press", [(date(2026, 12, 2), 80, 5)], exercise_id=2),
    ]
    partial = badges.evaluate(lifts, None, TODAY)
    assert status(partial, "total-300").note == "Log a barbell deadlift to complete your total."

    lifts.append(make_lift("Deadlift", [(date(2026, 12, 4), 120, 5)], exercise_id=3))
    full = badges.evaluate(lifts, None, TODAY)
    assert status(full, "total-300").earned_on == date(2026, 12, 4)
    assert status(full, "total-400").note == f"Your total so far: 300{NBSP}kg. 100{NBSP}kg to go."


def test_volume_badges():
    days = days_before(3)
    # 100 kg x 5 x 20 sets = 10,000 kg, reached on the second day.
    sessions = [(days[0], 100, 5)] * 10 + [(days[1], 100, 5)] * 10 + [(days[2], 100, 5)]
    collection = badges.evaluate([make_lift("Back squat", sessions)], None, TODAY)
    assert status(collection, "volume-10").earned_on == days[1]
    assert status(collection, "volume-50").note == f"10.5{NBSP}tonnes lifted so far."


def test_sample_workouts_earn_these_badges():
    by_name = {}
    for index, (name, day, weight, reps) in enumerate(sample_rows(TODAY)):
        by_name.setdefault(name, []).append(SetRecord(index, day, weight, reps))
    lifts = [
        Lift(db.Exercise(index, name, EQUIPMENT.get(name, "barbell")), summarize(sets, EQUIPMENT.get(name, "barbell")))
        for index, (name, sets) in enumerate(by_name.items(), 1)
    ]
    earned = badges.evaluate(lifts, 80, TODAY).earned_ids
    for badge_id in (
        "workouts-25",
        "streak-4",
        "records-50",
        "hat-trick",
        "bench-60",
        "squat-100",
        "deadlift-140",
        "total-300",
        "bw-deadlift-1-5",
        "volume-100",
    ):
        assert badge_id in earned
    for badge_id in ("workouts-50", "bench-100", "deadlift-180", "bw-deadlift-2", "total-400"):
        assert badge_id not in earned


def test_new_badges_and_their_message():
    day = date(2026, 12, 1)
    before = badges.evaluate([make_lift("Deadlift", [(day, 100, 5)])], 80, TODAY).earned_ids
    after = badges.evaluate([make_lift("Deadlift", [(day, 100, 5), (day + timedelta(days=2), 160, 1)])], 80, TODAY)
    fresh = badges.newly_earned(before, after)
    assert [item.badge.id for item in fresh][0] == "bw-deadlift-2"  # hardest first
    assert {item.badge.id for item in fresh} == {"bw-deadlift-2", "deadlift-140", "bw-deadlift-1-5", "records-1"}

    assert badges.unlocked_message(fresh[:1]) == "Badge unlocked: 2× bodyweight deadlift."
    assert badges.unlocked_message(fresh[:2]) == "2 badges unlocked: 2× bodyweight deadlift and Three-plate deadlift."
    assert badges.unlocked_message(fresh).startswith("4 badges unlocked: 2× bodyweight deadlift, ")
    assert badges.unlocked_message(fresh).endswith(" and 1 more.")


def test_next_up_takes_the_closest_badge_from_each_ladder():
    sessions = [(day, 95, 5) for day in days_before(9)]
    collection = badges.evaluate([make_lift("Back squat", sessions)], None, TODAY)
    next_up = collection.next_up()
    assert next_up[0].badge.id == "squat-100"  # 95 of 100 kg
    assert len({item.badge.ladder for item in next_up}) == len(next_up)


# --- the pages ---


def test_badges_page_needs_an_account(guest):
    assert guest.get("/badges").status_code in (302, 303)


def test_badges_page_shows_earned_and_locked_badges(browser):
    page = text(browser.get("/badges"))
    assert "Your first badge is one workout away" in page
    assert "Add your bodyweight" in page

    browser.log(exercise="Back squat", weight="100", reps="5")
    page = text(browser.get("/badges"))
    assert 'data-countup="2"' in page  # Day one and Two-plate squat
    assert "Two-plate squat" in page
    assert "Earned 1 Dec" in page
    assert "Three-plate squat" in page
    assert f"Heaviest so far: 100{NBSP}kg. 40{NBSP}kg to go." in page
    assert 'href="/badges"' in page  # in the menu


def test_logging_a_milestone_unlocks_a_badge(browser):
    browser.post("/account/profile", {"bodyweight": "80", "height_feet": "", "height_inches": "", "in_averages": "1"})
    page = text(browser.log(exercise="Deadlift", weight="160", reps="1"))
    assert 'data-toast="badge"' in page
    assert "4 badges unlocked: 2× bodyweight deadlift, Three-plate deadlift" in page

    badge_page = text(browser.get("/badges"))
    assert badge_page.count('class="award__new"') == 4
    assert "is-fresh" in badge_page
    # They're only new once.
    assert 'class="award__new"' not in text(browser.get("/badges"))

    # Logging again doesn't unlock anything new.
    assert 'data-toast="badge"' not in text(browser.log(exercise="Deadlift", weight="150", reps="1"))


def test_adding_your_bodyweight_can_unlock_badges(browser):
    browser.log(exercise="Deadlift", weight="160", reps="1")
    response = browser.post(
        "/account/profile",
        {"bodyweight": "80", "height_feet": "", "height_inches": "", "in_averages": "1"},
        follow_redirects=True,
    )
    page = text(response)
    assert "Saved your details." in page
    assert "2 badges unlocked: 2× bodyweight deadlift and 1.5× bodyweight deadlift." in page


def test_deleting_a_set_takes_its_badge_back(browser):
    browser.log(exercise="Back squat", weight="100", reps="5")
    assert "Earned 1 Dec" in text(browser.get("/badges"))
    browser.post("/sets/1/delete")
    assert "Earned" not in text(browser.get("/badges"))


def test_badges_are_your_own(browser, make_browser):
    browser.log(exercise="Back squat", weight="100", reps="5")
    other = make_browser("other")
    page = text(other.get("/badges"))
    assert "Your first badge is one workout away" in page
    assert "Earned" not in page


def test_home_shows_your_next_badge(browser):
    browser.log(exercise="Back squat", weight="100", reps="5")
    page = text(browser.get("/"))
    tile = page.split('<a class="tile tile--badge"')[1].split("</a>")[0]
    assert "Next badge" in tile and "medal--small" in tile
    assert "award__bar" in tile  # how close you are
