"""Swiping turns one page into the next in place, so every tab page has to be one that allows it."""

import re


def test_tab_pages_can_turn_into_each_other(browser):
    browser.log()
    heads = set()
    for path in ("/", "/library", "/today", "/food", "/people/lifter"):
        page = browser.get(path).get_data(as_text=True)
        head, body = page.split("</head>")
        heads.add(tuple(re.findall(r'(?:<script src|rel="stylesheet" href)="([^"]+)"', head)))
        assert 'type="module"' not in body and "js/swipe.js" in body, path
    assert len(heads) == 1  # the same styles and first script, or the browser has to open the page


def test_taps_can_be_felt_on_every_page(browser):
    browser.log()
    for path in ("/", "/library", "/today", "/food", "/people/lifter", "/account", "/photo", "/photo/plain"):
        page = browser.get(path).get_data(as_text=True)
        assert page.count("js/haptics.js") == 1, path
        # Last, so buttons the other scripts add are there, and their clicks are listened to first.
        assert page.rindex("js/haptics.js") > page.rindex("js/swipe.js")


def test_the_rest_timer_can_be_set(browser):
    page = browser.get("/today").get_data(as_text=True)
    sheet = page[page.index("data-rest-sheet") :]
    sheet = sheet[: sheet.index("</dialog>")]
    assert re.findall(r'name="time" value="(\d+)"', sheet) == ["0", "60", "90", "120", "180", "300"]
    assert re.findall(r'name="end" value="(\w+)"', sheet) == ["ring", "vibrate", "music", "none"]
    # Only some phones can do these two, so the script shows them where they work.
    assert re.findall(r'__end" hidden><input type="radio" name="end" value="(\w+)"', sheet) == ["vibrate", "music"]
