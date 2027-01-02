"""Doing a workout: one exercise at a time, whether it's in your plan or not, today or on an earlier day."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Dict, List, Optional, Sequence, Tuple

from flask import abort, flash, g, get_flashed_messages, jsonify, redirect, render_template, request, url_for

from . import cardio, coach, db, injuries, supersets, swaps, warmups, week
from . import exercise_library as library
from . import plan as planning
from .context import get_db, today
from .formatting import date_long, plain_number, plate_caption
from .forms import (
    EQUIPMENT,
    MAX_DROPS,
    MAX_NAME_LENGTH,
    MAX_REPS,
    MAX_SETS,
    MAX_WEIGHT,
    FormErrors,
    name_key,
    parse_entry,
    parse_partner,
)
from .library import picker_data
from .lifts import load_lifts
from .training import bp
from .views import drop_rows, partner_row, save_sets, sent_drops

USUAL_SETS = 3
FINISHED = "workout:finished"  # kept with what was skipped, once they say they're done for the day
QUICK_PICKS = 8
FIELDS = ("exercise", "weight", "reps", "sets", "rest", "warmup", "equipment")
LIMITS = {"weight": MAX_WEIGHT, "reps": MAX_REPS, "sets": MAX_SETS, "drops": MAX_DROPS, "name": MAX_NAME_LENGTH}


def day_cards(names: Sequence[str], on: Optional[date] = None, pairs: Sequence[supersets.Pair] = ()) -> List[dict]:
    """What to lift for each exercise, going by last time, and what's done already that day.

    Both halves of a superset get the same number of sets, as they're done together.
    """
    conn, on = get_db(), on or today()
    lifts = {name_key(lift.exercise.name): lift for lift in load_lifts(conn, g.user.id)}
    logged = {name_key(exercise.name): sets for exercise, sets in db.sets_on(conn, g.user.id, on)}
    skipped = db.skipped(conn, g.user.id, on)
    sore = db.personal(conn, g.user.id).sore
    notes = db.exercise_notes(conn, g.user.id)
    wanted, _ = db.workout_changes(conn, g.user.id, on)
    slugs = [guide.slug for guide in map(library.find, names) if guide]
    cards = []
    for name in names:
        key = name_key(name)
        lift, guide = lifts.get(key), library.find(name)
        card: Dict[str, object] = {
            "name": name,
            "picture": guide.thumbnail if guide else None,
            "guide": guide.slug if guide else None,
            "pictures": [guide.picture(which) for which in guide.pictures] if guide else [],  # start, then finish
            "dark": bool(guide and guide.open_pictures),  # what they're drawn on
            "done": logged.get(key, []),
            "skipped": key in skipped and key not in logged,
            "equipment": lift.exercise.equipment if lift else guide.log_equipment if guide else "barbell",
            "new": not lift and not guide,  # their own exercise, so we have to ask what it's done with
            "weight": "",
            "reps": "",
            "aim": USUAL_SETS,  # how many to do in all: as many as last time
            "last": None,
            "url": url_for("main.exercise", exercise_id=lift.exercise.id) if lift else None,
            "note": notes.get(key, ""),
            "race": None,  # last time's best set, to beat
            "sore": injuries.named(injuries.strains(guide, sore)),
        }
        if guide and card["sore"]:
            other = injuries.instead(guide, sore, slugs)
            card["instead"] = other.name if other else None
        if guide and guide.equipment == "bodyweight" and g.user.bodyweight:
            card["weight"] = plain_number(g.user.bodyweight)  # what you lift is yourself
        earlier = [session for session in lift.stats.sessions if session.day < on] if lift else []
        if earlier:
            best = earlier[-1].best_set
            card.update(aim=earlier[-1].set_count, last=best)
            if lift.stats.advice.kind != "deload":  # when going lighter is the plan, there's nothing to beat
                card["race"] = {"weight": plain_number(best.weight), "reps": best.reps}
        if card["done"]:
            latest = [item for item in card["done"] if not item.drop][-1]  # a warm-up too, as more often follow it
            card.update(weight=plain_number(latest.weight), reps=latest.reps)
        elif lift:
            advice = lift.stats.advice
            card.update(weight=plain_number(advice.weight), reps=advice.reps)
        card["aim"] = wanted.get(key, card["aim"])
        card["sets_done"] = sum(not (item.drop or item.warmup) for item in card["done"])
        cards.append(card)
    by_key = {name_key(card["name"]): card for card in cards}
    for card in cards:
        other = supersets.partner_of(card["name"], pairs)
        card["pair"] = other if other and name_key(other) in by_key else None
    for first, second in pairs:
        both = [by_key[key] for key in map(name_key, (first, second)) if key in by_key]
        for card in both:
            card["aim"] = max(each["aim"] for each in both)
    latest = max((item.id for card in cards for item in card["done"]), default=None)
    for key, card in by_key.items():
        # Any number of sets will do: once they've said they're done with it, it's done.
        card["ended"] = bool(card["done"]) and bool(skipped & {key, FINISHED})
        # Begun, with sets still to do. If they've logged something else since, they've moved on from it.
        last_one = latest in {item.id for item in card["done"]}
        card["under_way"] = 0 < card["sets_done"] < card["aim"] and not card["ended"] and (last_one or card["pair"])
    return cards


def changed(day: Optional[week.PlanDay], on: date) -> Optional[week.PlanDay]:
    """A day of the plan with that date's swaps and order in it. The plan itself stays as it is."""
    day = with_swaps(day, db.workout_changes(get_db(), g.user.id, on)[1])
    return day if day is None or day.rest else replace(day, exercises=tuple(in_order(day.exercises, on)))


