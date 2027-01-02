"""The food log: what you ate each day, with calories, macros and fats.

Foods come from USDA's database (see foods.py). You can search for them, or take a photo
and let the food scanner's model guess the dish, right on your phone.
"""

from __future__ import annotations

import functools
import hashlib
import json
import math
from datetime import date, timedelta
from typing import Dict, List, NamedTuple, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urlsplit

from flask import Blueprint, Response, abort, flash, g, redirect, render_template, request, url_for

from . import db, foods, meals, pwa
from .accounts import require_login, safe_next
from .context import get_db, today
from .food_data import MACROS, NUTRIENTS
from .formatting import asset, date_long

bp = Blueprint("food", __name__, url_prefix="/food")
bp.before_request(require_login)

MEAL_NAMES = {"breakfast": "Breakfast", "lunch": "Lunch", "dinner": "Dinner", "snacks": "Snacks"}
TARGET_LIMITS = {"kcal": (500, 10000), "protein": (0, 600), "carbs": (0, 1500), "fat": (0, 600)}
COVERS = ("grain_bowl", "shakshuka", "acai_bowl", "rigatoni_ragu", "porridge", "satay", "mixed_nuts")
AGAIN_WITHIN = 7  # days back to look for a meal to log again
WASM_CSP = "script-src 'self' 'wasm-unsafe-eval'"  # ONNX Runtime and the barcode reader are WebAssembly


def _day(value: Optional[str]) -> date:
    """The day asked for, or today. Future days aren't allowed."""
    try:
        day = date.fromisoformat(value or "")
    except ValueError:
        return today()
    return min(day, today())


def _meal(value: Optional[str]) -> str:
    return value if value in MEAL_NAMES else ""


def day_label(day: date) -> str:
    gap = (today() - day).days
    if gap == 0:
        return "Today"
    if gap == 1:
        return "Yesterday"
    return f"{day:%a} {day.day} {day:%b}" + ("" if day.year == today().year else f" {day.year}")


def totals(entries: List[db.FoodEntry]) -> Dict[str, Optional[float]]:
    """Each nutrient added up over the entries. None if no entry has a value for it."""
    out: Dict[str, Optional[float]] = {}
    for nutrient in NUTRIENTS:
        values = [entry.nutrients.get(nutrient.key) for entry in entries]
        known = [value for value in values if value is not None]
        out[nutrient.key] = sum(known) if known else None
    return out


def suggested_protein(bodyweight: Optional[float]) -> Optional[str]:
    if not bodyweight:
        return None
    low, high = round(bodyweight * 1.6), round(bodyweight * 2.2)
    return f"For building muscle, about {low}–{high} g of protein a day suits your bodyweight ({bodyweight:g} kg)."


def week_of(day: date, calories: Dict[date, float], target: Optional[int]) -> List[dict]:
    """Monday to Sunday around a day, for the strip at the top: how full each day's ring is."""
    monday = day - timedelta(days=day.weekday())
    out = []
    for each in (monday + timedelta(days=n) for n in range(7)):
        kcal = calories.get(each, 0)
        out.append(
            {
                "day": each,
                "kcal": kcal,
                "done": min(kcal / target, 1) if target else (1 if kcal else 0),
                "over": bool(target and kcal > target),
                "future": each > today(),
            }
        )
    return out


def day_photo(entries: List[db.FoodEntry], pictures: Dict[tuple, str], day: date) -> str:
    """The big photo behind the day's calories: the biggest thing you ate that has one, or a different idea each day."""
    big = meals.photos()
    for entry in sorted(entries, key=lambda entry: -(entry.nutrients.get("kcal") or 0)):
        picture = pictures[(entry.food_id, entry.name)]
        if picture in big:
            return big[picture]
    return big[COVERS[day.toordinal() % len(COVERS)]]


class Again(NamedTuple):
    """A meal from the last day they logged, to log again in one tap."""

    meal: str
    label: str
    words: str
    kcal: float
    picture: str


