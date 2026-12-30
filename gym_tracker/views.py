"""The workout pages: home, logging, exercise history, photos, badges, sample workouts and CSV export.

Every page here needs an account, and only ever shows the logged-in person's lifts.
"""

from __future__ import annotations

import csv
import io
import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from statistics import median
from typing import Dict, List, Mapping, Optional, Tuple
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    Response,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from . import badges, cardio, db, feed, friends, notices, nutrition, pwa, standards, streaks
from . import exercise_library as library
from .accounts import require_login, safe_next
from .analytics import Advice, ExerciseStats, SetRecord, estimated_1rm, summarize, weekly_streak
from .context import get_db, today
from .delivery import only_once
from .formatting import date_long, estimate, relative_day, weight
from .forms import (
    EQUIPMENT,
    MAX_DROPS,
    MAX_NAME_LENGTH,
    MAX_REPS,
    MAX_SETS,
    MAX_WEIGHT,
    FormErrors,
    SetEdit,
    name_key,
    parse_entry,
    parse_equipment,
    parse_partner,
    parse_workout,
)
from .library import picker_data
from .lifts import Lift, load_lifts
from .muscles import areas_worked, muscle_week, workout_title
from .sample_data import EQUIPMENT as SAMPLE_EQUIPMENT
from .sample_data import sample_rows

bp = Blueprint("main", __name__)
bp.before_request(require_login)

EPOCH_ORDINAL = date(1970, 1, 1).toordinal()
RECENT_WORKOUTS = 3
HOME_LIFTS = 4
VOLUME_WEEKS = 8  # bars in the weekly volume chart
QUICK_PICKS = 8
NEXT_UP_WINDOW = 56  # days of training that show how often you do each lift
ROUTINE_DAYS = 21  # a lift you've done this recently is part of your routine
PROGRESS_WINDOW = 91  # "in the last 3 months" on the progress page
PROGRESS_RECORDS = 8
PHOTO_DAYS = 60  # how far back you can pick a workout for a photo
FORM_FIELDS = ("exercise", "session_date", "weight", "reps", "sets", "equipment", "equipment_touched", "rest", "warmup")
PARTNER_FIELDS = ("partner_exercise", "partner_weight", "partner_reps")
# What to put in the weight box for each kind of equipment.
WEIGHT_HINTS = {
    "barbell": "The total, including the 20 kg bar.",
    "dumbbell": "The weight of one dumbbell.",
    "other": "For a bodyweight move, enter your bodyweight.",
}
# How equipment reads in the middle of a sentence.
EQUIPMENT_WORDS = {"barbell": "a barbell", "dumbbell": "dumbbells", "other": "other equipment"}
CSV_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class Workout:
    day: date
    exercises: Tuple[db.Exercise, ...]  # in the order they were done
    set_count: int
    heaviest: float  # the heaviest weight lifted that day
    records: int
    title: str  # like "Push day"
    cardio: Tuple[str, ...] = ()  # like "Treadmill 20 min, 3 km"


@dataclass(frozen=True)
class LatestRecord:
    exercise: db.Exercise
    lift: SetRecord


def latest_record(lifts: List[Lift]) -> Optional[LatestRecord]:
    """The newest personal record, or the biggest of them if you set a few that day."""
    records = [(lift, lift.stats.latest_record) for lift in lifts if lift.stats.latest_record is not None]
    if not records:
        return None
    lift, session_ = max(records, key=lambda item: (item[1].day, item[1].best_e1rm))
    return LatestRecord(lift.exercise, session_.best_set)


@dataclass(frozen=True)
class WeekVolume:
    """The weight lifted each week, Monday to Sunday, ending with this week."""

    weeks: Tuple[float, ...]

    @property
    def this_week(self) -> float:
        return self.weeks[-1]

    @property
    def bars(self) -> List[int]:
        """Each week as a percentage of the biggest, for a small chart."""
        most = max(self.weeks)
        return [round(week / most * 100) if most else 0 for week in self.weeks]


def week_volume(lifts: List[Lift], day: date, count: int = VOLUME_WEEKS) -> WeekVolume:
    monday = day - timedelta(days=day.weekday())
    weeks = [0.0] * count
    for lift in lifts:
        for session_ in lift.stats.sessions:
            ago = (monday - (session_.day - timedelta(days=session_.day.weekday()))).days // 7
            if 0 <= ago < count:
                weeks[count - 1 - ago] += session_.volume
    return WeekVolume(tuple(weeks))


