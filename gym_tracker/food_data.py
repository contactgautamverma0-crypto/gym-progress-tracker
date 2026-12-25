"""What the food log knows about nutrients and foods, before any database is opened.

- NUTRIENTS: every nutrient the app shows, with its USDA nutrient number and the US FDA daily value.
- COMMON_FOODS: everyday gym foods, with friendly names and portions, shown first in search.
- SCAN_CLASSES: what each label the food model can predict means: which food to log, and a note
  when the database only has a close match.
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


@dataclass(frozen=True)
class ScanClass:
    food_id: str
    name: str  # what the model saw, as people say it
    note: str = ""  # shown when the database only has a close match
    portion_word: str = ""  # start with the portion whose label has this word, like "piece"
    count: float = 1  # how many of that portion, like 6 pieces of sushi


def _scan(food_id: str, name: str, note: str = "", portion_word: str = "", count: float = 1) -> ScanClass:
    return ScanClass(food_id, name, note, portion_word, count)


CLOSEST = "Closest match in the nutrition database."

# The 101 dishes of the Food-101 dataset the model is trained on, plus gym staples you can teach it
# with your own photos (see ml/README.md).
SCAN_CLASSES = {
    "apple_pie": _scan("fndds-53301000", "Apple pie"),
    "baby_back_ribs": _scan("fndds-22701000", "Pork ribs"),
    "baklava": _scan("fndds-53441110", "Baklava"),
    "beef_carpaccio": _scan("fndds-27116400", "Beef carpaccio", CLOSEST),
    "beef_tartare": _scan("fndds-27116400", "Beef tartare"),
    "beet_salad": _scan("fndds-75102500", "Beetroot salad", "Beetroot only. Log any cheese or dressing separately."),
    "beignets": _scan("fndds-53520510", "Beignets", "", "beignet", 3),
    "bibimbap": _scan("fndds-58150100", "Bibimbap"),
    "bread_pudding": _scan("fndds-13210110", "Bread pudding"),
    "breakfast_burrito": _scan("fndds-34003100", "Breakfast burrito"),
    "bruschetta": _scan("fndds-51136000", "Bruschetta"),
    "caesar_salad": _scan("fndds-72116150", "Caesar salad", "Without dressing. Log the dressing separately."),
    "cannoli": _scan("fndds-53420100", "Cannoli", CLOSEST),
    "caprese_salad": _scan("fndds-14670000", "Caprese salad"),
    "carrot_cake": _scan("fndds-53104260", "Carrot cake"),
    "ceviche": _scan("fndds-27151030", "Ceviche"),
    "cheesecake": _scan("fndds-53104500", "Cheesecake"),
    "cheese_plate": _scan("fndds-14010000", "Cheese plate", "Cheese only. Log crackers or fruit separately."),
    "chicken_curry": _scan("fndds-27146150", "Chicken curry", "Curry only. Log rice separately."),
    "chicken_quesadilla": _scan("fndds-58104740", "Chicken quesadilla"),
    "chicken_wings": _scan("fndds-24167230", "Chicken wings", "", "wing", 6),
    "chocolate_cake": _scan("fndds-53105262", "Chocolate cake"),
    "chocolate_mousse": _scan("fndds-13250000", "Chocolate mousse"),
    "churros": _scan("fndds-53520200", "Churros", "", "regular", 2),
    "clam_chowder": _scan("fndds-28355120", "Clam chowder"),
    "club_sandwich": _scan("fndds-27540123", "Club sandwich"),
    "crab_cakes": _scan("fndds-27250040", "Crab cakes"),
    "creme_brulee": _scan("fndds-13210370", "Crème brûlée"),
    "croque_madame": _scan("fndds-27520220", "Croque madame", CLOSEST),
    "cup_cakes": _scan("fndds-53100100", "Cupcakes"),
    "deviled_eggs": _scan("fndds-32102000", "Devilled eggs", "", "egg", 2),
    "donuts": _scan("fndds-53520000", "Doughnut"),
    "dumplings": _scan("fndds-58112510", "Dumplings", "", "item", 6),
    "edamame": _scan("fndds-41420020", "Edamame"),
    "eggs_benedict": _scan("fndds-32101500", "Eggs Benedict"),
    "escargots": _scan("fndds-26321110", "Escargot", "", "snail", 6),
    "falafel": _scan("fndds-41209000", "Falafel", "", "patty", 4),
    "filet_mignon": _scan("fndds-21103180", "Filet mignon"),
    "fish_and_chips": _scan("fndds-26109140", "Fish and chips", "Fried fish only. Log the chips separately."),
    "foie_gras": _scan("fndds-25112200", "Foie gras", CLOSEST),
    "french_fries": _scan("fndds-71401031", "Chips (fries)"),
    "french_onion_soup": _scan("fndds-75608100", "French onion soup"),
    "french_toast": _scan("fndds-55301000", "French toast"),
    "fried_calamari": _scan("fndds-26213140", "Fried calamari"),
    "fried_rice": _scan("fndds-58150310", "Fried rice"),
    "frozen_yogurt": _scan("fndds-11460000", "Frozen yoghurt"),
    "garlic_bread": _scan("fndds-51121015", "Garlic bread"),
    "gnocchi": _scan("fndds-58122220", "Gnocchi"),
    "greek_salad": _scan("fndds-75146000", "Greek salad", "Without dressing. Log the dressing separately."),
    "grilled_cheese_sandwich": _scan("fndds-14640100", "Toasted cheese sandwich"),
    "grilled_salmon": _scan("fndds-26137120", "Grilled salmon"),
    "guacamole": _scan("fndds-63409010", "Guacamole"),
    "gyoza": _scan("fndds-58111110", "Gyoza", "", "item", 6),
    "hamburger": _scan("fndds-27510521", "Hamburger"),
    "hot_and_sour_soup": _scan("fndds-28340750", "Hot and sour soup"),
    "hot_dog": _scan("fndds-27564000", "Hot dog"),
    "huevos_rancheros": _scan("fndds-32105180", "Huevos rancheros"),
    "hummus": _scan("fndds-41205070", "Hummus"),
    "ice_cream": _scan("fndds-13110100", "Ice cream"),
    "lasagna": _scan("fndds-58130011", "Lasagne"),
    "lobster_bisque": _scan("fndds-28355250", "Lobster bisque"),
    "lobster_roll_sandwich": _scan("fndds-27450020", "Lobster roll", "Lobster salad only. Log the roll separately."),
    "macaroni_and_cheese": _scan("fndds-58145110", "Mac and cheese"),
    "macarons": _scan("fndds-53225000", "Macarons", CLOSEST, "cookie", 3),
    "miso_soup": _scan("fndds-41601070", "Miso soup"),
    "mussels": _scan("fndds-26313110", "Mussels"),
    "nachos": _scan("fndds-58104105", "Nachos"),
    "omelette": _scan("fndds-32129990", "Omelette"),
    "onion_rings": _scan("fndds-75415022", "Onion rings"),
    "oysters": _scan("fndds-26315100", "Oysters", "", "oyster", 6),
    "pad_thai": _scan("fndds-58137210", "Pad Thai"),
    "paella": _scan("fndds-27360090", "Paella"),
    "pancakes": _scan("fndds-55101000", "Pancakes"),
    "panna_cotta": _scan("fndds-13250000", "Panna cotta", CLOSEST),
    "peking_duck": _scan("fndds-24301010", "Peking duck"),
    "pho": _scan("fndds-28310330", "Pho"),
    "pizza": _scan("fndds-58106210", "Pizza"),
    "pork_chop": _scan("fndds-22101000", "Pork chop"),
    "poutine": _scan("fndds-71402500", "Poutine", "Chips with cheese. Log the gravy separately."),
    "prime_rib": _scan("fndds-21101170", "Prime rib"),
    "pulled_pork_sandwich": _scan("fndds-27520510", "Pulled pork sandwich"),
    "ramen": _scan("fndds-58400100", "Ramen", CLOSEST),
    "ravioli": _scan("fndds-58131100", "Ravioli", "Without sauce. Log the sauce separately."),
    "red_velvet_cake": _scan("fndds-53116520", "Red velvet cake"),
    "risotto": _scan("fndds-58163330", "Risotto", CLOSEST),
    "samosa": _scan("fndds-58124500", "Samosa"),
    "sashimi": _scan("fndds-26100100", "Sashimi"),
    "scallops": _scan("fndds-26317120", "Scallops"),
    "seaweed_salad": _scan("fndds-75127500", "Seaweed salad", "Seaweed only. Log the dressing separately."),
    "shrimp_and_grits": _scan("fndds-26319110", "Prawns and grits", "Prawns only. Log the grits separately."),
    "spaghetti_bolognese": _scan("fndds-58146120", "Spaghetti bolognese"),
    "spaghetti_carbonara": _scan("fndds-58146401", "Spaghetti carbonara", CLOSEST),
    "spring_rolls": _scan("fndds-58110130", "Spring rolls", "", "egg roll", 2),
    "steak": _scan("fndds-21101000", "Steak"),
    "strawberry_shortcake": _scan("fndds-53123070", "Strawberry shortcake"),
    "sushi": _scan("fndds-58151100", "Sushi", "", "piece", 6),
    "tacos": _scan("fndds-58102000", "Tacos", "", "small", 2),
    "takoyaki": _scan("fndds-26205110", "Takoyaki", "Octopus only. Closest match in the nutrition database."),
    "tiramisu": _scan("fndds-13252600", "Tiramisu"),
    "tuna_tartare": _scan("fndds-26153100", "Tuna tartare"),
    "waffles": _scan("fndds-55201000", "Waffles"),
    # Gym staples: not in Food-101. Add folders of your own photos with these names to teach the model.
    "chicken_breast": _scan("sr-05064", "Chicken breast"),
    "white_rice": _scan("sr-20045", "White rice"),
    "brown_rice": _scan("sr-20037", "Brown rice"),
    "boiled_eggs": _scan("fndds-31103010", "Boiled eggs"),
    "scrambled_eggs": _scan("sr-01132", "Scrambled eggs"),
    "porridge": _scan("sr-08121", "Porridge"),
    "banana": _scan("sr-09040", "Banana"),
    "apple": _scan("sr-09003", "Apple"),
    "broccoli": _scan("sr-11091", "Broccoli"),
    "sweet_potato": _scan("sr-11508", "Sweet potato"),
    "greek_yoghurt": _scan("sr-01256", "Greek yoghurt"),
    "protein_shake": _scan("sr-14066", "Protein shake", "Powder only. Log any milk separately."),
    "avocado": _scan("sr-09037", "Avocado"),
    "salmon": _scan("sr-15237", "Salmon"),
    "toast": _scan("sr-18069", "Toast"),
}

FOOD101_LABELS = tuple(list(SCAN_CLASSES)[:101])  # the dataset's 101 classes
GYM_LABELS = tuple(list(SCAN_CLASSES)[101:])


# The 103 foods of FoodSeg103, in the dataset's order (its mask ids 1 to 103; 0 is background).
# The model's second output says which of these it can see, so it works for plates with several foods.
FOODSEG103_NAMES = (
    "candy", "egg tart", "french fries", "chocolate", "biscuit", "popcorn", "pudding", "ice cream", "cheese butter",
    "cake", "wine", "milkshake", "coffee", "juice", "milk", "tea", "almond", "red beans", "cashew", "dried cranberries",
    "soy", "walnut", "peanut", "egg", "apple", "date", "apricot", "avocado", "banana", "strawberry", "cherry",
    "blueberry", "raspberry", "mango", "olives", "peach", "lemon", "pear", "fig", "pineapple", "grape", "kiwi", "melon",
    "orange", "watermelon", "steak", "pork", "chicken duck", "sausage", "fried meat", "lamb", "sauce", "crab", "fish",
    "shellfish", "shrimp", "soup", "bread", "corn", "hamburg", "pizza", "hanamaki baozi", "wonton dumplings", "pasta",
    "noodles", "rice", "pie", "tofu", "eggplant", "potato", "garlic", "cauliflower", "tomato", "kelp", "seaweed",
    "spring onion", "rape", "ginger", "okra", "lettuce", "pumpkin", "cucumber", "white radish", "carrot", "asparagus",
    "bamboo shoots", "broccoli", "celery stick", "cilantro mint", "snow peas", "cabbage", "bean sprouts", "onion",
    "pepper", "green beans", "French beans", "king oyster mushroom", "shiitake", "enoki mushroom", "oyster mushroom",
    "white button mushroom", "salad", "other ingredients",
)  # fmt: skip
FOODSEG103_LABELS = tuple(name.lower().replace(" ", "_") for name in FOODSEG103_NAMES)

# Seen but not worth logging on their own: garnishes, and labels too vague to give nutrition for
HIDDEN_INGREDIENTS = frozenset({"sauce", "garlic", "spring_onion", "ginger", "cilantro_mint", "other_ingredients"})

INGREDIENT_CLASSES = {
    "candy": _scan("fndds-91700010", "Lollies"),
    "egg_tart": _scan("fndds-53344000", "Egg tart", CLOSEST),
    "french_fries": _scan("fndds-71401031", "Chips (fries)"),
    "chocolate": _scan("sr-19120", "Chocolate"),
    "biscuit": _scan("fndds-53201000", "Biscuits", "", "cookie", 2),
    "popcorn": _scan("fndds-54403001", "Popcorn"),
    "pudding": _scan("fndds-13210280", "Pudding"),
    "ice_cream": _scan("fndds-13110100", "Ice cream"),
    "cheese_butter": _scan("fndds-14010000", "Cheese"),
    "cake": _scan("fndds-53100100", "Cake"),
    "wine": _scan("fndds-93401010", "Wine"),
    "milkshake": _scan("sr-01111", "Milkshake"),
    "coffee": _scan("sr-14209", "Coffee"),
    "juice": _scan("fndds-61210000", "Orange juice", "Logged as orange juice. Search for other juices."),
    "milk": _scan("sr-01077", "Milk"),
    "tea": _scan("fndds-92302000", "Tea"),
    "almond": _scan("sr-12061", "Almonds"),
    "red_beans": _scan("fndds-41105990", "Kidney beans"),
    "cashew": _scan("fndds-42104000", "Cashews"),
    "dried_cranberries": _scan("fndds-62109100", "Dried cranberries"),
    "soy": _scan("fndds-41107010", "Soybeans"),
    "walnut": _scan("fndds-42116000", "Walnuts"),
    "peanut": _scan("fndds-42111000", "Peanuts"),
    "egg": _scan("fndds-31103010", "Egg", "Logged as boiled. Fried or scrambled eggs have more fat: search for them."),
    "apple": _scan("sr-09003", "Apple"),
    "date": _scan("sr-09421", "Dates"),
    "apricot": _scan("fndds-63103010", "Apricot"),
    "avocado": _scan("sr-09037", "Avocado"),
    "banana": _scan("sr-09040", "Banana"),
    "strawberry": _scan("sr-09316", "Strawberries"),
    "cherry": _scan("fndds-63115010", "Cherries"),
    "blueberry": _scan("sr-09050", "Blueberries"),
    "raspberry": _scan("fndds-63219000", "Raspberries"),
    "mango": _scan("fndds-63129010", "Mango"),
    "olives": _scan("fndds-75510000", "Olives"),
    "peach": _scan("fndds-63135010", "Peach"),
    "lemon": _scan("fndds-61113010", "Lemon"),
    "pear": _scan("fndds-63137010", "Pear"),
    "fig": _scan("sr-09089", "Figs"),
    "pineapple": _scan("fndds-63141010", "Pineapple"),
    "grape": _scan("fndds-63123000", "Grapes"),
    "kiwi": _scan("fndds-63126500", "Kiwi fruit"),
    "melon": _scan("fndds-63109010", "Rockmelon"),
    "orange": _scan("sr-09200", "Orange"),
    "watermelon": _scan("fndds-63149010", "Watermelon"),
    "steak": _scan("sr-23630", "Steak"),
    "pork": _scan("fndds-22400100", "Pork"),
    "chicken_duck": _scan(
        "sr-05064", "Chicken", "Logged as skinless chicken breast. Duck or chicken with skin has more fat."
    ),
    "sausage": _scan("fndds-25221400", "Sausage"),
    "fried_meat": _scan(
        "fndds-24127200", "Fried chicken", "Logged as fried chicken breast. Search for other fried meats."
    ),
    "lamb": _scan("fndds-23101000", "Lamb"),
    "sauce": _scan("fndds-28520010", "Sauce"),
    "crab": _scan("fndds-26305160", "Crab"),
    "fish": _scan("fndds-26109120", "Fish", "Logged as baked white fish. Search for salmon or fried fish."),
    "shellfish": _scan("fndds-26300000", "Shellfish"),
    "shrimp": _scan("fndds-26319110", "Prawns"),
    "soup": _scan("fndds-75649110", "Soup", "Logged as vegetable soup. Search for other soups."),
    "bread": _scan("sr-18069", "Bread"),
    "corn": _scan("fndds-75216120", "Corn"),
    "hamburg": _scan("fndds-27510521", "Burger"),
    "pizza": _scan("fndds-58106210", "Pizza"),
    "hanamaki_baozi": _scan("fndds-58123120", "Steamed bun"),
    "wonton_dumplings": _scan("fndds-58112510", "Dumplings", "", "item", 6),
    "pasta": _scan("sr-20121", "Pasta"),
    "noodles": _scan("fndds-56112000", "Noodles"),
    "rice": _scan("sr-20045", "Rice"),
    "pie": _scan("fndds-53300100", "Pie"),
    "tofu": _scan("sr-16427", "Tofu"),
    "eggplant": _scan("fndds-75217020", "Eggplant"),
    "potato": _scan("sr-11674", "Potato"),
    "garlic": _scan("fndds-75111500", "Garlic"),
    "cauliflower": _scan("fndds-75214020", "Cauliflower"),
    "tomato": _scan("sr-11529", "Tomato"),
    "kelp": _scan("fndds-75127500", "Seaweed"),
    "seaweed": _scan("fndds-75127500", "Seaweed"),
    "spring_onion": _scan("fndds-75117010", "Spring onion"),
    "rape": _scan("fndds-75210020", "Asian greens"),
    "ginger": _scan("sr-11216", "Ginger"),
    "okra": _scan("fndds-75220020", "Okra"),
    "lettuce": _scan("fndds-75113000", "Lettuce"),
    "pumpkin": _scan("fndds-73201020", "Pumpkin"),
    "cucumber": _scan("fndds-75111000", "Cucumber"),
    "white_radish": _scan("fndds-75227110", "White radish (daikon)"),
    "carrot": _scan("fndds-73102220", "Carrots"),
    "asparagus": _scan("fndds-75202020", "Asparagus"),
    "bamboo_shoots": _scan("fndds-75203028", "Bamboo shoots"),
    "broccoli": _scan("sr-11091", "Broccoli"),
    "celery_stick": _scan("fndds-75109000", "Celery"),
    "cilantro_mint": _scan("fndds-75109550", "Coriander"),
    "snow_peas": _scan("fndds-75127750", "Snow peas"),
    "cabbage": _scan("fndds-75103000", "Cabbage"),
    "bean_sprouts": _scan("fndds-75101000", "Bean sprouts"),
    "onion": _scan("fndds-75117020", "Onion"),
    "pepper": _scan("sr-11821", "Capsicum"),
    "green_beans": _scan("fndds-75205030", "Green beans"),
    "french_beans": _scan("fndds-75205030", "Green beans"),
    "king_oyster_mushroom": _scan("sr-11987", "Mushrooms"),
    "shiitake": _scan("sr-11238", "Shiitake mushrooms"),
    "enoki_mushroom": _scan("sr-11950", "Enoki mushrooms"),
    "oyster_mushroom": _scan("sr-11987", "Mushrooms"),
    "white_button_mushroom": _scan("sr-11260", "Mushrooms"),
    "salad": _scan("fndds-75143050", "Salad", "Without dressing. Log the dressing separately."),
    "other_ingredients": _scan("fndds-58400000", "Other"),
}
INGREDIENT_PREFIX = "ingredient:"  # how a scanned food is passed to the add page, so it can't clash with a dish