def in_order(names: Sequence[str], on: date) -> List[str]:
    """Exercises in the order they've been dragged into that day. Any added since go last."""
    conn = get_db()
    places = db.workout_order(conn, g.user.id, on)
    if not places:
        return list(names)
    planned = {name_key(now): was for was, now in db.workout_changes(conn, g.user.id, on)[1].items()}
    return sorted(names, key=lambda name: places.get(planned.get(name_key(name), name_key(name)), len(places)))


def with_swaps(day: Optional[week.PlanDay], swapped: Dict[str, str]) -> Optional[week.PlanDay]:
    if day is None or day.rest or not swapped:
        return day

    def now(name: str) -> str:
        return swapped.get(name_key(name), name)

    names = tuple({name_key(now(name)): now(name) for name in day.exercises}.values())
    return replace(day, exercises=names, supersets=tuple((now(a), now(b)) for a, b in day.supersets))


def _pairs(day: Optional[week.PlanDay], name: str = "", other: str = "") -> Tuple[supersets.Pair, ...]:
    """The day's supersets, with one they've just put together in front."""
    planned = day.supersets if day else ()
    if not name or not other or name_key(name) == name_key(other):
        return planned
    new = {name_key(name), name_key(other)}
    return ((name, other), *(pair for pair in planned if not new & set(map(name_key, pair))))


def _together(card: dict, cards: List[dict]) -> Optional[Tuple[dict, dict]]:
    """An exercise and the one it's done with, in order, unless one of them is finished or skipped already."""
    both = [each for each in cards if name_key(each["name"]) in (name_key(card["name"]), name_key(card["pair"] or ""))]
    if len(both) != 2 or any(each["skipped"] for each in both):
        return None
    ended = [each["sets_done"] >= each["aim"] for each in both]
    return (both[0], both[1]) if ended[0] == ended[1] else None


def set_words(sets: Sequence) -> str:
    """Sets in a few words, like "3 x 10 at 20 kg". Warm-ups and drops don't count, unless there's nothing else."""
    working = [item for item in sets if not (item.warmup or item.drop)]
    if not working:
        return f"{len(sets)} warm-up {'set' if len(sets) == 1 else 'sets'}"
    weights, reps = {item.weight for item in working}, [item.reps for item in working]
    drop = " + drop" if any(item.drop for item in sets) else ""
    if len(weights) > 1:
        return f"{len(working)} sets, up to {plain_number(max(weights))} kg{drop}"
    amount = f"{len(reps)} × {reps[0]}" if len(set(reps)) == 1 else ", ".join(map(str, reps))
    return f"{amount} at {plain_number(max(weights))} kg{drop}"


def _cardio_cards(day: week.PlanDay, on: date) -> list:
    done = {item.kind: item for item in db.cardio_sessions(get_db(), g.user.id) if item.day == on}
    skipped = db.skipped(get_db(), g.user.id, on)
    return [
        {
            "kind": kind,
            "done": done.get(kind.key),
            "skipped": kind.key not in done and f"cardio:{kind.key}" in skipped,
        }
        for kind in day.cardio_kinds
    ]


def _date(text: str) -> date:
    """The day to log for. Anything that isn't a past date is today."""
    try:
        return min(date.fromisoformat(text), today())
    except ValueError:
        return today()


