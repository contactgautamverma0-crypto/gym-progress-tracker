"""You against one person: the score, the set that would beat them, muscles, days and the drawings."""

from datetime import date, timedelta

import pytest

from gym_tracker import versus
from gym_tracker.analytics import SetRecord, estimated_1rm, summarize
from gym_tracker.compare import match_lifts
from gym_tracker.db import Exercise
from gym_tracker.lifts import Lift, record_board, record_groups, strongest, totals_for

TODAY = date(2026, 12, 28)


def lift(name, sets, equipment="barbell", exercise_id=1):
    """``sets`` is (days ago, weight, reps)."""
    ordered = sorted(sets, key=lambda each: -each[0])
    records = [SetRecord(at, TODAY - timedelta(days=ago), kg, reps) for at, (ago, kg, reps) in enumerate(ordered)]
    return Lift(Exercise(exercise_id, name, equipment), summarize(records, equipment))


def test_a_point_for_each_lead_and_none_for_ties():
    mine = [lift("Bench press", [(5, 80, 4)]), lift("Back squat", [(5, 100, 5)]), lift("Deadlift", [(5, 140, 5)])]
    theirs = [lift("Bench press", [(0, 80, 10)]), lift("Back squat", [(0, 100, 5)]), lift("Deadlift", [(0, 100, 5)])]
    matchups, _ = match_lifts(mine, theirs)
    totals = [versus.Tally("Workouts", 3, 2), versus.Tally("Records broken", 0, 0)]
    assert versus.score(totals, matchups) == versus.Score(2, 1)
    assert versus.score(totals, []) == versus.Score(1, 0)


def test_tallies_when_you_havent_logged_anything():
    theirs = totals_for([lift("Deadlift", [(0, 100, 5)])], TODAY)
    workouts = versus.tallies(None, theirs, 0, 1)[0]
    assert (workouts.mine, workouts.theirs) == (0, 1)
    assert workouts.share(0) == 0 and workouts.share(1) == 1
    assert versus.Tally("Records broken", 0, 0).share(0) == 0


@pytest.mark.parametrize(
    "target, weight, reps, equipment, expected",
    [
        (106.67, 80, 4, "barbell", (80, 11)),  # the same weight for more reps
        (120, 80, 4, "barbell", (87.5, 12)),  # too many reps at 80, so heavier
        (200, 80, 4, "barbell", None),  # not in one go
        (90.67, 80, 4, "barbell", (80, 5)),  # beating your own record
        (30, 20, 15, "dumbbell", (20, 16)),  # past 12 reps only if you already do that many
    ],
)
def test_the_set_to_beat(target, weight, reps, equipment, expected):
    found = versus.set_to_beat(target, weight, reps, equipment)
    assert found == expected
    if found:
        assert estimated_1rm(*found) > target


def test_the_target_is_for_whoever_is_behind():
    matchups, _ = match_lifts([lift("Bench press", [(5, 100, 5)])], [lift("Bench press", [(0, 90, 5)])])
    weight, reps = versus.matchup_target(matchups[0])
    assert estimated_1rm(weight, reps) > matchups[0].mine.stats.best_e1rm
    level, _ = match_lifts([lift("Bench press", [(5, 100, 5)])], [lift("Bench press", [(0, 100, 5)])])
    assert versus.matchup_target(level[0]) == (100, 6)


def test_muscles_count_sets_from_the_last_four_weeks():
    mine = [
        lift("Bench press", [(1, 80, 5), (1, 80, 5), (40, 80, 5)]),
        lift("Leg press", [(2, 100, 8)] * 5),
        lift("Mystery", [(1, 5, 5)]),
    ]
    split = versus.muscle_split(mine, [lift("Bench press", [(3, 60, 5)] * 6)], TODAY)
    counts = {part.name: (part.mine, part.theirs) for part in split}
    assert counts["Chest"] == (2, 6) and counts["Legs"] == (5, 0)
    ahead, behind = versus.biggest_leads(split)
    assert ahead.name == "Legs" and behind.name == "Chest"
    web = versus.muscle_web(split)
    assert len(web["labels"]) == len(split) == 6
    assert web["mine"].count("L") == 5 and web["mine"].endswith("Z")


def test_no_muscle_chart_or_leads_without_recent_sets():
    split = versus.muscle_split([lift("Bench press", [(60, 80, 5)])], [], TODAY)
    assert split == [] and versus.muscle_web(split) is None and versus.biggest_leads(split) == (None, None)


def test_the_last_two_weeks_end_today():
    mine = versus.training_days([lift("Bench press", [(0, 80, 5), (13, 80, 5), (14, 80, 5)])], [TODAY - timedelta(3)])
    days = versus.recent_days(mine, set(), TODAY)
    assert len(days) == 14 and days[-1].day == TODAY
    assert [pair.day.day for pair in days if pair.mine] == [15, 25, 28]
    assert not any(pair.theirs for pair in days)


def test_the_line_on_a_record_card():
    stats = lift("Bench press", [(26, 70, 5), (16, 75, 5), (10, 60, 5), (5, 80, 4)]).stats
    line = versus.record_line(stats.sessions, stats.records)
    assert [point["record"] for point in line["points"]] == [True, True, False, True]
    assert line["points"][0]["x"] == line["left"] and line["points"][-1]["x"] == line["right"]
    values = [tick["value"] for tick in line["ticks"]]
    assert 2 <= len(values) <= 5 and values[0] <= 70 and values[-1] >= 90.6
    one = lift("Bench press", [(5, 80, 4)]).stats
    assert versus.record_line(one.sessions, one.records) is None
    flat = lift("Bench press", [(5, 80, 4), (1, 80, 4)]).stats
    assert len(versus.record_line(flat.sessions, flat.records)["ticks"]) >= 2


def test_record_groups_and_the_strongest_lift():
    boards = record_board(
        [
            lift("Curl of my own", [(1, 10, 5)]),
            lift("Leg press", [(1, 100, 5), (9, 90, 5)]),
            lift("Bench press", [(1, 80, 5)]),
        ]
    )
    assert record_groups(boards) == [("chest", "Chest"), ("legs", "Legs"), ("other", "Other")]
    best = strongest(boards)
    assert best.lift.exercise.name == "Leg press"
    assert best.gain == pytest.approx(10 * (1 + 5 / 30)) and best.gain_days == 8
    assert strongest([]) is None


def test_your_records_filter_and_link_to_the_next_one(browser):
    for name in ("Bench press", "Leg press", "Lat pulldown", "Lateral raise", "Barbell curl"):
        browser.log(exercise=name, weight="80", reps="4")
    page = browser.get("/people/lifter").text
    assert "Your strongest lift" in page and "data-records-filter" in page
    assert "Next record: 80 kg &times; 5" in page
    assert "No records yet" not in page
    assert "js/records.js" in page


def test_you_can_compare_before_you_log_anything(browser, make_browser):
    friend = make_browser("friend")
    friend.log(exercise="Deadlift", weight="100", reps="5")
    friend.post("/sharing", {"username": "lifter"})
    page = browser.get("/people/friend").text
    assert "friend is winning" in page and "You trained 0 days" in page


def test_the_chart_starts_with_the_lift_that_has_most_history():
    few, many = lift("Bench press", [(1, 80, 5)]), lift("Back squat", [(9, 100, 5), (1, 105, 5)])
    matchups, _ = match_lifts([few, many], [few, many])
    assert versus.most_history(matchups) == 1
    assert versus.most_history([]) == 0
