"""A week of meals to suit someone: what they eat and avoid, where they live, what they like, and their targets.

Each day starts from the meals that suit them best, then moves the portions up or down until the day comes close
to their calories and protein. Calories and macros are added up from the foods, as everywhere else in the app.

It never plans less than the least calories targets.py would suggest, whatever target someone has typed in.
No database and no Flask here.
"""

from __future__ import annotations

import functools
import itertools
import random
from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

from . import foods, meals
from .forms import name_key as _key
from .personal import REGIONS, Personal

DIET_FILE = foods.DATA_DIR / "diet.txt"
VERSION = 1  # goes up when the meals change enough that saved plans should be made again
SLOTS = {"breakfast": "Breakfast", "lunch": "Lunch", "snack": "Snack", "dinner": "Dinner", "snack2": "Second snack"}
LOGGED_AS = {"breakfast": "breakfast", "lunch": "lunch", "snack": "snacks", "dinner": "dinner", "snack2": "snacks"}
KIND = {"breakfast": "breakfast", "lunch": "main", "dinner": "main", "snack": "snack", "snack2": "snack"}
SCALES = {"breakfast": (0.75, 1.75), "main": (0.75, 2.0), "snack": (0.75, 1.5)}
HUGE_DAY, BIGGER = 3200, 0.75  # from here, plates can be this much bigger still
BIG_DAY, BIG_PROTEIN = 2500, 140  # from here, a second snack
# What's rarely eaten or hard to find somewhere, so it's only suggested to people who say they like it.
RARE = {"south_asia": ("beef", "pork"), "middle_east": ("pork",)}
CONSIDERED = {"breakfast": 5, "main": 7, "snack": 4}


@dataclass(frozen=True)
class DietMeal:
    slug: str
    name: str
    kind: str  # breakfast, main or snack
    cuisines: Tuple[str, ...]  # empty for food from anywhere
    items: Tuple[Tuple[str, float], ...]  # dishes, and how many of the portion each starts with
    tags: FrozenSet[str]
    kcal: float
    protein: float

    def plate(self, scale: float) -> List[meals.Item]:
        return [meals.item(dish, _quarters(count * scale)) for dish, count in self.items]


def _quarters(count: float) -> float:
    return max(0.25, round(count * 4) / 4)


@functools.lru_cache(maxsize=1)
def dish_tags() -> Dict[str, FrozenSet[str]]:
    return _read()[0]


@functools.lru_cache(maxsize=1)
def everything() -> Dict[str, DietMeal]:
    return _read()[1]


@functools.lru_cache(maxsize=1)
def _read() -> Tuple[Dict[str, FrozenSet[str]], Dict[str, DietMeal]]:
    tags: Dict[str, FrozenSet[str]] = {}
    found: Dict[str, DietMeal] = {}
    part = ""
    for line in DIET_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("["):
            part = line
        elif part == "[dishes]":
            dish, _, words = line.partition(":")
            tags[dish.strip()] = frozenset(words.split()) - {"plain"}
        else:
            name, kind, cuisines, listed = (each.strip() for each in line.split("|"))
            items = tuple(
                (dish, float(count)) for dish, _, count in (each.strip().partition(" x") for each in listed.split(";"))
            )
            plate = [meals.item(dish, count) for dish, count in items]
            slug = "-".join(_key(name).replace("'", "").replace(",", "").split())
            found[slug] = DietMeal(
                slug,
                name,
                kind,
                () if cuisines == "any" else tuple(cuisines.split()),
                items,
                frozenset().union(*(tags[dish] for dish, _ in items)),
                sum(item.nutrients.get("kcal") or 0 for item in plate),
                sum(item.nutrients.get("protein") or 0 for item in plate),
            )
    return tags, found


def allowed(answers: Personal) -> List[DietMeal]:
    """Every meal with nothing in it that they don't eat."""
    return [meal for meal in everything().values() if not meal.tags & answers.never]