def _focus(cards: List[dict], asked: str) -> Optional[int]:
    """Which exercise to show: the one asked for, one that's been started, or the next one that hasn't."""
    keys = [name_key(card["name"]) for card in cards]
    if asked and name_key(asked) in keys:
        return keys.index(name_key(asked))
    started = [at for at, card in enumerate(cards) if card["under_way"]]
    waiting = [at for at, card in enumerate(cards) if not (card["done"] or card["skipped"])]
    return (started or waiting or [None])[0]


def _names(day: Optional[week.PlanDay], on: date, asked: str) -> List[str]:
    """The day's exercises, then anything else logged that day, then one they've just picked."""
    names = list(day.exercises) if day else []
    for name in [exercise.name for exercise, _ in db.sets_on(get_db(), g.user.id, on)] + [asked]:
        if name and name_key(name) not in map(name_key, names):
            names.append(name)
    return in_order(names, on)


def _link(day: Optional[week.PlanDay], on: date, usual: Optional[int], **more):
    """This workout's address, leaving out what's as you'd expect."""
    return url_for(
        "training.workout",
        day=day.weekday if day and day.weekday != usual else None,
        on=on.isoformat() if on != today() else None,
        **more,
    )


def render_workout(form: Optional[Dict[str, str]] = None, errors: Optional[Dict[str, str]] = None):
    conn = get_db()
    form, errors = form or {}, errors or {}
    on = _date(form.get("session_date") or request.values.get("on", ""))
    plan, cycle = db.plan_week(conn, g.user.id), db.cycle(conn, g.user.id)
    usual = cycle.on(on)
    day = plan.get(request.values.get("day", usual, type=int))
    planned_rest = bool(plan) and (day is None or day.rest)
    day = None if day is not None and day.rest else changed(day, on)
    asked = (form.get("exercise") or request.values.get("lift", "")).strip()[:MAX_NAME_LENGTH]
    solo = request.values.get("solo") == "1"  # they'd rather do a superset's exercises one after the other
    partner = partner_row()
    together = request.form.get("both") == "1"  # sent from a superset's own screen, not the box for adding one
    other = ("" if solo else partner["exercise"] if together else request.args.get("pair", "")).strip()[
        :MAX_NAME_LENGTH
    ]
    names = _names(day, on, asked)
    if asked and other and name_key(other) not in map(name_key, names):
        names.append(other)
    cards = day_cards(names, on, () if solo else _pairs(day, asked, other))
    runs = _cardio_cards(day, on) if day else []
    at = None if request.args.get("finish") == "1" else _focus(cards, asked)
    # The whole workout before it's started, or to change something. Swiping here from another tab starts nothing.
    overview = request.args.get("list") == "1" and at is not None
    at = None if overview else at
    card = cards[at] if at is not None else None
    both = _together(card, cards) if card else None
    second = None
    if both:
        if other and asked and name_key(both[1]["name"]) == name_key(asked):
            both = both[::-1]  # the one they started with stays on top
        card, second = both
        at = cards.index(card)
        if together:
            second.update(weight=partner["weight"], reps=partner["reps"])
    if card:
        for name in ("weight", "reps"):  # from a link, like what to lift next
            if request.args.get(name) and not card["done"]:
                card[name] = _plain(request.args[name])
        if form:
            card.update(weight=_plain(form["weight"]), reps=_plain(form["reps"]), sets=_plain(form["sets"]) or "1")
            card.update(warmup=form["warmup"], drops=drop_rows())
        if form.get("equipment") in EQUIPMENT:
            card["equipment"] = form["equipment"]
    answers = db.personal(conn, g.user.id)
    first = next((each for each in cards if each["equipment"] in ("barbell", "dumbbell", "other")), None)
    lifts = load_lifts(conn, g.user.id)
    barbell = card and card["weight"] and card["equipment"] == "barbell"
    here = {name_key(each["name"]) for each in cards}
    from . import first_visit

    return render_template(
        "workout.html",
        simple=first_visit.keep_simple(answers.level),
        page="workout" if card else "workout-list",
        day=day,
        on=on,
        cycle=cycle,
        is_today=on == today(),
        cards=cards,
        card=card,
        at=at,
        overview=overview,
        stops=_stops(cards, at, second),
        rows=_rows(card, second) if card else [],
        have=db.sent_keys(conn, g.user.id, on),
        undo=_undo(day, on, cards),
        planned={name_key(name) for name in day.exercises} if day else set(),
        swapped_from=_swapped_from(day, on, usual, card),
        name_key=name_key,
        most_sets=MAX_SETS,
        runs=runs,
        done=sum(bool(each["done"]) for each in [*cards, *runs]),
        total=len(cards) + len(runs),
        trained=_trained(cards),
        skipped=sum(each["skipped"] for each in [*cards, *runs]),
        started=any(each["done"] for each in cards),
        set_count=sum(int(each["sets_done"]) for each in cards),
        planned_rest=planned_rest,
        has_plan=bool(plan),
        others=[other for other in plan.values() if not other.rest and other != day],
        upcoming=upcoming(plan, cycle),
        link=lambda **more: _link(day, on, usual, **more),
        # Only before the first set. Nobody warms up after training.
        warmup=warmups.warmup(day.parts, answers.sore) if day and card and not any(c["done"] for c in cards) else None,
        lighter=warmups.lighter_sets(float(first["weight"] or 0), str(first["equipment"])) if first else [],
        lighter_for=first["name"] if first else None,
        answers=answers,
        advice=coach.how_to_train(g.user.goals) if g.user.goals else "",
        warning=injuries.ADVICE,
        limits=LIMITS,
        errors=errors,
        partner=partner,
        second=second,
        solo=solo,
        to_pair=_to_pair(card, cards) if card and not second else [],
        plates=plate_caption(float(card["weight"])) if card and barbell else "",
        picker=picker_data([lift.exercise.name for lift in lifts], with_cardio=True),
        quick=[lift.exercise.name for lift in lifts if name_key(lift.exercise.name) not in here][:QUICK_PICKS],
    )


