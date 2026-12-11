from datetime import date

import pytest

from gym_tracker.forms import FormErrors, clean_name, name_key, parse_entry

TODAY = date(2026, 12, 11)


def entry(**overrides):
    form = {"exercise": "Back squat", "session_date": "2026-12-01", "weight": "100", "reps": "5", "sets": "3"}
    form.update(overrides)
    return parse_entry(form, TODAY)


def errors(**overrides):
    with pytest.raises(FormErrors) as caught:
        entry(**overrides)
    return caught.value.errors


def test_valid_entry():
    result = entry()
    assert (result.exercise, result.day, result.weight, result.reps, result.sets) == (
        "Back squat",
        date(2026, 12, 1),
        100.0,
        5,
        3,
    )


def test_names_keep_their_capitals_but_lose_extra_spaces():
    assert clean_name("  Romanian   DL ") == "Romanian DL"
    assert name_key("  Romanian   DL ") == "romanian dl"


def test_comma_decimals_are_accepted():
    assert entry(weight="62,5").weight == 62.5


def test_sets_default_to_one_when_missing():
    form = {"exercise": "Bench press", "session_date": "2026-12-01", "weight": "60", "reps": "8"}
    assert parse_entry(form, TODAY).sets == 1


def test_today_is_allowed_but_tomorrow_is_not():
    assert entry(session_date="2026-12-11").day == TODAY
    assert errors(session_date="2026-12-12") == {"session_date": "The date can't be in the future."}


@pytest.mark.parametrize(
    "field, value, message",
    [
        ("exercise", "   ", "Enter an exercise name."),
        ("exercise", "x" * 61, "Keep the name to 60 characters or fewer."),
        ("session_date", "", "Choose the date of the workout."),
        ("session_date", "01/12/2026", "Enter the date as YYYY-MM-DD."),
        ("session_date", "20261201", "Enter the date as YYYY-MM-DD."),
        ("session_date", "2026-02-30", "That date doesn't exist. Check the day and month."),
        ("session_date", "1899-12-31", "Enter a date from 1900 onwards."),
        ("weight", "", "Enter the weight in kg."),
        ("weight", "heavy", "Enter the weight as a number, like 60 or 62.5."),
        ("weight", "nan", "Enter the weight as a number, like 60 or 62.5."),
        ("weight", "0", "Weight must be more than 0 kg."),
        ("weight", "-5", "Weight must be more than 0 kg."),
        ("weight", "1000.5", "Weight must be 1,000 kg or less."),
        ("weight", "inf", "Weight must be 1,000 kg or less."),
        ("reps", "", "Enter the number of reps."),
        ("reps", "5.5", "Reps must be a whole number."),
        ("reps", "²", "Reps must be a whole number."),
        ("reps", "0", "Reps must be between 1 and 100."),
        ("reps", "101", "Reps must be between 1 and 100."),
        ("sets", "0", "Sets must be between 1 and 20."),
        ("sets", "21", "Sets must be between 1 and 20."),
    ],
)
def test_each_problem_has_a_clear_message(field, value, message):
    assert errors(**{field: value}) == {field: message}


def test_every_problem_is_reported_at_once():
    found = errors(exercise="", weight="", reps="", sets="")
    assert set(found) == {"exercise", "weight", "reps", "sets"}


def test_weights_are_rounded_to_two_decimals():
    assert entry(weight="61.256").weight == 61.26


def test_equipment_is_optional_and_checked():
    assert entry().equipment is None
    assert entry(equipment="dumbbell").equipment == "dumbbell"
    assert errors(equipment="trampoline") == {"equipment": "Choose barbell, dumbbells or other."}


def test_equipment_counts_as_chosen_only_when_you_touched_it():
    assert entry(equipment="other").equipment_chosen is False
    assert entry(equipment="other", equipment_touched="1").equipment_chosen is True
    assert entry(equipment_touched="1").equipment_chosen is False  # nothing chosen to apply
