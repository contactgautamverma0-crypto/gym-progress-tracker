"""The food log: what you ate each day, with calories, macros and micronutrients.

Foods come from USDA's database (see foods.py). You can search for them, or take a photo
and let the food scanner's model guess the dish, right on your phone.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Dict, List, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import db, foods, pwa
from .accounts import require_login, safe_next
from .context import get_db, today
from .food_data import MACROS, NUTRIENTS

bp = Blueprint("food", __name__, url_prefix="/food")
bp.before_request(require_login)

MEAL_NAMES = {"breakfast": "Breakfast", "lunch": "Lunch", "dinner": "Dinner", "snacks": "Snacks"}
TARGET_LIMITS = {"kcal": (500, 10000), "protein": (0, 600), "carbs": (0, 1500), "fat": (0, 600)}
WASM_CSP = "script-src 'self' 'wasm-unsafe-eval'"  # ONNX Runtime compiles WebAssembly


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


@bp.get("")
def index():
    day = _day(request.args.get("day"))
    conn = get_db()
    entries = db.food_entries(conn, g.user.id, day)
    by_meal = {meal: [entry for entry in entries if entry.meal == meal] for meal in MEAL_NAMES}
    day_totals = totals(entries)
    return render_template(
        "food.html",
        page="food",
        day=day,
        day_name=day_label(day),
        previous_day=day - timedelta(days=1),
        next_day=day + timedelta(days=1) if day < today() else None,
        is_today=day == today(),
        meals=MEAL_NAMES,
        by_meal=by_meal,
        meal_kcal={meal: sum(entry.nutrients.get("kcal") or 0 for entry in items) for meal, items in by_meal.items()},
        totals=day_totals,
        targets=db.food_targets(conn, g.user.id),
        nutrients=NUTRIENTS,
        macros=MACROS,
        has_entries=bool(entries),
        missing_values=any(value is None for entry in entries for value in entry.nutrients.values()),
        protein_hint=suggested_protein(getattr(g.user, "bodyweight", None)),
        scanner=pwa.food_model() is not None,
        format_amount=foods.format_amount,
    )


@bp.get("/search")
def search():
    query = (request.args.get("q") or "").strip()[:80]
    day, meal = _day(request.args.get("day")), _meal(request.args.get("meal"))
    hits = foods.search(query) if query else foods.popular()
    return render_template(
        "food_search.html",
        page="food",
        query=query,
        hits=hits,
        day=day,
        meal=meal,
        meal_name=MEAL_NAMES.get(meal),
        scanner=pwa.food_model() is not None,
    )


@bp.get("/add/<food_id>")
def add(food_id: str):
    food = foods.get(food_id)
    if food is None:
        abort(404)
    choices = food.portion_choices
    try:
        portion = int(request.args.get("portion", food.default_portion))
    except ValueError:
        portion = food.default_portion
    if not 0 <= portion < len(choices):
        portion = choices.index(food.starting_portion)
    count = _number(request.args.get("count"), 1, 0.25, 50)
    scan_label = (request.args.get("scan") or "")[:60]
    scan = foods.scan_class(scan_label) if scan_label else None
    return render_template(
        "food_add.html",
        page="food",
        food=food,
        choices=choices,
        portion=portion,
        count=count,
        grams=round(choices[portion].grams * count, 1),
        day=_day(request.args.get("day")),
        meal=_meal(request.args.get("meal")),
        meals=MEAL_NAMES,
        scan_label=scan_label if scan else "",
        scan=scan,
        back=_back_to_scanner(request.args.get("next")),
        back_cancel=_without_added(_back_to_scanner(request.args.get("next"))),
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
        portion_text = (f"{count:g} × " if count != 1 else "") + portion.text
    if not 0 < grams <= foods.MAX_GRAMS:
        flash(f"Enter an amount between 1 and {foods.MAX_GRAMS:,} grams.", "error")
        return redirect(url_for("food.add", food_id=food.id, day=day.isoformat(), meal=meal), code=303)
    scan = foods.scan_class(form.get("scan") or "")
    name = scan.name if scan and scan.food_id == food.id else food.name  # "Pizza", not USDA's long name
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
        scanned=scan is not None,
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
        choices=foods.scan_choices(model["labels"]) if model else {},
        ingredient_choices=foods.scan_choices(model["ingredients"], ingredients=True) if model else {},
        day=day,
        meal=meal,
    )


@bp.after_request
def allow_wasm_on_scanner(response):
    """Only the scanner page may compile WebAssembly, which ONNX Runtime needs."""
    if request.endpoint == "food.scan":
        from .web import CONTENT_SECURITY_POLICY

        policy = CONTENT_SECURITY_POLICY.replace("script-src 'self'", WASM_CSP)
        policy = policy.replace("img-src 'self' data:", "img-src 'self' data: blob:")  # the photo preview
        response.headers["Content-Security-Policy"] = policy
    return response
