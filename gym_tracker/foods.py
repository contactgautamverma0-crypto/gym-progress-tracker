"""The nutrition database: look up foods, their portions, nutrients and pictures, and search them.

The data is USDA's, built into gym_tracker/data/foods.sqlite by tools/build_food_db.py. Dishes USDA
doesn't have are worked out from a typical recipe by tools/build_recipes.py, and the pictures are
matched by tools/build_food_pictures.py. Values are per 100 g; amounts() scales them to what you ate.

data/dishes.csv lists the foods the scanner knows, with the food to log for each.
"""

from __future__ import annotations

import csv
import functools
import re
import sqlite3
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from .food_data import BY_KEY, COMMON_FOODS, NUTRIENTS

DATA_DIR = Path(__file__).parent / "data"
DATA_PATH = DATA_DIR / "foods.sqlite"
MAX_GRAMS = 5000
ANY_FOOD = "i/generic"  # the picture for a food without its own
RECIPE = "Recipe"  # the source of dishes worked out from a typical recipe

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


# USDA's portion labels are written for researchers. These patterns turn them into what people say.
TIDY_PORTIONS = [
    (re.compile(pattern, re.IGNORECASE), instead)
    for pattern, instead in [
        (r"\s*\((approx|about|yield|include|not packed)[^()]*\)", ""),
        (r"\s*\([^()]*(\"| dia)[^()]*\)", ""),
        (r"\s*\(\d+(\.\d+)? (oz|g)\)", ""),
        (r",? (NFS|NS as to [a-z ]+|any size)\b", ""),
        (r"^(1 cup).* not packed$", r"\1"),
        (r"^1 serving 8 fl oz.*", "1 glass"),
        (r"^1 (100 calorie package|small single serving bag)$", "1 small bag"),
        (r"^1 single serving container$", "1 single-serve tub"),
        (r"^1 individual container$", "1 small tub"),
        (r"^1 (snack size )?container$", "1 tub"),
        (r"^1 pouch/regular size$", "1 regular bar"),
        (r"^1 snack size/pouch/regular size$", "1 regular bag"),
        (r"^1 bun-size or griller link$", "1 sausage"),
        (r"^1 medium chappatti or roti$", "1 medium roti"),
        (r"^1 medium/regular/sandwich size roll$", "1 medium roll"),
        (r"^1 regular or small piece/slice, 2\+ layer cake$", "1 regular slice"),
        (r"^1 (small|medium|large|regular)[ /]?(or |and )?(small|medium|regular|thin|thick)\b", r"1 \1"),
        (r"\bpiece or stick\b", "stick"),
        (r"\b(piece/slice|slice/chunk)\b", "slice"),
        (r"^1 item$", "1 piece"),
        (r"^1/2 slice$", "1 half slice"),
        (r"^1 Calizza$", "1 small calzone"),
        (r"^Typical serving$", "1 serving"),
        (r"^Guideline amount per sandwich$", "1 sandwich's worth"),
    ]
]
FRACTIONS = {0.25: "\u00bc", 0.5: "\u00bd", 0.75: "\u00be"}
SIZES = {"small", "medium", "large", "regular", "miniature", "whole", "extra"}  # words with no plural


@functools.lru_cache(maxsize=4096)
def tidy(label: str) -> str:
    """A portion label as people say it: "1 piece/slice, any size" is "1 slice"."""
    for pattern, instead in TIDY_PORTIONS:
        label = pattern.sub(instead, label)
    return label.strip() or "1 serving"


def _plural(word: str) -> str:
    if word.lower() in SIZES or word.endswith("s"):
        return word
    if re.search(r"[^aeiou]y$", word):
        return word[:-1] + "ies"
    if re.search(r"(x|ch|sh|potato|tomato|mango)$", word):
        return word + "es"
    return word[:-1] + "ves" if word.endswith("loaf") else word + "s"


def serving(label: str, grams: float, count: float = 1) -> str:
    """How much of a food, like "2 cups (496 g)" or "\u00bd cup (120 g)"."""
    total = f"{_grams(grams * count)} g"
    if label == "100 g" or re.fullmatch(r"\d+(\.\d+)? oz", label):
        return total
    text = tidy(label)
    if count != 1:
        whole = int(count)
        amount = (str(whole) if whole else "") + FRACTIONS.get(count - whole, "")
        if not amount or (count - whole and count - whole not in FRACTIONS):
            amount = f"{count:g}"
        named = re.match(r"1 (.*?)(,| \(| with| without| of|$)", text)
        if named:
            words = named.group(1).split(" ")
            if count > 1:
                words[-1] = _plural(words[-1])
            text = f"{amount} {' '.join(words)}{text[named.end(1) :]}"
        else:
            text = f"{amount} \u00d7 {text}"
    return f"{text} ({total})"


