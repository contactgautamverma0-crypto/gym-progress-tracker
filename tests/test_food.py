import gzip
import json
import re
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
from conftest import TODAY

from gym_tracker import db, foods
from gym_tracker.food_data import (
    COMMON_FOODS,
    FOOD101_LABELS,
    FOODSEG103_LABELS,
    FOODSEG103_NAMES,
    GYM_LABELS,
    HIDDEN_INGREDIENTS,
    INGREDIENT_CLASSES,
    NUTRIENTS,
    SCAN_CLASSES,
)

ROOT = Path(__file__).resolve().parent.parent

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
    """A stand-in trained model: the scanner only needs the files to exist to switch on."""
    folder = tmp_path / "food_model"
    folder.mkdir()
    (folder / "model.onnx").write_bytes(b"not a real model")
    (folder / "labels.json").write_text(json.dumps(FOOD101 + ["chicken_breast", "my_lunch"]))
    (folder / "ingredients.json").write_text(json.dumps(list(FOODSEG103_LABELS)))
    metrics = {"top1": 0.846, "top5": 0.962, "model_mb": 8.1, "dataset": "Food-101", "ingredients_map": 0.612}
    (folder / "metrics.json").write_text(json.dumps(metrics))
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
    assert round(amounts["potassium"]) == 422
    assert banana.portion_choices[-1].label == "100 g"


def test_common_foods_and_scan_classes_all_exist():
    for food in COMMON_FOODS:
        assert foods.get(food.id) is not None, food.id
    for label, scan in SCAN_CLASSES.items():
        assert foods.get(scan.food_id) is not None, label


def test_scan_classes_cover_food101_and_gym_staples():
    assert sorted(FOOD101_LABELS) == sorted(FOOD101)
    assert len(FOOD101_LABELS) == 101
    assert {"chicken_breast", "white_rice", "banana", "protein_shake"} <= set(GYM_LABELS)
    assert not set(GYM_LABELS) & set(FOOD101)


def test_foodseg103_foods_all_map_to_usda_foods():
    assert len(FOODSEG103_LABELS) == 103 and set(INGREDIENT_CLASSES) == set(FOODSEG103_LABELS)
    assert FOODSEG103_LABELS[47] == "chicken_duck" and FOODSEG103_LABELS[65] == "rice"  # mask ids 48 and 66
    for label, scan in INGREDIENT_CLASSES.items():
        assert foods.get(scan.food_id) is not None, label
    assert set(FOODSEG103_LABELS) >= HIDDEN_INGREDIENTS


