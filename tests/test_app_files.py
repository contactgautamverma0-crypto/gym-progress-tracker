"""The iPhone app keeps copies of a few of the website's files. These check that the copies are up to date."""

import json
import re

import pytest

from tools import build_app_files as made


@pytest.mark.parametrize("path, data", made.files(), ids=lambda value: value.name if hasattr(value, "name") else "")
def test_the_apps_copies_are_up_to_date(path, data):
    assert made.plain(path) == data, f"{path.name} is out of date. Run: python tools/build_app_files.py"


def test_the_apps_photo_page_has_every_file_it_asks_for():
    page = (made.STUDIO / "index.html").read_text(encoding="utf-8")
    script = (made.STUDIO / "studio.js").read_text(encoding="utf-8")
    here = {path.name for path in made.STUDIO.iterdir()}
    asked = set(re.findall(r'(?:src="|url\(")([^"]+)"', page)) | set(re.findall(r'"([a-z-]+\.(?:svg|webp))"', script))
    assert asked <= here and here - asked <= {"index.html", "gym-neon.webp", "gym-rack.webp"}, asked ^ here
    # Every lettering the styles use is there, under the name they use.
    styles = (made.STUDIO / "photo-styles.js").read_text(encoding="utf-8")
    assert set(re.findall(r'"(Photo \w+|Archivo)"', styles)) == set(re.findall(r'font-family: "([^"]+)"', page))


def test_both_sides_of_the_body_are_in_view():
    body = json.loads(made.BODY_OUT.read_text(encoding="utf-8"))
    left, top, width, height = body["view"]
    assert "MIT" in body["licence"] and "HichamELBSI" not in body["licence"]
    for side in ("front", "back"):
        assert {"hair", "rest", "shoulders", "calves"} <= set(body[side])
        for area, path in body[side].items():
            assert not re.search("[^MLQCZ0-9. -]", path), area
            numbers = [float(number) for number in re.findall(r"-?[\d.]+", path)]
            assert left - 5 <= min(numbers[0::2]) and max(numbers[0::2]) <= left + width + 5, (side, area)
            assert top - 5 <= min(numbers[1::2]) and max(numbers[1::2]) <= top + height + 5, (side, area)


def test_an_arc_is_drawn_the_same():
    """Half a circle, from one side to the other over the top."""
    curves = made.without_arcs("M0 0A10 10 0 0 1 20 0Z")
    assert curves == "M0 0C0 -5.5 4.5 -10 10 -10C15.5 -10 20 -5.5 20 0Z"
