"""Example meals: ideas for what to eat, which you can add to your food log in one tap.

They're in data/meals.txt, made of the same foods as the rest of the food log. So their
calories and macros are added up from those foods, never typed in.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from . import foods

MEALS_FILE = foods.DATA_DIR / "meals.txt"
# What the ideas can be narrowed down to. Snacks are small, so they need less protein to count as high.
WANTS = {"protein": "High protein", "light": "Under 400 kcal", "veggie": "Veggie"}
HIGH_PROTEIN, HIGH_PROTEIN_SNACK, LIGHT = 25, 15, 400


@dataclass(frozen=True)
class Item:
    """One food in a meal, and how much of it."""

    name: str
    food_id: str
    picture: str
    dish: str
    portion: str  # like "1½ cups (351 g)"
    grams: float
    nutrients: Dict[str, Optional[float]]


@dataclass(frozen=True)
class Meal:
    slug: str
    name: str
    meal: str  # breakfast, lunch, dinner or snacks
    picture: str
    about: str
    items: Tuple[Item, ...]
    veggie: bool

    def total(self, key: str) -> float:
        return sum(item.nutrients.get(key) or 0 for item in self.items)

    @property
    def kcal(self) -> int:
        return round(self.total("kcal"))

    @property
    def protein(self) -> int:
        return round(self.total("protein"))

    @property
    def carbs(self) -> int:
        return round(self.total("carbs"))

    @property
    def fat(self) -> int:
        return round(self.total("fat"))

    @property
    def wants(self) -> List[str]:
        """Which of WANTS it is."""
        high = self.protein >= (HIGH_PROTEIN_SNACK if self.meal == "snacks" else HIGH_PROTEIN)
        fits = {"protein": high, "light": self.kcal < LIGHT, "veggie": self.veggie}
        return [want for want in WANTS if fits[want]]

    @property
    def card(self) -> str:
        return f"img/meals/{self.picture}.webp"

    @property
    def photo(self) -> str:
        return f"img/meals/{self.picture}-wide.webp"


def _item(text: str) -> Item:
    label, _, count = text.strip().partition(" x")
    return item(label, float(count))


@functools.lru_cache(maxsize=2048)
def item(label: str, count: float) -> Item:
    """So many of a dish's usual portion."""
    dish, choice = foods.dishes()[label], foods.scan_choices()[label]
    food = foods.get(dish.food_id)
    portion, count = food.portion_choices[choice["portion"]], count * choice["count"]
    grams = round(portion.grams * count, 1)
    return Item(
        name=dish.name,
        food_id=food.id,
        picture=dish.picture,
        dish=label,
        portion=foods.serving(portion.label, portion.grams, count),
        grams=grams,
        nutrients=food.amounts(grams),
    )


@functools.lru_cache(maxsize=1)
def everything() -> Dict[str, Meal]:
    """Every example meal by slug, in the order of the file."""
    found = {}
    for chunk in re.split(r"\n\s*\n", MEALS_FILE.read_text(encoding="utf-8")):
        lines = [line for line in chunk.splitlines() if line.strip() and not line.startswith("#")]
        if not lines:
            continue
        slug, name, meal, picture = (part.strip() for part in lines[0].split("|"))
        parts = {key.strip(): value.strip() for key, _, value in (line.partition(":") for line in lines[1:])}
        items = tuple(_item(item) for item in parts["items"].split(";"))
        found[slug] = Meal(slug, name, meal, picture, parts["about"], items, parts["veggie"] == "yes")
    return found


def ideas(meal: str = "", want: str = "") -> List[Meal]:
    """The example meals for a meal of the day, and for what you're after."""
    return [each for each in everything().values() if meal in ("", each.meal) and (not want or want in each.wants)]


@functools.lru_cache(maxsize=1)
def photos() -> Dict[str, str]:
    """The big photo for each food that has one, by the name of its picture."""
    return {each.picture: each.photo for each in everything().values()}