def eaten_again(day: date, by_meal: Dict[str, List[db.FoodEntry]]) -> Optional[Tuple[date, str, List[Again]]]:
    """Meals to offer again: what they had last time, for each meal with nothing in it yet."""
    before = db.eaten_before(get_db(), g.user.id, day, AGAIN_WITHIN)
    if before is None:
        return None
    entries = db.food_entries(get_db(), g.user.id, before)
    pictures = foods.pictures((entry.food_id, entry.name) for entry in entries)
    found = []
    for meal, label in MEAL_NAMES.items():
        items = [entry for entry in entries if entry.meal == meal]
        if items and not by_meal[meal]:
            biggest = max(items, key=lambda entry: entry.nutrients.get("kcal") or 0)
            words = items[0].name if len(items) == 1 else f"{items[0].name} and {len(items) - 1} more"
            kcal = sum(entry.nutrients.get("kcal") or 0 for entry in items)
            found.append(Again(meal, label, words, kcal, pictures[(biggest.food_id, biggest.name)]))
    when = "yesterday" if day == today() and before == day - timedelta(days=1) else before.strftime("%A")
    return (before, when, found) if found else None


@bp.post("/again")
def again():
    """Log a meal, or every meal, from an earlier day. Meals that already have food are left alone."""
    conn, day = get_db(), _day(request.form.get("day"))
    before = db.eaten_before(conn, g.user.id, day, AGAIN_WITHIN)
    asked = request.form.get("meal", "")
    if asked not in (*MEAL_NAMES, "all"):
        abort(400)
    taken = {entry.meal for entry in db.food_entries(conn, g.user.id, day)}
    copied = [
        entry
        for entry in (db.food_entries(conn, g.user.id, before) if before else [])
        if entry.meal not in taken and asked in (entry.meal, "all")
    ]
    for entry in copied:
        db.add_food_entry(
            conn,
            g.user.id,
            eaten_on=day,
            meal=entry.meal,
            food_id=entry.food_id,
            name=entry.name,
            grams=entry.grams,
            portion=entry.portion,
            nutrients=entry.nutrients,
            scanned=entry.scanned,
        )
    if copied:
        kcal = sum(entry.nutrients.get("kcal") or 0 for entry in copied)
        flash(f"Added {'your meals' if asked == 'all' else MEAL_NAMES[asked].lower()}, {kcal:,.0f} kcal.", "success")
    return redirect(url_for("food.index", day=day.isoformat() if day != today() else None), code=303)


@bp.get("")
def index():
    day = _day(request.args.get("day"))
    conn = get_db()
    entries = db.food_entries(conn, g.user.id, day)
    by_meal = {meal: [entry for entry in entries if entry.meal == meal] for meal in MEAL_NAMES}
    day_totals = totals(entries)
    targets_set = db.food_targets(conn, g.user.id)
    plan = g.user.plan(today())
    pictures = foods.pictures((entry.food_id, entry.name) for entry in entries)
    monday = day - timedelta(days=day.weekday())
    calories = db.food_calories(conn, g.user.id, monday, monday + timedelta(days=6))
    return render_template(
        "food.html",
        quick=quick_url(),
        again=eaten_again(day, by_meal),
        week=week_of(day, calories, targets_set["kcal"]),
        week_before=day - timedelta(days=7),
        week_after=min(day + timedelta(days=7), today()) if monday + timedelta(days=6) < today() else None,
        cover=day_photo(entries, pictures, day),
        ideas={meal: meals.ideas(meal) for meal in MEAL_NAMES},
        page="food",
        day=day,
        day_name=day_label(day),
        is_today=day == today(),
        meals=MEAL_NAMES,
        by_meal=by_meal,
        meal_kcal={meal: sum(entry.nutrients.get("kcal") or 0 for entry in items) for meal, items in by_meal.items()},
        totals=day_totals,
        targets=targets_set,
        nutrients=NUTRIENTS,
        macros=MACROS,
        pictures=pictures,
        dish_labels={(dish.food_id, dish.name): dish.label for dish in foods.dishes().values()},
        has_entries=bool(entries),
        missing_values=any(value is None for entry in entries for value in entry.nutrients.values()),
        plan=plan,
        protein_hint=None if plan else suggested_protein(g.user.bodyweight),
        scanner=pwa.food_model() is not None,
        format_amount=foods.format_amount,
    )