def _to_pair(card: dict, cards: List[dict]) -> List[dict]:
    """What's left today that this could be a superset with. The ones best suited to it come first."""
    if card["ended"] or card["sets_done"] >= card["aim"]:
        return []
    side = supersets.side(card["name"])
    left = [each for each in cards if each is not card and not (each["done"] or each["skipped"])]
    suits = [bool(side) and supersets.side(each["name"]) == supersets.OPPOSITE[side] for each in left]
    ordered = sorted(zip(suits, left), key=lambda each: not each[0])
    return [{"name": each["name"], "picture": each["picture"], "suits": fits} for fits, each in ordered]


def _trained(cards: List[dict]) -> Dict[str, int]:
    """The body-map areas today's exercises trained, brighter for the ones they're mainly for."""
    guides = [library.find(str(card["name"])) for card in cards if card["done"]]
    levels = {area: 1 for guide in guides if guide for area in guide.helped_areas}
    return {**levels, **{area: 3 for guide in guides if guide for area in guide.areas}}


def _plain(text: object) -> str:
    """A number that's safe to put in a number box, or nothing."""
    typed = str(text or "").strip().replace(",", ".")
    return typed if typed.replace(".", "", 1).isdigit() else ""


def upcoming(plan: Dict[int, week.PlanDay], cycle: week.Cycle) -> Optional[tuple]:
    """The next day with a workout after today, and when it is."""
    ahead = [(cycle.next_date(day.weekday, today()), day) for day in plan.values() if not day.rest]
    ahead = [each for each in ahead if each[0] > today()]
    return min(ahead, key=lambda each: each[0]) if ahead else None


@bp.route("/today", methods=["GET", "POST"])
def workout():
    """Log a set, then stay on that exercise until there are as many as last time."""
    if request.method == "GET":
        return render_workout()
    conn = get_db()
    form = {name: request.form.get(name, "").strip() for name in FIELDS}
    on = _date(request.values.get("on", ""))
    plan, usual = db.plan_week(conn, g.user.id), db.cycle(conn, g.user.id).on(on)
    day = plan.get(request.form.get("day", usual, type=int))
    day = None if day is not None and day.rest else changed(day, on)
    if form["equipment"] not in EQUIPMENT and form["exercise"]:
        form["equipment"] = str(day_cards([form["exercise"]], on)[0]["equipment"])
    form["sets"] = form["sets"] or "1"
    try:
        entry = parse_entry({**form, "session_date": on.isoformat()}, today(), sent_drops())
        partner = parse_partner(request.form, entry)
    except FormErrors as exc:
        if request.headers.get("X-Queued"):
            return _told(**exc.errors)
        return render_workout({**form, "session_date": on.isoformat()}, exc.errors)
    if not _again(on):
        save_sets(conn, entry, partner)
    if request.headers.get("X-Queued"):
        return _told()
    solo = request.form.get("solo") == "1"
    pairs = () if solo else _pairs(day, entry.exercise, partner.exercise if partner else "")
    cards = day_cards(_names(day, on, ""), on, pairs)
    here = next(card for card in cards if name_key(card["name"]) == name_key(entry.exercise))
    if here["sets_done"] < here["aim"]:
        planned = supersets.partner_of(entry.exercise, day.supersets) if day else None
        new = partner and name_key(partner.exercise) != name_key(planned or "")
        more = {"pair": partner.exercise} if partner and new else {"solo": 1} if solo and planned else {}
        return redirect(_link(day, on, usual, lift=here["name"], **more), code=303)
    return _onwards(cards, day, on, usual)


