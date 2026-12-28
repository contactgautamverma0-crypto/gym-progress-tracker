from dataclasses import replace
from datetime import date, timedelta

import pytest

from gym_tracker.analytics import SetRecord, summarize
from gym_tracker.compare import (
    MIN_PEOPLE,
    average,
    compare_with_groups,
    group_sizes,
    height_band,
    in_height_class,
    in_weight_class,
    match_lifts,
    race_data,
    weight_range,
)
from gym_tracker.db import Exercise, User
from gym_tracker.lifts import Lift

TODAY = date(2026, 12, 11)


def person(user_id, bodyweight=None, height=None, demo=False):
    return User(user_id, f"user{user_id}", "key", TODAY, bodyweight, height, True, demo)


def lift(exercise_id, name, weights, equipment="barbell", reps=5):
    sets = [SetRecord(i, TODAY - timedelta(days=7 * (len(weights) - i)), w, reps) for i, w in enumerate(weights)]
    return Lift(Exercise(exercise_id, name, equipment), summarize(sets, equipment))


@pytest.mark.parametrize(
    "height, band",
    [
        (67, (67, 69)),  # 5'7" to 5'9", as asked for
        (68, (67, 69)),
        (69, (67, 69)),
        (70, (70, 72)),  # 5'10" to 6'0"
        (72, (70, 72)),
        (66, (64, 66)),  # 5'4" to 5'6"
        (64, (64, 66)),
        (48, (46, 48)),
        (95, (94, 96)),
    ],
)
def test_height_bands_are_three_inches_lined_up_on_five_foot_seven(height, band):
    assert height_band(height) == band


def test_weight_class_is_five_kg_either_way():
    me = person(1, bodyweight=80.0)
    assert weight_range(80.0) == (75.0, 85.0)
    assert in_weight_class(me, person(2, bodyweight=75.0))
    assert in_weight_class(me, person(2, bodyweight=85.0))
    assert not in_weight_class(me, person(2, bodyweight=85.1))
    assert not in_weight_class(me, person(2, bodyweight=74.9))
    assert not in_weight_class(me, person(2))
    assert not in_weight_class(person(1), person(2, bodyweight=80.0))


def test_height_class():
    me = person(1, height=68)
    assert in_height_class(me, person(2, height=67))
    assert in_height_class(me, person(2, height=69))
    assert not in_height_class(me, person(2, height=70))
    assert not in_height_class(me, person(2))


def test_an_average_needs_enough_people():
    assert MIN_PEOPLE == 2
    assert average([]).value is None
    assert average([100.0]) == average([100.0], 2)
    assert average([100.0]).value is None and average([100.0]).people == 1
    assert average([100.0, 110.0]).value == pytest.approx(105.0)
    assert average([100.0], min_people=1).value == 100.0


def test_compare_with_groups():
    me = person(1, bodyweight=80.0, height=68)
    people = {
        2: person(2, bodyweight=78.0, height=68),  # both classes
        3: person(3, bodyweight=83.0, height=72),  # weight class only
        4: person(4, bodyweight=95.0, height=69),  # height class only
        5: person(5),  # everyone only
    }
    bests = {
        ("back squat", "barbell"): {2: 120.0, 3: 130.0, 4: 150.0, 5: 100.0, 99: 999.0},  # 99 doesn't count
        ("curl", "dumbbell"): {2: 20.0},
    }
    mine = [lift(1, "Back Squat", [100.0, 110.0]), lift(2, "Curl", [15.0], equipment="dumbbell")]
    squat, curl = compare_with_groups(me, mine, people, bests, TODAY)

    assert squat.mine == pytest.approx(110 * (1 + 5 / 30))
    assert squat.weight_class.value == pytest.approx(125.0) and squat.weight_class.people == 2
    assert squat.height_class.value == pytest.approx(135.0) and squat.height_class.people == 2
    assert squat.everyone.value == pytest.approx(125.0) and squat.everyone.people == 4
    assert squat.scale == pytest.approx(135.0)

    assert curl.everyone.value is None and curl.everyone.people == 1  # not enough people
    assert curl.scale == curl.mine


