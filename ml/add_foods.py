"""Teach the scanner the foods added to the end of dishes.csv, leaving every other food's numbers alone.

    python add_foods.py --tinyclip TinyCLIP --weights TinyCLIP-ViT-40M-32-Text-19M-LAION400M.pt

New foods are recognised from their descriptions, as in build_scanner.py, but what the scanner has already
learned from photos stays. Then run test_scanner.py --save.
"""

from __future__ import annotations

import argparse
import csv

import numpy as np
from blend_scanner import MODEL_DIR, load
from build_scanner import DISHES, NUMBERS, PHRASINGS, words_to_numbers, write_scanner
from shrink_vision import load_tinyclip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--tinyclip", required=True)
    parser.add_argument("--weights", required=True)
    args = parser.parse_args()
    now, foods = load(MODEL_DIR)
    with open(DISHES, encoding="utf-8", newline="") as file:
        dishes = list(csv.DictReader(file))
    labels = [dish["label"] for dish in dishes]
    if labels[: len(foods)] != foods:
        raise SystemExit("Only add foods to the end of dishes.csv. For other changes, use build_scanner.py.")
    fresh = [[phrase.strip() for phrase in dish["looks_like"].split(";")] for dish in dishes[len(foods) :]]
    if not fresh:
        raise SystemExit("There are no new foods in dishes.csv.")
    numbers = words_to_numbers(load_tinyclip(args.tinyclip, args.weights), fresh, PHRASINGS)
    write_scanner(np.concatenate([now[: len(foods)], numbers]), now[len(foods) :], labels, MODEL_DIR)
    with np.load(NUMBERS) as kept:
        saved = {key: kept[key] for key in kept.files}
    saved["words"] = np.concatenate([saved["words"][: len(foods)], numbers.astype(np.float16)])
    np.savez_compressed(NUMBERS, **saved)
    print(f"{len(fresh)} foods added. The scanner knows {len(labels)}.")


if __name__ == "__main__":
    main()
