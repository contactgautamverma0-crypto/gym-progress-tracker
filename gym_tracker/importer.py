"""Bring workouts over from Strong, Hevy, or any spreadsheet with a date, an exercise, a weight and reps.

Nothing is saved until you've seen what was found. Sets you already have are skipped, so importing the same
file twice adds nothing the second time.
"""

from __future__ import annotations

import csv
import io
import json
import re
import time
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from . import badges, db
from . import exercise_library as library
from .accounts import require_login
from .context import get_db, today
from .forms import MAX_NAME_LENGTH, MAX_REPS, MAX_WEIGHT, clean_name, name_key

MOST_BYTES = 8 * 1024 * 1024
MOST_SETS = 60_000
MOST_IN_ALL = 100_000  # sets one account can reach by importing, so nobody can fill the disk
KEEP_FOR = 3600  # seconds between looking at what was found and saving it
NEEDS_WEIGHT = "had no weight to go by"
LB = 0.45359237

bp = Blueprint("importer", __name__)
bp.before_request(require_login)

# What each app calls its columns, once they're in lower case with only letters and numbers.
COLUMNS = {
    "day": ("date", "start time", "day", "workout date", "session date", "started at"),
    "exercise": ("exercise name", "exercise title", "exercise", "movement", "lift"),
    "kg": ("weight kg", "kg", "weight in kg"),
    "lb": ("weight lbs", "weight lb", "lbs", "lb", "weight in lbs"),
    "weight": ("weight", "load"),
    "unit": ("weight unit", "unit"),
    "reps": ("reps", "repetitions", "rep"),
    "order": ("set order",),
    "kind": ("set type", "type"),
    "warmup": ("warmup", "warm up", "is warmup"),
    "drop": ("drop set", "dropset"),
    "superset": ("superset id", "superset"),
}
DATES = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d",
    "%d %b %Y, %H:%M",
    "%d %b %Y",
    "%b %d, %Y, %I:%M %p",
    "%b %d, %Y at %I:%M %p",
    "%b %d, %Y",
    "%d %B %Y",
    "%B %d, %Y",
    "%Y/%m/%d",
)
# What's in brackets after an exercise's name in Strong and Hevy, and the equipment it means here.
KINDS = {
    "barbell": "barbell",
    "ez bar": "barbell",
    "trap bar": "barbell",
    "dumbbell": "dumbbell",
    "cable": "cable",
    "machine": "machine",
    "smith machine": "machine",
    "leverage machine": "machine",
    "plate loaded": "machine",
    "bodyweight": "bodyweight",
    "kettlebell": "kettlebell",
    "band": "band",
    "resistance band": "band",
    "suspension": "gear",
}
# Names in Strong and Hevy that don't line up with the library's by themselves.
SAME = {
    "incline bench press (dumbbell)": "Incline dumbbell press",
    "overhead press (dumbbell)": "Dumbbell shoulder press",
    "seated overhead press (dumbbell)": "Seated dumbbell press",
    "bent over row (dumbbell)": "Bent-over dumbbell row",
    "seated cable row - bar grip": "Seated cable row",
    "seated cable row - v grip (cable)": "Seated cable row",
    "lat pulldown (machine)": "Lat pulldown",
    "triceps dip": "Dips",
    "chest dip": "Dips",
    "triceps dip (weighted)": "Weighted dips",
    "chest dip (weighted)": "Weighted dips",
    "triceps dip (assisted)": "Assisted dips",
    "chest dip (assisted)": "Assisted dips",
    "ez bar biceps curl": "EZ-bar curl",
    "skullcrusher (barbell)": "Skull crusher",
    "skullcrusher (dumbbell)": "Dumbbell skull crusher",
    "walking lunge (dumbbell)": "Walking lunge",
    "cable fly crossovers": "Cable fly",
    "butterfly (pec deck)": "Pec deck",
    "rear delt reverse fly (machine)": "Reverse pec deck",
    "bench press - close grip (barbell)": "Close-grip bench press",
    "seated incline curl (dumbbell)": "Incline dumbbell curl",
    "single arm lateral raise (cable)": "Cable lateral raise",
}
_BRACKETS = re.compile(r"^(.*?)\s*\(([^()]*)\)\s*$")


class ImportProblem(Exception):
    """The file can't be used. The message is for whoever sent it."""


@dataclass(frozen=True)
class Row:
    exercise: str
    day: date
    weight: Optional[float]  # kg, or None if the file has none, like for pull-ups
    reps: int
    warmup: bool = False
    drop: bool = False
    superset: str = ""


@dataclass(frozen=True)
class Found:
    rows: Sequence[Row]
    skipped: Mapping[str, int]  # why sets were left out, and how many
    needs_unit: bool  # the file doesn't say whether it's in kg or lb


