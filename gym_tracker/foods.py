"""The nutrition database: look up foods, their portions and nutrients, and search them.

The data is USDA's, built into gym_tracker/data/foods.sqlite by tools/build_food_db.py.
Values are per 100 g; amounts() scales them to what you ate.
"""

from __future__ import annotations

import functools
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from .food_data import (
    BY_KEY,
    COMMON_FOODS,
    HIDDEN_INGREDIENTS,
    INGREDIENT_CLASSES,
    INGREDIENT_PREFIX,
    NUTRIENTS,
    SCAN_CLASSES,
    ScanClass,
)

DATA_PATH = Path(__file__).parent / "data" / "foods.sqlite"
MAX_GRAMS = 5000

# Australian words for things USDA names differently. Each word also matches its alternatives.
SYNONYMS: Dict[str, Tuple[str, ...]] = {
    "yoghurt": ("yogurt",),
    "prawn": ("shrimp",),
    "prawns": ("shrimp",),
    "capsicum": ("peppers sweet", "pepper"),
    "mince": ("ground",),
    "coriander": ("cilantro",),
    "rockmelon": ("cantaloupe",),
    "chips": ("fries", "chips"),
    "lollies": ("candies", "candy"),
    "biscuit": ("cookie", "crackers"),
    "biscuits": ("cookies", "crackers"),
    "porridge": ("oats",),
    "wholemeal": ("whole wheat",),
    "aubergine": ("eggplant",),
    "courgette": ("zucchini",),
    "beetroot": ("beets",),
    "silverbeet": ("chard",),
    "spud": ("potato",),
    "snags": ("sausage",),
    "snag": ("sausage",),
}


@dataclass(frozen=True)
class Portion:
    label: str
    grams: float

    @property
    def text(self) -> str:
        if self.label.endswith(" g)") or self.label == "100 g":
            return self.label
        return f"{self.label} ({_grams(self.grams)} g)"


@dataclass(frozen=True)
class Food:
    id: str
    name: str
    usda_name: str
    source: str
    category: str
    per_100g: Dict[str, Optional[float]]
    portions: Tuple[Portion, ...]
    default_portion: int

    @property
    def portion_choices(self) -> Tuple[Portion, ...]:
        """USDA's household portions, then 100 g."""
        return self.portions + (Portion("100 g", 100.0),)

    @property
    def starting_portion(self) -> Portion:
        choices = self.portion_choices
        return choices[self.default_portion] if 0 <= self.default_portion < len(choices) else choices[-1]

    def amounts(self, grams: float) -> Dict[str, Optional[float]]:
        """Nutrients in this many grams. None where USDA has no value."""
        return {key: (None if value is None else value * grams / 100) for key, value in self.per_100g.items()}

    def find_portion(self, word: str) -> int:
        """Index of the first portion whose label has this word, or -1."""
        if not word:
            return -1
        word = word.lower()
        return next((i for i, portion in enumerate(self.portion_choices) if word in portion.label.lower()), -1)


@dataclass(frozen=True)
class Hit:
    id: str
    name: str
    source: str
    kcal_per_100g: Optional[float]
    portion: Optional[Portion]

    @property
    def portion_kcal(self) -> Optional[float]:
        if self.kcal_per_100g is None:
            return None
        grams = self.portion.grams if self.portion else 100
        return self.kcal_per_100g * grams / 100


def _grams(value: float) -> str:
    return f"{value:.0f}" if value >= 10 or value == int(value) else f"{value:.1f}"


