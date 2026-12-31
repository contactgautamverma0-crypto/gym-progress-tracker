"""Several workout plans each: pick which one to use, keep the rest for later, and send one to a friend.

The one in use is where it's always been, in db.plan_week and db.cycle, so nothing else has to know about the
others. Changing plans puts that one away and gets the other one out.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from flask import abort, flash, g, redirect, render_template, request, url_for

from . import db, feed, injuries, posts, week
from . import exercise_library as library
from .context import get_db, today
from .training import bp

MOST = 10  # plans each
NAME_MOST = 40
SENT_A_DAY = 20
WAITING_MOST = 10  # from one friend
FIRST_NAME = "My workouts"


@dataclass(frozen=True)
class MyPlan:
    id: int
    name: str
    in_use: bool
    length: int
    days: Tuple[week.PlanDay, ...]
    made_by: str = ""

    @property
    def training(self) -> List[week.PlanDay]:
        return [day for day in self.days if not day.rest]

    @property
    def summary(self) -> str:
        """Like "4 days a week" or "3 days out of 8"."""
        count = len(self.training)
        if not count:
            return "Nothing in it yet"
        days = f"{count} {'day' if count == 1 else 'days'}"
        return f"{days} a week" if self.length == week.WEEK else f"{days} out of {self.length}"


@dataclass(frozen=True)
class Gift:
    id: int
    user: db.User
    plan: MyPlan
    at: float


# ---------- Storage ----------


def _pack(days: Sequence[week.PlanDay]) -> str:
    return json.dumps(
        [[day.weekday, day.parts, day.exercises, day.cardio, day.supersets] for day in days], separators=(",", ":")
    )


def _unpack(text: str, length: int) -> Tuple[week.PlanDay, ...]:
    return tuple(
        week.PlanDay(at, tuple(parts), tuple(names), tuple(kinds), length, tuple(tuple(pair) for pair in pairs))
        for at, parts, names, kinds, pairs in json.loads(text)
    )


def _tidy_name(text: object, other: str = "") -> str:
    return " ".join(str(text or "").split())[:NAME_MOST] or other


def _free_name(conn: sqlite3.Connection, user_id: int, wanted: str) -> str:
    """The name, with a number if there's one called that already."""
    taken = {row[0].lower() for row in conn.execute("SELECT name FROM plans WHERE user_id = ?", (user_id,))}
    names = [wanted, *(f"{wanted[: NAME_MOST - 3]} {number}" for number in range(2, MOST + 3))]
    return next((name for name in names if name.lower() not in taken), wanted)


def _in_use(conn: sqlite3.Connection, user_id: int) -> Optional[int]:
    row = conn.execute("SELECT id FROM plans WHERE user_id = ? AND in_use = 1", (user_id,)).fetchone()
    return row[0] if row else None


def everything(conn: sqlite3.Connection, user_id: int) -> List[MyPlan]:
    """All their plans, the one in use first. Somebody with just the one doesn't have a row for it until it's named."""
    now, length = tuple(db.plan_week(conn, user_id).values()), db.cycle(conn, user_id).length
    found = []
    for row in conn.execute("SELECT * FROM plans WHERE user_id = ? ORDER BY in_use DESC, id DESC", (user_id,)):
        if row["in_use"]:
            found.append(MyPlan(row["id"], row["name"], True, length, now, row["made_by"]))
        else:
            days = _unpack(row["days"], row["length"])
            found.append(MyPlan(row["id"], row["name"], False, row["length"], days, row["made_by"]))
    if now and not any(each.in_use for each in found):
        found.insert(0, MyPlan(0, FIRST_NAME, True, length, now))
    return found


def _put_away(conn: sqlite3.Connection, user_id: int) -> None:
    """Keep the plan in use, so another can take its place."""
    now, length = db.plan_week(conn, user_id), db.cycle(conn, user_id).length
    at = _in_use(conn, user_id)
    with conn:
        if at is None:
            if now:
                conn.execute(
                    "INSERT INTO plans (user_id, name, in_use, length, days) VALUES (?, ?, 0, ?, ?)",
                    (user_id, _free_name(conn, user_id, FIRST_NAME), length, _pack(tuple(now.values()))),
                )
        elif now:
            conn.execute(
                "UPDATE plans SET in_use = 0, length = ?, days = ? WHERE id = ?",
                (length, _pack(tuple(now.values())), at),
            )
        else:
            conn.execute("DELETE FROM plans WHERE id = ?", (at,))  # there was nothing in it