@dataclass(frozen=True)
class Portion:
    label: str
    grams: float

    @property
    def text(self) -> str:
        return serving(self.label, self.grams)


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
    picture: str = ANY_FOOD

    @property
    def from_recipe(self) -> bool:
        """Worked out from a typical recipe, as USDA doesn't have this dish."""
        return self.source == RECIPE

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
    picture: str = ANY_FOOD
    dish: str = ""  # the label of the dish it was found as, like "schnitzel"
    count: float = 1  # how many of the portion

    @property
    def portion_text(self) -> str:
        return serving(self.portion.label, self.portion.grams, self.count) if self.portion else "100 g"

    @property
    def portion_kcal(self) -> Optional[float]:
        if self.kcal_per_100g is None:
            return None
        grams = self.portion.grams if self.portion else 100
        return self.kcal_per_100g * grams * self.count / 100


def _grams(value: float) -> str:
    return f"{value:.0f}" if value >= 10 or value == int(value) else f"{value:.1f}"


@functools.lru_cache(maxsize=32)
def _connection(path: str, thread: int) -> sqlite3.Connection:
    """One for each thread, because two asking the same one at the same moment is an error.

    A thread's number is used again once it has finished, so its connection is too.
    """
    conn = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def connection() -> sqlite3.Connection:
    return _connection(str(DATA_PATH), threading.get_ident())


def available() -> bool:
    return DATA_PATH.exists()


def get(food_id: str) -> Optional[Food]:
    if not re.fullmatch(r"(sr|fndds|mix)-\d{4,8}", food_id or ""):
        return None
    conn = connection()
    row = conn.execute(
        "SELECT f.*, p.name AS picture FROM foods f LEFT JOIN pictures p ON p.food_id = f.id WHERE f.id = ?", (food_id,)
    ).fetchone()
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
        picture=row["picture"] or ANY_FOOD,
    )


def pictures(logged: Iterable[Tuple[str, str]]) -> Dict[Tuple[str, str], str]:
    """The picture for each logged food, given as (food id, name). A dish keeps its own picture."""
    items = list(dict.fromkeys(logged))
    ids = list({food_id for food_id, _ in items})
    marks = ", ".join("?" * len(ids))
    rows = connection().execute(f"SELECT food_id, name FROM pictures WHERE food_id IN ({marks})", ids).fetchall()
    found = {row["food_id"]: row["name"] for row in rows}
    named = {(dish.food_id, dish.name): dish.picture for dish in dishes().values()}
    return {item: named.get(item) or found.get(item[0], ANY_FOOD) for item in items}


def _words(query: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", (query or "").lower())[:8]


def search(query: str, limit: int = 30) -> List[Hit]:
    """Foods whose names have every word searched for: everyday foods, then dishes, then all the rest."""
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
            "SELECT f.id, f.name, f.source, f.kcal, f.popularity, f.default_portion, p.label, p.grams, "
            "pic.name AS picture FROM foods f "
            "LEFT JOIN portions p ON p.food_id = f.id AND p.seq = f.default_portion "
            "LEFT JOIN pictures pic ON pic.food_id = f.id "
            f"WHERE {' AND '.join(clauses)} ORDER BY f.popularity DESC, length(f.name) LIMIT 400",
            params,
        )
        .fetchall()
    )
    first = words[0]
    everyday = {food.id for food in COMMON_FOODS}

    def rank(row) -> tuple:
        name = row["name"].lower()
        return (
            -row["popularity"],
            0 if name.startswith(first) else 1,
            0 if row["source"].startswith("FNDDS") else 1,  # foods as eaten read better
            len(name),
        )

    rows.sort(key=rank)
    top = [_hit(row) for row in rows if row["id"] in everyday]
    found = {hit.id for hit in top}
    dish_hits = [hit for hit in _dish_hits(words) if hit.id not in found]
    found.update(hit.id for hit in dish_hits)
    return (top + dish_hits + [_hit(row) for row in rows if row["id"] not in found])[:limit]


def _dish_hits(words: List[str]) -> List[Hit]:
    """Dishes by the names people use, like "schnitzel", which USDA calls fried chicken breast."""
    hits: Dict[str, Hit] = {}
    for label, dish in _dishes_to_search():
        text = " " + " ".join(re.findall(r"[a-z0-9]+", f"{dish.name} {label}".lower()))
        if not all(any(f" {option}" in text for option in (word,) + SYNONYMS.get(word, ())) for word in words):
            continue
        food = get(dish.food_id)
        if food and dish.name not in hits:
            portion = food.portion_choices[scan_choices()[label]["portion"]]
            hits[dish.name] = Hit(
                food.id, dish.name, food.source, food.per_100g["kcal"], portion, dish.picture, label, dish.count
            )
    query = " ".join(words)
    return sorted(hits.values(), key=lambda hit: (hit.name.lower() != query, not hit.name.lower().startswith(words[0])))


@functools.lru_cache(maxsize=1)
def _dishes_to_search() -> List[Tuple[str, Dish]]:
    """Plain foods first, like chicken thighs and rice, then the dishes made from them."""
    everything = list(dishes().items())
    start = next(i for i, (label, _) in enumerate(everything) if label == "chicken_breast")
    return everything[start:] + everything[:start]