@functools.lru_cache(maxsize=1)
def _connection(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def connection() -> sqlite3.Connection:
    return _connection(str(DATA_PATH))


def available() -> bool:
    return DATA_PATH.exists()


def get(food_id: str) -> Optional[Food]:
    if not re.fullmatch(r"(sr|fndds)-\d{4,8}", food_id or ""):
        return None
    conn = connection()
    row = conn.execute("SELECT * FROM foods WHERE id = ?", (food_id,)).fetchone()
    if row is None:
        return None
    portions = tuple(
        Portion(portion["label"], portion["grams"])
        for portion in conn.execute("SELECT label, grams FROM portions WHERE food_id = ? ORDER BY seq", (food_id,))
    )
    default = row["default_portion"]
    return Food(
        id=row["id"],
        name=row["name"],
        usda_name=row["usda_name"],
        source=row["source"],
        category=row["category"],
        per_100g={nutrient.key: row[nutrient.key] for nutrient in NUTRIENTS},
        portions=portions,
        default_portion=default if default >= 0 else len(portions),
    )


def _words(query: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", (query or "").lower())[:8]


def search(query: str, limit: int = 30) -> List[Hit]:
    """Foods whose names have every word searched for, everyday foods first."""
    words = _words(query)
    if not words:
        return popular(limit)
    clauses, params = [], []
    for word in words:
        options = (word,) + SYNONYMS.get(word, ())
        clauses.append("(" + " OR ".join("(' ' || search) LIKE ?" for _ in options) + ")")
        params.extend(f"% {option}%" for option in options)
    rows = (
        connection()
        .execute(
            "SELECT f.id, f.name, f.source, f.kcal, f.popularity, f.default_portion, p.label, p.grams "
            "FROM foods f LEFT JOIN portions p ON p.food_id = f.id AND p.seq = f.default_portion "
            f"WHERE {' AND '.join(clauses)} LIMIT 400",
            params,
        )
        .fetchall()
    )
    first = words[0]

    def rank(row) -> tuple:
        name = row["name"].lower()
        return (
            -row["popularity"],
            0 if name.startswith(first) else 1,
            0 if row["source"].startswith("FNDDS") else 1,  # foods as eaten read better
            len(name),
        )

    return [_hit(row) for row in sorted(rows, key=rank)[:limit]]


def popular(limit: int = 30) -> List[Hit]:
    ids = [food.id for food in sorted(COMMON_FOODS, key=lambda food: -food.popularity)][:limit]
    return [hit for hit in (lookup_hit(food_id) for food_id in ids) if hit]


def lookup_hit(food_id: str) -> Optional[Hit]:
    row = (
        connection()
        .execute(
            "SELECT f.id, f.name, f.source, f.kcal, p.label, p.grams FROM foods f "
            "LEFT JOIN portions p ON p.food_id = f.id AND p.seq = f.default_portion WHERE f.id = ?",
            (food_id,),
        )
        .fetchone()
    )
    return _hit(row) if row else None


def _hit(row) -> Hit:
    portion = Portion(row["label"], row["grams"]) if row["label"] else None
    return Hit(row["id"], row["name"], row["source"], row["kcal"], portion)


def scan_class(label: str) -> Optional[ScanClass]:
    """A dish label like "pizza", or a food the model saw, like "ingredient:rice"."""
    label = label or ""
    if label.startswith(INGREDIENT_PREFIX):
        return INGREDIENT_CLASSES.get(label[len(INGREDIENT_PREFIX) :])
    return SCAN_CLASSES.get(label)


def scan_choices(labels: Sequence[str], ingredients: bool = False) -> Dict[str, dict]:
    """What the scanner shows for each label the model knows: food, starting portion and calories.

    With ingredients=True, the labels are foods the model can see (FoodSeg103's), and garnishes
    like garlic are left out, so the scanner never offers them.
    """
    classes = INGREDIENT_CLASSES if ingredients else SCAN_CLASSES
    prefix = INGREDIENT_PREFIX if ingredients else ""
    out = {}
    for label in labels:
        if ingredients and label in HIDDEN_INGREDIENTS:
            continue
        scan = classes.get(label)
        food = get(scan.food_id) if scan else None
        if scan is None or food is None:
            if not ingredients:
                out[label] = {"name": label.replace("_", " ").capitalize(), "search": label.replace("_", " ")}
            continue
        index = food.find_portion(scan.portion_word)
        portion = food.portion_choices[index] if index >= 0 else food.starting_portion
        index = index if index >= 0 else food.portion_choices.index(portion)
        grams = portion.grams * scan.count
        kcal = food.per_100g["kcal"]
        out[label] = {
            "name": scan.name,
            "scan": prefix + label,
            "food": food.id,
            "portion": index,
            "count": scan.count,
            "serving": (f"{scan.count:g} × " if scan.count != 1 else "") + portion.text,
            "kcal": None if kcal is None else round(kcal * grams / 100),
            "note": scan.note,
        }
    return out


def format_amount(key: str, value: Optional[float]) -> str:
    if value is None:
        return "–"
    nutrient = BY_KEY[key]
    decimals = nutrient.decimals
    if value and abs(value) < 1 and nutrient.unit in ("g", "mg", "µg") and decimals == 0:
        decimals = 1
    return f"{value:,.{decimals}f}"
