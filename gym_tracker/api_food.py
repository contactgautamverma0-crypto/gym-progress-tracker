"""The food log for the iPhone app: each day, search, portions, meal ideas and targets.

These add to the addresses in api.py, which checks who's asking.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from flask import g, jsonify, request

from . import db, foods, meals, pwa
from .api import bp, keep, problem, seen_already, sent
from .context import get_db, today
from .food_data import NUTRIENTS
from .formatting import asset
from .nutrition import MEAL_NAMES, TARGET_LIMITS, day_photo, photo_of_meal, suggested_protein, totals, week_of
from .targets import Plan

SHOWN = ("kcal", "protein", "carbs", "fat")


def _food_picture(name: str) -> str:
    return asset(f"img/foods/{name}.webp")


def _day(value: object) -> date:
    """The day asked for, or today. Future days aren't allowed."""
    try:
        return min(date.fromisoformat(str(value or "")), today())
    except ValueError:
        return today()


def _numbers(nutrients: Dict[str, Optional[float]]) -> Dict[str, float]:
    return {key: nutrients.get(key) or 0 for key in SHOWN}


def _nutrients(amounts: Dict[str, Optional[float]]) -> List[Dict[str, Any]]:
    """Every nutrient with how much of it there is, or None where USDA has no value."""
    return [
        {
            "key": each.key,
            "name": each.label,
            "unit": each.unit,
            "group": each.group,
            "daily": each.daily_value,
            "decimals": each.decimals,
            "amount": amounts.get(each.key),
        }
        for each in NUTRIENTS
    ]


def _credit(picture: str) -> Optional[str]:
    """Who took a food's photo, for the ones that ask to be named."""
    found = foods.photo_credits().get(picture)
    return f"Photo: {found['credit']}, {found['licence']}" if found else None


def _idea(idea: meals.Meal) -> Dict[str, Any]:
    return {
        "slug": idea.slug,
        "name": idea.name,
        "meal": idea.meal,
        "about": idea.about,
        "card": asset(idea.card),
        "photo": asset(idea.photo),
        "credit": _credit(idea.picture),
        "wants": idea.wants,
        "kcal": idea.kcal,
        "protein": idea.protein,
        "carbs": idea.carbs,
        "fat": idea.fat,
        "items": [
            {
                "food": item.food_id,
                "dish": item.dish or None,
                "name": item.name,
                "picture": _food_picture(item.picture),
                "portion": item.portion,
                "kcal": round(item.nutrients.get("kcal") or 0),
            }
            for item in idea.items
        ],
    }


def plan_card(plan: Optional[Plan], targets: Dict[str, Optional[int]]) -> Optional[Dict[str, Any]]:
    """The daily target suggested for you, and how it was worked out."""
    if plan is None:
        return None
    return {
        "goal": plan.goal.name,
        "resting": plan.resting,
        "used": plan.used,
        "change": plan.change,
        "underweight": plan.underweight,
        "inUse": plan.targets == targets,
        **plan.targets,
    }


@bp.get("/food")
def food_day():
    """One day of the food log, with the week around it."""
    conn, day = get_db(), _day(request.args.get("day"))
    entries = db.food_entries(conn, g.user.id, day)
    pictures = foods.pictures((entry.food_id, entry.name) for entry in entries)
    labels = {(dish.food_id, dish.name): dish.label for dish in foods.dishes().values()}
    targets = db.food_targets(conn, g.user.id)
    monday = day - timedelta(days=day.weekday())
    calories = db.food_calories(conn, g.user.id, monday, monday + timedelta(days=6))
    added = totals(entries)
    plan = g.user.plan(today())
    return jsonify(
        day=day.isoformat(),
        week=[
            {"day": each["day"].isoformat(), "kcal": each["kcal"], "done": each["done"], "over": each["over"]}
            for each in week_of(day, calories, targets["kcal"])
        ],
        cover=asset(day_photo(entries, pictures, day)),
        meals=[
            {
                "key": meal,
                "name": name,
                "entries": [
                    {
                        "id": entry.id,
                        "food": entry.food_id,
                        "dish": labels.get((entry.food_id, entry.name)),
                        "name": entry.name,
                        "picture": _food_picture(pictures[(entry.food_id, entry.name)]),
                        "portion": entry.portion,
                        "scanned": entry.scanned,
                        **_numbers(entry.nutrients),
                    }
                    for entry in entries
                    if entry.meal == meal
                ],
            }
            for meal, name in MEAL_NAMES.items()
        ],
        totals=_numbers(added),
        nutrients=_nutrients(added),
        missing=any(value is None for entry in entries for value in entry.nutrients.values()),
        targets=targets,
        plan=plan_card(plan, targets),
        hint=None if plan else suggested_protein(g.user.bodyweight),
    )


@bp.get("/food/photo")
def food_photo():
    """What goes on a photo of a meal, and the meals to choose from. ``of`` is like "2026-12-27:lunch"."""
    day, _, meal = request.args.get("of", "").partition(":")
    found = photo_of_meal(day or None, meal)
    if found is None:
        return problem(404, "Log some food first. Then you can put its calories and protein on a photo.")
    photo, choices, chosen = found
    return jsonify(photo=photo, choices=choices, chosen=chosen)


@bp.get("/food/search")
def food_search():
    query = request.args.get("q", "").strip()[:80]
    return jsonify(
        foods=[
            {
                "food": hit.id,
                "dish": hit.dish or None,
                "name": hit.name,
                "picture": _food_picture(hit.picture),
                "portion": hit.portion_text,
                "kcal": hit.portion_kcal,
            }
            for hit in (foods.search(query) if query else foods.popular())
        ]
    )