WHY = {
    "add_weight": "Time to add weight.",
    "add_rep": "Same weight, one more rep.",
    "repeat": "Repeat it and add a rep.",
    "deload": "Go lighter to break the plateau.",
}


@dataclass(frozen=True)
class NextUp:
    """The lift to do next, and what to try on it."""

    lift: Lift

    @property
    def advice(self) -> Advice:
        return self.lift.stats.advice

    @property
    def last(self) -> SetRecord:
        """The best set of the latest workout, which the advice builds on."""
        return self.lift.stats.latest.best_set

    @property
    def change(self) -> str:
        """How the suggestion differs from last time, like "+2.5 kg" or "+1 rep"."""
        advice, last = self.advice, self.last
        if advice.weight > last.weight:
            return f"+{weight(advice.weight - last.weight)} kg"
        if advice.weight < last.weight:
            return f"\u2212{weight(last.weight - advice.weight)} kg"
        extra = advice.reps - last.reps
        if extra > 0:
            return f"+{extra} rep" if extra == 1 else f"+{extra} reps"
        return "Same again"

    @property
    def why(self) -> str:
        return WHY[self.advice.kind]


def usual_gap(sessions, day: date) -> float:
    """How many days you usually leave between workouts of one lift, lately. A week if it's not clear yet."""
    recent = [s.day for s in sessions if (day - s.day).days <= NEXT_UP_WINDOW]
    gaps = [(later - earlier).days for earlier, later in zip(recent, recent[1:])]
    return float(median(gaps)) if gaps else 7.0


def pick_next_up(lifts: List[Lift], day: date) -> Optional[NextUp]:
    """The lift that's most due, going by how often you usually train it.

    Only lifts from your current routine count: ones you've done in the last
    ``ROUTINE_DAYS`` days, but not today. A lift you do twice a week is due again
    after three or four days, one you do weekly after seven. When two are just as
    due, it's the one you did first last time. If you haven't trained lately,
    it's the lift you've done most.
    """
    routine, older = [], []
    for lift in lifts:
        sessions = lift.stats.sessions
        latest = sessions[-1]
        since = (day - latest.day).days
        if since <= 0:
            continue
        first_set = -min(s.id for s in latest.sets)
        if since <= ROUTINE_DAYS:
            routine.append(((since / usual_gap(sessions, day), len(sessions), first_set), lift))
        else:
            older.append(((len(sessions), latest.day.toordinal(), first_set), lift))
    pool = routine or older
    if not pool:
        return None
    return NextUp(max(pool, key=lambda item: item[0])[1])


def food_today(conn: sqlite3.Connection, user_id: int, day: date) -> dict:
    """What the food card on Home needs: today's totals, the targets, and whether the scanner works."""
    entries = db.food_entries(conn, user_id, day)
    return {
        "logged": bool(entries),
        "totals": nutrition.totals(entries),
        "targets": db.food_targets(conn, user_id),
        "scanner": pwa.food_model() is not None,
    }


@dataclass(frozen=True)
class DayLift:
    """One exercise of one workout, for the workout photo."""

    exercise: db.Exercise
    session: object  # analytics.Session
    is_record: bool


def workout_lifts(lifts: List[Lift], day: date) -> List[DayLift]:
    """The exercises done on one day, in the order you did them."""
    found = []
    for lift in lifts:
        for session_, is_record in zip(lift.stats.sessions, lift.stats.records):
            if session_.day == day:
                found.append((min(s.id for s in session_.sets), DayLift(lift.exercise, session_, is_record)))
    return [item for _, item in sorted(found, key=lambda pair: pair[0])]


def workout_minutes(times: List[str]) -> Optional[int]:
    """How long a workout took, from when its first and last sets were logged.

    Only if you logged as you went: under 10 minutes between them means the
    sets were typed in afterwards, and over 4 hours isn't one workout. The last
    set takes a few minutes too, so 5 are added.
    """
    if len(times) < 2:
        return None
    try:
        first, last = (datetime.fromisoformat(times[0]), datetime.fromisoformat(times[-1]))
    except ValueError:
        return None
    span = (last - first).total_seconds() / 60
    if span < 10 or span > 240:
        return None
    return round(span) + 5


def photo_streak(days: List[date], day: date) -> int:
    """Your day streak as it stood at the end of ``day``, or 0 if you weren't on one.

    One workout on its own doesn't count: "1-day streak" on a photo says nothing.
    """
    run = streaks.streak([d for d in days if d <= day], day)
    length = run.days if run.current and run.current.end == day else 0
    return length if length >= 2 else 0