def _get_out(conn: sqlite3.Connection, user_id: int, length: int, days: Sequence[week.PlanDay]) -> None:
    """Put a plan where the one in use goes. A cycle that isn't a week starts today."""
    db.save_plan_week(conn, user_id, [])
    db.save_cycle(conn, user_id, week.make_cycle(length, 0, today()))
    db.save_plan_week(conn, user_id, days)


def has_room(conn: sqlite3.Connection, user_id: int) -> bool:
    return len(everything(conn, user_id)) < MOST


def start_new(
    conn: sqlite3.Connection,
    user_id: int,
    name: str,
    days: Sequence[week.PlanDay] = (),
    length: int = week.WEEK,
    made_by: str = "",
) -> None:
    """Put away the plan in use and start using a new one."""
    _put_away(conn, user_id)
    with conn:
        conn.execute(
            "INSERT INTO plans (user_id, name, in_use, length, made_by) VALUES (?, ?, 1, ?, ?)",
            (user_id, _free_name(conn, user_id, _tidy_name(name, "New plan")), length, made_by),
        )
    _get_out(conn, user_id, length, days)


def keep_for_later(conn: sqlite3.Connection, user_id: int, plan: MyPlan, made_by: str) -> None:
    with conn:
        conn.execute(
            "INSERT INTO plans (user_id, name, in_use, length, days, made_by) VALUES (?, ?, 0, ?, ?, ?)",
            (user_id, _free_name(conn, user_id, plan.name), plan.length, _pack(plan.days), made_by),
        )


def use(conn: sqlite3.Connection, user_id: int, plan: MyPlan) -> None:
    if plan.in_use:
        return
    _put_away(conn, user_id)
    with conn:
        conn.execute("UPDATE plans SET in_use = 1, days = '[]' WHERE id = ? AND user_id = ?", (plan.id, user_id))
    _get_out(conn, user_id, plan.length, plan.days)


def gifts(conn: sqlite3.Connection, user_id: int, since: float = 0) -> List[Gift]:
    """Plans friends have sent that haven't been answered, newest first. Not from someone who's no longer a friend."""
    people = {user.id: user for user in posts.friends(conn, user_id)}
    rows = conn.execute("SELECT * FROM plan_gifts WHERE user_id = ? AND at > ? ORDER BY id DESC", (user_id, since))
    return [
        Gift(
            row["id"],
            people[row["from_id"]],
            MyPlan(0, row["name"], False, row["length"], _unpack(row["days"], row["length"])),
            row["at"],
        )
        for row in rows
        if row["from_id"] in people
    ]


def send(conn: sqlite3.Connection, from_id: int, to_id: int, plan: MyPlan, at: float) -> None:
    """Sending the same plan again replaces the one that's waiting."""
    with conn:
        conn.execute(
            "DELETE FROM plan_gifts WHERE user_id = ? AND from_id = ? AND name = ?", (to_id, from_id, plan.name)
        )
        conn.execute(
            "INSERT INTO plan_gifts (user_id, from_id, name, length, days, at) VALUES (?, ?, ?, ?, ?, ?)",
            (to_id, from_id, plan.name, plan.length, _pack(plan.days), at),
        )
        conn.execute(
            "DELETE FROM plan_gifts WHERE user_id = ? AND from_id = ? AND id NOT IN "
            "(SELECT id FROM plan_gifts WHERE user_id = ? AND from_id = ? ORDER BY id DESC LIMIT ?)",
            (to_id, from_id, to_id, from_id, WAITING_MOST),
        )


# ---------- Pages ----------


def _mine(plan_id: int) -> MyPlan:
    found = next((each for each in everything(get_db(), g.user.id) if each.id == plan_id), None)
    if found is None:
        abort(404)
    return found


def full():
    flash(f"You have {MOST} plans, which is the most. Delete one first.", "error")
    return redirect(url_for("training.all_plans"), code=303)


def _clashes(plan: MyPlan) -> int:
    """How many of its exercises can load something that hurts."""
    sore = db.personal(get_db(), g.user.id).sore
    names = {name for day in plan.days for name in day.exercises}
    return sum(bool(injuries.strains(library.find(name), sore)) for name in names)


@bp.get("/plans")
def all_plans():
    conn = get_db()
    return render_template(
        "my_plans.html",
        page="plan",
        plans=everything(conn, g.user.id),
        gifts=gifts(conn, g.user.id),
        most=MOST,
        name_most=NAME_MOST,
    )


@bp.post("/plans/new")
def new_plan():
    conn = get_db()
    if not has_room(conn, g.user.id):
        return full()
    start_new(conn, g.user.id, _tidy_name(request.form.get("name"), "New plan"))
    return redirect(url_for("training.index"), code=303)


