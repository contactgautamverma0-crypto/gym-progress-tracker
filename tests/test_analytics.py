import pytest

from gym_tracker.analytics import SetRecord, best_per_session, estimated_1rm, is_plateau


def test_single_rep_returns_weight_unchanged():
    assert estimated_1rm(100, 1) == 100


def test_epley_estimate_for_five_reps():
    assert estimated_1rm(100, 5) == pytest.approx(116.667, rel=1e-3)


@pytest.mark.parametrize("weight, reps", [(0, 5), (-10, 5), (100, 0)])
def test_rejects_invalid_values(weight, reps):
    with pytest.raises(ValueError):
        estimated_1rm(weight, reps)


def test_best_per_session_keeps_highest_estimate_per_day():
    sets = [
        SetRecord("2026-01-01", 100, 5),
        SetRecord("2026-01-01", 110, 3),
        SetRecord("2026-01-08", 100, 5),
    ]
    result = best_per_session(sets)
    assert [day for day, _ in result] == ["2026-01-01", "2026-01-08"]
    assert result[0][1] == pytest.approx(110 * (1 + 3 / 30))


def test_steady_progress_is_not_a_plateau():
    bests = [("d1", 100), ("d2", 105), ("d3", 110), ("d4", 115), ("d5", 120)]
    assert is_plateau(bests) is False


def test_stalled_sessions_are_a_plateau():
    bests = [("d1", 100), ("d2", 120), ("d3", 118), ("d4", 119), ("d5", 117)]
    assert is_plateau(bests) is True


def test_too_few_sessions_is_not_a_plateau():
    assert is_plateau([("d1", 100), ("d2", 110)]) is False