def photo_data(conn: sqlite3.Connection, lifts: List[Lift], days: List[date], day: date) -> dict:
    """One day's workout, as static/js/photo-styles.js draws it on a photo."""
    entries = workout_lifts(lifts, day)

    def lifted(set_) -> str:
        return f"{weight(set_.weight)} kg \u00d7 {set_.reps}"

    names = [entry.exercise.name for entry in entries]
    main, helped = areas_worked(names)
    # The biggest record goes first: it's the one that gets the big letters.
    records = sorted((entry for entry in entries if entry.is_record), key=lambda entry: -entry.session.best_e1rm)
    # The heaviest set says how strong you were. Weight times reps would turn 120 kg for 4 into 480 kg.
    heaviest = max(entries, key=lambda entry: (entry.session.top_set.weight, entry.session.top_set.reps))
    return {
        "day": day.isoformat(),
        "date": date_long(day),
        "title": workout_title([(entry.exercise.name, entry.session.set_count) for entry in entries]),
        "exercises": [
            {"name": entry.exercise.name, "sets": entry.session.set_count, "best": lifted(entry.session.best_set)}
            for entry in entries
        ],
        "sets": sum(entry.session.set_count for entry in entries),
        "top": {"name": heaviest.exercise.name, "best": lifted(heaviest.session.top_set)},
        "records": [{"name": entry.exercise.name, "best": lifted(entry.session.best_set)} for entry in records],
        "streak": photo_streak(days, day),
        "minutes": workout_minutes(db.set_times(conn, g.user.id, day)),
        "areas": {"main": main, "helped": helped},
        "name": g.user.username,
    }


def recent_workouts(
    lifts: List[Lift],
    sessions: List[db.CardioSession] = (),
    limit: int = RECENT_WORKOUTS,
    before: Optional[date] = None,
) -> List[Workout]:
    """The latest workouts, newest first, or the ones before a day."""
    workouts = []
    ran = {}
    for item in reversed(sessions):
        if item.kind in cardio.BY_KEY:
            line = f"{cardio.BY_KEY[item.kind].name} {cardio.summary(item)}"
            ran.setdefault(item.day, []).append(line)
    lifted = {session_.day for lift in lifts for session_ in lift.stats.sessions}
    days = [day for day in lifted | set(ran) if before is None or day < before]
    for day in sorted(days, reverse=True)[:limit]:
        entries = workout_lifts(lifts, day)
        workouts.append(
            Workout(
                day=day,
                exercises=tuple(entry.exercise for entry in entries),
                set_count=sum(entry.session.set_count for entry in entries),
                heaviest=max((entry.session.top_set.weight for entry in entries), default=0.0),
                records=sum(entry.is_record for entry in entries),
                title=workout_title([(entry.exercise.name, entry.session.set_count) for entry in entries])
                if entries
                else "Cardio",
                cardio=tuple(ran.get(day, ())),
            )
        )
    return workouts


@bp.get("/")
def dashboard():
    conn = get_db()
    lifts = load_lifts(conn, g.user.id)
    week_plan = db.plan_week(conn, g.user.id)
    todays = week_plan.get(today().weekday())
    plan_done = 0
    if todays and not todays.rest:
        logged = {name_key(item.name) for item, _ in db.sets_on(conn, g.user.id, today())}
        cardio_done = {item.kind for item in db.cardio_sessions(conn, g.user.id) if item.day == today()}
        plan_done = sum(name_key(name) in logged for name in todays.exercises)
        plan_done += sum(kind.key in cardio_done for kind in todays.cardio_kinds)
    if not lifts:
        return render_template(
            "dashboard.html",
            page="dashboard",
            lifts=[],
            plan_today=todays,
            plan_done=plan_done,
            has_plan=bool(week_plan),
            cardio_count=len(db.cardio_sessions(conn, g.user.id)),
        )
    lift_days = db.workout_days(conn, g.user.id)
    days = db.active_days(conn, g.user.id)
    # The lifts you train most, as those are the ones you'll look for.
    favourites = sorted(lifts, key=lambda lift: (-len(lift.stats.sessions), -lift.stats.latest.day.toordinal()))
    return render_template(
        "dashboard.html",
        page="dashboard",
        lifts=favourites[:HOME_LIFTS],
        lift_count=len(lifts),
        record=latest_record(lifts),
        next_up=pick_next_up(lifts, today()),
        food=food_today(conn, g.user.id, today()),
        photo=photo_data(conn, lifts, days, lift_days[-1]),
        photo_day=lift_days[-1],
        workouts=recent_workouts(lifts, db.cardio_sessions(conn, g.user.id)),
        plan_today=todays,
        plan_done=plan_done,
        has_plan=bool(week_plan),
        volume=week_volume(lifts, today()),
        muscles=muscle_week(lifts, today()),
        awards=badges.evaluate(lifts, g.user.bodyweight, today(), db.cardio_days(conn, g.user.id)),
        usual=standards.compare(g.user, lifts, today()),
        friends=friends.friends_board(conn, g.user.id, today(), lifts=lifts),
        streak=day_streak(conn),
        week=streaks.this_week(days, today()),
    )