@bp.post("/plans/use")
def use_plan():
    plan = _mine(request.form.get("plan", -1, type=int))
    use(get_db(), g.user.id, plan)
    flash(f"Now using {plan.name}.", "success")
    return redirect(url_for("training.index"), code=303)


@bp.post("/plans/<int:plan_id>/name")
def name_plan(plan_id: int):
    conn, plan = get_db(), _mine(plan_id)
    name = _tidy_name(request.form.get("name"), plan.name)
    with conn:
        if plan.id:
            conn.execute("UPDATE plans SET name = ? WHERE id = ? AND user_id = ?", (name, plan.id, g.user.id))
        else:
            conn.execute(
                "INSERT INTO plans (user_id, name, in_use, length) VALUES (?, ?, 1, ?)", (g.user.id, name, plan.length)
            )
    flash(f"Called it {name}.", "success")
    return redirect(url_for("training.all_plans"), code=303)


@bp.post("/plans/<int:plan_id>/delete")
def delete_plan(plan_id: int):
    conn, plan = get_db(), _mine(plan_id)
    if plan.in_use:
        flash("That's the one you're using. Switch to another one first.", "error")
    else:
        with conn:
            conn.execute("DELETE FROM plans WHERE id = ? AND user_id = ?", (plan.id, g.user.id))
        flash(f"Deleted {plan.name}. Everything you've logged is still here.", "success")
    return redirect(url_for("training.all_plans"), code=303)


@bp.route("/plans/<int:plan_id>/send", methods=["GET", "POST"])
def send_plan(plan_id: int):
    conn, plan = get_db(), _mine(plan_id)
    if not plan.training:
        flash("There's nothing in that plan to send yet.", "error")
        return redirect(url_for("training.all_plans"), code=303)
    friends = posts.friends(conn, g.user.id)
    if request.method == "POST":
        chosen = [user for user in friends if user.username in request.form.getlist("to")]
        now = feed.clock()
        sent = conn.execute(
            "SELECT COUNT(*) FROM plan_gifts WHERE from_id = ? AND at > ?", (g.user.id, now - 86400)
        ).fetchone()[0]
        if not chosen:
            flash("Pick who to send it to.", "error")
        elif sent + len(chosen) > SENT_A_DAY:
            flash("That's a lot of plans for one day. Try again tomorrow.", "error")
        else:
            for user in chosen:
                send(conn, g.user.id, user.id, plan, now)
            flash(f"Sent {plan.name} to {feed.names(chosen)}.", "success")
            return redirect(url_for("training.index"), code=303)
        return redirect(url_for("training.send_plan", plan_id=plan_id), code=303)
    return render_template("plan_send.html", page="plan", plan=plan, friends=friends)


@bp.route("/plans/from/<int:gift_id>", methods=["GET", "POST"])
def plan_from_friend(gift_id: int):
    """See a plan a friend sent, then use it, keep it for later or leave it."""
    conn = get_db()
    gift = next((each for each in gifts(conn, g.user.id) if each.id == gift_id), None)
    if gift is None:
        flash("You've already answered that one, or it's no longer there.", "error")
        return redirect(url_for("training.all_plans"), code=303)
    if request.method == "GET":
        return render_template("plan_gift.html", page="plan", gift=gift, plan=gift.plan, clashes=_clashes(gift.plan))
    answer, who = request.form.get("answer"), gift.user.username
    if answer not in ("use", "keep", "no"):
        abort(400)
    if answer != "no" and not has_room(conn, g.user.id):
        return full()
    if answer == "use":
        start_new(conn, g.user.id, gift.plan.name, gift.plan.days, gift.plan.length, who)
        flash(f"Now using {gift.plan.name} from {who}.", "success")
    elif answer == "keep":
        keep_for_later(conn, g.user.id, gift.plan, who)
        flash(f"Kept {gift.plan.name} for later.", "success")
    with conn:
        conn.execute("DELETE FROM plan_gifts WHERE id = ? AND user_id = ?", (gift.id, g.user.id))
    return redirect(url_for("training.index" if answer == "use" else "training.all_plans"), code=303)


def for_page(conn: sqlite3.Connection, user_id: int) -> Dict[str, Any]:
    """What the page of your workouts says about your other plans."""
    plans = everything(conn, user_id)
    return {
        "plans": plans,
        "using": next((each for each in plans if each.in_use), None),
        "gifts": gifts(conn, user_id),
    }
