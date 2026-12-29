"""A copy of the website on this computer with ten weeks of made-up workouts, some food and two friends, for trying
the app.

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

from gym_tracker import db, feed, foods, posts  # noqa: E402
from gym_tracker.demo_people import add_demo_people, demo_rows  # noqa: E402
from gym_tracker.lifts import load_lifts, record_board  # noqa: E402
from gym_tracker.sample_data import EQUIPMENT, sample_rows  # noqa: E402
from gym_tracker.web import create_app  # noqa: E402
from gym_tracker.week import PlanDay  # noqa: E402

PHOTOS = Path(__file__).resolve().parent.parent / "gym_tracker" / "static" / "img"
HOUR = 3600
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


def add_friends(conn, you: db.User, today: date) -> None:
    """Two people who share with you both ways, with stories, posts, and something to say about yours."""
    now, people = time.time(), {}
    for index, (name, bodyweight, height, strength) in enumerate(
        (("sofia", 62, 65, 0.72), ("marcus", 84, 71, 1.08)), 1
    ):
        person, _ = db.create_user(conn, name, db.NO_PASSWORD, today - timedelta(days=70))
        db.update_profile(conn, person.id, bodyweight, height, True)
        db.bulk_insert(conn, person.id, demo_rows(index, strength, today), equipment=EQUIPMENT)
        db.share(conn, person.id, you.id, today - timedelta(days=20))
        db.share(conn, you.id, person.id, today - timedelta(days=20))
        people[name] = person
    for person in (you, *people.values()):
        posts.join(conn, person.id, today.isoformat(), age=25, on=today)

    def share(person: db.User, hours: float, photo: str = "", **said) -> int:
        picture = (PHOTOS / f"sample-{photo}.webp").read_bytes() if photo else None
        return posts.add(
            conn, person.id, now - hours * HOUR, picture=picture, size=(480, 600) if photo else (0, 0), **said
        )

    marcus, sofia = people["marcus"], people["sofia"]
    best = record_board(load_lifts(conn, marcus.id, include_sample=False))[0]
    lifted = share(marcus, 26, title="New record", records=[feed.record_card(best)])
    yours = share(you, 22, "big", title="Pull day", caption="Finally")
    receipt = share(sofia, 3, "receipt", title="Pull day", caption="Receipts don't lie")
    share(marcus, 2, "movie", story=True, title="Pull day")
    share(marcus, 1, "big", story=True, title="Pull day", caption="Two weeks of chasing this one")
    share(sofia, 5, "muscles", story=True, title="Pull day")
    for person, post, kind in (
        (marcus, yours, "fire"),
        (sofia, yours, "strong"),
        (marcus, receipt, "clap"),
        (sofia, lifted, "fire"),
    ):
        posts.react(conn, person.id, post, kind, now - HOUR / 2)
    posts.add_comment(conn, marcus.id, yours, "Told you it'd go up", now - HOUR / 3)
    posts.add_comment(conn, marcus.id, receipt, "The top set though", now - 2 * HOUR)


def main() -> None:
    path, key, today = str(Path(tempfile.mkdtemp()) / "demo.db"), secrets.token_urlsafe(32), date.today()
    conn = db.connect(path)
    user, _ = db.create_user(conn, "gautam", db.NO_PASSWORD, today)
    db.bulk_insert(conn, user.id, sample_rows(today), sample=False, equipment=EQUIPMENT)
    details = {"age": 23, "age_on": today, "sex": "male", "activity": "moderate", "goal": "muscle"}
    db.update_profile(conn, user.id, 78, 70, True, **details, lifting_since=today - timedelta(days=800))
    add_demo_people(conn, today)
    add_friends(conn, user, today)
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

    @app.get("/old-engine")  # TEMPORARY: the way the website sent it before
    def old_engine():
        from flask import send_file

        from gym_tracker.pwa import RUNTIME_DIR

        old = send_file(RUNTIME_DIR / "ort-wasm-simd-threaded.wasm.gz", mimetype="application/wasm")
        old.headers["Content-Encoding"] = "gzip"
        return old

    run_simple("127.0.0.1", 8000, app, threaded=True)


if __name__ == "__main__":
    main()