def progress_gain(stats: ExerciseStats, day: date) -> Tuple[float, Optional[date]]:
    """How much your best estimated max has gone up lately.

    Compared with your best as it stood ``PROGRESS_WINDOW`` days ago. For a lift
    you started more recently, it's since your first workout, whose date comes
    back too.
    """
    since = day - timedelta(days=PROGRESS_WINDOW)
    before = [s.best_e1rm for s in stats.sessions if s.day <= since]
    if before:
        return stats.best_e1rm - max(before), None
    return stats.best_e1rm - stats.first.best_e1rm, stats.first.day


@bp.get("/progress")
def progress():
    """One lift's progress chart, every lift's best, and the next badges to earn."""
    conn = get_db()
    lifts = load_lifts(conn, g.user.id)
    if not lifts:
        return render_template("progress.html", page="progress", lifts=[])
    # Most-trained first: they're the lifts you're likeliest to want to check.
    ordered = sorted(lifts, key=lambda lift: (-len(lift.stats.sessions), -lift.stats.latest.day.toordinal()))
    chosen = next((lift for lift in ordered if lift.exercise.id == request.args.get("lift", type=int)), ordered[0])
    gain, started = progress_gain(chosen.stats, today())
    records = sorted(lifts, key=lambda lift: (lift.stats.best_session.day, lift.stats.best_e1rm), reverse=True)
    return render_template(
        "progress.html",
        page="progress",
        lifts=ordered,
        chosen=chosen,
        stats=chosen.stats,
        chart=chart_data(chosen.stats, False),
        gain=gain,
        started=started,
        records=records[:PROGRESS_RECORDS],
        awards=badges.evaluate(lifts, g.user.bodyweight, today(), db.cardio_days(conn, g.user.id)),
    )


def day_streak(conn: sqlite3.Connection) -> streaks.Streak:
    return streaks.streak(db.active_days(conn, g.user.id), today())


@bp.get("/streak")
def streak():
    conn = get_db()
    days = db.active_days(conn, g.user.id)
    current = streaks.streak(days, today())
    grid = streaks.calendar(days, today())
    milestones = [status for status in badge_collection(conn).statuses if status.badge.kind == "day_streak"]
    return render_template(
        "streak.html",
        page="streak",
        streak=current,
        calendar=grid,
        trained_count=sum(cell.kind == "trained" for week in grid for cell in week),
        streak_milestones=streaks.MILESTONES,
        milestones=milestones,
        weekly=weekly_streak(days, today()),
        workouts=len(days),
        rest_days=streaks.REST_DAYS,
    )


def badge_collection(conn: sqlite3.Connection) -> badges.Collection:
    return badges.evaluate(load_lifts(conn, g.user.id), g.user.bodyweight, today(), db.cardio_days(conn, g.user.id))


def celebrate_badges(before: frozenset, after: badges.Collection) -> None:
    """Announce badges that ``after`` has and ``before`` didn't, and mark them new on the badges page."""
    fresh = badges.newly_earned(before, after)
    if fresh:
        flash(badges.unlocked_message(fresh), "badge")
        session["new_badges"] = [status.badge.id for status in fresh]


def photo_of_workout(asked: str) -> Optional[Tuple[dict, List[date]]]:
    """What goes on a photo of one day's workout, and the days to choose from, newest first.

    The latest workout if there wasn't one on the day asked for. None before the first workout.
    """
    conn = get_db()
    days = db.workout_days(conn, g.user.id)
    if not days:
        return None
    try:
        day = date.fromisoformat(asked)
    except ValueError:
        day = days[-1]
    if day not in days:
        day = days[-1]
    photo = photo_data(conn, load_lifts(conn, g.user.id), db.active_days(conn, g.user.id), day)
    return photo, list(reversed(days))[:PHOTO_DAYS]


@bp.get("/photo")
def workout_photo():
    """Put a workout's stats on a photo to share. The photo itself never leaves the browser."""
    found = photo_of_workout(request.args.get("day", ""))
    if found is None:
        return render_template("workout_photo.html", page="photo", day=None, days=[])
    photo, days = found
    day = date.fromisoformat(photo["day"])
    return render_template(
        "workout_photo.html", page="photo", day=day, days=days, photo=photo, minutes=photo["minutes"]
    )


