import csv
import gzip
import json
import re
import sqlite3
import threading
from datetime import timedelta
from pathlib import Path

import pytest
from conftest import TODAY

from gym_tracker import db, foods, meals
from gym_tracker.food_data import COMMON_FOODS, NUTRIENTS

ROOT = Path(__file__).resolve().parent.parent
MODEL = ROOT / "gym_tracker/data/food_model"
STATIC = ROOT / "gym_tracker/static"
PICTURES = STATIC / "img/foods"

FOOD101 = """apple_pie baby_back_ribs baklava beef_carpaccio beef_tartare beet_salad beignets bibimbap bread_pudding
breakfast_burrito bruschetta caesar_salad cannoli caprese_salad carrot_cake ceviche cheese_plate cheesecake
chicken_curry chicken_quesadilla chicken_wings chocolate_cake chocolate_mousse churros clam_chowder club_sandwich
crab_cakes creme_brulee croque_madame cup_cakes deviled_eggs donuts dumplings edamame eggs_benedict escargots
falafel filet_mignon fish_and_chips foie_gras french_fries french_onion_soup french_toast fried_calamari fried_rice
frozen_yogurt garlic_bread gnocchi greek_salad grilled_cheese_sandwich grilled_salmon guacamole gyoza hamburger
hot_and_sour_soup hot_dog huevos_rancheros hummus ice_cream lasagna lobster_bisque lobster_roll_sandwich
macaroni_and_cheese macarons miso_soup mussels nachos omelette onion_rings oysters pad_thai paella pancakes
panna_cotta peking_duck pho pizza pork_chop poutine prime_rib pulled_pork_sandwich ramen ravioli red_velvet_cake
risotto samosa sashimi scallops seaweed_salad shrimp_and_grits spaghetti_bolognese spaghetti_carbonara spring_rolls
steak strawberry_shortcake sushi tacos takoyaki tiramisu tuna_tartare waffles""".split()  # noqa: SIM905


def text(response):
    return response.get_data(as_text=True)


@pytest.fixture
def model_dir(tmp_path, app):
    """A stand-in scanner: the page only needs the files to exist to switch on."""
    folder = tmp_path / "food_model"
    folder.mkdir()
    for name in ("vision.onnx", "model.onnx", "foods.bin"):
        (folder / name).write_bytes(b"not a real model")
    (folder / "labels.json").write_text(json.dumps(FOOD101))
    metrics = {"photos": 7000, "top1": 0.594, "top5": 0.849}
    (folder / "foods.json").write_text(json.dumps({"foods": list(foods.dishes()), "metrics": metrics}))
    app.config["FOOD_MODEL_DIR"] = str(folder)
    return folder


def add(browser, food_id="sr-09040", **fields):
    form = {"portion": "4", "count": "1", "meal": "breakfast", "day": TODAY.isoformat()}  # 4: a medium banana
    form.update(fields)
    return browser.post(f"/food/add/{food_id}", form)


# The nutrition data


def test_database_is_built_from_usda_data():
    conn = sqlite3.connect(foods.DATA_PATH)
    info = dict(conn.execute("SELECT key, value FROM info"))
    assert "USDA SR28" in info["sources"] and "FNDDS" in info["sources"]
    assert int(info["foods"]) > 13000
    columns = {row[1] for row in conn.execute("PRAGMA table_info(foods)")}
    assert {nutrient.key for nutrient in NUTRIENTS} <= columns


@pytest.mark.parametrize(
    "food_id, kcal, protein, carbs, fat",
    [
        ("sr-09040", 89, 1.09, 22.84, 0.33),  # banana
        ("sr-05064", 165, 31.02, 0, 3.57),  # chicken breast, roasted
        ("sr-20045", 130, 2.69, 28.17, 0.28),  # white rice, cooked
        ("sr-01123", 143, 12.56, 0.72, 9.51),  # egg
    ],
)
def test_values_match_usda(food_id, kcal, protein, carbs, fat):
    food = foods.get(food_id)
    assert food.per_100g["kcal"] == kcal
    assert food.per_100g["protein"] == pytest.approx(protein)
    assert food.per_100g["carbs"] == pytest.approx(carbs)
    assert food.per_100g["fat"] == pytest.approx(fat)


def test_amounts_scale_with_grams():
    banana = foods.get("sr-09040")
    assert banana.starting_portion.label.startswith("1 medium")
    amounts = banana.amounts(118)
    assert round(amounts["kcal"]) == 105
    assert round(amounts["fibre"], 1) == 3.1
    assert banana.portion_choices[-1].label == "100 g"


