"""Works out the nutrition of dishes USDA doesn't have, like butter chicken, laksa and meat pies.

    python tools/build_recipes.py          # writes them into gym_tracker/data/foods.sqlite
    python tools/build_recipes.py --list   # shows what each one comes to

USDA does the same for the mixed dishes in its own database: add up what goes in, then divide by
what comes out. Each line of recipes.txt is a typical recipe: its name, other names to search by, what the
finished dish weighs in grams, a portion or two, and the ingredients in grams. The finished weight
allows for water lost in the pan or soaked up. Deep-fried dishes count only the oil that stays in the
food. Your dish will differ, so the app marks these as worked out from a typical recipe.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

DATABASE = Path(__file__).resolve().parent.parent / "gym_tracker" / "data" / "foods.sqlite"
RECIPES = Path(__file__).resolve().parent / "recipes.txt"
SOURCE = "Recipe"
POPULARITY = 60  # dishes people really eat go above USDA's rarer foods in search

# What the recipes are made of, as USDA foods.
INGREDIENTS = {
    "chicken thigh": "sr-05096", "chicken breast": "sr-05062", "poached chicken": "sr-05099",
    "cooked chicken breast": "sr-05064", "fried chicken": "fndds-24167200", "chicken schnitzel": "fndds-24127200",
    "beef mince, cooked": "sr-23563", "beef, braised": "sr-23091", "beef steak, cooked": "sr-23630",
    "lamb, braised": "sr-17382", "lamb mince, cooked": "sr-17225", "roast lamb": "sr-17022",
    "pork, roasted": "sr-10073", "pork mince, cooked": "sr-10220", "pork belly, cooked": "fndds-22708020",
    "sausage, cooked": "sr-07064", "chorizo": "fndds-25220710", "bacon, cooked": "sr-10862", "ham": "sr-07029",
    "pate": "fndds-25112200", "kebab meat": "sr-17225",
    "prawns, cooked": "sr-15271", "salmon, raw": "sr-15236", "smoked salmon": "fndds-26137190",
    "octopus, cooked": "fndds-26205110", "canned tuna": "sr-15121", "dried anchovies": "sr-15002",
    "egg": "sr-01123", "egg white": "sr-01124", "fried egg": "fndds-31105030",
    "milk": "sr-01077", "milk powder": "sr-01090", "condensed milk": "sr-01095", "cream": "sr-01053",
    "yoghurt": "sr-01116", "greek yoghurt": "fndds-11411400", "butter": "sr-01001", "ghee": "fndds-81204000",
    # USDA's own paneer has far more carbs than any packet says. Queso fresco is much the same cheese, but salted.
    "paneer": "sr-01228", "soft paneer": "sr-01037", "cheddar": "sr-01009", "mozzarella": "sr-01026",
    "feta": "sr-01019",
    "parmesan": "sr-01032", "cream cheese": "sr-01017",
    "oil": "sr-04582", "olive oil": "sr-04053", "sesame oil": "sr-04058", "mayonnaise": "fndds-83107000",
    "coconut milk": "sr-12118", "dried coconut": "sr-12108",
    "onion": "sr-11282", "garlic": "sr-11215", "ginger": "sr-11216", "chilli": "sr-11670", "herbs": "sr-11165",
    "tomato": "sr-11529", "crushed tomatoes": "sr-11693", "tomato puree": "sr-11547", "tomato paste": "sr-11546",
    "capsicum": "sr-11821", "carrot": "sr-11124", "cucumber": "sr-11205", "lettuce": "sr-11252",
    "cabbage": "sr-11109", "broccoli": "sr-11091", "spinach": "sr-11457", "mushrooms": "sr-11260",
    "eggplant": "sr-11209", "okra": "sr-11278", "cauliflower, cooked": "sr-11136", "peas, cooked": "sr-11305",
    "green beans": "sr-11052", "bean sprouts": "sr-11043", "mixed vegetables": "fndds-75311020",
    "potato, boiled": "sr-11367", "roast potato": "fndds-71104030", "mashed potato": "fndds-71501000",
    "chips": "fndds-71401031", "hash brown": "fndds-71404000", "avocado": "sr-09037", "edamame": "sr-11212",
    "chickpeas": "sr-16057", "kidney beans": "sr-16033", "black lentils": "sr-16084", "baked beans": "fndds-41201010",
    "tofu": "sr-16127", "firm tofu": "sr-16427", "fried tofu": "fndds-41421010",
    "white rice": "sr-20045", "brown rice": "sr-20037", "sticky rice": "fndds-56205190", "raw rice": "sr-20044",
    "puffed rice": "sr-08156", "quinoa": "fndds-56204005", "oats": "sr-20038", "granola": "fndds-57227000",
    "corn flakes": "fndds-57134000",
    "flour": "sr-20081", "wholemeal flour": "sr-20080", "semolina": "sr-20066", "chickpea flour": "sr-16157",
    "cornflour": "sr-20027", "breadcrumbs": "sr-18079",
    "egg noodles": "sr-20110", "rice noodles": "sr-20134", "buckwheat noodles": "sr-20115",
    "glass noodles": "fndds-56116990", "pasta": "sr-20121",
    "white bread": "sr-18069", "toast": "fndds-51101010", "baguette": "sr-18029", "bread roll": "sr-18350",
    "pita": "sr-18041", "paratha": "fndds-51300185", "bagel": "fndds-51180010", "puff pastry, baked": "sr-18211",
    "pie pastry, baked": "sr-18946", "sponge cake": "sr-18133", "custard": "sr-19170",
    "sugar": "sr-19335", "icing sugar": "sr-19336", "golden syrup": "sr-19353", "honey": "sr-19296",
    "cocoa": "sr-19165", "sprinkles": "fndds-91705250", "jam": "fndds-91402000", "dates": "sr-09087",
    "peanuts": "sr-16087", "peanut butter": "sr-16098", "almonds": "sr-12061", "cashews": "sr-12087",
    "sesame seeds": "sr-12023", "chia seeds": "sr-12006",
    "banana": "sr-09040", "mango": "fndds-63129010", "strawberries": "sr-09316", "blueberries": "sr-09050",
    "kiwi": "sr-09148", "passionfruit": "sr-09231", "papaya": "fndds-63133010", "tamarind": "sr-09322",
    "berry smoothie": "fndds-64134030", "pomegranate": "sr-09286", "fresh coconut": "sr-12104",
    "tapioca pearls": "sr-20068", "rice flour": "sr-20061", "bulgur": "sr-20012", "corn": "sr-11168",
    "raw mung beans": "sr-16080", "mung beans, cooked": "sr-16381", "wontons, steamed": "fndds-58112510",
    "full-fat greek yoghurt": "sr-01293", "ice cream": "fndds-13110100", "brown sugar": "sr-19334",
    "rose syrup": "sr-42040", "bok choy": "sr-11117",
    "curry powder": "sr-02015", "cumin": "sr-02014", "salt": "sr-02047", "soy sauce": "sr-16123",
    "fish sauce": "sr-06179", "oyster sauce": "sr-06176", "hoisin sauce": "sr-06175", "peanut sauce": "sr-27059",
    "curry sauce": "fndds-81312100", "garlic sauce": "fndds-81301000", "barbecue sauce": "fndds-74406010",
    "gravy": "fndds-28520010", "pesto": "sr-06626", "yeast spread": "sr-43406", "stock": "sr-14412",
    "celery": "sr-11143", "sour cream": "fndds-12310100", "raisins": "sr-09298", "milk chocolate": "sr-19120",
    "dark chocolate": "fndds-91705300", "marshmallows": "sr-19116", "shortbread": "fndds-53239000",
    "jelly": "fndds-91501010", "coconut oil": "sr-04047", "beef patty": "fndds-21500310", "beetroot": "sr-11084",
    "pineapple": "sr-09266", "roast chicken with skin": "sr-05009", "zucchini": "sr-11477",
    "tortilla": "fndds-52215200", "salmon, cooked": "sr-15237", "whey powder": "sr-14066",
    "pumpkin, cooked": "fndds-73201020", "chocolate biscuits": "sr-18157", "battered fish": "fndds-26109140",
    "fried squid": "fndds-26213140", "fried prawns": "fndds-26319140", "espresso": "fndds-92101610",
    "chocolate milk": "fndds-11511000", "vodka": "fndds-93505000", "coffee liqueur": "fndds-93202000",
    "water": "sr-14411",
}  # fmt: skip


def recipes() -> list:
    out = []
    for line in RECIPES.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        number, name, words, makes, portions, parts = (part.strip() for part in line.split(" | "))
        sizes = [(label.strip(), float(grams)) for label, grams in (p.rsplit("=", 1) for p in portions.split(", "))]
        # An ingredient's name can have a comma in it, so a new one starts at each number.
        amounts, words_ = [], parts.split(" ")
        for word in words_:
            if word.replace(".", "", 1).isdigit():
                amounts.append([float(word), ""])
            else:
                amounts[-1][1] = f"{amounts[-1][1]} {word}".strip()
        amounts = [(grams, ingredient.rstrip(",")) for grams, ingredient in amounts]
        out.append((f"mix-{number}", name, words, float(makes), sizes, amounts))
    return out


def work_out(conn: sqlite3.Connection, makes: float, amounts: list, nutrients: list) -> dict:
    """Nutrients per 100 g of the finished dish. None where USDA doesn't know a big share of it."""
    total, unknown = dict.fromkeys(nutrients, 0.0), dict.fromkeys(nutrients, 0.0)
    for grams, ingredient in amounts:
        row = conn.execute("SELECT * FROM foods WHERE id = ?", (INGREDIENTS[ingredient],)).fetchone()
        for key in nutrients:
            if row[key] is None:
                unknown[key] += grams
            else:
                total[key] += row[key] * grams / 100
    weight = sum(grams for grams, _ in amounts)
    return {key: None if unknown[key] > weight * 0.3 else round(total[key] * 100 / makes, 3) for key in nutrients}