def _heading(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _number(text: str) -> Optional[float]:
    text = text.strip().replace("\u00a0", "")
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    try:
        value = float(text.replace(",", ""))
    except ValueError:
        return None
    return value if 0 <= value < 1e6 else None


def _day(text: str) -> Optional[date]:
    text = " ".join(text.split())
    for pattern in DATES:
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def _slashed_days(texts: Sequence[str]) -> Dict[str, date]:
    """Dates like 03/12/2026. Whether the day or the month comes first is worked out from the whole file."""
    parts = {text: re.match(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b", text) for text in set(texts)}
    known = {text: tuple(int(each) for each in match.groups()) for text, match in parts.items() if match}
    month_first = any(second > 12 for _, second, _ in known.values())
    out = {}
    for text, (first, second, year) in known.items():
        try:
            out[text] = date(year, first, second) if month_first else date(year, second, first)
        except ValueError:
            continue
    return out


def read(data: bytes, pounds: bool, latest: date) -> Found:
    """Everything in a file that can be a set here."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    if "\x00" in text or not text.strip():
        raise ImportProblem("That file isn't a CSV. Export your workouts as CSV and choose that file.")
    first = text.lstrip().splitlines()[0]
    mark = max(",;\t", key=first.count)
    rows = csv.reader(io.StringIO(text), delimiter=mark)
    try:
        table = [row for row in rows if any(cell.strip() for cell in row)]
    except csv.Error as error:
        raise ImportProblem("That file couldn't be read as a CSV.") from error
    headings = [_heading(cell) for cell in table[0]]
    at = {
        key: next((headings.index(name) for name in names if name in headings), None) for key, names in COLUMNS.items()
    }
    has_weight = any(at[key] is not None for key in ("kg", "lb", "weight"))
    if at["day"] is None or at["exercise"] is None or at["reps"] is None or not has_weight:
        raise ImportProblem(
            "That file needs columns for the date, exercise, weight and reps. An export from Strong or Hevy has them."
        )
    if len(table) > MOST_SETS:
        raise ImportProblem(f"That's more than {MOST_SETS:,} sets. Split the file and import it in parts.")

    def cell(row: List[str], key: str) -> str:
        place = at[key]
        return row[place].strip() if place is not None and place < len(row) else ""

    slashed = _slashed_days([cell(row, "day") for row in table[1:]])
    days: Dict[str, Optional[date]] = {}
    found: List[Row] = []
    skipped: Counter = Counter()
    needs_unit = at["kg"] is None and at["lb"] is None and at["unit"] is None
    for row in table[1:]:
        when = cell(row, "day")
        if when not in days:
            days[when] = slashed.get(when) or _day(when)
        day, name = days[when], clean_name(cell(row, "exercise"))
        order = cell(row, "order").lower()
        if order in ("rest timer", "note"):  # Strong writes these as rows of their own
            continue
        reps = _number(cell(row, "reps"))
        kind = cell(row, "kind").lower().replace(" ", "").replace("_", "")
        weight = _number(cell(row, "kg"))
        if weight is None and at["lb"] is not None:
            weight = _number(cell(row, "lb"))
            weight = weight * LB if weight is not None else None
        if weight is None and at["weight"] is not None:
            weight = _number(cell(row, "weight"))
            unit = cell(row, "unit").lower()
            if weight is not None and (unit.startswith("lb") or (not unit and pounds)):
                weight *= LB
        if day is None or not name:
            skipped["had no date or exercise"] += 1
        elif day > latest or day.year < 1950:
            skipped["had a date that can't be right"] += 1
        elif not reps:
            skipped["had no reps, like cardio and timed holds"] += 1
        elif reps != int(reps) or reps > MAX_REPS or (weight or 0) > MAX_WEIGHT:
            skipped["had a weight or reps too big to be right"] += 1
        else:
            found.append(
                Row(
                    name,
                    day,
                    round(weight, 2) if weight else None,
                    int(reps),
                    warmup=order == "w" or kind == "warmup" or cell(row, "warmup").lower() in ("yes", "true", "1"),
                    drop=order == "d"
                    or kind in ("dropset", "drop")
                    or cell(row, "drop").lower() in ("yes", "true", "1"),
                    superset=cell(row, "superset"),
                )
            )
    return Found(found, skipped, needs_unit)


def match(name: str) -> Optional[library.Guide]:
    """The exercise here that means the same as one there, like "Bench Press (Barbell)"."""
    if name.lower() in SAME:
        return library.find(SAME[name.lower()])
    bracketed = _BRACKETS.match(name)
    if not bracketed:
        return library.find(name)
    base, inside = bracketed.group(1), _heading(bracketed.group(2))
    kind = KINDS.get(inside)
    for tried in (f"{inside} {base}", f"{base} {inside}", base):
        guide = library.find(tried)
        if guide and (kind is None or guide.equipment == kind):
            return guide
    return None


@dataclass(frozen=True)
class Move:
    """One exercise in the file, and what it becomes here."""

    there: str
    here: str
    equipment: str
    bodyweight: bool
    count: int
    added: bool = False  # the weight there is only what was added to their own, so theirs is added here


def moves(rows: Sequence[Row], yours: Sequence[db.Exercise]) -> List[Move]:
    """What each exercise will be called: the name you already use, else the library's, else the file's."""
    by_key = {name_key(exercise.name): exercise for exercise in yours}
    by_guide = {}
    for exercise in yours:
        guide = library.find(exercise.name)
        if guide:
            by_guide.setdefault(guide.slug, exercise)
    out = []
    for there, count in Counter(row.exercise for row in rows).most_common():
        guide = match(there)
        own = by_key.get(name_key(there)) or (by_guide.get(guide.slug) if guide else None)
        inside = _BRACKETS.match(there)
        kind = KINDS.get(_heading(inside.group(2)), "") if inside else ""
        if own:
            here, equipment = own.name, own.equipment
        elif guide:
            here, equipment = guide.name, guide.log_equipment
        else:
            here, equipment = there[:MAX_NAME_LENGTH].strip(), kind if kind in ("barbell", "dumbbell") else "other"
        added = bool(inside and _heading(inside.group(2)) == "weighted")
        own_weight = added or bool(guide and guide.equipment in ("bodyweight", "gear"))
        out.append(Move(there, here, equipment, own_weight, count, added))
    return out


def plan(found: Found, yours: Sequence[db.Exercise], bodyweight: Optional[float]) -> Tuple[List[list], Dict[str, int]]:
    """The sets to save, as [exercise, equipment, day, weight, reps, warm-up, drop, superset], and what's left out."""
    moved = {move.there: move for move in moves(found.rows, yours)}
    skipped = Counter(found.skipped)
    ready: List[list] = []
    for row in found.rows:
        move = moved[row.exercise]
        weight = row.weight
        if move.bodyweight and (weight is None or move.added):
            weight = (
                (weight or 0) + bodyweight if bodyweight else None
            )  # what you lift is yourself, as when you log one
        if weight is None:
            skipped[NEEDS_WEIGHT] += 1
            continue
        ready.append(
            [move.here, move.equipment, row.day.isoformat(), weight, row.reps, row.warmup, row.drop, row.superset]
        )
    return ready, dict(skipped)


def _mine_already(conn, user_id: int) -> Counter:
    return Counter(db.own_sets(conn, user_id))


def without_repeats(ready: Sequence[list], already: Counter) -> List[list]:
    left, fresh = Counter(already), []
    for each in ready:
        key = (name_key(each[0]), each[2], each[3], each[4])
        if left[key] > 0:
            left[key] -= 1
        else:
            fresh.append(each)
    return fresh


def _page(problem: str = ""):
    return render_template("import.html", page="import", problem=problem, preview=None), 400 if problem else 200


@bp.route("/import", methods=["GET", "POST"])
def start():
    if request.method == "GET":
        return _page()
    file = request.files.get("file")
    data = file.read(MOST_BYTES + 1) if file else b""
    if not data:
        return _page("Choose the file you exported.")
    conn = get_db()
    pounds = request.form.get("unit") == "lb"
    try:
        found = read(data, pounds, today())
    except ImportProblem as problem:
        return _page(str(problem))
    yours = db.list_exercises(conn, g.user.id)
    ready, skipped = plan(found, yours, g.user.bodyweight)
    already = _mine_already(conn, g.user.id)
    fresh = without_repeats(ready, already)
    if fresh and len(fresh) + sum(already.values()) > MOST_IN_ALL:
        return _page(f"That would take you past {MOST_IN_ALL:,} sets, which is the most an account can import.")
    if fresh:
        db.keep_import(conn, g.user.id, json.dumps(fresh), time.time())
    names = Counter(each[0] for each in fresh)
    return render_template(
        "import.html",
        page="import",
        problem="",
        preview={
            "sets": len(fresh),
            "workouts": len({each[2] for each in fresh}),
            "repeats": len(ready) - len(fresh),
            "skipped": skipped,
            "needs_bodyweight": NEEDS_WEIGHT in skipped and not g.user.bodyweight,
            "first": date.fromisoformat(min(each[2] for each in fresh)) if fresh else None,
            "last": date.fromisoformat(max(each[2] for each in fresh)) if fresh else None,
            "unit": ("lb" if pounds else "kg") if found.needs_unit else "",
            "moves": [
                {"there": move.there, "here": move.here, "changed": move.there != move.here}
                for move in moves(found.rows, yours)
                if names[move.here]
            ],
            "heaviest": max(fresh, key=lambda each: each[3]) if fresh else None,
        },
    )


@bp.post("/import/save")
def save():
    conn = get_db()
    kept = db.take_import(conn, g.user.id, time.time() - KEEP_FOR)
    if kept is None:
        flash("That took too long, so choose the file again.", "error")
        return redirect(url_for("importer.start"), code=303)
    from .views import badge_collection  # here, as views uses most of the app

    earned = badge_collection(conn).earned_ids
    already = _mine_already(conn, g.user.id)
    rows: List[List[Any]] = without_repeats(json.loads(kept), already)[: max(0, MOST_IN_ALL - sum(already.values()))]
    db.remove_sample_data(conn, g.user.id)
    db.import_sets(conn, g.user.id, rows)
    days = len({row[2] for row in rows})
    flash(f"Imported {len(rows):,} sets from {days:,} {'workout' if days == 1 else 'workouts'}.", "success")
    fresh = badges.newly_earned(earned, badge_collection(conn))
    if fresh:
        flash(badges.unlocked_message(fresh), "badge")
    return redirect(url_for("main.dashboard"), code=303)