@functools.lru_cache(maxsize=4)
def _quick(root: str) -> Tuple[str, str]:
    """The foods phones keep, as JSON, and a version that changes when they do."""
    rows = [
        [
            hit.name,
            other,
            hit.portion_text,
            None if hit.portion_kcal is None else round(hit.portion_kcal),
            asset(f"img/foods/{hit.picture}.webp"),
            hit.id,
            hit.dish,
        ]
        for hit, other in foods.quick_list()
    ]
    body = json.dumps(rows, separators=(",", ":"), ensure_ascii=False)
    return body, hashlib.sha256(body.encode()).hexdigest()[:10]


def quick_url() -> str:
    return url_for("food.quick", v=_quick(request.script_root)[1])


@bp.get("/quick.json")
def quick():
    """Everyday foods and dishes, to search on the phone as you type."""
    body, version = _quick(request.script_root)
    response = Response(body, mimetype="application/json")
    if request.args.get("v") == version:
        response.headers["Cache-Control"] = f"public, max-age={pwa.YEAR}, immutable"
    return response


@bp.get("/search")
def search():
    query = (request.args.get("q") or "").strip()[:80]
    day, meal = _day(request.args.get("day")), _meal(request.args.get("meal"))
    hits = foods.search(query) if query else foods.popular()
    if request.args.get("rows") == "1":  # for food-search.js, which adds them to what it's showing
        return render_template("_food_rows.html", hits=hits, day=day, meal=meal)
    return render_template(
        "food_search.html",
        quick=quick_url(),
        page="food",
        query=query,
        hits=hits,
        day=day,
        meal=meal,
        meal_name=MEAL_NAMES.get(meal),
        scanner=pwa.food_model() is not None,
    )


@bp.get("/ideas")
def ideas():
    """Every example meal, narrowed down to a meal of the day and what you're after."""
    meal, want = _meal(request.args.get("meal")), request.args.get("want", "")
    want = want if want in meals.WANTS else ""
    return render_template(
        "food_ideas.html",
        page="food",
        found=meals.ideas(meal, want),
        day=_day(request.args.get("day")),
        meal=meal,
        want=want,
        meals=MEAL_NAMES,
        wants=meals.WANTS,
    )


@bp.get("/ideas/<slug>")
def idea(slug: str):
    found = meals.everything().get(slug)
    if found is None:
        abort(404)
    alike = [each for each in meals.ideas(found.meal) if each is not found]
    return render_template(
        "food_idea.html",
        page="food",
        idea=found,
        day=_day(request.args.get("day")),
        meal=_meal(request.args.get("meal")) or found.meal,
        meals=MEAL_NAMES,
        wants=meals.WANTS,
        alike=alike,
        credit=foods.photo_credits().get(found.picture),
    )


@bp.post("/ideas/<slug>/add")
def add_idea(slug: str):
    """Log everything in an example meal at once."""
    found = meals.everything().get(slug)
    if found is None:
        abort(404)
    day, meal = _day(request.form.get("day")), _meal(request.form.get("meal")) or found.meal
    conn = get_db()
    for item in found.items:
        db.add_food_entry(
            conn,
            g.user.id,
            eaten_on=day,
            meal=meal,
            food_id=item.food_id,
            name=item.name,
            grams=item.grams,
            portion=item.portion,
            nutrients=item.nutrients,
        )
    flash(f"Added {found.name} to {MEAL_NAMES[meal].lower()} ({found.kcal:,} kcal).", "success")
    return redirect(url_for("food.index", day=day.isoformat()) + f"#meal-{meal}", code=303)


def meal_photo(entries: List[db.FoodEntry], day: date, title: str) -> dict:
    """What was eaten, as static/js/photo-styles.js draws it on a photo."""
    added = totals(entries)
    return {
        "kind": "meal",
        "day": day.isoformat(),
        "date": date_long(day),
        "title": title,
        "foods": [
            # "Chicken breast, cooked" is just "Chicken breast" when you're showing it off
            {"name": entry.name.split(",")[0], "kcal": f"{entry.nutrients.get('kcal') or 0:,.0f}"}
            for entry in sorted(entries, key=lambda entry: -(entry.nutrients.get("kcal") or 0))
        ],
        "kcal": f"{added['kcal'] or 0:,.0f}",
        **{key: round(added[key] or 0) for key in ("protein", "carbs", "fat")},
        "name": g.user.username,
    }


