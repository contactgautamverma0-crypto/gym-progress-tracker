"""A copy of the website on this computer with ten weeks of made-up workouts and some food, for trying the app.

    python ios/demo_server.py

It prints SPOT_KEY for the app, and serves http://localhost:8000. Nothing in it touches your real data.
"""

import hashlib
import secrets
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from werkzeug.serving import run_simple  # noqa: E402

from gym_tracker import db, foods  # noqa: E402
from gym_tracker.demo_people import add_demo_people  # noqa: E402
from gym_tracker.sample_data import EQUIPMENT, sample_rows  # noqa: E402
from gym_tracker.web import create_app  # noqa: E402
from gym_tracker.week import PlanDay  # noqa: E402

EATEN = (("sr-09040", "breakfast"), ("sr-05064", "lunch"), ("sr-20045", "lunch"))  # a banana, chicken and rice


def eat(conn, user_id: int, day: date) -> None:
    for food_id, meal in EATEN:
        food = foods.get(food_id)
        portion = food.starting_portion
        db.add_food_entry(
            conn,
            user_id,
            eaten_on=day,
            meal=meal,
            food_id=food.id,
            name=food.name,
            grams=portion.grams,
            portion=portion.text,
            nutrients=food.amounts(portion.grams),
        )


def main() -> None:
    path, key, today = str(Path(tempfile.mkdtemp()) / "demo.db"), secrets.token_urlsafe(32), date.today()
    conn = db.connect(path)
    user, _ = db.create_user(conn, "gautam", db.NO_PASSWORD, today)
    db.bulk_insert(conn, user.id, sample_rows(today), sample=False, equipment=EQUIPMENT)
    details = {"age": 23, "age_on": today, "sex": "male", "activity": "moderate", "goal": "muscle"}
    db.update_profile(conn, user.id, 78, 70, True, **details, lifting_since=today - timedelta(days=800))
    add_demo_people(conn, today)
    for day in (today, today - timedelta(days=1), today - timedelta(days=2)):
        eat(conn, user.id, day)
    chest = PlanDay(
        today.weekday(), ("chest", "triceps"), ("Bench press", "Incline dumbbell press", "Triceps pushdown")
    )
    back = PlanDay((today.weekday() + 1) % 7, ("back", "biceps"), ("Deadlift", "Lat pulldown", "Barbell curl"))
    legs = PlanDay((today.weekday() + 3) % 7, ("legs",), ("Back squat", "Leg press", "Standing calf raise"))
    for day in (chest, back, legs):
        db.save_plan_day(conn, user.id, day)
    db.add_device(conn, user, hashlib.sha256(key.encode()).hexdigest(), "Demo", time.time())
    conn.close()
    print(f"SPOT_KEY={key}", flush=True)
    app = create_app({"DATABASE": path, "SECRET_KEY": secrets.token_hex(16), "GOOGLE": None, "LOCAL_SIGN_IN": True})
    run_simple("127.0.0.1", 8000, app, threaded=True)


if __name__ == "__main__":
    main()
