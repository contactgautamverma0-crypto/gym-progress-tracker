"""Gives every food in the app a picture.

    python tools/build_food_pictures.py                  # match the foods to the pictures we have
    python tools/build_food_pictures.py --sources DIR    # and cut the pictures out of the originals again

Where a free photo of a food exists, the app shows it: gym_tracker/data/food_photos.csv says where each
one is from, who took it, its licence, and which part of it to use. Every other food gets a 3D icon, from
ingredient-icons (CC0) or Microsoft's Fluent emoji (MIT).

USDA names foods like "Chicken, broilers or fryers, drumstick, meat only, raw". The first part says what
the food is, so tools/food_pictures/main_food.txt picks from that, and any_part.txt matches the rest.
The dishes in gym_tracker/data/dishes.csv name their own picture. The matches go into the `pictures`
table of gym_tracker/data/foods.sqlite.

DIR holds the originals in folders: umami, jetsnack, themes, mui, recipes, malaysian and grocery for the
photos, then ingredient-icons and fluent-emoji for the icons.
"""

from __future__ import annotations

import argparse
import csv
import re
import sqlite3
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "gym_tracker" / "data"
RULES = Path(__file__).resolve().parent / "food_pictures"
OUT = ROOT / "gym_tracker" / "static" / "img" / "foods"
PHOTO, ICON = 240, 128  # pixels a side

# Dishes whose name can come after another food, like "Chicken fillet sandwich".
ANYWHERE = {
    "pizza", "burger", "halloumi_burger", "toastie", "quesadilla", "lasagna", "ravioli", "stroganoff", "paella",
    "meatballs", "mee_goreng", "waffles", "french_toast", "pancakes", "e/sandwich", "e/hot-dog", "e/burrito",
    "e/taco", "e/tamale", "e/sushi", "i/chicken-gyoza", "i/vegetable-spring-roll",
}  # fmt: skip
# The picture for a food nothing else matches.
CATEGORIES = {
    "Beef Products": "i/beef-steak", "Baked Products": "bread_loaf",
    "Vegetables and Vegetable Products": "i/vegetables",
    "Soups, Sauces, and Gravies": "e/pot-of-food", "Lamb, Veal, and Game Products": "i/lamb",
    "Poultry Products": "i/whole-chicken", "Legumes and Legume Products": "i/legumes", "Beverages": "i/drinks",
    "Fruits and Fruit Juices": "i/fruits", "Sweets": "jelly_beans", "Breakfast Cereals": "i/breakfast-cereal",
    "Pork Products": "i/pork", "Dairy and Egg Products": "i/dairy", "Finfish and Shellfish Products": "i/seafood",
    "Fats and Oils": "i/oils-and-fats", "Cereal Grains and Pasta": "i/grains", "Snacks": "i/cracker",
    "Sausages and Luncheon Meats": "i/charcuterie", "Nut and Seed Products": "i/nuts-and-seeds",
    "Spices and Herbs": "i/spices", "Meals, Entrees, and Side Dishes": "e/pot-of-food", "Coffee": "black_coffee",
    "Fish": "grilled_fish", "Shellfish": "i/seafood", "Lamb, goat, game": "i/meats",
    "Beef, excludes ground": "i/beef-steak",
    "Ground beef": "i/minced-beef", "Meat mixed dishes": "e/shallow-pan-of-food",
    "Poultry mixed dishes": "e/shallow-pan-of-food", "Seafood mixed dishes": "e/shallow-pan-of-food",
    "Stir-fry and soy-based sauce mixtures": "beef_stir_fry", "Chicken, whole pieces": "fried_chicken",
    "Sausages": "i/sausage", "Cold cuts and cured meats": "i/cured-sausage", "Liver and organ meats": "i/meats",
    "Burgers": "burger", "Frankfurter sandwiches": "e/hot-dog", "Doughnuts, sweet rolls, pastries": "donut",
    "Biscuits, muffins, quick breads": "i/bread-roll", "Cookies and brownies": "oat_cookies",
    "Cakes and pies": "i/desserts", "Rice": "i/rice", "Other Mexican mixed dishes": "e/burrito",
    "Pasta mixed dishes, excludes macaroni and cheese": "tomato_pasta", "Soups": "e/pot-of-food",
    "Blueberries and other berries": "blueberries", "Other fruits and fruit salads": "i/fruits",
    "Mustard and other condiments": "i/condiments", "Mashed potatoes and white potato mixtures": "mashed_potato",
    "Other starchy vegetables": "i/potato", "Other dark green vegetables": "i/leafy-greens",
    "Other vegetables and combinations": "i/vegetables", "Vegetable dishes": "i/vegetables",
    "Fried vegetables": "e/fried-shrimp", "Butter and animal fats": "i/butter",
    "Salad dressings and vegetable oils": "i/salad-dressing", "Jams, syrups, toppings": "i/syrup",
    "Gelatins, ices, sorbets": "e/shaved-ice", "Pudding": "i/creme-caramel",
    "Candy not containing chocolate": "jelly_beans",
    "Fruit drinks": "i/fruit-juice", "Smoothies and grain drinks": "smoothie",
    "Ice cream and frozen dairy desserts": "i/ice-cream", "Cheese": "cheese",
}  # fmt: skip
MIXED = {name for name in CATEGORIES if "mixed dishes" in name or "mixtures" in name} | {"Vegetable dishes"}
ANYTHING = "i/generic"
SKIP = re.compile(
    r"^(fast foods?|beverages?|restaurant|family style|chinese|italian|mexican|latino|snacks?|usda commodity"
    r"|school lunch)$"
)