def _onwards(cards: List[dict], day: Optional[week.PlanDay], on: date, usual: Optional[int], **told):
    """To the next exercise that hasn't been done or skipped, or the end."""
    waiting = next((card for card in cards if not (card["done"] or card["skipped"])), None)
    more = {"lift": waiting["name"]} if waiting else {"finish": 1}
    return redirect(_link(day, on, usual, **more, **told), code=303)


def _again(on: date) -> bool:
    """Whether this came from a phone's outbox (outbox.js) and has been here before."""
    key = request.form.get("key", "")[:40]
    return bool(key) and not db.note_sent(get_db(), g.user.id, on, key)


def _told(**errors):
    """The answer to a phone's outbox, which has shown it already, so it only wants to know it's saved."""
    get_db().commit()
    if errors:
        return jsonify(errors=errors), 422
    return jsonify(saved=True, messages=get_flashed_messages(with_categories=True))


def _sent_day() -> tuple:
    """The date and workout a form is about, and which workout is usual then."""
    conn, on = get_db(), _date(request.values.get("on", ""))
    usual = db.cycle(conn, g.user.id).on(on)
    day = db.plan_week(conn, g.user.id).get(request.values.get("day", usual, type=int))
    return on, None if day is not None and day.rest else changed(day, on), usual


def _back(cards: List[dict], day: Optional[week.PlanDay], on: date, usual: Optional[int], **more):
    """To the list or the exercise they made the change on, or else onwards."""
    back = " ".join(request.form.get("back", "").split())[:MAX_NAME_LENGTH]
    if back == "list":
        return redirect(_link(day, on, usual, list=1, **more), code=303)
    if name_key(back) in [name_key(card["name"]) for card in cards]:
        return redirect(_link(day, on, usual, lift=back, **more), code=303)
    return _onwards(cards, day, on, usual, **more)


def _beside(cards: List[dict], at: Optional[int], second: Optional[dict]) -> Dict[str, Optional[dict]]:
    """The exercises to swipe to on either side. A superset is one stop."""
    if at is None:
        return {"before": None, "after": None}
    return {
        "before": next((card for card in reversed(cards[:at]) if card is not second), None),
        "after": next((card for card in cards[at + 1 :] if card is not second), None),
    }


def _stops(cards: List[dict], at: Optional[int], second: Optional[dict]) -> List[dict]:
    """The bar at the top: a part for each exercise, as full as the sets done of it."""
    if at is None:
        return []
    near = _beside(cards, at, second)
    found = []
    for card in cards:
        if card is second:
            continue
        side = -1 if card is near["before"] else 1 if card is near["after"] else 0
        whole = card["ended"] or (card["done"] and not card["under_way"] and card is not cards[at])
        share = 100 if whole else min(100, round(100 * card["sets_done"] / max(1, card["aim"])))
        words = {-1: "Exercise before: ", 1: "Next exercise: "}.get(side, "")
        found.append(
            {
                "name": card["name"],
                "label": words + card["name"],
                "side": side,
                "now": card is cards[at],
                "share": share,
                "skipped": card["skipped"],
                "open": not (card["done"] or card["skipped"]),
                "sets": card["sets_done"],
                "aim": card["aim"],
            }
        )
    return found


def _rows(card: dict, second: Optional[dict]) -> List[dict]:
    """The sets done so far, each with its drops, or with the other half of a superset."""
    others = {item.superset: item for item in second["done"] if item.superset} if second else {}
    found: List[dict] = []
    count = 0
    for item in card["done"]:
        if item.drop and found:
            found[-1]["drops"].append(item)
            continue
        count += not item.warmup
        found.append(
            {
                "number": "W" if item.warmup else count,
                "weight": item.weight,
                "reps": item.reps,
                "drops": [],
                "second": others.get(item.superset) if item.superset else None,
            }
        )
    return found


