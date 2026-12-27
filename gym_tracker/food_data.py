"""What the food log knows about nutrients and foods, before any database is opened.

- NUTRIENTS: every nutrient the app shows, with its USDA nutrient number and the US FDA daily value.
- COMMON_FOODS: everyday gym foods, with friendly names and portions, shown first in search.

The foods the scanner recognises are in data/dishes.csv.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class Nutrient:
    key: str  # column name in foods.sqlite
    number: str  # USDA nutrient number
    label: str
    unit: str
    group: str  # energy, macro, fat, mineral, vitamin, other
    daily_value: Optional[float] = None  # US FDA daily value for adults, in the same unit

    @property
    def decimals(self) -> int:
        if self.unit in ("kcal",):
            return 0
        if self.unit == "mg" and (self.daily_value or 0) >= 100:
            return 0
        return 1


NUTRIENTS: Tuple[Nutrient, ...] = (
    Nutrient("kcal", "208", "Calories", "kcal", "energy", 2000),
    Nutrient("protein", "203", "Protein", "g", "macro", 50),
    Nutrient("carbs", "205", "Carbohydrate", "g", "macro", 275),
    Nutrient("fat", "204", "Fat", "g", "macro", 78),
    Nutrient("fibre", "291", "Fibre", "g", "macro", 28),
    Nutrient("sugars", "269", "Sugars", "g", "macro"),
    Nutrient("sat_fat", "606", "Saturated fat", "g", "fat", 20),
    Nutrient("mono_fat", "645", "Monounsaturated fat", "g", "fat"),
    Nutrient("poly_fat", "646", "Polyunsaturated fat", "g", "fat"),
    Nutrient("cholesterol", "601", "Cholesterol", "mg", "fat", 300),
    Nutrient("sodium", "307", "Sodium", "mg", "mineral", 2300),
    Nutrient("potassium", "306", "Potassium", "mg", "mineral", 4700),
    Nutrient("calcium", "301", "Calcium", "mg", "mineral", 1300),
    Nutrient("iron", "303", "Iron", "mg", "mineral", 18),
    Nutrient("magnesium", "304", "Magnesium", "mg", "mineral", 420),
    Nutrient("phosphorus", "305", "Phosphorus", "mg", "mineral", 1250),
    Nutrient("zinc", "309", "Zinc", "mg", "mineral", 11),
    Nutrient("selenium", "317", "Selenium", "µg", "mineral", 55),
    Nutrient("copper", "312", "Copper", "mg", "mineral", 0.9),
    Nutrient("vit_a", "320", "Vitamin A", "µg", "vitamin", 900),
    Nutrient("vit_c", "401", "Vitamin C", "mg", "vitamin", 90),
    Nutrient("vit_d", "328", "Vitamin D", "µg", "vitamin", 20),
    Nutrient("vit_e", "323", "Vitamin E", "mg", "vitamin", 15),
    Nutrient("vit_k", "430", "Vitamin K", "µg", "vitamin", 120),
    Nutrient("thiamin", "404", "Thiamin (B1)", "mg", "vitamin", 1.2),
    Nutrient("riboflavin", "405", "Riboflavin (B2)", "mg", "vitamin", 1.3),
    Nutrient("niacin", "406", "Niacin (B3)", "mg", "vitamin", 16),
    Nutrient("vit_b6", "415", "Vitamin B6", "mg", "vitamin", 1.7),
    Nutrient("folate", "435", "Folate", "µg", "vitamin", 400),
    Nutrient("vit_b12", "418", "Vitamin B12", "µg", "vitamin", 2.4),
    Nutrient("choline", "421", "Choline", "mg", "vitamin", 550),
    Nutrient("caffeine", "262", "Caffeine", "mg", "other"),
    Nutrient("alcohol", "221", "Alcohol", "g", "other"),
)
BY_KEY = {nutrient.key: nutrient for nutrient in NUTRIENTS}
MACROS = ("protein", "carbs", "fat")


@dataclass(frozen=True)
class CommonFood:
    id: str
    name: str
    popularity: int  # higher shows earlier in search
    aliases: Tuple[str, ...] = ()
    portion: Optional[Tuple[str, float]] = None  # a portion to offer first, as (label, grams)


COMMON_FOODS: Tuple[CommonFood, ...] = (
    CommonFood(
        "sr-05064", "Chicken breast, cooked", 100, ("chicken", "grilled chicken"), ("1 breast (no skin or bone)", 172)
    ),
    CommonFood("sr-20045", "White rice, cooked", 98, ("rice", "jasmine rice", "basmati rice")),
    CommonFood("fndds-31103010", "Egg, boiled or poached", 97, ("eggs", "boiled egg", "hard boiled egg")),
    CommonFood("sr-01132", "Egg, scrambled", 90, ("scrambled eggs",)),
    CommonFood("sr-01124", "Egg white", 85, ("egg whites",)),
    CommonFood("sr-20038", "Oats, dry", 96, ("rolled oats", "oatmeal", "porridge oats"), ("½ cup (40 g)", 40)),
    CommonFood("sr-08121", "Porridge (oats cooked with water)", 88, ("oatmeal", "porridge")),
    CommonFood("sr-14066", "Whey protein powder", 95, ("protein powder", "protein shake", "whey"), ("1 scoop", 30)),
    CommonFood("sr-09040", "Banana", 94, ("bananas",)),
    CommonFood("sr-09003", "Apple", 90, ("apples",)),
    CommonFood("sr-01256", "Greek yoghurt, plain, nonfat", 92, ("greek yogurt", "yogurt", "yoghurt")),
    CommonFood(
        "sr-01293", "Greek yoghurt, plain, full fat", 86, ("greek yogurt", "yogurt", "yoghurt"), ("1 tub (170 g)", 170)
    ),
    CommonFood("sr-20037", "Brown rice, cooked", 89, ("rice",)),
    CommonFood("sr-15237", "Salmon, cooked", 91, ("salmon fillet",)),
    CommonFood("sr-15121", "Tuna, canned in water", 90, ("tuna", "canned tuna")),
    CommonFood("sr-23563", "Beef mince (90% lean), cooked", 89, ("mince", "ground beef", "beef patty")),
    CommonFood("sr-23630", "Beef steak, lean, cooked", 88, ("steak", "sirloin")),
    CommonFood("sr-11508", "Sweet potato, baked", 87, ("sweet potato", "kumara")),
    CommonFood("sr-11674", "Potato, baked", 84, ("potato", "jacket potato")),
    CommonFood("sr-11091", "Broccoli, cooked", 86, ("broccoli",), ("1 cup, chopped", 78)),
    CommonFood("sr-20121", "Pasta, cooked", 87, ("pasta", "spaghetti", "penne")),
    CommonFood("sr-18069", "White bread", 85, ("bread", "toast"), ("1 slice", 29)),
    CommonFood("sr-18075", "Wholemeal bread", 85, ("bread", "toast", "whole wheat bread"), ("1 slice", 32)),
    CommonFood("sr-16098", "Peanut butter", 88, ("pb",), ("1 tbsp", 16)),
    CommonFood("sr-12061", "Almonds", 84, ("nuts",), ("1 handful (28 g)", 28)),
    CommonFood("sr-09037", "Avocado", 84, ("avo",), ("½ avocado", 68)),
    CommonFood("sr-01077", "Milk, full cream", 86, ("milk", "whole milk")),
    CommonFood("sr-01079", "Milk, reduced fat (2%)", 85, ("milk", "lite milk")),
    CommonFood("sr-01151", "Milk, skim", 84, ("milk", "skim milk", "fat free milk")),
    CommonFood("sr-01015", "Cottage cheese, low fat", 82, ("cottage cheese",)),
    CommonFood("sr-01009", "Cheddar cheese", 82, ("cheese", "tasty cheese"), ("1 slice (21 g)", 21)),
    CommonFood("sr-16427", "Tofu", 80, ("bean curd",)),
    CommonFood("sr-04053", "Olive oil", 80, ("oil",)),
    CommonFood("sr-01001", "Butter", 78, ()),
    CommonFood("sr-09200", "Orange", 80, ("oranges",)),
    CommonFood("sr-09050", "Blueberries", 80, ("berries",)),
    CommonFood("sr-09316", "Strawberries", 79, ("berries",)),
    CommonFood("sr-11457", "Spinach, raw", 78, ("spinach", "baby spinach")),
    CommonFood("sr-11124", "Carrot, raw", 77, ("carrots",)),
    CommonFood("sr-11529", "Tomato, raw", 77, ("tomatoes",)),
    CommonFood("sr-19296", "Honey", 75, ()),
    CommonFood("sr-14209", "Coffee, black", 75, ("coffee", "long black", "espresso")),
)
