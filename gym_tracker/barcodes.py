"""Add packaged food by scanning its barcode.

The phone reads the barcode and asks Open Food Facts (https://world.openfoodfacts.org) about it itself, so
this server never has to. What it found arrives here in the address of the page for that product, where you
check it and choose how much you ate. Products nobody has added yet can be copied from the label instead.

Open Food Facts is shared under the Open Database License. Only what you log is kept, with your food log:
none of it is added to this app's own food database.
"""

from __future__ import annotations

import math
import re
from typing import Dict, Mapping, Optional

from flask import abort, flash, g, redirect, render_template, request, url_for

from . import db, foods
from .context import get_db
from .food_data import NUTRIENTS
from .nutrition import MEAL_NAMES, _day, _meal, _number, bp

PREFIX = "off-"  # the start of a product's food id, before its barcode
SOURCE = "https://world.openfoodfacts.org"
LONGEST_NAME = 90
MOST = {"kcal": 950, "cholesterol": 5000}  # in 100 g. Everything else is in grams, so at most 100.
ASKED = ("kcal", "protein", "carbs", "fat", "fibre", "sugars", "sat_fat")  # what labels have


def _amount(raw: Optional[str], most: float) -> Optional[float]:
    try:
        value = float((raw or "").strip().replace(",", "."))
    except ValueError:
        return None
    return round(value, 3) if math.isfinite(value) and 0 <= value <= most else None


def product(code: str, values: Mapping[str, str]) -> Optional[foods.Food]:
    """A product from what the phone found, or what someone typed. None without a name and calories."""
    name = " ".join(values.get("name", "").split())[:LONGEST_NAME].strip()
    per_100g = {each.key: _amount(values.get(each.key), MOST.get(each.key, 100)) for each in NUTRIENTS}
    if not name or per_100g["kcal"] is None:
        return None
    portions = []
    for key, label in (("serving", "1 serving"), ("pack", "1 pack")):
        grams = _amount(values.get(key), foods.MAX_GRAMS)
        if grams and grams not in (portion.grams for portion in portions):
            portions.append(foods.Portion(label, grams))
    return foods.Food(PREFIX + code, name, name, "Open Food Facts", "", per_100g, tuple(portions), 0)


def logged_before(code: str) -> Optional[foods.Food]:
    """The product as it was last time they logged it, so it can be added again without looking it up."""
    entry = db.last_food_entry(get_db(), g.user.id, PREFIX + code)
    if entry is None or not entry.grams:
        return None
    per_100g: Dict[str, Optional[float]] = {}
    for each in NUTRIENTS:
        value = entry.nutrients.get(each.key)
        per_100g[each.key] = None if value is None else round(value * 100 / entry.grams, 3)
    portions = (foods.Portion("Same as last time", entry.grams),)
    return foods.Food(entry.food_id, entry.name, entry.name, "Open Food Facts", "", per_100g, portions, 0)


def _code(code: str) -> str:
    if not re.fullmatch(r"\d{8,14}", code, re.ASCII):
        abort(404)
    return code


@bp.get("/barcode")
def barcode():
    return render_template(
        "food_barcode.html", page="food", day=_day(request.args.get("day")), meal=_meal(request.args.get("meal"))
    )


@bp.get("/barcode/<code>")
def barcode_product(code: str):
    code, args = _code(code), request.args
    day, meal = _day(args.get("day")), _meal(args.get("meal"))
    found = product(code, args)
    before = None if found or args.get("label") else logged_before(code)
    food = found or before
    if food is None or args.get("label") == "fix":
        return render_template(
            "food_label.html",
            page="food",
            code=code,
            day=day,
            meal=meal,
            values=args,
            asked=[each for each in NUTRIENTS if each.key in ASKED],
            tried="kcal" in args and args.get("label") != "fix",
        )
    grams = food.starting_portion.grams
    return render_template(
        "food_add.html",
        page="food",
        food=food,
        name=food.name,
        picture=food.picture,
        choices=food.portion_choices,
        portion=0,
        count="1",
        grams=grams,
        day=day,
        meal=meal,
        meals=MEAL_NAMES,
        barcode={
            "code": code,
            "again": before is not None,
            "typed": args.get("from") == "label",
            "drink": args.get("unit") == "ml",
            "carried": _carried(food),
        },
        nutrients=NUTRIENTS,
        format_amount=foods.format_amount,
    )


def _carried(food: foods.Food) -> Dict[str, str]:
    """What the form sends back when they save, as the server doesn't keep products."""
    carried = {key: f"{value:g}" for key, value in food.per_100g.items() if value is not None}
    for portion in food.portions:
        carried["pack" if portion.label == "1 pack" else "serving"] = f"{portion.grams:g}"
    return {"name": food.name, **carried}


@bp.post("/barcode/<code>")
def save_barcode(code: str):
    code, form = _code(code), request.form
    day, meal = _day(form.get("day")), _meal(form.get("meal")) or "snacks"
    food = product(code, form)
    if food is None:
        flash("Something was missing, so nothing was saved. Try scanning it again.", "error")
        return redirect(url_for("food.barcode", day=day.isoformat(), meal=meal), code=303)
    choice = form.get("portion", "")
    if choice == "grams":
        grams = _number(form.get("grams"), 0, 0, foods.MAX_GRAMS)
        portion_text = f"{grams:g} g"
    else:
        try:
            portion = food.portion_choices[int(choice)]
        except (ValueError, IndexError):
            portion = food.starting_portion
        count = _number(form.get("count"), 1, 0.25, 50)
        grams = round(portion.grams * count, 1)
        portion_text = foods.serving(portion.label, portion.grams, count)
    if not 0 < grams <= foods.MAX_GRAMS:
        flash(f"Enter an amount between 1 and {foods.MAX_GRAMS:,} grams.", "error")
        carried = {**_carried(food), "day": day.isoformat(), "meal": meal}
        return redirect(url_for("food.barcode_product", code=code, **carried), code=303)
    amounts = food.amounts(grams)
    db.add_food_entry(
        get_db(),
        g.user.id,
        eaten_on=day,
        meal=meal,
        food_id=food.id,
        name=food.name,
        grams=grams,
        portion=portion_text,
        nutrients=amounts,
    )
    flash(f"Added {food.name} to {MEAL_NAMES[meal].lower()} ({grams:g} g, {amounts['kcal']:,.0f} kcal).", "success")
    return redirect(url_for("food.index", day=day.isoformat()) + f"#meal-{meal}", code=303)