def clean(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[,;()'’/]", " ", name.lower())).strip()


def parts(name: str) -> list[str]:
    """The name split at its commas, without brand names (in capitals) and words like "Fast foods"."""
    out = []
    for part in re.sub(r"\([^)]*\)", " ", name).split(","):
        words = [w for w in part.split() if not (len(re.sub(r"[^A-Za-z]", "", w)) > 1 and w == w.upper() != w.lower())]
        text = clean(" ".join(words))
        if text and not SKIP.match(text):
            out.append(text)
    return out or [clean(name)]


def lines(file: str) -> list[str]:
    text = (RULES / file).read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]


def anywhere_rules() -> list[tuple[str, re.Pattern]]:
    rules = []
    for line in lines("any_part.txt"):
        picture, patterns = line.split(": ", 1)
        for pattern in patterns.split(", "):
            start = "^" if pattern.startswith("^") else r"\b"
            rules.append((picture, re.compile(rf"{start}(?:{pattern.lstrip('^')})\b")))
    return rules


def main_food_rules() -> list[tuple[re.Pattern, list]]:
    blocks: list[tuple[re.Pattern, list]] = []
    for line in lines("main_food.txt"):
        if line.startswith("@ "):
            blocks.append((re.compile(f"(?:{line[2:]})$"), []))
            continue
        picture, patterns = line.split(": ", 1)
        words = None if patterns == "*" else re.compile("|".join(rf"\b(?:{p})\b" for p in patterns.split(", ")))
        blocks[-1][1].append((picture, words))
    return blocks


def pick(name: str, category: str, rules: list, blocks: list) -> str:
    full, pieces = clean(name), parts(name)
    plain = " ".join(pieces)
    for picture, pattern in rules:
        if picture in ANYWHERE and pattern.search(plain):
            return picture
    for text in (pieces[0], " ".join(pieces[:2])):
        if len(text.split()) <= 7:
            for head, choices in blocks:
                if head.match(text):
                    return next(
                        (picture for picture, words in choices if words is None or words.search(full)), ANYTHING
                    )
        for picture, pattern in rules:
            if pattern.search(text):
                return picture
    if category in MIXED:
        return CATEGORIES[category]
    return next((picture for picture, pattern in rules if pattern.search(full)), CATEGORIES.get(category, ANYTHING))


def dish_pictures(conn: sqlite3.Connection) -> dict[str, str]:
    """The foods that dishes.csv names, with the dish's own picture. A photo beats an icon."""

    def words(text: str) -> set[str]:
        return {word.rstrip("s") for word in re.findall(r"[a-z]{4,}", text.lower())}

    out: dict[str, str] = {}
    with open(DATA / "dishes.csv", encoding="utf-8", newline="") as file:
        for dish in csv.DictReader(file):
            food = conn.execute("SELECT name, source FROM foods WHERE id = ?", (dish["food"],)).fetchone()
            if not food or not (food[1] == "Recipe" or words(dish["name"]) & words(food[0])):
                continue  # only a close match, so its photo would show something else
            known = out.get(dish["food"])
            if known is None or ("/" in known and "/" not in dish["picture"]):
                out[dish["food"]] = dish["picture"]
    return out


def match(conn: sqlite3.Connection) -> dict[str, str]:
    rules, blocks, dishes = anywhere_rules(), main_food_rules(), dish_pictures(conn)
    foods = conn.execute("SELECT id, name, category FROM foods").fetchall()
    return {food_id: dishes.get(food_id) or pick(name, category, rules, blocks) for food_id, name, category in foods}


def photo_rows() -> list[dict]:
    with open(DATA / "food_photos.csv", encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def cut_photos(sources: Path) -> None:
    import io

    from PIL import Image, ImageCms, ImageOps

    for row in photo_rows():
        image = ImageOps.exif_transpose(Image.open(sources / row["file"]))
        profile, image = image.info.get("icc_profile"), image.convert("RGB")
        if profile:
            colours = ImageCms.ImageCmsProfile(io.BytesIO(profile))
            image = ImageCms.profileToProfile(image, colours, ImageCms.createProfile("sRGB"), outputMode="RGB")
        x, y, share = (float(number) for number in row["crop"].split())
        width, height = image.size
        side = min(width, height) * share
        left = min(max(x * width, side / 2), width - side / 2) - side / 2
        top = min(max(y * height, side / 2), height - side / 2) - side / 2
        box = (left, top, left + side, top + side)
        image = image.resize((PHOTO, PHOTO), Image.Resampling.LANCZOS, box=box, reducing_gap=3.0)
        image.save(OUT / f"{row['picture']}.webp", quality=74, method=6)


def copy_icons(sources: Path, wanted: set[str]) -> None:
    from PIL import Image

    emoji = {}
    for path in (sources / "fluent-emoji").glob("*.webp"):
        if re.fullmatch(r"[0-9a-f]{4,5}", path.stem):
            name = unicodedata.name(chr(int(path.stem, 16)), "").lower().replace(" ", "-")
            emoji[f"e/{name}"] = path
    for name in sorted(wanted):
        path = emoji.get(name) or sources / "ingredient-icons" / f"{name[2:]}.webp"
        image = Image.open(path).convert("RGBA").resize((ICON, ICON), Image.Resampling.LANCZOS)
        image.save(OUT / f"{name}.webp", quality=80, method=6)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sources", type=Path, help="the folder with the original photos and icons")
    options = parser.parse_args()
    conn = sqlite3.connect(DATA / "foods.sqlite")
    pictures = match(conn)
    with open(DATA / "dishes.csv", encoding="utf-8", newline="") as file:
        wanted = set(pictures.values()) | {dish["picture"] for dish in csv.DictReader(file)} | {ANYTHING}
    if options.sources:
        for folder in (OUT, OUT / "i", OUT / "e"):
            folder.mkdir(parents=True, exist_ok=True)
            for old in folder.glob("*.webp"):
                old.unlink()
        cut_photos(options.sources)
        copy_icons(options.sources, {name for name in wanted if "/" in name})
    missing = sorted(name for name in wanted if not (OUT / f"{name}.webp").is_file())
    if missing:
        raise SystemExit(f"No picture for: {', '.join(missing)}")
    conn.execute("DROP TABLE IF EXISTS pictures")
    conn.execute("CREATE TABLE pictures (food_id TEXT PRIMARY KEY, name TEXT NOT NULL) WITHOUT ROWID")
    conn.executemany("INSERT INTO pictures VALUES (?, ?)", pictures.items())
    conn.commit()
    conn.execute("VACUUM")
    photos = sum("/" not in name for name in pictures.values())
    print(f"{len(pictures):,} foods: {photos:,} with a photo, {len(pictures) - photos:,} with an icon.")
    print(f"{sum('/' not in name for name in wanted)} photos and {sum('/' in name for name in wanted)} icons in use.")


if __name__ == "__main__":
    main()