def test_training_uses_the_same_foodseg103_list():
    import ast

    tree = ast.parse((ROOT / "ml/train_food_model.py").read_text())
    names = next(
        ast.literal_eval(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "FOODSEG_NAMES"
    )
    assert tuple(names) == FOODSEG103_NAMES


def test_ingredient_choices_leave_out_garnishes():
    choices = foods.scan_choices(list(FOODSEG103_LABELS), ingredients=True)
    assert len(choices) == 103 - len(HIDDEN_INGREDIENTS)
    assert "garlic" not in choices and "spring_onion" not in choices
    assert choices["rice"]["scan"] == "ingredient:rice" and choices["rice"]["food"] == "sr-20045"
    assert choices["wonton_dumplings"]["count"] == 6
    assert foods.scan_class("ingredient:chicken_duck").name == "Chicken"
    assert foods.scan_class("ingredient:pizza").food_id == foods.scan_class("pizza").food_id
    assert foods.scan_class("ingredient:nope") is None and foods.scan_class("") is None


def test_starting_portions_are_everyday_amounts():
    odd = re.compile(r"cubic inch|surface inch|\bpod\b|yields", re.IGNORECASE)
    for label, scan in SCAN_CLASSES.items():
        portion = foods.get(scan.food_id).starting_portion
        assert not odd.search(portion.label), (label, portion.label)
        assert 5 <= portion.grams <= 1000, (label, portion)


def test_scan_choices():
    choices = foods.scan_choices(["sushi", "pizza", "my_lunch"])
    assert choices["sushi"]["count"] == 6
    assert choices["sushi"]["serving"].startswith("6 × 1 piece")
    assert choices["pizza"]["kcal"] > 300
    assert choices["my_lunch"] == {"name": "My lunch", "search": "my lunch"}
    assert foods.scan_choices(["caesar_salad"])["caesar_salad"]["note"].startswith("Without dressing")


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
    assert foods.format_amount("sodium", 0.4) == "0.4"
    assert foods.format_amount("vit_d", None) == "–"


# Pages


@pytest.mark.parametrize("path", ["/food", "/food/search?q=egg", "/food/add/sr-09040", "/food/scan"])
def test_food_pages_need_login(guest, path):
    assert guest.get(path).status_code in (302, 303)


def test_empty_day(browser):
    page = text(browser.get("/food"))
    assert "Today" in page and page.count("Nothing logged.") == 4
    assert 'class="food-ring__value">0<' in page
    assert "Search foods, like chicken breast" in page
    assert "Scan food" not in page  # no model yet
    assert 'href="/food"' in page  # in the menu
    assert "Log something to see your fibre" in page


def test_search_page(browser):
    page = text(browser.get("/food/search?q=banana&meal=snacks&day=2026-12-10"))
    assert "Add food to snacks" in page
    assert "Banana" in page and "105</strong> kcal" in page
    assert "/food/add/sr-09040?day=2026-12-10&amp;meal=snacks" in page
    empty = text(browser.get("/food/search"))
    assert "Everyday foods" in empty and "Chicken breast, cooked" in empty
    assert "No foods match" in text(browser.get("/food/search?q=zzzqqq"))


def test_add_page(browser):
    page = text(browser.get("/food/add/sr-09040?meal=breakfast"))
    assert '<h1 class="page-title">Banana</h1>' in page
    assert "USDA: Bananas, raw" in page
    assert "selected>1 medium (7&#34; to 7-7/8&#34; long) (118 g)</option>" in page
    assert "data-total-kcal>105<" in page
    assert 'data-nutrient="potassium"' in page and "422" in page
    assert 'id="food-per100"' in page
    assert "data-meal-auto" not in page  # the meal was given
    assert "data-meal-auto" in text(browser.get("/food/add/sr-09040"))


def test_add_page_from_a_scan(browser):
    page = text(browser.get("/food/add/fndds-72116150?scan=caesar_salad&confidence=82&portion=0"))
    assert "Scanned: Caesar salad · 82% sure" in page
    assert "Without dressing. Log the dressing separately." in page
    assert 'name="scan" value="caesar_salad"' in page
    assert "Scanned:" not in text(browser.get("/food/add/fndds-72116150?scan=not_a_label"))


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
    assert "2 × 1 medium" in page
    assert 'class="food-ring__value">210<' in page
    assert page.count("Nothing logged.") == 3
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
    assert "Yesterday" in page and "Banana" in page and "Next day" in page
    assert "Thu 3 Dec" in text(browser.get("/food?day=2026-12-03"))


def test_deleting(browser, make_browser):
    add(browser)
    entry = db.food_entries(db.connect(browser.client.application.config["DATABASE"]), 1, TODAY)[0]
    other = make_browser("other")
    other.post(f"/food/entries/{entry.id}/delete", {"day": TODAY.isoformat()})
    assert "Banana" in text(browser.get("/food"))  # someone else can't remove it
    response = browser.post(f"/food/entries/{entry.id}/delete", {"day": TODAY.isoformat()})
    page = text(browser.get(response.headers["Location"]))
    assert "Removed from your food log." in page and page.count("Nothing logged.") == 4


def test_scanned_entries_are_marked(browser):
    response = add(browser, "fndds-58151100", scan="sushi", portion="0", count="6")
    page = text(browser.get(response.headers["Location"]))
    assert "Added Sushi to breakfast" in page
    assert '">Sushi</a>' in page and "Scanned" in page and "6 × 1 piece" in page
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
    browser.post("/account/profile", {"bodyweight": "80", "height_feet": "", "height_inches": "", "in_averages": "1"})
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
    assert re.search(r'data-model="/food-model/model.onnx\?v=[0-9a-f]+"', page)
    assert 'data-wasm-path="/runtime/ort/"' in page and 'data-meal="lunch"' in page
    assert "names the dish right 85% of the time" in page and "top 5 96%" in page
    assert "It knows 103 dishes and can spot 97 everyday foods" in page and "(11.9 MB)" in page
    assert "61% mean average precision on FoodSeg103" in page
    assert "Foods I can see" in page
    food_choices = json.loads(re.search(r'id="ingredient-choices">(.*?)</script>', page, re.S).group(1))
    assert "rice" in food_choices and "garlic" not in food_choices
    choices = json.loads(re.search(r'id="scan-choices">(.*?)</script>', page, re.S).group(1))
    assert choices["sushi"]["food"] == "fndds-58151100" and choices["my_lunch"]["search"] == "my lunch"
    assert "script-src 'self' 'wasm-unsafe-eval'" in response.headers["Content-Security-Policy"]
    assert "img-src 'self' data: blob:" in response.headers["Content-Security-Policy"]
    assert "Scan food" in text(browser.get("/food"))


def test_scanned_foods_come_back_to_the_scan(browser, model_dir):
    back = "/food/scan?day=2026-12-11&restore=1&added=ingredient:rice"
    page = text(browser.get(f"/food/add/sr-20045?scan=ingredient:rice&portion=0&next={back.replace('&', '%26')}"))
    assert '<h1 class="page-title">Rice</h1>' in page
    assert 'name="next" value="/food/scan?day=2026-12-11&amp;restore=1&amp;added=ingredient:rice"' in page
    assert 'href="/food/scan?day=2026-12-11&amp;restore=1">Back to the scan' in page
    response = add(browser, "sr-20045", portion="0", scan="ingredient:rice", meal="lunch", next=back)
    assert response.headers["Location"] == "/food/scan?day=2026-12-11&restore=1&added=ingredient%3Arice&meal=lunch"
    page = text(browser.get(response.headers["Location"]))
    assert "Added Rice to lunch" in page
    assert '">Rice</a>' in text(browser.get("/food"))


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
    assert guest.get("/food-model/ingredients.json").json[65] == "rice"
    assert guest.get("/food-model/secret.txt").status_code == 404
    assert guest.get("/food-model/..%2Fconfig.py").status_code == 404


def test_the_bundled_model():
    folder = ROOT / "gym_tracker/data/food_model"
    if not (folder / "model.onnx").exists():
        pytest.skip("no trained model in this checkout")
    labels = json.loads((folder / "labels.json").read_text())
    assert set(FOOD101_LABELS) <= set(labels)
    metrics = json.loads((folder / "metrics.json").read_text())
    assert 0.5 < metrics["top1"] <= metrics["top5"] <= 1
    if (folder / "ingredients.json").exists():
        assert json.loads((folder / "ingredients.json").read_text()) == list(FOODSEG103_LABELS)
    ort = pytest.importorskip("onnxruntime")
    import numpy as np

    session = ort.InferenceSession(str(folder / "model.onnx"), providers=["CPUExecutionProvider"])
    image = np.zeros((1, 3, 224, 224), dtype=np.float32)
    outputs = session.run(None, {session.get_inputs()[0].name: image})
    assert outputs[0].shape == (1, len(labels))


def test_scanner_preprocessing_matches_training():
    script = (ROOT / "gym_tracker/static/js/food-scan.js").read_text()
    trainer = (ROOT / "ml/train_food_model.py").read_text()
    assert "const SIZE = 224;" in script and "IMAGE_SIZE = 224" in trainer
    assert "[0.485, 0.456, 0.406]" in script and "(0.485, 0.456, 0.406)" in trainer
    assert "[0.229, 0.224, 0.225]" in script and "(0.229, 0.224, 0.225)" in trainer
    assert "/ 256" in script and "T.Resize(256)" in trainer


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
    plain = guest.get("/runtime/ort/ort-wasm-simd-threaded.wasm", headers={"Accept-Encoding": "identity"})
    assert plain.data[:4] == b"\0asm" and "Content-Encoding" not in plain.headers
    assert guest.get("/runtime/ort/ort.wasm.min.mjs").mimetype == "text/javascript"
    assert guest.get("/runtime/ort/LICENSE").status_code == 404
    assert guest.get("/runtime/ort/..%2F..%2Fdb.py").status_code == 404
