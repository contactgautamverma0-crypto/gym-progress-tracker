from datetime import date, timedelta

import pytest

from gym_tracker.analytics import SetRecord, summarize
from gym_tracker.formatting import (
    date_long,
    date_short,
    dumbbell_caption,
    dumbbell_scale,
    estimate,
    plain_number,
    plate_caption,
    relative_day,
    sparkline,
    trend,
    trend_parts,
    volume_parts,
    weight,
)
from gym_tracker.sample_data import EQUIPMENT as SAMPLE_EQUIPMENT
from gym_tracker.sample_data import sample_rows, workout_days

TODAY = date(2026, 12, 11)


@pytest.mark.parametrize(
    "value, text", [(100, "100"), (102.5, "102.5"), (61.25, "61.25"), (1000, "1,000"), (0.5, "0.5"), (10.0, "10")]
)
def test_weight(value, text):
    assert weight(value) == text


def test_estimate_and_plain_numbers():
    assert estimate(116.6667) == "116.7"
    assert estimate(1234.5) == "1,234.5"
    assert plain_number(1250.0) == "1250"
    assert plain_number(117.5) == "117.5"


def test_volume_switches_to_tonnes():
    assert volume_parts(850) == {"value": "850", "unit": "kg"}
    assert volume_parts(75565) == {"value": "75.6", "unit": "tonnes"}


def test_trend_uses_a_real_minus_sign():
    assert trend(1.24) == "+1.2 kg a week"
    assert trend(-0.81) == "−0.8 kg a week"
    assert trend(0.01) == "Holding steady"
    assert trend(None) == ""
    assert trend_parts(-2.0) == {"value": "−2.0", "unit": "kg a week"}
    assert trend_parts(None) is None


def test_dates():
    assert date_long(date(2026, 12, 9)) == "Wed 9 Dec 2026"
    assert date_short(date(2026, 12, 9), TODAY) == "9 Dec"
    assert date_short(date(2025, 12, 9), TODAY) == "9 Dec 2025"


@pytest.mark.parametrize(
    "days_ago, text, sentence",
    [(0, "today", "today"), (1, "yesterday", "yesterday"), (3, "3 days ago", "3 days ago"), (9, "2 Dec", "on 2 Dec")],
)
def test_relative_days(days_ago, text, sentence):
    day = TODAY - timedelta(days=days_ago)
    assert relative_day(day, TODAY) == text
    assert relative_day(day, TODAY, sentence=True) == sentence


def test_sparkline_geometry():
    geometry = sparkline([100, 110, 105])
    assert geometry["path"].startswith("M6.0 26.0 L60.0 6.0")
    assert (geometry["end_x"], geometry["end_y"]) == ("114.0", "16.0")
    assert sparkline([100])["single"] is True
    assert sparkline([100, 100])["end_y"] == "16.0"
    assert sparkline([]) is None


def test_sample_workouts_end_yesterday_three_times_a_week():
    days = workout_days(TODAY)
    assert len(days) == 30
    assert days[-1] == TODAY - timedelta(days=1)
    assert all(later > earlier for earlier, later in zip(days, days[1:]))


def test_sample_workouts_tell_the_intended_story():
    by_name = {}
    for index, (name, day, kg, reps) in enumerate(sample_rows(TODAY)):
        assert day < TODAY and kg > 0 and reps > 0
        by_name.setdefault(name, []).append(SetRecord(index + 1, day, kg, reps))
    statuses = {name: summarize(sets, SAMPLE_EQUIPMENT.get(name, "barbell")).status for name, sets in by_name.items()}
    assert statuses == {
        "Back squat": "record",
        "Bench press": "plateau",
        "Lat pulldown": "building",
        "Deadlift": "record",
        "Overhead press": "building",
        "Dumbbell row": "record",
    }
    assert set(SAMPLE_EQUIPMENT) <= set(by_name)


def test_dumbbell_caption():
    assert dumbbell_caption(22.5) == "A pair of 22.5 kg dumbbells."
    assert dumbbell_caption(None) == "Enter a weight to see the dumbbells."
    assert dumbbell_caption(float("nan")) == "Enter a weight to see the dumbbells."


def test_dumbbell_heads_grow_with_the_weight_and_stop_at_sixty():
    sizes = [dumbbell_scale(w) for w in (2, 10, 22.5, 40, 60)]
    assert [s["y"] for s in sizes] == sorted(s["y"] for s in sizes)
    assert dumbbell_scale(60) == {"x": 1.0, "y": 1.0}
    assert dumbbell_scale(90) == dumbbell_scale(60)
    assert dumbbell_scale(None) == dumbbell_scale(10)


def test_plate_caption_handles_impossible_weights():
    assert plate_caption(60) == "Each side: 20 kg."
    assert plate_caption(None) == "Enter a weight to see the plates."
    assert plate_caption(1e9) == ""