def popular(limit: int = 30) -> List[Hit]:
    ids = [food.id for food in sorted(COMMON_FOODS, key=lambda food: -food.popularity)][:limit]
    return [hit for hit in (lookup_hit(food_id) for food_id in ids) if hit]


def quick_list() -> List[Tuple[Hit, str]]:
    """Everyday foods, then every dish, each with the other names for it. The phone keeps these to search itself."""
    names = {food.id: " | ".join(food.aliases) for food in COMMON_FOODS}
    found = [(hit, names[hit.id]) for hit in popular(len(COMMON_FOODS))]
    # "Chicken breast, cooked" is there, so the scanner's "Chicken breast" would be the same thing twice.
    seen = {name for hit, _ in found for name in (hit.name.lower(), hit.name.lower().split(",")[0])}
    for label, dish in _dishes_to_search():
        food = get(dish.food_id) if dish.food_id else None
        if food is None or dish.name.lower() in seen:
            continue
        seen.add(dish.name.lower())
        portion = food.portion_choices[scan_choices()[label]["portion"]]
        kcal = food.per_100g["kcal"]
        hit = Hit(food.id, dish.name, food.source, kcal, portion, dish.picture, label, dish.count)
        found.append((hit, label.replace("_", " ")))
    return [(hit, _also(hit.name, other)) for hit, other in found]


def _also(name: str, other: str) -> str:
    """Other names for a food, with the Australian words for what's in it."""
    text = f" {' '.join(_all_words(f'{name} {other}'))} "
    extra = [word for word, options in SYNONYMS.items() if any(f" {option}" in text for option in options)]
    return "|".join(filter(None, [*(each.strip() for each in other.split("|")), *extra]))


def _all_words(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def lookup_hit(food_id: str) -> Optional[Hit]:
    row = (
        connection()
        .execute(
            "SELECT f.id, f.name, f.source, f.kcal, p.label, p.grams, pic.name AS picture FROM foods f "
            "LEFT JOIN portions p ON p.food_id = f.id AND p.seq = f.default_portion "
            "LEFT JOIN pictures pic ON pic.food_id = f.id WHERE f.id = ?",
            (food_id,),
        )
        .fetchone()
    )
    return _hit(row) if row else None


def _hit(row) -> Hit:
    portion = Portion(row["label"], row["grams"]) if row["label"] else None
    return Hit(row["id"], row["name"], row["source"], row["kcal"], portion, row["picture"] or ANY_FOOD)


@dataclass(frozen=True)
class Dish:
    """Something the scanner can recognise, and what to log for it."""

    label: str
    name: str  # as people say it
    food_id: str  # blank when no food in the database is close
    portion_word: str  # start with the portion whose label has this word, like "piece"
    count: float  # how many of that portion, like 6 pieces of sushi
    note: str  # shown when the database only has a close match, or something is left out
    picture: str


@functools.lru_cache(maxsize=1)
def dishes() -> Dict[str, Dish]:
    """Everything the scanner can recognise, by label, in the order of data/dishes.csv."""
    with open(DATA_DIR / "dishes.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    return {
        row["label"]: Dish(
            row["label"],
            row["name"],
            row["food"],
            row["portion"],
            float(row["count"] or 1),
            row["note"],
            row["picture"],
        )
        for row in rows
    }


def scanned_dish(label: Optional[str]) -> Optional[Dish]:
    """The dish with this label, if the scanner knows it and there's a food to log."""
    dish = dishes().get(label or "")
    return dish if dish and dish.food_id else None


@functools.lru_cache(maxsize=1)
def scan_choices() -> Dict[str, dict]:
    """What the scanner shows for each dish: the food to log, its starting portion and its calories."""
    out = {}
    for label, dish in dishes().items():
        choice = {"name": dish.name, "picture": dish.picture}
        food = get(dish.food_id) if dish.food_id else None
        if food:
            index = food.find_portion(dish.portion_word)
            if index < 0:
                index = food.portion_choices.index(food.starting_portion)
            portion, kcal = food.portion_choices[index], food.per_100g["kcal"]
            choice.update(
                food=food.id,
                portion=index,
                count=dish.count,
                serving=serving(portion.label, portion.grams, dish.count),
                kcal=None if kcal is None else round(kcal * portion.grams * dish.count / 100),
            )
        out[label] = choice
    return out


@functools.lru_cache(maxsize=1)
def photo_credits() -> Dict[str, dict]:
    """Who took each food photo, its licence and where it's from."""
    with open(DATA_DIR / "food_photos.csv", encoding="utf-8", newline="") as file:
        return {row["picture"]: row for row in csv.DictReader(file)}


def format_amount(key: str, value: Optional[float]) -> str:
    if value is None:
        return "–"
    nutrient = BY_KEY[key]
    decimals = nutrient.decimals
    if value and abs(value) < 1 and nutrient.unit in ("g", "mg", "µg") and decimals == 0:
        decimals = 1
    return f"{value:,.{decimals}f}"
