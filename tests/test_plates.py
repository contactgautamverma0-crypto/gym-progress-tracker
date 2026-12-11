import pytest

from gym_tracker.formatting import bar_caption
from gym_tracker.plates import PLATE_SIZES, load_bar


@pytest.mark.parametrize(
    "target, plates",
    [
        (20, ()),
        (60, (20.0,)),
        (100, (25.0, 15.0)),
        (157.5, (25.0, 25.0, 15.0, 2.5, 1.25)),
        (102.5, (25.0, 15.0, 1.25)),
        (101, (25.0, 15.0, 0.5)),
        (20.5, (0.25,)),
        (250, (25.0, 25.0, 25.0, 25.0, 15.0)),
    ],
)
def test_fewest_plates_per_side(target, plates):
    load = load_bar(target)
    assert load.per_side == plates
    assert load.exact
    assert load.loaded == target


def test_lighter_than_the_bar():
    load = load_bar(12.5)
    assert load.below_bar
    assert load.per_side == ()
    assert load.loaded is None


def test_weights_plates_cannot_make_use_the_nearest_load():
    load = load_bar(100.3)
    assert not load.exact
    assert load.loaded == 100
    assert load.per_side == (25.0, 15.0)


@pytest.mark.parametrize("target", [x / 4 for x in range(80, 2001)])
def test_every_quarter_kilo_load_adds_up(target):
    load = load_bar(target)
    assert sum(load.per_side) * 2 + 20 == pytest.approx(load.loaded)
    assert all(size in PLATE_SIZES for size in load.per_side)
    assert list(load.per_side) == sorted(load.per_side, reverse=True)


@pytest.mark.parametrize("target", [-1, float("nan"), float("inf"), 1e12, True, "100"])
def test_rejects_impossible_targets(target):
    with pytest.raises(ValueError):
        load_bar(target)


@pytest.mark.parametrize(
    "target, caption",
    [
        (None, "Enter a weight to see the plates."),
        (12.5, "Lighter than the 20 kg bar."),
        (20, "Just the 20 kg bar."),
        (20.1, "Just the 20 kg bar (nearest load 20 kg)."),
        (157.5, "Each side: 25 + 25 + 15 + 2.5 + 1.25 kg."),
        (100.3, "Each side: 25 + 15 kg (nearest load 100 kg)."),
    ],
)
def test_captions(target, caption):
    assert bar_caption(None if target is None else load_bar(target)) == caption
