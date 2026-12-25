"""Build gym_tracker/data/foods.sqlite from USDA's public-domain food data.

Two USDA databases go in:

- SR28, the National Nutrient Database for Standard Reference, release 28 (2015/2016):
  about 8,800 basic foods like "Bananas, raw", with household portions.
  https://www.ars.usda.gov/northeast-area/beltsville-md-bhnrc/beltsville-human-nutrition-research-center/methods-and-application-of-food-composition-laboratory/mafcl-site-pages/sr11-sr28/
- FNDDS 2019-2020, the Food and Nutrient Database for Dietary Studies, as FoodData Central's
  "Survey Foods" JSON: about 5,600 foods as people eat them, including mixed dishes like pad thai.
  https://fdc.nal.usda.gov/download-datasets

Usage:
    python tools/build_food_db.py --sr28 path/to/sr28_folder --fndds path/to/FoodData_Central_survey_food_json.json

Both are in the public domain (CC0), so the built database can ship with the app.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gym_tracker.food_data import COMMON_FOODS, NUTRIENTS  # noqa: E402

OUT = ROOT / "gym_tracker" / "data" / "foods.sqlite"

SR_SKIP_GROUPS = {"0300"}  # baby foods
FNDDS_SKIP = re.compile(r"human milk|baby|infant formula|formula, ready|as ingredient in", re.IGNORECASE)
FRACTIONS = {0.125: "⅛", 0.25: "¼", 1 / 3: "⅓", 0.5: "½", 2 / 3: "⅔", 0.75: "¾"}


def search_key(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def amount_words(amount: float) -> str:
    whole = int(amount)
    rest = amount - whole
    for value, glyph in FRACTIONS.items():
        if abs(rest - value) < 0.01:
            return f"{whole if whole else ''}{glyph}"
    if abs(rest) < 0.001:
        return str(whole)
    return f"{amount:g}"


def sr_rows(folder: pathlib.Path, name: str):
    with open(folder / name, encoding="latin-1") as handle:
        for line in handle:
            line = line.rstrip("\r\n")
            if line:
                yield [field.strip("~") for field in line.split("^")]


def load_sr28(folder: pathlib.Path):
    wanted = {nutrient.number for nutrient in NUTRIENTS}
    groups = {row[0]: row[1] for row in sr_rows(folder, "FD_GROUP.txt")}
    values: dict[str, dict[str, float]] = {}
    for row in sr_rows(folder, "NUT_DATA.txt"):
        if row[1] in wanted:
            values.setdefault(row[0], {})[row[1]] = float(row[2])
    portions: dict[str, list[tuple[str, float]]] = {}
    for row in sr_rows(folder, "WEIGHT.txt"):
        grams = float(row[4])
        if grams > 0:
            portions.setdefault(row[0], []).append((f"{amount_words(float(row[2]))} {row[3]}", grams))
    for row in sr_rows(folder, "FOOD_DES.txt"):
        number, group, name = row[0], row[1], row[2]
        if group in SR_SKIP_GROUPS or number not in values:
            continue
        yield {
            "id": f"sr-{number}",
            "name": name,
            "category": groups.get(group, ""),
            "values": values[number],
            "portions": portions.get(number, []),
            "typical": None,
        }


def load_fndds(path: pathlib.Path):
    foods = json.loads(path.read_text(encoding="utf-8"))["SurveyFoods"]
    for food in foods:
        category = (food.get("wweiaFoodCategory") or {}).get("wweiaFoodCategoryDescription", "")
        if FNDDS_SKIP.search(food["description"]) or FNDDS_SKIP.search(category):
            continue
        values = {}
        for entry in food["foodNutrients"]:
            number = entry["nutrient"]["number"]
            if "amount" in entry:
                values[number] = float(entry["amount"])
        portions, typical = [], None
        for portion in sorted(food.get("foodPortions", []), key=lambda p: p.get("sequenceNumber", 0)):
            grams = float(portion.get("gramWeight") or 0)
            label = (portion.get("portionDescription") or "").strip()
            if grams <= 0 or not label:
                continue
            if label.lower() == "quantity not specified":
                typical = grams
                label = "Typical serving"
            portions.append((label, grams))
        yield {
            "id": f"fndds-{food['foodCode']}",
            "name": food["description"],
            "category": category,
            "values": values,
            "portions": portions,
            "typical": typical,
        }


ODD_MEASURES = re.compile(
    r"cubic inch|surface inch|square inch|\bpod\b|yields|\boz\b|fl oz"
    r"|tbsp|tsp|tablespoon|teaspoon|\blb\b|quart|pint|gallon",
    re.IGNORECASE,
)


def default_portion(portions: list[tuple[str, float]], typical: float | None) -> int:
    """The portion to start with: an everyday "1 ..." portion, close to what people usually eat."""
    if not portions:
        return -1
    usable = [i for i, (label, _) in enumerate(portions) if not ODD_MEASURES.search(label)]
    singles = [i for i in usable if portions[i][0].startswith("1 ")]
    if typical:  # FNDDS knows the typical amount eaten
        pool = singles or usable
        if pool:
            return min(pool, key=lambda i: abs(portions[i][1] - typical))
        return next((i for i, (label, _) in enumerate(portions) if label == "Typical serving"), 0)
    for word in ("medium", "serving", "large", "small"):  # SR28: pick a normal-sized piece
        for i in singles:
            if word in portions[i][0].lower():
                return i
    return singles[0] if singles else (usable[0] if usable else 0)


def build(sr28: pathlib.Path, fndds: pathlib.Path, out: pathlib.Path) -> int:
    common = {food.id: food for food in COMMON_FOODS}
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    conn = sqlite3.connect(out)
    columns = ", ".join(f"{nutrient.key} REAL" for nutrient in NUTRIENTS)
    conn.executescript(
        f"""
        CREATE TABLE foods (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            usda_name TEXT NOT NULL,
            source TEXT NOT NULL,
            category TEXT NOT NULL,
            search TEXT NOT NULL,
            popularity INTEGER NOT NULL DEFAULT 0,
            default_portion INTEGER NOT NULL DEFAULT -1,
            {columns}
        );
        CREATE TABLE portions (
            food_id TEXT NOT NULL REFERENCES foods(id),
            seq INTEGER NOT NULL,
            label TEXT NOT NULL,
            grams REAL NOT NULL,
            PRIMARY KEY (food_id, seq)
        );
        CREATE TABLE info (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """
    )
    count = 0
    for source, rows in (("SR28", load_sr28(sr28)), ("FNDDS 2019-2020", load_fndds(fndds))):
        for food in rows:
            values = food["values"]
            if "208" not in values:  # no calories, not useful here
                continue
            pick = common.get(food["id"])
            portions = list(food["portions"])
            chosen = default_portion(portions, food["typical"])
            if pick and pick.portion:
                label, grams = pick.portion
                portions = [(label, grams)] + [p for p in portions if p != (label, grams)]
                chosen = 0
            name = pick.name if pick else food["name"]
            search = search_key(f"{name} {food['name']} {' '.join(pick.aliases) if pick else ''}")
            conn.execute(
                f"INSERT INTO foods (id, name, usda_name, source, category, search, popularity, default_portion, "
                f"{', '.join(n.key for n in NUTRIENTS)}) VALUES ({', '.join('?' * (8 + len(NUTRIENTS)))})",
                [
                    food["id"],
                    name,
                    food["name"],
                    source,
                    food["category"],
                    search,
                    pick.popularity if pick else 0,
                    chosen,
                    *[values.get(n.number) for n in NUTRIENTS],
                ],
            )
            conn.executemany(
                "INSERT OR IGNORE INTO portions (food_id, seq, label, grams) VALUES (?, ?, ?, ?)",
                [(food["id"], seq, label, round(grams, 1)) for seq, (label, grams) in enumerate(portions)],
            )
            count += 1
    missing = [
        food.id for food in COMMON_FOODS if not conn.execute("SELECT 1 FROM foods WHERE id = ?", (food.id,)).fetchone()
    ]
    if missing:
        raise SystemExit(f"Common foods not found in the USDA data: {missing}")
    conn.executemany(
        "INSERT INTO info (key, value) VALUES (?, ?)",
        [
            ("sources", "USDA SR28 (2015/2016) and FNDDS 2019-2020 via FoodData Central. Public domain (CC0)."),
            ("foods", str(count)),
        ],
    )
    conn.commit()
    conn.execute("VACUUM")
    conn.close()
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--sr28", type=pathlib.Path, required=True, help="Folder with SR28's ASCII files (FOOD_DES.txt and so on)"
    )
    parser.add_argument("--fndds", type=pathlib.Path, required=True, help="FoodData Central Survey Foods JSON file")
    parser.add_argument("--out", type=pathlib.Path, default=OUT)
    args = parser.parse_args()
    count = build(args.sr28, args.fndds, args.out)
    print(f"Wrote {count} foods to {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