def photo_of_meal(day_asked: Optional[str], meal_asked: Optional[str]) -> Optional[Tuple[dict, List[dict], str]]:
    """What goes on a photo of a meal, the meals to choose from, and which of them it is.

    A day without a meal is all of it. The latest meal if nothing was eaten that day. None before anything's logged.
    """
    conn = get_db()
    days: Dict[date, List[str]] = {}
    for eaten_on, name in db.food_meals(conn, g.user.id):
        days.setdefault(eaten_on, []).append(name)
    if not days:
        return None
    day, meal = _day(day_asked), _meal(meal_asked)
    if day not in days:
        day = max(days)
        meal = days[day][0]
    elif meal not in days[day]:
        meal = "" if len(days[day]) > 1 and day_asked is not None else days[day][0]
    entries = [entry for entry in db.food_entries(conn, g.user.id, day) if not meal or entry.meal == meal]
    choices = []
    for each, eaten in days.items():
        parts = [(name, MEAL_NAMES[name].lower()) for name in eaten]
        if len(eaten) > 1:
            parts.append(("", "everything"))
        choices += [
            {"value": f"{each.isoformat()}:{name}", "label": f"{day_label(each)}, {words}"} for name, words in parts
        ]
    title = MEAL_NAMES[meal] if meal else "Day of eating"
    return meal_photo(entries, day, title), choices, f"{day.isoformat()}:{meal}"


@bp.get("/photo")
def photo():
    """Put a meal's calories and macros on a photo, ready to share."""
    # "2026-12-27:lunch" from the list, or a day and a meal from a link.
    day_asked, _, meal_asked = (request.args.get("of") or "").partition(":")
    found = photo_of_meal(day_asked or request.args.get("day"), meal_asked or request.args.get("meal"))
    if found is None:
        return render_template("meal_photo.html", page="photo", photo=None, scanner=pwa.food_model() is not None)
    drawn, choices, chosen = found
    return render_template("meal_photo.html", page="photo", photo=drawn, choices=choices, chosen=chosen)


def _dish(food: foods.Food, values) -> tuple:
    """The dish this food was found as, by name in search or by the scanner, and whether it was scanned."""
    scanned = foods.scanned_dish(values.get("scan"))
    dish = scanned or foods.scanned_dish(values.get("dish"))
    if dish is None or dish.food_id != food.id:
        return None, False
    return dish, scanned is not None


@bp.get("/add/<food_id>")
def add(food_id: str):
    food = foods.get(food_id)
    if food is None:
        abort(404)
    choices = food.portion_choices
    dish, scanned = _dish(food, request.args)
    start, start_count = choices.index(food.starting_portion), 1.0
    if dish:  # its own starting portion, like 6 pieces of sushi
        choice = foods.scan_choices()[dish.label]
        start, start_count = choice["portion"], choice["count"]
    try:
        portion = int(request.args.get("portion", start))
    except ValueError:
        portion = start
    if not 0 <= portion < len(choices):
        portion = start
    count = _number(request.args.get("count"), start_count, 0.25, 50)
    name = dish.name if dish else food.name
    picture = dish.picture if dish else food.picture
    back = _back_to_scanner(request.args.get("next"))
    return render_template(
        "food_add.html",
        page="food",
        food=food,
        name=name,
        picture=picture,
        credit=foods.photo_credits().get(picture),
        choices=choices,
        portion=portion,
        count=f"{count:g}",
        grams=round(choices[portion].grams * count, 1),
        day=_day(request.args.get("day")),
        meal=_meal(request.args.get("meal")),
        meals=MEAL_NAMES,
        dish=dish,
        scanned=scanned,
        back=back,
        back_cancel=_without_added(back),
        confidence=request.args.get("confidence", "")[:3],
        nutrients=NUTRIENTS,
        format_amount=foods.format_amount,
    )


