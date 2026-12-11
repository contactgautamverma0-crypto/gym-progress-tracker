from datetime import date, timedelta

import pytest

from gym_tracker.analytics import (
    SetRecord,
    assess,
    deload_weight,
    estimated_1rm,
    group_sessions,
    is_plateau,
    record_flags,
    summarize,
    trend_per_week,
    weekly_streak,
    weight_increment,
    workouts_this_week,
)

START = date(2026, 1, 5)  # a Monday


def sessions_from(plan, gap_days=3):
    """Build sessions from [(weight, reps), ...], one set per session."""
    sets = [SetRecord(i + 1, START + timedelta(days=i * gap_days), w, r) for i, (w, r) in enumerate(plan)]
    return group_sessions(sets)


# --- estimated one-rep max ---


def test_single_rep_is_the_weight_itself():
    assert estimated_1rm(100, 1) == 100


def test_epley_formula():
    assert estimated_1rm(100, 5) == pytest.approx(116.6667, rel=1e-4)
    assert estimated_1rm(60, 10) == pytest.approx(80.0)


@pytest.mark.parametrize(
    "weight, reps",
    [(0, 5), (-10, 5), (100, 0), (float("nan"), 5), (float("inf"), 5), (100, 2.5), (True, 5), ("100", 5)],
)
def test_rejects_invalid_values(weight, reps):
    with pytest.raises(ValueError):
        estimated_1rm(weight, reps)


# --- sessions ---


def test_sets_are_grouped_by_day_in_date_order():
    sets = [
        SetRecord(3, date(2026, 1, 8), 105, 5),
        SetRecord(1, date(2026, 1, 1), 100, 5),
        SetRecord(2, date(2026, 1, 1), 110, 3),
    ]
    sessions = group_sessions(sets)
    assert [s.day for s in sessions] == [date(2026, 1, 1), date(2026, 1, 8)]
    assert [s.id for s in sessions[0].sets] == [1, 2]


def test_best_set_and_top_set_can_differ():
    session = group_sessions([SetRecord(1, START, 120, 1), SetRecord(2, START, 100, 8)])[0]
    assert session.top_set.id == 1  # heaviest
    assert session.best_set.id == 2  # 100 x 8 has the higher estimated max
    assert session.volume == 120 + 800


def test_ties_go_to_the_earliest_set():
    session = group_sessions([SetRecord(1, START, 100, 5), SetRecord(2, START, 100, 5)])[0]
    assert session.best_set.id == 1
    assert session.top_set.id == 1


# --- records ---


def test_first_session_is_never_a_record():
    assert record_flags(sessions_from([(100, 5)])) == [False]


def test_records_must_beat_every_earlier_session():
    flags = record_flags(sessions_from([(100, 5), (105, 5), (100, 5), (105, 5), (107.5, 5)]))
    assert flags == [False, True, False, False, True]


# --- plateau ---


def test_steady_progress_is_not_a_plateau():
    assert is_plateau([100, 105, 110, 115, 120]) is False


def test_stalled_sessions_are_a_plateau():
    assert is_plateau([100, 120, 118, 119, 117]) is True


def test_a_small_gain_below_one_percent_is_still_a_plateau():
    assert is_plateau([100, 100, 100.5, 100.2, 100.9]) is True


def test_too_few_sessions_is_not_a_plateau():
    assert is_plateau([100, 110, 90]) is False


def test_plateau_window_must_be_positive():
    with pytest.raises(ValueError):
        is_plateau([1, 2, 3], window=0)


# --- trend ---


def test_trend_is_kg_per_week():
    sessions = sessions_from([(100, 1), (101, 1), (102, 1), (103, 1), (104, 1)], gap_days=7)
    assert trend_per_week(sessions) == pytest.approx(1.0)


def test_trend_needs_three_sessions_over_two_weeks():
    assert trend_per_week(sessions_from([(100, 1), (110, 1)], gap_days=10)) is None
    assert trend_per_week(sessions_from([(100, 1), (101, 1), (102, 1)], gap_days=3)) is None
    assert trend_per_week(sessions_from([(100, 1), (101, 1), (102, 1)], gap_days=7)) is not None


def test_trend_uses_only_the_last_eight_sessions():
    plan = [(200, 1)] * 5 + [(100 + i, 1) for i in range(8)]
    assert trend_per_week(sessions_from(plan, gap_days=7)) == pytest.approx(1.0)


# --- next-session advice ---


def test_light_lifts_get_smaller_jumps():
    assert weight_increment(60) == 2.5
    assert weight_increment(20) == 2.5
    assert weight_increment(12) == 1.0


