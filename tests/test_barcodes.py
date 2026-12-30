"""Food added by its barcode."""

import gzip
import re

import pytest
from conftest import TODAY

from gym_tracker import barcodes, db, pwa

CODE = "9300633929169"
FOUND = {
    "name": "Some Brand Oat Clusters",
    "kcal": "411",
    "protein": "9.1",
    "carbs": "61",
    "fat": "14.2",
    "serving": "45",
    "pack": "500",
}


def text(response):
    return response.get_data(as_text=True)


def entries(app, user=1):
    conn = db.connect(app.config["DATABASE"])
    try:
        return db.food_entries(conn, user, TODAY)
    finally:
        conn.close()


def test_only_its_page_may_ask_the_food_database(browser):
    allowed = browser.get("/food/barcode").headers["Content-Security-Policy"]
    assert "connect-src 'self' https://world.openfoodfacts.org;" in allowed and "'wasm-unsafe-eval'" in allowed
    for path in ("/food", f"/food/barcode/{CODE}", "/food/scan"):
        assert "openfoodfacts" not in browser.get(path).headers["Content-Security-Policy"]


def test_the_reader_is_served(guest):
    packed = guest.get("/runtime/barcode/zxing_reader.wasm", headers={"Accept-Encoding": "gzip"})
    assert packed.headers["Content-Encoding"] == "gzip" and packed.mimetype == "application/wasm"
    plain = guest.get("/runtime/barcode/zxing_reader.wasm", headers={"Accept-Encoding": "identity"})
    assert plain.data[:4] == b"\0asm" and plain.data == gzip.decompress(pwa.BARCODE_READER.read_bytes())


def test_add_what_was_found(app, browser):
    page = text(browser.get(f"/food/barcode/{CODE}", query_string={**FOUND, "meal": "breakfast"}))
    assert "1 serving (45 g)" in page and "1 pack (500 g)" in page and "Open Database License" in page
    hidden = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)">', page))
    done = browser.post(
        f"/food/barcode/{CODE}",
        {**{key: value for key, value in hidden.items() if key != "csrf_token"}, "meal": "breakfast", "portion": "0"}
        | {"count": "2"},
        follow_redirects=True,
    )
    assert "Added Some Brand Oat Clusters to breakfast (90 g, 370 kcal)." in text(done)
    (entry,) = entries(app)
    assert entry.food_id == f"off-{CODE}" and entry.portion == "2 servings (90 g)"
    assert entry.nutrients["protein"] == pytest.approx(8.19) and entry.nutrients["mono_fat"] is None
    assert f"/food/barcode/{CODE}?" in text(browser.get("/food"))  # to add it again


def test_it_remembers_yours_but_nobody_elses(browser, make_browser):
    browser.post(f"/food/barcode/{CODE}", {**FOUND, "portion": "grams", "grams": "30"})
    again = text(browser.get(f"/food/barcode/{CODE}"))
    assert (
        "same as last time" in again and "Same as last time (30 g)" in again and '"kcal":411' in again.replace(" ", "")
    )
    assert "Copy it from the label" in text(make_browser("other").get(f"/food/barcode/{CODE}"))


def test_copy_the_label(browser):
    page = text(browser.get(f"/food/barcode/{CODE}", query_string={"name": "Bar <b>"}))
    assert "with its calories" in page and "Bar &lt;b&gt;" in page
    missing = text(browser.get(f"/food/barcode/{CODE}", query_string={"name": "Bar", "kcal": "", "from": "label"}))
    assert "It needs a name and the calories" in missing
    typed = text(browser.get(f"/food/barcode/{CODE}", query_string={"name": "Bar", "kcal": "380,5", "from": "label"}))
    assert "As you typed it from the label" in typed and "380.5" in typed
    fix = text(browser.get(f"/food/barcode/{CODE}", query_string={**FOUND, "label": "fix"}))
    assert 'value="411"' in fix and "Change anything" in fix


@pytest.mark.parametrize("values", [{"kcal": "nan"}, {"kcal": "-1"}, {"kcal": "99999"}, {"name": "  "}, {"kcal": "x"}])
def test_numbers_that_cannot_be_right(app, browser, values):
    assert barcodes.product(CODE, {**FOUND, **values}) is None
    browser.post(f"/food/barcode/{CODE}", {**FOUND, **values, "portion": "0"})
    assert entries(app) == []


@pytest.mark.parametrize("code", ["1", "abcdefgh", "9" * 15, "\u0661" * 13])
def test_codes_that_are_not(browser, code):
    assert browser.get(f"/food/barcode/{code}").status_code == 404