def _undo(day: Optional[week.PlanDay], on: date, cards: List[dict]) -> Optional[dict]:
    """What they've just changed, in words, and the form that puts it back."""
    names = {name_key(card["name"]): card for card in cards}
    skipped = names.get(name_key(request.args.get("skipped", "")))
    if skipped and skipped["skipped"]:
        fields = {"exercise": skipped["name"]}
        return {"words": f"Skipped {skipped['name'].lower()}", "action": "unskip", "fields": fields}
    removed = " ".join(request.args.get("removed", "").split())[:MAX_NAME_LENGTH]
    if removed and day and name_key(removed) not in names:
        fields = {"exercise": removed, "at": request.args.get("at", "")}
        return {"words": f"Took out {removed.lower()}", "action": "put_back", "fields": fields}
    was = " ".join(request.args.get("was", "").split())[:MAX_NAME_LENGTH]
    now = names.get(name_key(request.args.get("lift", "") or request.args.get("new", "")))
    if was and now and name_key(was) not in names:
        always = request.args.get("when") == "always"
        fields = {"exercise": now["name"], "to": was, "when": "always" if always else "today"}
        when = "every time" if always else "just today"
        return {"words": f"Swapped {was.lower()}, {when}", "action": "swap", "fields": fields}
    return None


def _swapped_from(day: Optional[week.PlanDay], on: date, usual: Optional[int], card: Optional[dict]) -> Optional[str]:
    """What this exercise is standing in for today."""
    if not day or not card:
        return None
    _, swapped = db.workout_changes(get_db(), g.user.id, on)
    plan = db.plan_week(get_db(), g.user.id).get(day.weekday)
    here = name_key(card["name"])
    return next((n for n in plan.exercises if name_key(swapped.get(name_key(n), "")) == here), None) if plan else None


@bp.post("/today/skip")
def skip_exercise():
    """Leave one exercise out today, or call it done after however many sets. Either way it can still be opened."""
    on, day, usual = _sent_day()
    told = {}
    name = " ".join(request.form.get("exercise", "").split())[:MAX_NAME_LENGTH]
    names = _names(day, on, "")
    keys = [name_key(each) for each in names]
    if name_key(name) in keys and not _again(on):
        both = name_key(request.form.get("partner_exercise", "")) if request.form.get("both") == "1" else ""
        db.skip(get_db(), g.user.id, on, [name_key(name), *([both] if both in keys else [])])
        at = keys.index(name_key(name)) + 1
        names = names[at:] + names[:at]  # carry on from here, then go back for any passed over
    if request.headers.get("X-Queued"):
        return _told()
    cards = day_cards(names, on)
    if any(card["skipped"] and name_key(card["name"]) == name_key(name) for card in cards):
        told = {"skipped": name}
    return _back(cards, day, on, usual, **told)


@bp.post("/today/unskip")
def unskip_exercise():
    on, day, usual = _sent_day()
    name = " ".join(request.form.get("exercise", "").split())[:MAX_NAME_LENGTH]
    if not _again(on):
        db.unskip(get_db(), g.user.id, on, name_key(name))
        db.unskip(get_db(), g.user.id, on, FINISHED)
    if request.headers.get("X-Queued"):
        return _told()
    if request.form.get("back") == "list" or name_key(name) not in map(name_key, _names(day, on, "")):
        return redirect(_link(day, on, usual, list=1), code=303)
    return redirect(_link(day, on, usual, lift=name), code=303)


@bp.post("/today/sets")
def choose_sets():
    """Do as many sets as they like. The workout screen saves it without leaving the page."""
    on, day, usual = _sent_day()
    name = " ".join(request.form.get("exercise", "").split())[:MAX_NAME_LENGTH]
    want = request.form.get("want", type=int)
    if not name or want is None or not 1 <= want <= MAX_SETS:
        abort(400)
    both = [name_key(request.form.get("partner_exercise", ""))] if request.form.get("both") == "1" else []
    if not _again(on):
        db.want_sets(get_db(), g.user.id, on, [name_key(name), *filter(None, both)], want)
        for key in (name_key(name), *both, FINISHED):  # they'd said they were done with it, and now there's more
            db.unskip(get_db(), g.user.id, on, key)
    if request.headers.get("X-Queued"):
        return _told()
    return redirect(_link(day, on, usual, lift=name), code=303)