def main() -> None:
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(foods)")]
    nutrients = columns[columns.index("kcal") :]
    conn.execute("DELETE FROM portions WHERE food_id LIKE 'mix-%'")
    conn.execute("DELETE FROM foods WHERE id LIKE 'mix-%'")
    everything = recipes()
    for food_id, name, words, makes, sizes, amounts in everything:
        per_100g = work_out(conn, makes, amounts, nutrients)
        made_of = ", ".join(ingredient for _, ingredient in sorted(amounts, reverse=True))
        row = [food_id, name, made_of, SOURCE, "Dishes", f"{name} {words}".lower(), POPULARITY, 0]
        marks = ", ".join("?" * len(columns))
        conn.execute(f"INSERT INTO foods VALUES ({marks})", row + [per_100g[key] for key in nutrients])
        conn.executemany(
            "INSERT INTO portions VALUES (?, ?, ?, ?)", [(food_id, i, *size) for i, size in enumerate(sizes)]
        )
        if "--list" in sys.argv:
            label, grams = sizes[0]
            macros = "  ".join(f"{key} {per_100g[key]:.1f}" for key in ("protein", "carbs", "fat"))
            kcal = per_100g["kcal"]
            print(f"{name[:34]:34} {kcal:4.0f} kcal per 100 g  {macros}  |  {label}: {kcal * grams / 100:.0f}")
    count = conn.execute("SELECT count(*) FROM foods").fetchone()[0]
    conn.execute("UPDATE info SET value = ? WHERE key = 'foods'", (str(count),))
    conn.commit()
    conn.execute("VACUUM")
    print(f"{len(everything)} dishes added. {count:,} foods in all. Now run tools/build_food_pictures.py.")


if __name__ == "__main__":
    main()
