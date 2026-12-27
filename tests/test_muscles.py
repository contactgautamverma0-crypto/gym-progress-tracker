"""The body map's areas, what the last week trained, and naming a workout."""

from datetime import date, timedelta

import pytest

from gym_tracker import db
from gym_tracker.lifts import load_lifts
from gym_tracker.muscles import areas_worked, muscle_week, workout_title
from gym_tracker.views import week_volume

TODAY = date(2026, 12, 11)  # a Friday


@pytest.fixture
def lifts(app):
    """Adds sets as (exercise, days ago, sets) and gives back the lifts."""

    def make(*rows):
        with app.app_context():
            conn = db.connect(app.config["DATABASE"])
            user, _ = db.create_user(conn, "lifter", "!", TODAY)
            entries = [(name, TODAY - timedelta(days=ago), 100.0, 5) for name, ago, sets in rows for _ in range(sets)]
            db.bulk_insert(conn, user.id, entries)
            return load_lifts(conn, user.id)

    return make


def test_areas_worked():
    main, helped = areas_worked(["Bench press", "Hammer curl", "Zercher carry"])
    assert main == ["chest", "biceps", "forearms"]
    assert helped == ["shoulders", "triceps"]
    assert areas_worked([]) == ([], [])
    # Something one exercise trains and another only helps with counts as trained.
    assert areas_worked(["Bench press", "Skull crusher"]) == (["chest", "triceps"], ["shoulders"])


def test_muscle_week_counts_sets_from_the_last_seven_days(lifts):
    week = muscle_week(
        lifts(("Bench press", 0, 4), ("Cable fly", 6, 6), ("Back squat", 3, 3), ("Deadlift", 7, 5), ("Carry", 1, 2)),
        TODAY,
    )
    assert {area.key: area.sets for area in week.areas if area.sets} == {"chest": 10, "quads": 3, "glutes": 3}
    assert [area.key for area in week.trained] == ["chest", "quads", "glutes"]
    assert week.level("chest") == 4 and week.level("quads") == 2
    assert week.level("hamstrings") == 1  # squats only help them
    assert week.level("calves") == 0
    assert "chest" not in [area.key for area in week.missed]
    assert week.unknown == ("Carry",)


def test_week_volume(lifts):
    # 100 kg x 5 a set. Friday's week started on Monday, 4 days ago.
    volume = week_volume(lifts(("Bench press", 0, 2), ("Bench press", 4, 1), ("Bench press", 5, 4)), TODAY, count=3)
    assert volume.weeks == (0.0, 2000.0, 1500.0)
    assert volume.this_week == 1500.0
    assert volume.bars == [0, 100, 75]


@pytest.mark.parametrize(
    "done, title",
    [
        ([("Bench press", 3), ("Cable fly", 3)], "Chest day"),
        ([("Bench press", 3), ("Lateral raise", 3), ("Triceps pushdown", 3)], "Push day"),
        ([("Lat pulldown", 3), ("Face pull", 2), ("Barbell curl", 3)], "Pull day"),
        ([("Back squat", 4), ("Leg press", 3), ("Seated calf raise", 3)], "Leg day"),
        ([("Barbell curl", 3), ("Skull crusher", 3)], "Arm day"),
        ([("Bench press", 3), ("Seated cable row", 3)], "Upper body"),
        ([("Back squat", 3), ("Bench press", 3), ("Lat pulldown", 3)], "Full body"),
        # Deadlifts are a pull on a pull day and legs otherwise.
        ([("Deadlift", 3), ("Lat pulldown", 3), ("Barbell curl", 3)], "Pull day"),
        ([("Deadlift", 3), ("Back squat", 3)], "Leg day"),
        ([("Deadlift", 3), ("Overhead press", 3), ("Dumbbell row", 3)], "Full body"),
        ([("Sumo deadlift", 3), ("Lat pulldown", 3), ("Barbell curl", 3)], "Pull day"),
        # Full-body moves fit in with any day.
        ([("Kettlebell swing", 3), ("Bench press", 3), ("Overhead press", 3)], "Push day"),
        ([("Kettlebell swing", 4), ("Power clean", 4), ("Plank", 2)], "Full body"),
        # One exercise is its own name, and one the app doesn't know much about is just a workout.
        ([("Zercher carry", 3)], "Zercher carry"),
        ([("Zercher carry", 3), ("Tyre flip", 3), ("Bench press", 1)], "Workout"),
        ([("Deadlift", 5), ("Zercher carry", 2)], "Workout"),
    ],
)
def test_workout_titles(done, title):
    assert workout_title(done) == title