@bp.get("/badges", endpoint="badges")
def show_badges():
    collection = badge_collection(get_db())
    fresh = session.pop("new_badges", None) or []
    return render_template(
        "badges.html",
        page="badges",
        collection=collection,
        groups=badges.GROUPS,
        tier_names=badges.TIER_NAMES,
        next_up=collection.next_up(),
        fresh=set(fresh) if isinstance(fresh, list) else set(),
        has_bodyweight=g.user.bodyweight is not None,
    )


_HTML_NUMBER = re.compile(r"^-?[0-9]+(\.[0-9]+)?$")


def _input_values(form: Dict[str, str]) -> Dict[str, str]:
    """Values safe to put back into the date and number inputs.

    Browsers only accept real dates and plain numbers in those fields, so
    anything else is cleared; the error message says what was wrong.
    """
    values = dict(form)
    try:
        values["session_date"] = date.fromisoformat(form.get("session_date", "")).isoformat()
    except ValueError:
        values["session_date"] = ""
    for name in ("weight", "reps", "sets"):
        text = form.get(name, "").strip().replace(",", ".")
        values[name] = text if _HTML_NUMBER.match(text) else ""
    return values


def library_suggestions(known: List[dict]) -> List[str]:
    """Exercise library names to suggest, leaving out ones you already log under some name."""
    yours = {library.find(item["name"]) for item in known}
    return [guide.name for guide in library.GUIDES if guide not in yours]


@lru_cache(maxsize=1)
def library_equipment() -> Dict[str, str]:
    """What the exercise library's exercises log as, for the log form's script: each kind's names, with | between."""
    names: Dict[str, List[str]] = {kind: [] for kind in EQUIPMENT}
    for guide in library.GUIDES:
        names[guide.log_equipment].extend(library.name_key(name) for name in guide.names)
    return {kind: "|".join(each) for kind, each in names.items()}


def render_log(conn: sqlite3.Connection, form: Dict[str, str], errors: Dict[str, str], status: int = 200):
    form = _input_values(form)
    lifts = load_lifts(conn, g.user.id)
    known = [
        {
            "key": name_key(lift.exercise.name),
            "name": lift.exercise.name,
            "equipment": lift.exercise.equipment,
            # Full precision, so the "new record" preview agrees exactly with the server.
            "best": lift.stats.best_e1rm,
            "weight": lift.stats.latest.best_set.weight,
            "reps": lift.stats.latest.best_set.reps,
            "when": relative_day(lift.stats.latest.day, today()),
            "bestWeight": lift.stats.best_session.best_set.weight,
            "bestReps": lift.stats.best_session.best_set.reps,
        }
        for lift in lifts
    ]
    facts = next((item for item in known if item["key"] == name_key(form.get("exercise", ""))), None)

    # Show the equipment you chose, else what a known exercise uses, else what the
    # exercise library says, else a barbell.
    equipment = form.get("equipment") if form.get("equipment") in EQUIPMENT else None
    if equipment is None:
        match = next((item for item in known if item["key"] == name_key(form.get("exercise", ""))), None)
        guide = library.find(form.get("exercise", ""))
        equipment = match["equipment"] if match else guide.log_equipment if guide else "barbell"
    form["equipment"] = equipment
    form["equipment_touched"] = "1" if form.get("equipment_touched") == "1" else "0"

    preview = None
    try:
        typed = float(form.get("weight", "").replace(",", "."))
    except ValueError:
        typed = 0.0
    if 0 < typed <= MAX_WEIGHT:
        preview = typed

    body = render_template(
        "log.html",
        page="log",
        form=form,
        errors=errors,
        known=known,
        facts=facts,
        library_names=library_suggestions(known),
        picker=picker_data([item["name"] for item in known], with_cardio=True),
        library_equipment=library_equipment(),
        quick_picks=lifts[:QUICK_PICKS],
        preview=preview,
        weight_hints=WEIGHT_HINTS,
        limits={
            "weight": MAX_WEIGHT,
            "reps": MAX_REPS,
            "sets": MAX_SETS,
            "drops": MAX_DROPS,
            "name": MAX_NAME_LENGTH,
        },
        drops=drop_rows(),
        partner=partner_row(),
    )
    return body, status


def celebrate(conn: sqlite3.Connection, earned_before: frozenset, streak_before: streaks.Streak) -> None:
    """Say so if what was just logged grew the streak or unlocked a badge."""
    cheer = streaks.celebration(streak_before, day_streak(conn))
    if cheer:
        flash(cheer, "streak")
    celebrate_badges(earned_before, badge_collection(conn))


