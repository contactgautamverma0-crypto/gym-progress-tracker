"""Mix newly taught foods into the scanner the app has, without spoiling what it's already good at.

    python blend_scanner.py --taught taught

taught is the folder from teach_from_open_images.py. Used whole, it was better at everyday food but worse
at the dishes test_scanner.py measures. Just over a third of it keeps most of the gain and loses next to
nothing. Dishes that build_scanner.py already taught from their own photos stay as they were.
Then run test_scanner.py --save.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
from build_scanner import NUMBERS, write_scanner

MODEL_DIR = Path(__file__).resolve().parent.parent / "gym_tracker" / "data" / "food_model"
SHARE = 0.35


def load(folder: Path) -> tuple:
    info = json.loads((folder / "foods.json").read_text())
    numbers = np.fromfile(folder / "foods.bin", np.int8).reshape(-1, info["size"]).astype(np.float32)
    return numbers * np.array(info["scales"], np.float32)[:, None], info["foods"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--taught", type=Path, required=True)
    args = parser.parse_args()
    (now, foods), (taught, same) = load(MODEL_DIR), load(args.taught)
    if foods != same:
        raise SystemExit("dishes.csv has changed since these were taught. Run the notebook again.")
    mixed = (1 - SHARE) * now[: len(foods)] + SHARE * taught[: len(foods)]
    with np.load(NUMBERS) as kept:
        own = [foods.index(food) for food in set(kept["right"].tolist())]
    mixed[own] = now[own]
    write_scanner(mixed, now[len(foods) :], foods, MODEL_DIR)


if __name__ == "__main__":
    main()
