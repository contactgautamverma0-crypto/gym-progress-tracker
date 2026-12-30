"""The lists the scanner is taught from."""

import csv
import json
from pathlib import Path

from gym_tracker import foods

ML = Path(__file__).resolve().parent.parent / "ml"


def test_open_images_foods_are_ones_the_scanner_knows():
    with open(ML / "open_images_foods.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    labels = [row["food"] for row in rows]
    assert len(labels) == len(set(labels)) >= 400
    assert set(labels) <= set(foods.dishes())
    assert all(name.strip() == name and name for row in rows for name in row["names"].split(";"))


def test_the_notebooks_are_valid():
    for path in ML.glob("*.ipynb"):
        notebook = json.loads(path.read_text(encoding="utf-8"))
        assert notebook["nbformat"] == 4 and any(cell["cell_type"] == "code" for cell in notebook["cells"])


def test_myfoodrepo_foods_are_ones_the_scanner_knows():
    with open(ML / "myfoodrepo_foods.csv", encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    known = set(foods.dishes())
    assert len(rows) > 150 and {row["food"] for row in rows} <= known
    assert len({row["food"] for row in rows}) == len(rows) and all(row["names"] for row in rows)
