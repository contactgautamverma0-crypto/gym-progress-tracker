"""The iPhone app keeps copies of a few of the website's files. These check that the copies are up to date."""

import json
import re

import pytest

from tools import build_app_files as made


@pytest.mark.parametrize("path, data", made.files(), ids=lambda value: value.name if hasattr(value, "name") else "")
def test_the_apps_copies_are_up_to_date(path, data):
    kept = path.read_bytes().replace(b"\r\n", b"\n") if path.suffix in (".json", ".js", ".svg") else path.read_bytes()
    assert kept == data, f"{path.name} is out of date. Run: python tools/build_app_files.py"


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