def test_without_bodyweight_or_height_only_everyone_is_compared():
    rows = compare_with_groups(
        person(1),
        [lift(1, "Deadlift", [140.0])],
        {2: person(2), 3: person(3)},
        {("deadlift", "barbell"): {2: 150.0, 3: 170.0}},
        TODAY,
    )
    assert rows[0].weight_class is None and rows[0].height_class is None
    assert rows[0].everyone.value == pytest.approx(160.0)


def test_lifts_with_other_equipment_are_not_compared():
    rows = compare_with_groups(
        person(1),
        [lift(1, "Curl", [15.0], equipment="dumbbell")],
        {2: person(2), 3: person(3)},
        {("curl", "barbell"): {2: 40.0, 3: 45.0}},
        TODAY,
    )
    assert rows[0].everyone.people == 0


def test_group_sizes():
    me = person(1, bodyweight=80.0, height=68)
    sizes = group_sizes(me, {2: person(2, 78.0, 68, demo=True), 3: person(3, 90.0, 60), 4: person(4)}, TODAY)
    assert (sizes.everyone, sizes.weight_class, sizes.height_class, sizes.demo) == (3, 1, 1, 1)
    sizes = group_sizes(person(1), {2: person(2, 78.0, 68)}, TODAY)
    assert sizes.weight_class is None and sizes.height_class is None


def test_people_with_the_same_time_lifting():
    def lifter(user_id, months):
        return replace(person(user_id), lifting_since=TODAY - timedelta(days=round(months * 30.5)))

    me = lifter(1, 24)
    people = {2: lifter(2, 14), 3: lifter(3, 34), 4: lifter(4, 60), 5: person(5)}
    bests = {("deadlift", "barbell"): {2: 150.0, 3: 170.0, 4: 250.0, 5: 100.0}}
    row = compare_with_groups(me, [lift(1, "Deadlift", [140.0])], people, bests, TODAY)[0]
    assert row.time_class.value == pytest.approx(160.0)  # the two others in their first to third year
    assert group_sizes(me, people, TODAY).time_class == 2
    assert compare_with_groups(person(1), [lift(1, "Deadlift", [140.0])], people, bests, TODAY)[0].time_class is None


def test_match_lifts_by_name_and_equipment():
    mine = [
        lift(1, "Back squat", [100.0]),
        lift(2, "Curl", [15.0], equipment="dumbbell"),
        lift(3, "Plank", [1.0], "other"),
    ]
    theirs = [lift(7, "back  SQUAT", [120.0]), lift(8, "Curl", [40.0]), lift(9, "Deadlift", [180.0])]
    matchups, only_theirs = match_lifts(mine, theirs)
    assert [(m.mine.exercise.id, m.theirs.exercise.id) for m in matchups] == [(1, 7)]
    assert [other.exercise.id for other in only_theirs] == [8, 9]  # their barbell curl isn't your dumbbell curl
    gap = matchups[0].gap
    assert gap == pytest.approx(-20 * (1 + 5 / 30))
    assert matchups[0].scale == pytest.approx(120 * (1 + 5 / 30))


def test_race_data_has_both_series_for_each_lift():
    matchups, _ = match_lifts([lift(1, "Back squat", [100.0, 105.0])], [lift(7, "Back squat", [120.0])])
    data = race_data(matchups, "sam")
    assert data["names"] == {"mine": "You", "theirs": "sam"}
    (entry,) = data["lifts"]
    assert entry["name"] == "Back squat"
    assert [point["weight"] for point in entry["mine"]] == [100.0, 105.0]
    assert entry["theirs"][0]["e1rm"] == pytest.approx(140.0)
    assert entry["theirs"][0]["day"] == (TODAY - timedelta(days=7) - date(1970, 1, 1)).days