def suits(meal: DietMeal, answers: Personal) -> float:
    """How well a meal fits what they like. Higher is better."""
    score = 0.0
    usual = REGIONS[answers.region][1] if answers.region in REGIONS else ()
    if meal.cuisines:
        score += 3 if set(meal.cuisines) & set(answers.cuisines) else -2 if answers.cuisines else 0
        score += 1 if set(meal.cuisines) & set(usual) else 0
    else:
        score += 1
    score += 1.5 * min(3, len(meal.tags & set(answers.likes)))
    if "tofu" in meal.tags and "tofu" not in answers.likes and answers.diet not in ("veg", "vegan"):
        score -= 2.5  # few people who eat meat or eggs go for it unasked
    score -= 6 * len(meal.tags & set(RARE.get(answers.region, ())) - set(answers.likes))
    return score


# ---------- Making a day ----------


@dataclass(frozen=True)
class Aim:
    kcal: Optional[int]  # None to use ordinary portions, without counting
    protein: Optional[int] = None


def _range(kind: str, aim: Aim) -> Tuple[float, float]:
    """The least and most of a meal to have, as a share of how it's written."""
    low, high = SCALES[kind]
    return low, high + (BIGGER if (aim.kcal or 0) >= HUGE_DAY else 0)


def _miss(kcal: float, protein: float, aim: Aim) -> float:
    """How far off a day is. 0 is perfect."""
    if not aim.kcal:
        return 0.0
    off = 12 * abs(kcal - aim.kcal) / aim.kcal
    if aim.protein:
        off += 9 * max(0.0, aim.protein - protein) / aim.protein
        off += 4 * max(0.0, protein - 1.2 * aim.protein) / aim.protein  # far more than they need costs carbs
    return off


def _portions(chosen: Sequence[DietMeal], aim: Aim) -> Tuple[List[float], float]:
    """How much of each meal to have, and how far off that leaves the day."""
    scales = [1.0] * len(chosen)
    if not aim.kcal:
        return scales, 0.0
    kcal, protein = sum(meal.kcal for meal in chosen), sum(meal.protein for meal in chosen)
    now = _miss(kcal, protein, aim)
    for _ in range(20):
        best = None
        for at, meal in enumerate(chosen):
            low, high = _range(meal.kind, aim)
            for step in (0.25, -0.25):
                new = scales[at] + step
                if not low <= new <= high:
                    continue
                after = _miss(kcal + step * meal.kcal, protein + step * meal.protein, aim)
                after += 0.15 * (abs(new - 1) - abs(scales[at] - 1))  # rather than one huge plate and one tiny one
                if after < now - 1e-9 and (best is None or after < best[0]):
                    best = (after, at, step)
        if best is None:
            break
        now, at, step = best
        scales[at] += step
        kcal, protein = kcal + step * chosen[at].kcal, protein + step * chosen[at].protein
    return scales, now


def slots_for(aim: Aim) -> List[str]:
    more = bool(aim.kcal and (aim.kcal >= BIG_DAY or (aim.protein or 0) >= BIG_PROTEIN))
    return [slot for slot in SLOTS if more or slot != "snack2"]


def _lean(meal: DietMeal, aim: Aim) -> float:
    """What a meal loses for being short on protein for its calories, when someone needs a lot of it."""
    if not (aim.kcal and aim.protein and meal.kcal):
        return 0.0
    return 7 * min(0.0, (meal.protein / meal.kcal) / (aim.protein / aim.kcal) - 1)