@bp.get("/food/item/<food_id>")
def food_item(food_id: str):
    """One food: its portions, and what's in 100 g of it. ``dish`` is the name it was found by, like "schnitzel"."""
    food, dish = foods.get(food_id), foods.scanned_dish(request.args.get("dish"))
    if food is None:
        return problem(404, "That food isn't in the list any more.")
    dish = dish if dish and dish.food_id == food.id else None
    choices = food.portion_choices
    portion, count = choices.index(food.starting_portion), 1.0
    if dish:  # its own starting portion, like 6 pieces of sushi
        start = foods.scan_choices()[dish.label]
        portion, count = start["portion"], start["count"]
    picture = dish.picture if dish else food.picture
    return jsonify(
        food=food.id,
        dish=dish.label if dish else None,
        name=dish.name if dish else food.name,
        usdaName=food.usda_name,
        note=dish.note if dish else "",
        recipe=food.from_recipe,
        picture=_food_picture(picture),
        credit=_credit(picture),
        nutrients=_nutrients(food.per_100g),
        portions=[{"name": foods.tidy(each.label), "text": each.text, "grams": each.grams} for each in choices],
        portion=portion,
        count=count,
    )


def _number(value: object, low: float, high: float) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        return None
    return float(value)


@bp.post("/food/entries")
def add_food():
    """Log a food: a portion and how many of it, or just the grams."""
    body = sent()
    before = seen_already(str(body.get("id", "")))
    if before is not None:
        return before
    food = foods.get(str(body.get("food", "")))
    if food is None:
        return problem(404, "That food isn't in the list any more.")
    choices, at = food.portion_choices, body.get("portion")
    if type(at) is int and 0 <= at < len(choices):
        count = _number(body.get("count"), 0.25, 50)
        if count is None:
            return problem(422, "Choose how many, from a quarter to 50.")
        grams, portion = round(choices[at].grams * count, 1), foods.serving(choices[at].label, choices[at].grams, count)
    else:
        grams = round(_number(body.get("grams"), 0.1, foods.MAX_GRAMS) or 0, 1)
        portion = f"{grams:g} g"
    if not 0 < grams <= foods.MAX_GRAMS:
        return problem(422, f"Enter an amount between 1 and {foods.MAX_GRAMS:,} grams.")
    dish = foods.scanned_dish(str(body.get("dish") or ""))
    name = dish.name if dish and dish.food_id == food.id else food.name
    meal, nutrients = body.get("meal"), food.amounts(grams)
    meal = meal if meal in MEAL_NAMES else "snacks"
    db.add_food_entry(
        get_db(),
        g.user.id,
        eaten_on=_day(body.get("day")),
        meal=meal,
        food_id=food.id,
        name=name,
        grams=grams,
        portion=portion,
        nutrients=nutrients,
        scanned=body.get("scanned") is True and dish is not None,
    )
    return keep(body["id"], name=name, meal=MEAL_NAMES[meal], kcal=round(nutrients.get("kcal") or 0))


@bp.delete("/food/entries/<int:entry_id>")
def delete_food(entry_id: int):
    if not db.delete_food_entry(get_db(), g.user.id, entry_id):
        return problem(404, "That's already gone.")
    return jsonify(done=True)


@bp.put("/food/targets")
def food_targets():
    """Set the daily targets. One that's left out is just tracked. ``suggested`` uses the ones worked out for you."""
    body, values = sent(), {}
    if body.get("suggested") is True:
        plan = g.user.plan(today())
        if plan is None:
            return problem(422, "Add your age, height, weight, activity and goal first.")
        values = plan.targets
    else:
        for key, (low, high) in TARGET_LIMITS.items():
            asked = _number(body.get(key), low, high)
            values[key] = None if asked is None else round(asked)
            if asked is None and body.get(key) is not None:
                name = "Calories" if key == "kcal" else key.capitalize()
                return problem(422, f"{name} should be between {low:,} and {high:,}.")
    db.set_food_targets(get_db(), g.user.id, values)
    return jsonify(targets=values)


@bp.get("/food/scanner")
def food_scanner():
    """The food scanner's files, for the phone to keep, and how well it does. A file's version is new when it is."""
    model = pwa.food_model()
    if model is None:
        return problem(404, "The food scanner isn't set up on this website yet.")
    metrics = model["metrics"]
    return jsonify(
        foods=model["foods"],
        photos=metrics.get("photos"),
        first=metrics.get("top1"),
        firstFive=metrics.get("top5"),
        files=pwa.scanner_files(model),
    )


@bp.get("/food/ideas")
def food_ideas():
    return jsonify(
        ideas=[_idea(idea) for idea in meals.everything().values()],
        wants=[{"key": key, "name": name} for key, name in meals.WANTS.items()],
    )


@bp.post("/food/ideas/<slug>")
def add_idea(slug: str):
    """Log everything in an example meal at once."""
    body, idea = sent(), meals.everything().get(slug)
    before = seen_already(str(body.get("id", "")))
    if before is not None:
        return before
    if idea is None:
        return problem(404, "That idea isn't there any more.")
    meal = body.get("meal") if body.get("meal") in MEAL_NAMES else idea.meal
    for item in idea.items:
        db.add_food_entry(
            get_db(),
            g.user.id,
            eaten_on=_day(body.get("day")),
            meal=meal,
            food_id=item.food_id,
            name=item.name,
            grams=item.grams,
            portion=item.portion,
            nutrients=item.nutrients,
        )
    return keep(body["id"], name=idea.name, meal=MEAL_NAMES[meal], kcal=idea.kcal)