def save_sets(conn: sqlite3.Connection, entry, partner=None) -> db.AddResult:
    """Log some sets, and the other half of a superset, with a message about them and anything they earned."""
    earned_before, streak_before = badge_collection(conn).earned_ids, day_streak(conn)
    result = db.add_sets(conn, g.user.id, entry)
    other = db.add_sets(conn, g.user.id, partner) if partner else None
    if other:
        db.link_superset(conn, [result, other])
    if result.is_record:
        message = f"New record on {result.exercise.name}: estimated max {estimate(result.e1rm)} kg."
    else:
        noun = ("warm-up " if entry.warmup else "") + ("set" if result.count == 1 else "sets")
        message = f"Logged {result.count} {noun} of {result.exercise.name}."
    if entry.drops:
        message += " Drop set logged too." if len(entry.drops) == 1 else f" {len(entry.drops)} drops logged too."
    if other:
        message += f" Superset with {other.exercise.name}."
        if other.is_record:
            message += f" That's a new record too: estimated max {estimate(other.e1rm)} kg."
    if result.equipment_changed:
        message += f" It's now done with {EQUIPMENT_WORDS[result.exercise.equipment]}."
    records = [each for each in (result, other) if each and each.is_record]
    flash(message, "record" if records else "success")
    for each in records:
        notices.tell_friends(conn, each, entry.day)
    if entry.day == today():
        for each in records:
            feed.offer_record(each.exercise.id)
    celebrate(conn, earned_before, streak_before)
    return result


def sent_drops() -> List[Tuple[str, str]]:
    """The weight and reps typed for each drop, in order."""
    pairs = zip(request.form.getlist("drop_weight"), request.form.getlist("drop_reps"))
    return [(weight_.strip(), reps.strip()) for weight_, reps in pairs][:MAX_DROPS]


def drop_rows() -> List[Dict[str, str]]:
    """What to put back in the drop boxes when a form comes back with a mistake in it."""
    rows = []
    for weight_, reps in sent_drops():
        number = weight_.replace(",", ".")
        rows.append(
            {"weight": number if _HTML_NUMBER.match(number) else "", "reps": reps if _HTML_NUMBER.match(reps) else ""}
        )
    return rows


def partner_row() -> Dict[str, str]:
    """What to put back in the superset boxes when the form comes back with a mistake in it."""
    row = {name[len("partner_") :]: request.form.get(name, "").strip()[:120] for name in PARTNER_FIELDS}
    for name in ("weight", "reps"):
        number = row[name].replace(",", ".")
        row[name] = number if _HTML_NUMBER.match(number) else ""
    return row


@bp.route("/log", methods=["GET", "POST"])
def log_set():
    conn = get_db()
    if request.method == "POST":
        form = {name: request.form.get(name, "").strip() for name in FORM_FIELDS}
        try:
            entry = parse_entry(form, today(), sent_drops())
            partner = parse_partner(request.form, entry)
        except FormErrors as exc:
            return render_log(conn, form, exc.errors)

        result = save_sets(conn, entry, partner)
        session["just_logged"] = result.exercise.id
        return redirect(url_for("main.exercise", exercise_id=result.exercise.id), code=303)

    form = {
        "equipment": request.args.get("equipment", ""),
        "exercise": request.args.get("exercise", "")[: MAX_NAME_LENGTH * 2],
        "session_date": request.args.get("day", "")[:10] or today().isoformat(),
        "weight": request.args.get("weight", "")[:12],
        "reps": request.args.get("reps", "")[:4],
        "sets": request.args.get("sets", "1")[:3],
    }
    return render_log(conn, form, {})


def chart_data(stats: ExerciseStats, just_logged: bool) -> dict:
    """The numbers the progress chart needs, one point per session."""
    points = []
    for session_, is_record in zip(stats.sessions, stats.records):
        best, top = session_.best_set, session_.top_set
        points.append(
            {
                "day": session_.day.toordinal() - EPOCH_ORDINAL,
                "date": date_long(session_.day),
                "e1rm": round(best.e1rm, 2),
                "bestWeight": best.weight,
                "bestReps": best.reps,
                "topWeight": top.weight,
                "topReps": top.reps,
                "volume": round(session_.volume, 2),
                "sets": session_.set_count,
                "record": is_record,
            }
        )
    return {"points": points, "justLogged": just_logged}