def _number(value: Optional[str], default: float, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return min(max(number, low), high)


@bp.post("/add/<food_id>")
def save(food_id: str):
    food = foods.get(food_id)
    if food is None:
        abort(404)
    form = request.form
    day = _day(form.get("day"))
    meal = _meal(form.get("meal")) or "snacks"
    choices = food.portion_choices
    choice = form.get("portion", "")
    if choice == "grams":
        grams = _number(form.get("grams"), 0, 0, foods.MAX_GRAMS)
        portion_text = f"{grams:g} g"
    else:
        try:
            portion = choices[int(choice)]
        except (ValueError, IndexError):
            portion = food.starting_portion
        count = _number(form.get("count"), 1, 0.25, 50)
        grams = round(portion.grams * count, 1)
        portion_text = foods.serving(portion.label, portion.grams, count)
    if not 0 < grams <= foods.MAX_GRAMS:
        flash(f"Enter an amount between 1 and {foods.MAX_GRAMS:,} grams.", "error")
        return redirect(url_for("food.add", food_id=food.id, day=day.isoformat(), meal=meal), code=303)
    dish, scanned = _dish(food, form)
    name = dish.name if dish else food.name  # "Pizza", not USDA's long name
    db.add_food_entry(
        get_db(),
        g.user.id,
        eaten_on=day,
        meal=meal,
        food_id=food.id,
        name=name,
        grams=grams,
        portion=portion_text,
        nutrients=food.amounts(grams),
        scanned=scanned,
    )
    kcal = food.per_100g.get("kcal")
    calories = f", {kcal * grams / 100:,.0f} kcal" if kcal is not None else ""
    flash(f"Added {name} to {MEAL_NAMES[meal].lower()} ({grams:g} g{calories}).", "success")
    back = _back_to_scanner(form.get("next"))
    if back:  # back to the scan results, to add the next food on the plate to the same meal
        parts = urlsplit(back)
        query = dict(parse_qsl(parts.query))
        query["meal"] = meal
        return redirect(f"{parts.path}?{urlencode(query)}", code=303)
    return redirect(url_for("food.index", day=day.isoformat()) + f"#meal-{meal}", code=303)


def _without_added(target: Optional[str]) -> Optional[str]:
    """The scan page without marking a food as added, for going back without saving."""
    if not target:
        return None
    parts = urlsplit(target)
    query = [(key, value) for key, value in parse_qsl(parts.query) if key != "added"]
    return f"{parts.path}?{urlencode(query)}"


def _back_to_scanner(target: Optional[str]) -> Optional[str]:
    """Only ever go back to this site's scan page."""
    target = safe_next(target or "")
    if target and urlsplit(target).path == url_for("food.scan"):
        return target
    return None


@bp.post("/entries/<int:entry_id>/delete")
def delete(entry_id: int):
    day = _day(request.form.get("day"))
    if db.delete_food_entry(get_db(), g.user.id, entry_id):
        flash("Removed from your food log.", "success")
    return redirect(url_for("food.index", day=day.isoformat()), code=303)


@bp.post("/targets")
def targets():
    values: Dict[str, Optional[int]] = {}
    for key, (low, high) in TARGET_LIMITS.items():
        raw = (request.form.get(key) or "").strip()
        if not raw:
            values[key] = None
            continue
        try:
            number = int(float(raw))
        except ValueError:
            number = -1
        if not low <= number <= high:
            label = "Calories" if key == "kcal" else key.capitalize()
            flash(f"{label} target should be between {low:,} and {high:,}.", "error")
            return redirect(url_for("food.index", day=request.form.get("day", "")) + "#targets", code=303)
        values[key] = number
    db.set_food_targets(get_db(), g.user.id, values)
    flash("Daily targets saved.", "success")
    return redirect(url_for("food.index", day=request.form.get("day", "")), code=303)


@bp.get("/scan")
def scan():
    model = pwa.food_model()
    day, meal = _day(request.args.get("day")), _meal(request.args.get("meal"))
    return render_template(
        "food_scan.html",
        page="food",
        model=model,
        day=day,
        meal=meal,
    )


@bp.after_request
def allow_what_scanners_need(response):
    """Only the scanner pages may compile WebAssembly, and only the barcode one may ask Open Food Facts."""
    if request.endpoint in ("food.scan", "food.barcode"):
        from .web import CONTENT_SECURITY_POLICY

        policy = CONTENT_SECURITY_POLICY.replace("script-src 'self'", WASM_CSP)
        if request.endpoint == "food.scan":
            policy = policy.replace("img-src 'self' data:", "img-src 'self' data: blob:")  # the photo preview
        else:
            policy = policy.replace("connect-src 'self'", "connect-src 'self' https://world.openfoodfacts.org")
        response.headers["Content-Security-Policy"] = policy
    return response