def test_common_foods_and_dishes_all_exist():
    for food in COMMON_FOODS:
        assert foods.get(food.id) is not None, food.id
    without = [label for label, dish in foods.dishes().items() if not foods.get(dish.food_id)]
    assert without == ["thali", "hot_pot", "bento"]  # too different every time, so the scanner offers a search


def test_the_scanner_knows_dishes_and_plain_foods():
    dishes = foods.dishes()
    assert len(dishes) == 845
    assert set(FOOD101) <= set(dishes)
    assert {"chicken_breast", "white_rice", "banana", "protein_shake", "butter_chicken", "laksa"} <= set(dishes)
    with open(ROOT / "gym_tracker/data/dishes.csv", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            assert re.fullmatch(r"[a-z0-9_]+", row["label"]) and row["name"][0].isupper(), row["label"]
            assert row["looks_like"].strip(), row["label"]  # the scanner recognises it by this


def test_the_scanner_knows_what_people_eat_in_australia():
    dishes = foods.dishes()
    known = {"meat_pie", "parma_and_chips", "dim_sim", "chiko_roll", "potato_cake", "lamington", "finger_bun"}
    for label in known | {"kangaroo", "barramundi", "burger_with_the_lot", "zucchini_slice", "cappuccino"}:
        assert foods.scan_choices()[label]["kcal"], label
        assert dishes[label].food_id
    assert [hit.name for hit in foods.search("parma")][:2] == ["Parma, chips and salad", "Chicken parma"]


def test_every_food_has_a_picture():
    conn = foods.connection()
    without = conn.execute("SELECT COUNT(*) FROM foods WHERE id NOT IN (SELECT food_id FROM pictures)").fetchone()[0]
    assert without == 0
    used = {row["name"] for row in conn.execute("SELECT DISTINCT name FROM pictures")}
    used |= {dish.picture for dish in foods.dishes().values()} | {foods.ANY_FOOD}
    on_disk = {path.relative_to(PICTURES).with_suffix("").as_posix() for path in PICTURES.rglob("*.webp")}
    assert used <= on_disk
    assert foods.get("sr-09040").picture == "banana" and foods.get("sr-20045").picture == "i/rice"


def test_every_food_photo_is_credited():
    credits = foods.photo_credits()
    assert {path.stem for path in PICTURES.glob("*.webp")} == set(credits)
    for name, photo in credits.items():
        assert photo["credit"] and photo["licence"] and photo["link"].startswith("https://"), name


def test_dishes_from_recipes():
    butter_chicken = foods.get(foods.dishes()["butter_chicken"].food_id)
    assert butter_chicken.from_recipe and butter_chicken.id.startswith("mix-")
    assert 130 < butter_chicken.per_100g["kcal"] < 200 and butter_chicken.per_100g["protein"] > 8
    assert "chicken thigh" in butter_chicken.usda_name  # what it's made of
    assert not foods.get("sr-09040").from_recipe
    for food_id, alcohol in foods.connection().execute("SELECT id, alcohol FROM foods WHERE id LIKE 'mix-%'"):
        food = foods.get(food_id)
        value = food.per_100g
        from_macros = 4 * value["protein"] + 4 * value["carbs"] + 9 * value["fat"] + 7 * (alcohol or 0)
        assert value["kcal"] == pytest.approx(from_macros, rel=0.2, abs=12), (food.name, from_macros)


def test_starting_portions_are_everyday_amounts():
    odd = re.compile(r"cubic inch|surface inch|\bpod\b|yield|any size|NFS|NS as to|×", re.IGNORECASE)
    for label, choice in foods.scan_choices().items():
        if "food" not in choice:
            continue
        assert not odd.search(choice["serving"]), (label, choice["serving"])
        grams = foods.get(choice["food"]).portion_choices[choice["portion"]].grams * choice["count"]
        assert 4 <= grams <= 1000, (label, choice["serving"])
        assert choice["kcal"] is not None, label


@pytest.mark.parametrize(
    "label, grams, count, said",
    [
        ("1 cup", 248, 2, "2 cups (496 g)"),
        ("1 cup, sliced", 150, 0.25, "¼ cup, sliced (38 g)"),
        ("1 piece/slice, any size", 175, 1, "1 slice (175 g)"),
        ("1 item, any size", 25, 6, "6 pieces (150 g)"),
        ('1 patty (approx 2-1/4" dia)', 17, 4, "4 patties (68 g)"),
        ("1 skewer with sauce", 45, 4, "4 skewers with sauce (180 g)"),
        ('1 medium (7" to 7-7/8" long)', 118, 2, "2 medium (236 g)"),
        ("1 potato, any size", 147, 1.5, "1½ potatoes (220 g)"),
        ("1 slice (21 g)", 21, 2, "2 slices (42 g)"),
        ("1 cup", 100, 1.3, "1.3 cups (130 g)"),
        ("3 oz", 85, 2, "170 g"),
        ("100 g", 100, 1, "100 g"),
        ("Typical serving", 30, 1, "1 serving (30 g)"),
    ],
)
def test_servings_read_well(label, grams, count, said):
    assert foods.serving(label, grams, count) == said


def test_scan_choices():
    choices = foods.scan_choices()
    assert choices["sushi"]["count"] == 6 and choices["sushi"]["serving"] == "6 pieces (180 g)"
    assert choices["pizza"]["kcal"] > 300 and choices["pizza"]["picture"] == "pizza"
    assert "food" not in choices["thali"] and choices["thali"]["name"]
    assert foods.scanned_dish("sushi").food_id == choices["sushi"]["food"]
    assert not any(foods.scanned_dish(label) for label in ("thali", "nope", "", None))


def test_search_finds_dishes_by_the_names_people_use():
    hit = foods.search("schnitzel")[0]
    assert hit.name == "Schnitzel" and hit.dish == "schnitzel"  # USDA only has fried chicken breast
    assert foods.search("butter chicken")[0].name == "Butter chicken"
    assert foods.search("biryani")[0].dish.endswith("biryani")
    assert "Banana" in [hit.name for hit in foods.search("banana")[:3]]


def test_search_puts_everyday_foods_first():
    assert foods.search("chicken breast")[0].name == "Chicken breast, cooked"
    assert foods.search("rice")[0].name == "White rice, cooked"
    assert foods.search("egg")[0].name.startswith("Egg")
    assert len(foods.search("chicken", limit=5)) == 5


def test_search_understands_australian_words():
    assert any("yogurt" in hit.name.lower() or "yoghurt" in hit.name.lower() for hit in foods.search("yoghurt"))
    assert any("Shrimp" in hit.name for hit in foods.search("prawns"))
    assert any("Beets" in hit.name for hit in foods.search("beetroot"))


def test_search_edge_cases():
    assert [hit.id for hit in foods.search("")] == [hit.id for hit in foods.popular()]
    assert foods.search("zzzqqq") == []
    assert foods.search("'; DROP TABLE foods; --") == []
    assert foods.get("sr-09040") is not None
    assert foods.get("../etc/passwd") is None and foods.get("sr-99999999") is None


def test_format_amount():
    assert foods.format_amount("kcal", 1234.4) == "1,234"
    assert foods.format_amount("protein", 31.02) == "31.0"
    assert foods.format_amount("cholesterol", 0.4) == "0.4"
    assert foods.format_amount("mono_fat", None) == "–"


# Pages


@pytest.mark.parametrize("path", ["/food", "/food/search?q=egg", "/food/add/sr-09040", "/food/scan"])
def test_food_pages_need_login(guest, path):
    assert guest.get(path).status_code in (302, 303)


def test_empty_day(browser):
    page = text(browser.get("/food"))
    assert "Today" in page and page.count("ideas, one tap to log") == 4
    assert 'class="food-ring__value">0<' in page
    assert 'placeholder="Search foods"' in page
    assert "Scan food" not in page  # no model yet
    assert 'href="/food"' in page  # in the menu
    assert "Log something to see your protein" in page


def test_search_page(browser):
    page = text(browser.get("/food/search?q=banana&meal=snacks&day=2026-12-10"))
    assert "Add food to snacks" in page
    assert "Banana" in page and "105</strong> kcal" in page
    assert "/food/add/sr-09040?day=2026-12-10&amp;meal=snacks" in page
    assert re.search(r'<img src="/static/img/foods/banana\.webp\?v=[0-9a-f]+" alt=""', page)
    empty = text(browser.get("/food/search"))
    assert "Everyday foods" in empty and "Chicken breast, cooked" in empty
    assert "No foods match" in text(browser.get("/food/search?q=zzzqqq"))


def test_add_page(browser):
    page = text(browser.get("/food/add/sr-09040?meal=breakfast"))
    assert '<h1 class="page-title">Banana</h1>' in page
    assert "USDA: Bananas, raw" in page
    assert "selected>1 medium (118 g)</option>" in page
    assert "data-total-kcal>105<" in page
    shown = re.findall(r'data-nutrient="([a-z_]+)"', page)
    assert shown == ["protein", "carbs", "fat", "fibre", "sugars", "sat_fat", "mono_fat", "poly_fat", "cholesterol"]
    assert "Vitamins" not in page and "Minerals" not in page  # only macros and fats
    assert 'id="food-per100"' in page
    assert "data-meal-auto" not in page  # the meal was given
    assert "data-meal-auto" in text(browser.get("/food/add/sr-09040"))


def test_add_page_from_a_scan(browser):
    page = text(browser.get("/food/add/fndds-72116150?scan=caesar_salad&confidence=82&portion=0"))
    assert "Scanned · 82% sure" in page and '<h1 class="page-title">Caesar salad</h1>' in page
    assert "Without dressing. Log the dressing separately." in page
    assert 'name="scan" value="caesar_salad"' in page
    assert "Scanned" not in text(browser.get("/food/add/fndds-72116150?scan=not_a_label"))


def test_add_page_for_a_dish_found_by_name(browser):
    food_id = foods.dishes()["sushi"].food_id
    page = text(browser.get(f"/food/add/{food_id}?dish=sushi"))
    assert '<h1 class="page-title">Sushi</h1>' in page and "Scanned" not in page
    assert 'name="dish" value="sushi"' in page and 'value="6"' in page  # six pieces to start with
    response = add(browser, food_id, dish="sushi", portion="0", count="6")
    assert "Added Sushi to breakfast" in text(browser.get(response.headers["Location"]))
    assert "Scanned" not in text(browser.get("/food"))


def test_add_page_for_a_recipe_says_so(browser):
    page = text(browser.get(f"/food/add/{foods.dishes()['butter_chicken'].food_id}?dish=butter_chicken"))
    assert "Worked out from a typical recipe" in page and "USDA:" not in page
    assert "Photo: <a href=" in page  # the photo's credit


def test_unknown_food_is_404(browser):
    assert browser.get("/food/add/sr-00000").status_code == 404
    assert browser.get("/food/add/nonsense").status_code == 404
    assert add(browser, "sr-00000").status_code == 404


def test_saving_a_portion(browser):
    response = add(browser, count="2")
    assert response.status_code == 303
    assert response.headers["Location"].endswith(f"/food?day={TODAY.isoformat()}#meal-breakfast")
    page = text(browser.get(response.headers["Location"]))
    assert "Added Banana to breakfast (236 g, 210 kcal)." in page
    assert "2 medium (236 g)" in page
    assert 'class="food-ring__value">210<' in page
    assert page.count("ideas, one tap to log") == 3
    assert "Percentages are of the US FDA daily values" in page


def test_saving_grams(browser):
    add(browser, "sr-05064", portion="grams", grams="150", meal="dinner")
    page = text(browser.get("/food"))
    assert "Chicken breast, cooked" in page and "150 g" in page
    assert "<strong>47</strong>" in page  # 46.5 g protein, rounded


def test_bad_amounts_are_refused(browser):
    response = add(browser, portion="grams", grams="0")
    assert response.headers["Location"].startswith("/food/add/sr-09040")
    assert "Enter an amount between 1 and 5,000 grams." in text(browser.get(response.headers["Location"]))
    add(browser, portion="grams", grams="99999")
    add(browser, count="nan")  # counts as one
    entries = text(browser.get("/food"))
    assert "Banana" in entries and "99999" not in entries


def test_meal_and_day_are_checked(browser):
    future = (TODAY + timedelta(days=3)).isoformat()
    add(browser, meal="midnight feast", day=future)
    page = text(browser.get("/food"))
    assert "Banana" in page.split('id="meal-snacks"')[1]  # an unknown meal goes to snacks
    assert "Next day" not in page  # today is the latest day


def test_days(browser):
    yesterday = (TODAY - timedelta(days=1)).isoformat()
    add(browser, day=yesterday)
    assert "food-entry__name" not in text(browser.get("/food"))
    page = text(browser.get(f"/food?day={yesterday}"))
    assert "Yesterday" in page and 'class="food-entry__name"' in page
    assert re.search(r'food-day is-picked"[^>]*aria-current="date".*?Thursday 10: 105 kcal', page, re.S)
    page = text(browser.get("/food?day=2026-12-03"))
    assert "Thu 3 Dec" in page and "The week after" in page and "The week after" not in text(browser.get("/food"))


def test_deleting(browser, make_browser):
    add(browser)
    entry = db.food_entries(db.connect(browser.client.application.config["DATABASE"]), 1, TODAY)[0]
    other = make_browser("other")
    other.post(f"/food/entries/{entry.id}/delete", {"day": TODAY.isoformat()})
    assert "food-entry__name" in text(browser.get("/food"))  # someone else can't remove it
    response = browser.post(f"/food/entries/{entry.id}/delete", {"day": TODAY.isoformat()})
    page = text(browser.get(response.headers["Location"]))
    assert "Removed from your food log." in page and page.count("ideas, one tap to log") == 4


def test_scanned_entries_are_marked(browser):
    response = add(browser, "fndds-58151100", scan="sushi", portion="0", count="6")
    page = text(browser.get(response.headers["Location"]))
    assert "Added Sushi to breakfast" in page
    assert '">Sushi</a>' in page and "Scanned" in page and "6 pieces (180 g)" in page
    add(browser, "sr-09040", scan="sushi")  # a label that doesn't match the food keeps the food's name
    assert '">Banana</a>' in text(browser.get("/food"))


def test_targets(browser):
    response = browser.post("/food/targets", {"kcal": "2500", "protein": "160", "carbs": "", "fat": "70", "day": ""})
    assert response.status_code == 303
    page = text(browser.get("/food"))
    assert "Daily targets saved." in page
    assert "of 2,500" in page and "2,500</strong> kcal left" in page
    assert '<strong>0</strong><span class="food-macro__of"> / 160 g</span>' in page
    assert 'value="160"' in page
    error = browser.post("/food/targets", {"kcal": "90000"})
    assert "Calories target should be between 500 and 10,000." in text(browser.get(error.headers["Location"]))
    add(browser, "sr-04053", portion="grams", grams="400")  # 400 g of olive oil: 3,536 kcal
    assert "kcal over" in text(browser.get("/food"))


def test_protein_suggestion_uses_bodyweight(browser):
    assert "of protein a day suits your bodyweight" not in text(browser.get("/food"))
    browser.post("/about-you", {"bodyweight": "80", "height_feet": "", "height_inches": "", "in_averages": "1"})
    assert "about 128–176 g of protein a day suits your bodyweight (80 kg)" in text(browser.get("/food"))


def test_food_is_deleted_with_the_account(app, browser):
    add(browser)
    conn = db.connect(app.config["DATABASE"])
    assert conn.execute("SELECT COUNT(*) FROM food_entries").fetchone()[0] == 1
    db.delete_user(conn, 1)
    assert conn.execute("SELECT COUNT(*) FROM food_entries").fetchone()[0] == 0


# The scanner


def test_scanner_without_a_model(browser):
    response = browser.get("/food/scan")
    page = text(response)
    assert "The food scanner isn't set up yet" in page and "ml/README.md" in page
    assert "wasm-unsafe-eval" in response.headers["Content-Security-Policy"]
    assert "food-scan.js" not in page


def test_scanner_with_a_model(browser, model_dir):
    response = browser.get("/food/scan?meal=lunch")
    page = text(response)
    assert "Take a photo" in page and 'capture="environment"' in page
    for data, name in (("vision", "vision.onnx"), ("numbers", "foods.bin"), ("own", "model.onnx")):
        assert re.search(rf'data-{data}="/food-model/{name}\?v=[0-9a-f]+"', page), name
    assert 'data-wasm="/runtime/ort/"' in page and 'data-meal="lunch"' in page
    assert "It knows 845 foods" in page and "On 7,000 test photos" in page
    assert "its first guess was right 59% of the time" in page and "in its first five 85% of the time" in page
    choices = browser.get(re.search(r'data-choices="([^"]+)"', page).group(1))
    assert "immutable" in choices.headers["Cache-Control"]
    assert choices.json["sushi"]["food"] == "fndds-58151100" and choices.json["thali"]["name"]
    assert browser.get(choices.json["pizza"]["picture"]).mimetype == "image/webp"
    assert "script-src 'self' 'wasm-unsafe-eval'" in response.headers["Content-Security-Policy"]
    assert "img-src 'self' data: blob:" in response.headers["Content-Security-Policy"]
    assert "Scan food" in text(browser.get("/food"))


@pytest.mark.parametrize("name", ["vision.onnx", "foods.bin", "foods.json", "model.onnx", "labels.json"])
def test_scanner_needs_all_its_files(browser, model_dir, name):
    (model_dir / name).unlink()
    assert "The food scanner isn't set up yet" in text(browser.get("/food/scan"))


def test_scanner_files_have_to_agree(browser, model_dir):
    (model_dir / "labels.json").write_text(json.dumps([*FOOD101, "something_new"]))
    assert "The food scanner isn't set up yet" in text(browser.get("/food/scan"))


def test_scanned_foods_come_back_to_the_scan(browser, model_dir):
    back = "/food/scan?day=2026-12-11&restore=1&added=white_rice"
    rice = foods.dishes()["white_rice"].food_id
    page = text(browser.get(f"/food/add/{rice}?scan=white_rice&next={back.replace('&', '%26')}"))
    assert '<h1 class="page-title">White rice</h1>' in page
    assert 'name="next" value="/food/scan?day=2026-12-11&amp;restore=1&amp;added=white_rice"' in page
    assert 'href="/food/scan?day=2026-12-11&amp;restore=1">Back to the scan' in page
    response = add(browser, rice, portion="0", scan="white_rice", meal="lunch", next=back)
    assert response.headers["Location"] == "/food/scan?day=2026-12-11&restore=1&added=white_rice&meal=lunch"
    page = text(browser.get(response.headers["Location"]))
    assert "Added White rice to lunch" in page
    assert '">White rice</a>' in text(browser.get("/food"))


def test_only_the_scan_page_is_a_place_to_come_back_to(browser):
    for target in ("https://evil.example/food/scan", "//evil.example/food/scan", "/food", "/account"):
        response = add(browser, next=target)
        assert response.headers["Location"].startswith("/food?day="), target
        assert "Back to the scan" not in text(browser.get(f"/food/add/sr-09040?next={target}"))


def test_only_the_scanner_may_run_webassembly(browser, model_dir):
    for path in ("/food", "/", "/food/search"):
        policy = browser.get(path).headers["Content-Security-Policy"]
        assert "wasm-unsafe-eval" not in policy and "blob:" not in policy


def test_model_files(guest, model_dir):
    response = guest.get("/food-model/model.onnx?v=abc")
    assert response.data == b"not a real model"
    assert "immutable" in response.headers["Cache-Control"]
    assert guest.get("/food-model/labels.json").json[0] == "apple_pie"
    assert guest.get("/food-model/secret.txt").status_code == 404
    assert guest.get("/food-model/metrics.json").status_code == 404
    assert guest.get("/food-model/..%2Fconfig.py").status_code == 404


def test_the_bundled_scanner_matches_the_food_list():
    info = json.loads((MODEL / "foods.json").read_text())
    assert info["foods"] == list(foods.dishes())  # run ml/build_scanner.py after changing dishes.csv
    rows = len(info["foods"]) + info["not_food"]
    assert len(info["scales"]) == rows
    assert (MODEL / "foods.bin").stat().st_size == rows * info["size"]
    assert set(json.loads((MODEL / "labels.json").read_text())) == set(FOOD101)
    assert 0.5 < info["metrics"]["top1"] <= info["metrics"]["top5"] <= 1 and info["metrics"]["photos"] > 1000


def test_the_bundled_models_run():
    ort = pytest.importorskip("onnxruntime")
    import numpy as np

    image = np.zeros((1, 3, 224, 224), dtype=np.float32)
    outputs = {}
    for name in ("vision.onnx", "model.onnx"):
        session = ort.InferenceSession(str(MODEL / name), providers=["CPUExecutionProvider"])
        outputs[name] = session.run(None, {session.get_inputs()[0].name: image})[0]
    assert outputs["model.onnx"].shape == (1, 101)
    assert outputs["vision.onnx"].shape == (1, 512)
    assert np.linalg.norm(outputs["vision.onnx"]) == pytest.approx(1, abs=1e-3)


def test_the_app_and_the_tests_do_the_same_sums():
    script = (ROOT / "gym_tracker/static/js/food-model.js").read_text()
    shrink, test = (ROOT / "ml/shrink_vision.py").read_text(), (ROOT / "ml/test_scanner.py").read_text()
    trainer = (ROOT / "ml/train_food_model.py").read_text()
    assert "const SIZE = 224;" in script and "SIZE = 224" in shrink and "IMAGE_SIZE = 224" in trainer
    for numbers in ("0.48145466, 0.4578275, 0.40821073", "0.26862954, 0.26130258, 0.27577711"):
        assert numbers in script and numbers in shrink
    for numbers in ("0.485, 0.456, 0.406", "0.229, 0.224, 0.225"):
        assert numbers in script and numbers in test and numbers in trainer
    assert "224 / 256" in script and "SIZE / 256" in test and "T.Resize(256)" in trainer


def test_photos_the_scanner_learned_from_are_licensed():
    with open(ROOT / "ml/scanner_photos.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) > 200
    for row in rows:
        assert re.fullmatch(r"CC0|Public domain|Attribution|CC BY \d\.\d", row["licence"]), row
        assert row["author"] and row["link"].startswith("https://commons.wikimedia.org/"), row
        assert not row["food"] or row["food"] in foods.dishes(), row


def test_everyday_photos_the_scanner_learned_from_are_credited():
    with open(ROOT / "ml/lesson_photos.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 20_616
    for row in rows:
        assert re.fullmatch(r"https://creativecommons.org/licenses/by/[24]\.0/", row["licence"]), row
        assert row["author"] and row["link"].startswith("https://") and row["food"] in foods.dishes(), row


# Meal photos


def test_meal_photo_needs_a_meal(browser):
    page = text(browser.get("/food/photo"))
    assert "Your first meal photo starts with a meal" in page and "photo-data" not in page


def photo_data(page):
    return json.loads(re.search(r'id="photo-data">(.*?)</script>', page, re.S).group(1))


def test_meal_photo(browser):
    add(browser, "sr-05064", portion="grams", grams="200", meal="lunch")  # chicken breast
    add(browser, "sr-20045", portion="grams", grams="300", meal="lunch")  # white rice
    add(browser, "sr-09040", meal="breakfast")
    page = text(browser.get("/food/photo?meal=lunch"))
    data = photo_data(page)
    assert data["kind"] == "meal" and data["title"] == "Lunch" and data["day"] == TODAY.isoformat()
    assert [food["name"] for food in data["foods"]] == ["White rice", "Chicken breast"]  # most calories first
    assert data["kcal"] == "720" and data["protein"] == 70
    assert "Your meal photo: Lunch on" in page and ">Today, lunch</option>" in page
    assert "/food/photo?day=" + TODAY.isoformat() + "&amp;meal=lunch" in text(browser.get("/food"))
    # The whole day, and the list to choose from
    everything = photo_data(text(browser.get(f"/food/photo?of={TODAY.isoformat()}:")))
    assert everything["title"] == "Day of eating" and len(everything["foods"]) == 3
    assert photo_data(text(browser.get(f"/food/photo?of={TODAY.isoformat()}:breakfast")))["title"] == "Breakfast"
    # Anything else falls back to the latest meal
    for query in ("", "?day=2020-01-01", "?day=nonsense&meal=nonsense", "?of=nonsense:lunch"):
        assert browser.get("/food/photo" + query).status_code == 200, query
    assert photo_data(text(browser.get("/food/photo")))["title"] == "Breakfast"


def test_photo_pages_link_to_each_other(browser):
    page = text(browser.get("/photo"))
    assert re.search(r'href="/food/photo"[^>]*>Meal</a>', page)
    assert re.search(r'href="/photo" aria-current="page"[^>]*>Workout</a>', page)


# Credits


def test_credits(guest):
    page = text(guest.get("/credits"))
    assert "TinyCLIP" in page and "Food-101" in page and "FoodData Central" in page and "RepDB" in page
    assert page.count('class="photo-credit"') == len(foods.photo_credits())
    assert "https://creativecommons.org/licenses/by-sa/4.0/" in page
    assert 'href="/credits"' in text(guest.get("/app"))  # in the footer


# The installable app


def test_manifest(guest):
    response = guest.get("/manifest.webmanifest")
    assert response.mimetype == "application/manifest+json"
    data = response.json
    assert data["display"] == "standalone" and data["start_url"].startswith("/")
    sizes = {icon["sizes"] for icon in data["icons"]}
    assert {"192x192", "512x512"} <= sizes and any(icon.get("purpose") == "maskable" for icon in data["icons"])
    for icon in data["icons"]:
        assert guest.get(icon["src"]).mimetype == "image/png"


def test_service_worker(guest):
    response = guest.get("/sw.js")
    assert response.mimetype == "text/javascript" and response.headers["Cache-Control"] == "no-cache"
    script = text(response)
    precache = json.loads(re.search(r"const PRECACHE = (\[.*?\]);", script).group(1))
    assert "/offline" in precache
    for url in precache:
        assert guest.get(url).status_code == 200, url
    assert 'request.mode === "navigate"' in script  # pages always come from the network


def test_offline_and_get_app_pages_are_public(guest):
    assert "You're offline" in text(guest.get("/offline"))
    page = text(guest.get("/app"))
    assert "Add to Home Screen" in page and "data-install-button" in page


def test_pages_link_the_manifest(browser):
    page = text(browser.get("/"))
    assert '<link rel="manifest" href="/manifest.webmanifest">' in page
    assert "apple-touch-icon" in page and "viewport-fit=cover" in page
    assert 'href="/app"' in page


def test_runtime_is_sent_gzipped(guest):
    packed = guest.get("/runtime/ort/ort-wasm-simd-threaded.wasm", headers={"Accept-Encoding": "gzip, br"})
    assert packed.headers["Content-Encoding"] == "gzip" and packed.mimetype == "application/wasm"
    assert gzip.decompress(packed.data)[:4] == b"\0asm"
    assert ".gz" not in packed.headers.get("Content-Disposition", ""), "the iPhone app would get it still packed"
    plain = guest.get("/runtime/ort/ort-wasm-simd-threaded.wasm", headers={"Accept-Encoding": "identity"})
    assert plain.data[:4] == b"\0asm" and "Content-Encoding" not in plain.headers
    assert guest.get("/runtime/ort/ort.wasm.min.mjs").mimetype == "text/javascript"
    assert guest.get("/runtime/ort/LICENSE").status_code == 404
    assert guest.get("/runtime/ort/..%2F..%2Fdb.py").status_code == 404


# --- example meals ---


@pytest.mark.parametrize("meal", meals.everything().values(), ids=lambda meal: meal.slug)
def test_every_example_meal_is_complete(meal):
    assert meal.meal in ("breakfast", "lunch", "dinner", "snacks")
    assert 100 < meal.kcal < 900 and meal.items
    assert abs(meal.protein * 4 + meal.carbs * 4 + meal.fat * 9 - meal.kcal) < meal.kcal * 0.2  # the macros add up
    assert (STATIC / meal.card).is_file() and (STATIC / meal.photo).is_file()
    assert meal.picture in foods.photo_credits()
    assert 20 < len(meal.about) <= 110


def test_there_are_ideas_for_every_meal_and_want():
    for meal in ("breakfast", "lunch", "dinner", "snacks"):
        assert len(meals.ideas(meal)) == 6
    assert all(meal.protein >= 15 for meal in meals.ideas(want="protein"))
    assert all(meal.kcal < 400 for meal in meals.ideas(want="light"))
    meaty = re.compile("chicken|beef|fish|meat|satay|bolognese|pho", re.I)
    assert not any(meaty.search(item.name) for meal in meals.ideas(want="veggie") for item in meal.items)


def test_an_example_meal_logs_everything_in_it(browser):
    idea = meals.everything()["butter-chicken-and-rice"]
    page = text(browser.get("/food"))
    assert 'action="/food/ideas/butter-chicken-and-rice/add"' in page
    response = browser.post("/food/ideas/butter-chicken-and-rice/add", {"day": TODAY.isoformat(), "meal": "lunch"})
    assert response.headers["Location"].endswith(f"/food?day={TODAY.isoformat()}#meal-lunch")
    page = text(browser.get(response.headers["Location"]))
    assert f"Added Butter chicken and rice to lunch ({idea.kcal} kcal)." in page
    assert page.count('class="food-entry__name"') == 2 and f'class="food-ring__value">{idea.kcal}<' in page
    assert "img/meals/butter_chicken-wide.webp" in page  # what you ate is behind the numbers


def test_meal_idea_pages(browser):
    page = text(browser.get("/food/ideas?meal=dinner&want=veggie"))
    assert "Chickpea curry and rice" in page and "Satay" not in page and "Rainbow bowl" not in page
    page = text(browser.get("/food/ideas?meal=tea&want=gold"))
    assert page.count('class="idea__link"') == len(meals.everything())
    page = text(browser.get("/food/ideas/satay-and-rice"))
    assert "High protein" in page and "6 skewers with sauce (270 g)" in page and "CC BY 2.0" in page
    assert browser.get("/food/ideas/soup-of-the-day").status_code == 404
    assert browser.post("/food/ideas/soup-of-the-day/add", {}).status_code == 404


def test_meal_ideas_need_an_account(guest):
    assert guest.get("/food/ideas").status_code in (302, 303)


def test_two_people_can_look_at_foods_at_the_same_moment():
    """The database was shared between threads once, which failed now and then with two requests at a time."""
    ids = [hit.id for hit in foods.popular()]
    wrong, ready = [], threading.Barrier(8)

    def look():
        ready.wait()
        for _ in range(30):
            for food_id in ids:
                try:
                    if foods.get(food_id).id != food_id:
                        wrong.append(food_id)
                except Exception as exc:  # whatever it is, it's a failure
                    wrong.append(exc)

    people = [threading.Thread(target=look) for _ in range(8)]
    for person in people:
        person.start()
    for person in people:
        person.join()
    assert wrong == []


def test_foods_to_search_on_the_phone(browser):
    page = text(browser.get("/food"))
    address = re.search(r'data-food-results="([^"]+)"', page).group(1)
    assert address in text(browser.get("/food/search"))
    answer = browser.get(address)
    assert "immutable" in answer.headers["Cache-Control"]
    assert "immutable" not in browser.get("/food/quick.json?v=old").headers.get("Cache-Control", "")
    rows = answer.get_json()
    names = [row[0] for row in rows]
    assert names[0] == "Chicken breast, cooked" and "Butter chicken" in names and len(names) == len(set(names)) > 600
    for name, _, portion, kcal, picture, food_id, dish in rows:
        assert name and portion and picture.startswith("/static/img/foods/") and foods.get(food_id)
        assert kcal is None or kcal >= 0
        assert not dish or foods.scanned_dish(dish).food_id == food_id


def test_more_foods_are_just_the_rows(browser):
    page = text(browser.get("/food/search?q=banana&rows=1&meal=snacks&day=2026-12-10"))
    assert page.count('class="food-hit"') > 3 and "<html" not in page
    assert "/food/add/sr-09040?day=2026-12-10&amp;meal=snacks" in page


def test_foods_on_the_phone_need_login(guest):
    assert guest.get("/food/quick.json").status_code in (302, 303)