def _day(answers: Personal, aim: Aim, used: Dict[str, int], chance: random.Random) -> List[dict]:
    pool = allowed(answers)
    scored: Dict[str, List[Tuple[float, DietMeal]]] = {}
    for kind, repeat in (("breakfast", 2.5), ("main", 5.0), ("snack", 2.0)):
        rated = [
            (suits(meal, answers) + _lean(meal, aim) + chance.uniform(0, 2.5) - repeat * used.get(meal.slug, 0), meal)
            for meal in pool
            if meal.kind == kind
        ]
        scored[kind] = sorted(rated, key=lambda each: (-each[0], each[1].slug))[: CONSIDERED[kind]]
    slots = slots_for(aim)
    snacks = sum(KIND[slot] == "snack" for slot in slots)
    best: Tuple[float, List[DietMeal], List[float]] = (float("inf"), [], [])
    for breakfast in scored["breakfast"] or [None]:
        for mains in itertools.combinations(scored["main"], min(2, len(scored["main"]))):
            for bites in itertools.combinations(scored["snack"], min(snacks, len(scored["snack"]))):
                picked = [each for each in (breakfast, *mains, *bites) if each]
                chosen = [meal for _, meal in picked]
                scales, off = _portions(chosen, aim)
                total = off - 0.12 * sum(score for score, _ in picked)
                # Two different dinners, not chicken and then more chicken.
                if len(mains) == 2 and mains[0][1].items[0][0] == mains[1][1].items[0][0]:
                    total += 1
                if total < best[0]:
                    best = (total, chosen, scales)
    left = {"breakfast": [], "main": [], "snack": []}
    for meal, scale in zip(best[1], best[2]):
        left[meal.kind].append((meal, scale))
        used[meal.slug] = used.get(meal.slug, 0) + 1
    day = []
    for slot in slots:
        if left[KIND[slot]]:
            meal, scale = left[KIND[slot]].pop(0)
            day.append({"slot": slot, "meal": meal.slug, "scale": scale})
    return day


def make_week(answers: Personal, aim: Aim, seed: int = 0) -> List[List[dict]]:
    """Seven days, Monday first. The same answers and seed always give the same week."""
    chance, used = random.Random(f"diet-{VERSION}-{seed}"), {}
    return [_day(answers, aim, used, chance) for _ in range(7)]


def swap(day: List[dict], at: int, answers: Personal, aim: Aim, passed: Iterable[str]) -> Optional[dict]:
    """The next best meal for one place in a day, with a portion that fits what's left. None if there isn't one."""
    meals_now = everything()
    others = [each for index, each in enumerate(day) if index != at and each["meal"] in meals_now]
    skip = set(passed) | {each["meal"] for each in day}
    kind = KIND[day[at]["slot"]]
    found = [meal for meal in allowed(answers) if meal.kind == kind and meal.slug not in skip]
    if not found:
        return None
    kcal = sum(meals_now[each["meal"]].kcal * each["scale"] for each in others)
    protein = sum(meals_now[each["meal"]].protein * each["scale"] for each in others)
    low, high = _range(kind, aim)

    def fit(meal: DietMeal, scale: float) -> float:
        return _miss(kcal + meal.kcal * scale, protein + meal.protein * scale, aim) + 0.1 * abs(scale - 1)

    scales = [low + 0.25 * n for n in range(int((high - low) / 0.25) + 1)] if aim.kcal else [1.0]
    options = [(fit(meal, scale) - 0.35 * suits(meal, answers), meal.slug, scale) for meal in found for scale in scales]
    _, slug, scale = min(options)
    return {"slot": day[at]["slot"], "meal": slug, "scale": scale}


# ---------- Showing a day ----------


@dataclass(frozen=True)
class Plate:
    slot: str
    meal: DietMeal
    items: List[meals.Item]

    @property
    def title(self) -> str:
        return "Snack" if self.slot == "snack2" else SLOTS[self.slot]

    def total(self, key: str) -> float:
        return sum(item.nutrients.get(key) or 0 for item in self.items)


def plates(day: Sequence[dict]) -> List[Plate]:
    known = everything()
    return [
        Plate(each["slot"], known[each["meal"]], known[each["meal"]].plate(each["scale"]))
        for each in day
        if each["meal"] in known
    ]