def coach_words(exercise_: db.Exercise, stats: ExerciseStats) -> Tuple[str, str]:
    """What to do next workout: a headline and a sentence or two."""
    advice, kg = stats.advice, " kg dumbbells" if exercise_.equipment == "dumbbell" else " kg"
    lifted = f"{weight(advice.weight)}{kg}"
    if advice.kind == "repeat":
        return "Repeat it and add a rep", (
            f"This was your first {exercise_.name} workout. Next time, try {lifted} for {advice.reps} reps. "
            f"If it felt easy, go up {weight(advice.increment)} kg instead."
        )
    if advice.kind == "add_weight":
        how = "set a new record" if stats.status == "record" else "matched your best"
        return "Time to add weight", f"You {how} last workout. Try {lifted} for {advice.reps} reps next time."
    if advice.kind == "add_rep":
        return "Same weight, one more rep", (
            f"Stay at {lifted} and aim for {advice.reps} reps. "
            "Beat your best estimated max and the next step is more weight."
        )
    return "Lighten the load to break the plateau", (
        "Your estimated max hasn't gone up by at least 1% in the last 3 workouts. "
        f"Drop to {lifted} for {advice.reps} reps, then build back up over the next few workouts."
    )


@bp.get("/exercises/<int:exercise_id>")
def exercise(exercise_id: int):
    conn = get_db()
    found = db.get_exercise(conn, g.user.id, exercise_id)
    stats = summarize(db.sets_for_exercise(conn, g.user.id, exercise_id), found.equipment) if found else None
    if found is None or stats is None:
        abort(404)

    just_logged = session.pop("just_logged", None) == exercise_id
    if just_logged:
        only_once()  # the chart celebrates and the page offers a photo, just this time
    # What people like you usually lift, on a barbell squat, bench press or deadlift.
    family = badges.lift_family(found.name, found.equipment)
    usual = standards.compare(g.user, [Lift(found, stats)], today()) if family in standards.LIFTS else None
    record_set_ids = {s.best_set.id for s, is_record in zip(stats.sessions, stats.records) if is_record}
    history = list(zip(reversed(stats.sessions), reversed(stats.records)))
    return render_template(
        "exercise.html",
        page="exercise",
        just_logged=just_logged,
        exercise=found,
        stats=stats,
        coach=coach_words(found, stats),
        history=history,
        partners=db.superset_partners(conn, g.user.id, exercise_id),
        record_set_ids=record_set_ids,
        chart=chart_data(stats, just_logged),
        guide=library.find(found.name),
        muscle_names=library.MUSCLE_NAMES,
        usual_row=usual.lift(family) if usual else None,
        usual_time=usual.time if usual else None,
        usual_missing=usual.missing if usual and not usual.under_age else [],
    )


@bp.post("/exercises/<int:exercise_id>/equipment")
def change_equipment(exercise_id: int):
    conn = get_db()
    found = db.get_exercise(conn, g.user.id, exercise_id)
    if found is None:
        abort(404)
    problems: Dict[str, str] = {}
    equipment = parse_equipment(request.form.get("equipment"), problems)
    if equipment is None:
        flash("Choose barbell, dumbbells or other.", "error")
    elif equipment == found.equipment:
        flash(f"{found.name} is already done with {EQUIPMENT_WORDS[equipment]}.", "success")
    else:
        db.set_equipment(conn, g.user.id, exercise_id, equipment)
        flash(f"{found.name} is now done with {EQUIPMENT_WORDS[equipment]}.", "success")
    return redirect(url_for("main.exercise", exercise_id=exercise_id), code=303)


@bp.post("/sets/<int:set_id>/delete")
def delete_set(set_id: int):
    outcome = db.delete_set(get_db(), g.user.id, set_id)
    if outcome is None:
        flash("That set had already been deleted.", "error")
        return redirect(url_for("main.dashboard"), code=303)
    exercise_, has_sets_left = outcome
    if has_sets_left:
        flash("Set deleted.", "success")
        return redirect(url_for("main.exercise", exercise_id=exercise_.id), code=303)
    flash(f"Set deleted. That was the last set of {exercise_.name}, so it's no longer listed.", "success")
    return redirect(url_for("main.dashboard"), code=303)


def render_edit(day: date, found, form: Dict[str, str], errors: Dict[str, str]):
    names = [lift.exercise.name for lift in load_lifts(get_db(), g.user.id)]
    body = render_template(
        "edit_workout.html",
        page="edit",
        day=day,
        found=found,
        form=form,
        errors=errors,
        names=names,
        picker=picker_data(names),
        limits={"weight": MAX_WEIGHT, "reps": MAX_REPS, "name": MAX_NAME_LENGTH},
    )
    return body, 200