@pytest.mark.parametrize("weight, expected", [(100, 90), (72.5, 65), (61, 55), (10, 9), (2, 1), (1, 1)])
def test_deload_is_about_ninety_percent_and_loadable(weight, expected):
    assert deload_weight(weight) == expected


def test_first_session_suggests_one_more_rep():
    result = assess(sessions_from([(100, 5)]))
    assert result.status == "baseline"
    assert (result.advice.kind, result.advice.weight, result.advice.reps) == ("repeat", 100, 6)


def test_new_record_suggests_more_weight():
    result = assess(sessions_from([(100, 5), (102.5, 5)]))
    assert result.status == "record"
    assert (result.advice.kind, result.advice.weight, result.advice.reps) == ("add_weight", 105, 5)


def test_matching_the_best_suggests_more_weight():
    result = assess(sessions_from([(100, 5), (100, 5)]))
    assert result.status == "building"
    assert result.advice.kind == "add_weight"


def test_falling_short_suggests_one_more_rep():
    result = assess(sessions_from([(100, 5), (105, 5), (105, 3)]))
    assert result.status == "building"
    assert (result.advice.kind, result.advice.weight, result.advice.reps) == ("add_rep", 105, 4)


def test_plateau_suggests_a_deload():
    result = assess(sessions_from([(100, 5), (120, 5), (120, 4), (120, 5), (120, 4)]))
    assert result.status == "plateau"
    assert (result.advice.kind, result.advice.weight, result.advice.reps) == ("deload", 107.5, 4)


def test_advice_follows_the_best_set_not_the_heaviest():
    sets = [
        SetRecord(1, START, 100, 5),
        SetRecord(2, START + timedelta(days=3), 110, 1),
        SetRecord(3, START + timedelta(days=3), 95, 10),  # the best set of the session
    ]
    result = assess(group_sessions(sets))
    assert result.status == "record"
    assert (result.advice.weight, result.advice.reps) == (97.5, 10)


def test_assess_needs_sessions():
    with pytest.raises(ValueError):
        assess([])


# --- summary ---


def test_summary_of_an_exercise():
    stats = summarize(
        [
            SetRecord(1, date(2026, 1, 1), 100, 5),
            SetRecord(2, date(2026, 1, 1), 100, 5),
            SetRecord(3, date(2026, 1, 4), 110, 3),
            SetRecord(4, date(2026, 1, 8), 105, 5),
        ]
    )
    assert len(stats.sessions) == 3
    assert stats.total_sets == 4
    assert stats.total_volume == 500 + 500 + 330 + 525
    assert stats.heaviest_set.id == 3
    assert stats.best_e1rm == pytest.approx(122.5)
    assert stats.best_session.day == date(2026, 1, 8)
    assert stats.record_count == 2
    assert stats.latest_record.day == date(2026, 1, 8)
    assert stats.spark_values() == [s.best_e1rm for s in stats.sessions]


def test_summary_of_nothing_is_none():
    assert summarize([]) is None


def test_latest_record_is_none_without_records():
    assert summarize([SetRecord(1, START, 100, 5)]).latest_record is None


# --- weeks ---


def test_this_week_runs_monday_to_sunday():
    friday = date(2026, 12, 11)
    days = [date(2026, 12, 7), date(2026, 12, 9), date(2026, 12, 9), date(2026, 12, 6)]
    assert workouts_this_week(days, friday) == 2


def test_streak_counts_consecutive_weeks():
    friday = date(2026, 12, 11)
    days = [date(2026, 12, 9), date(2026, 12, 2), date(2026, 11, 24), date(2026, 11, 10)]
    assert weekly_streak(days, friday) == 3


def test_streak_survives_until_the_week_is_over():
    monday = date(2026, 12, 14)
    assert weekly_streak([date(2026, 12, 9), date(2026, 12, 2)], monday) == 2


def test_streak_is_zero_after_a_missed_week():
    assert weekly_streak([date(2026, 11, 25)], date(2026, 12, 11)) == 0
    assert weekly_streak([], date(2026, 12, 11)) == 0


def test_dumbbells_jump_by_two_and_a_half_from_ten_kilos():
    assert weight_increment(12.5, "dumbbell") == 2.5
    assert weight_increment(10, "dumbbell") == 2.5
    assert weight_increment(8, "dumbbell") == 1.0
    assert weight_increment(12.5, "barbell") == 1.0
    assert weight_increment(12.5, "other") == 1.0


def test_dumbbell_advice_uses_dumbbell_jumps():
    result = assess(sessions_from([(12.5, 10), (12.5, 12)]), "dumbbell")
    assert (result.advice.kind, result.advice.weight, result.advice.reps) == ("add_weight", 15.0, 12)
    assert deload_weight(15, "dumbbell") == 12.5