@bp.route("/today/swap", methods=["GET", "POST"])
def swap():
    """Do something else instead, just today or every time."""
    conn = get_db()
    on, day, usual = _sent_day()
    name = " ".join(request.values.get("exercise", "").split())[:MAX_NAME_LENGTH]
    here = list(map(name_key, _names(day, on, "")))
    plan_day = db.plan_week(conn, g.user.id).get(day.weekday) if day else None
    planned = list(map(name_key, plan_day.exercises)) if plan_day else []
    _, swapped = db.workout_changes(conn, g.user.id, on)
    # The one in the plan, if this is already standing in for it.
    first = next((key for key, now in swapped.items() if name_key(now) == name_key(name)), name_key(name))
    if not name:
        abort(400)
    if request.method == "GET":
        lifts, guide = load_lifts(conn, g.user.id), library.find(name)
        known = {found.slug for found in (library.find(lift.exercise.name) for lift in lifts) if found}
        taken = [found.slug for found in map(library.find, _names(day, on, "")) if found]
        sore = db.personal(conn, g.user.id).sore
        return render_template(
            "swap.html",
            page="start",
            name=name,
            day=day,
            on=on,
            is_today=on == today(),
            in_plan=first in planned,
            back=request.args.get("back", "")[:MAX_NAME_LENGTH],
            options=swaps.options(guide, sore, taken, known) if guide else [],
            known=known,
            picker=picker_data([lift.exercise.name for lift in lifts]),
            leave=_link(day, on, usual, lift=name),
        )
    to = " ".join((request.form.get("other") or request.form.get("to", "")).split())[:MAX_NAME_LENGTH]
    if not to or (name_key(to) in here and name_key(to) != name_key(name)):
        flash("That one's already in today's workout." if to else "Pick something to do instead.", "error")
        return redirect(_link(day, on, usual, lift=name), code=303)
    guide = library.find(to)
    to = guide.name if guide and name_key(to) == name_key(guide.name) else to
    told = {"was": name, "when": "always" if request.form.get("when") == "always" else None}
    if first not in planned:  # not in their plan, so there's nothing to keep: it opens the other one
        return redirect(_link(day, on, usual, lift=to), code=303)
    if told["when"]:
        kept = {first: to}
        names = tuple(kept.get(name_key(each), each) for each in plan_day.exercises)
        pairs = tuple((kept.get(name_key(a), a), kept.get(name_key(b), b)) for a, b in plan_day.supersets)
        db.swap_for_day(conn, g.user.id, on, first, None)
        db.save_plan_day(conn, g.user.id, replace(plan_day, exercises=names, supersets=pairs))
    else:
        db.swap_for_day(conn, g.user.id, on, first, None if name_key(to) == first else to)
    if request.form.get("undo"):
        told = {}
    if request.form.get("back") == "list":
        return redirect(_link(day, on, usual, list=1, new=to, **told), code=303)
    return redirect(_link(day, on, usual, lift=to, **told), code=303)


@bp.post("/today/remove")
def remove_exercise():
    """Take an exercise out of this day of their plan, for good."""
    conn = get_db()
    on, day, usual = _sent_day()
    key = name_key(request.form.get("exercise", ""))
    plan_day = db.plan_week(conn, g.user.id).get(day.weekday) if day else None
    _, swapped = db.workout_changes(conn, g.user.id, on)
    key = next((was for was, now in swapped.items() if name_key(now) == key), key)
    keys = list(map(name_key, plan_day.exercises)) if plan_day else []
    if key not in keys or len(keys) == 1:
        flash("A workout needs at least one exercise." if key in keys else "That's not in your plan.", "error")
        return _back(day_cards(_names(day, on, ""), on), day, on, usual)
    at = keys.index(key)
    gone = plan_day.exercises[at]
    db.save_plan_day(
        conn, g.user.id, replace(plan_day, exercises=plan_day.exercises[:at] + plan_day.exercises[at + 1 :])
    )
    day = changed(db.plan_week(conn, g.user.id)[day.weekday], on)
    return _back(day_cards(_names(day, on, ""), on), day, on, usual, removed=gone, at=at)


@bp.post("/today/put-back")
def put_back():
    """Undo taking one out."""
    conn = get_db()
    on, day, usual = _sent_day()
    name = " ".join(request.form.get("exercise", "").split())[:MAX_NAME_LENGTH]
    at = request.form.get("at", 0, type=int)
    plan_day = db.plan_week(conn, g.user.id).get(day.weekday) if day else None
    if plan_day is None or not name:
        abort(400)
    if name_key(name) not in map(name_key, plan_day.exercises):
        at = min(max(at, 0), len(plan_day.exercises))
        names = planning.clean([*plan_day.exercises[:at], name, *plan_day.exercises[at:]], MAX_NAME_LENGTH)
        db.save_plan_day(conn, g.user.id, replace(plan_day, exercises=names))
    day = changed(db.plan_week(conn, g.user.id)[day.weekday], on)
    return _back(day_cards(_names(day, on, ""), on), day, on, usual)