def apply_edits(conn: sqlite3.Connection, when: date, found, form: Mapping[str, object]) -> Tuple[int, date]:
    """Change a workout to what a form says. Returns how many sets changed and the day it's on now."""
    logged = {exercise_.id: [(item.id, item.weight, item.reps) for item in sets] for exercise_, sets in found}
    new_day, names, changes = parse_workout(form, logged, today())
    equipment = {}
    for exercise_, _ in found:
        guide = library.find(names.get(exercise_.id, ""))
        equipment[exercise_.id] = guide.log_equipment if guide else exercise_.equipment
    edits = [
        SetEdit(set_id, names[exercise_id], equipment[exercise_id], new_day, new_weight, reps, delete, drop, warmup)
        for exercise_id, set_id, new_weight, reps, delete, drop, warmup in changes
    ]
    return db.edit_workout(conn, g.user.id, when, edits), new_day


@bp.route("/workouts/<day>/edit", methods=["GET", "POST"])
def edit_workout(day: str):
    """Fix a workout: its date, its exercises, and each set's weight and reps."""
    try:
        when = date.fromisoformat(day)
    except ValueError:
        abort(404)
    conn = get_db()
    found = db.sets_on(conn, g.user.id, when)
    if not found:
        abort(404)
    if request.method == "GET":
        return render_edit(when, found, {}, {})

    earned_before = badge_collection(conn).earned_ids
    try:
        changed, new_day = apply_edits(conn, when, found, request.form)
    except FormErrors as exc:
        form = {name: value.strip()[:120] for name, value in request.form.items()}
        for name, value in form.items():
            if name.startswith(("weight-", "reps-")):
                number = value.replace(",", ".")
                form[name] = number if _HTML_NUMBER.match(number) else ""
        return render_edit(when, found, form, exc.errors)

    if not changed:
        flash("Nothing changed.", "success")
    elif not db.sets_on(conn, g.user.id, new_day):
        flash("Workout deleted.", "success")
    else:
        flash("Workout updated.", "success")
        celebrate_badges(earned_before, badge_collection(conn))
    back = safe_next(request.form.get("back"))
    if back and urlsplit(back).path.startswith("/exercises/"):
        exercise_id = back.rsplit("/", 1)[-1]
        if not (exercise_id.isdigit() and db.get_exercise(conn, g.user.id, int(exercise_id[:9]))):
            back = None  # that exercise went when its last set did
    return redirect(back or url_for("main.dashboard"), code=303)


@bp.post("/sample")
def add_sample():
    conn = get_db()
    if db.has_data(conn, g.user.id):
        flash("Sample workouts can only be added when you haven't logged anything yet.", "error")
    else:
        db.bulk_insert(conn, g.user.id, sample_rows(today()), sample=True, equipment=SAMPLE_EQUIPMENT)
        flash("Sample workouts added. Remove them any time from the banner at the top.", "success")
    return redirect(url_for("main.dashboard"), code=303)


@bp.post("/sample/remove")
def remove_sample():
    removed = db.remove_sample_data(get_db(), g.user.id)
    if removed:
        flash("Sample workouts removed.", "success")
    else:
        flash("There were no sample workouts to remove.", "error")
    return redirect(url_for("main.dashboard"), code=303)


def _csv_text(value: str) -> str:
    """Stop spreadsheet apps treating a name like "=SUM(A1)" as a formula."""
    return "'" + value if value.startswith(CSV_FORMULA_STARTS) else value


def _csv_number(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


@bp.get("/export.csv")
def export_csv():
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "date",
            "exercise",
            "equipment",
            "weight_kg",
            "reps",
            "estimated_max_kg",
            "drop_set",
            "rest_seconds",
            "warmup",
            "superset",
        ]
    )
    for name, equipment, day, weight_kg, reps, drop, rest, warmup, superset in db.export_rows(get_db(), g.user.id):
        writer.writerow(
            [
                day.isoformat(),
                _csv_text(name),
                equipment,
                _csv_number(weight_kg),
                reps,
                f"{estimated_1rm(weight_kg, reps):.1f}",
                "yes" if drop else "",
                rest or "",
                "yes" if warmup else "",
                superset or "",
            ]
        )
    # Usernames are letters, numbers, dots, dashes and underscores, so they're safe in a filename.
    filename = f"spot-me-bro-{g.user.username}-{today().isoformat()}.csv"
    # The byte-order mark helps Excel read accented names correctly.
    return Response(
        "﻿" + buffer.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
