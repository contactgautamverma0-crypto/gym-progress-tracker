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