@bp.post("/today/order")
def order_exercises():
    """Do today's exercises in another order, and keep it in the plan if they ask to."""
    conn = get_db()
    on, day, usual = _sent_day()
    names = _names(day, on, "")
    known = {name_key(name): name for name in names}
    sent = list(dict.fromkeys(name_key(name) for name in request.form.getlist("order")))
    keys = [key for key in sent if key in known]
    keys += [key for key in known if key not in keys]
    _, swapped = db.workout_changes(conn, g.user.id, on)
    planned = {name_key(now): was for was, now in swapped.items()}
    keys = [planned.get(key, key) for key in keys]
    if not _again(on):
        db.order_for_day(conn, g.user.id, on, keys)
        plan_day = db.plan_week(conn, g.user.id).get(day.weekday) if day else None
        if request.form.get("keep") == "1" and plan_day:
            exercises = sorted(plan_day.exercises, key=lambda name: keys.index(name_key(name)))
            db.save_plan_day(conn, g.user.id, replace(plan_day, exercises=tuple(exercises)))
    if request.headers.get("X-Queued"):
        return _told()
    return redirect(_link(day, on, usual, list=1), code=303)


@bp.post("/today/finish")
def finish_workout():
    """That's it for today: whatever's left counts as skipped, so the day is done."""
    on, day, usual = _sent_day()
    if day:
        left = [name_key(card["name"]) for card in day_cards(day.exercises, on) if not card["done"]]
        left += [f"cardio:{run['kind'].key}" for run in _cardio_cards(day, on) if not run["done"]]
        if not _again(on):
            db.skip(get_db(), g.user.id, on, [*left, FINISHED])
    if request.headers.get("X-Queued"):
        return _told()
    return redirect(_link(day, on, usual, finish=1), code=303)


@bp.route("/workouts/add", methods=["GET", "POST"])
def add_to_workout():
    """Put an exercise in one of your workouts, or several, or take it out again."""
    conn = get_db()
    name = " ".join(request.values.get("exercise", "").split())[:MAX_NAME_LENGTH]
    if not name:
        return redirect(url_for("library.index"))
    guide, key = library.find(name), name_key(name)
    plan, cycle = db.plan_week(conn, g.user.id), db.cycle(conn, g.user.id)
    if request.method == "POST":
        chosen = set(request.form.getlist("day", type=int))
        if not chosen <= set(range(cycle.length)):
            abort(400)
        added, taken = [], []
        for at in range(cycle.length):
            day = plan.get(at) or week.PlanDay(at, length=cycle.length)
            has = key in map(name_key, day.exercises)
            if at in chosen and not has:
                parts = day.parts or planning.parts_of(guide)
                db.save_plan_day(conn, g.user.id, replace(day, parts=parts, exercises=(*day.exercises, name)))
                added.append(day)
            elif has and at not in chosen:
                left = tuple(each for each in day.exercises if name_key(each) != key)
                db.save_plan_day(conn, g.user.id, replace(day, exercises=left, parts=day.parts if left else ()))
                taken.append(day)
        if added:
            where = added[0].day if len(added) == 1 else f"{len(added)} days"
            flash(f"Added {name} to {where}.", "success")
        elif taken:
            flash(f"Took {name} out of {taken[0].day if len(taken) == 1 else f'{len(taken)} days'}.", "success")
        back = url_for("library.guide", slug=guide.slug) if guide else url_for("library.index")
        return redirect(back if request.form.get("back") == "guide" else url_for("training.index"), code=303)
    return render_template("add_to_workout.html", page="library", guide=guide, sheet=add_sheet(name))


def add_sheet(name: str) -> dict:
    """What the "Add to workout" sheet shows: each day, and whether the exercise is on it already."""
    conn, key = get_db(), name_key(name)
    plan, cycle = db.plan_week(conn, g.user.id), db.cycle(conn, g.user.id)
    now = cycle.on(today())
    days = [plan.get(at) or week.PlanDay(at, length=cycle.length) for at in range(cycle.length)]
    return {
        "name": name,
        "days": [{"day": day, "on": key in map(name_key, day.exercises), "today": day.weekday == now} for day in days],
        "has_plan": any(not day.rest for day in days),
    }


@bp.app_context_processor
def workout_words():
    return {"add_sheet": add_sheet, "set_words": set_words, "date_long": date_long, "all_cardio": cardio.KINDS}
