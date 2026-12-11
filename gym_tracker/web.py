"""Flask web interface."""

import os
from datetime import date

from flask import Flask, abort, flash, g, redirect, render_template, request, url_for

from . import db
from .analytics import PLATEAU_MIN_GAIN_PCT, PLATEAU_WINDOW, best_per_session, is_plateau


def create_app(db_path: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")
    app.config["DB_PATH"] = db_path or os.environ.get("GYM_DB", "gym.db")

    def get_conn():
        if "conn" not in g:
            g.conn = db.connect(app.config["DB_PATH"])
        return g.conn

    @app.teardown_appcontext
    def close_conn(_exc):
        conn = g.pop("conn", None)
        if conn is not None:
            conn.close()

    @app.get("/")
    def index():
        return render_template(
            "index.html",
            exercises=db.list_exercises(get_conn()),
            today=date.today().isoformat(),
        )

    @app.post("/log")
    def log_set():
        form = request.form
        try:
            db.add_set(
                get_conn(),
                form.get("exercise", ""),
                form.get("session_date", ""),
                form.get("weight", ""),
                form.get("reps", ""),
            )
        except ValueError as err:
            flash(str(err), "error")
        else:
            flash("Set logged.", "success")
        return redirect(url_for("index"))

    @app.get("/exercise/<name>")
    def exercise(name: str):
        try:
            sets = db.get_sets(get_conn(), name)
        except ValueError:
            abort(404)
        if not sets:
            abort(404)

        bests = best_per_session(sets)
        return render_template(
            "exercise.html",
            name=db.normalise_exercise(name).title(),
            points=[{"x": day, "y": round(value, 1)} for day, value in bests],
            sessions=len(bests),
            latest=round(bests[-1][1], 1),
            peak=round(max(value for _, value in bests), 1),
            plateau=is_plateau(bests),
            plateau_window=PLATEAU_WINDOW,
            plateau_gain=PLATEAU_MIN_GAIN_PCT,
        )

    return app
