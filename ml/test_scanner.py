"""Measure how often the scanner is right, with the same files and the same sums as the app.

    python test_scanner.py --photos test_photos.csv --save

test_photos.csv lists labelled photos the scanner hasn't learned from: path, labels (every answer that
counts as right, separated by spaces, as in gym_tracker/data/dishes.csv) and group (any name, to score
sets of photos separately). With --save, the results go in foods.json, and the scan page shows them.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image
from shrink_vision import HERE, SIZE, open_photo, views

MODEL_DIR = HERE.parent / "gym_tracker" / "data" / "food_model"
OWN_MEAN = np.array([0.485, 0.456, 0.406], np.float32)  # ImageNet's, for this app's own model
OWN_STD = np.array([0.229, 0.224, 0.225], np.float32)


def log_softmax(values: np.ndarray) -> np.ndarray:
    values = values - values.max()
    return values - np.log(np.exp(values).sum())


def own_view(path: Path) -> np.ndarray:
    """As in training: the shorter side to 256, then the middle 224 by 224."""
    image = open_photo(path)
    width, height = image.size
    side = min(width, height) * SIZE / 256
    left, top = (width - side) / 2, (height - side) / 2
    image = image.resize((SIZE, SIZE), Image.BILINEAR, box=(left, top, left + side, top + side), reducing_gap=3)
    return ((np.asarray(image, np.float32) / 255 - OWN_MEAN) / OWN_STD).transpose(2, 0, 1)


class Scanner:
    def __init__(self, folder: Path):
        info = json.loads((folder / "foods.json").read_text())
        numbers = np.fromfile(folder / "foods.bin", np.int8).reshape(-1, info["size"]).astype(np.float32)
        self.numbers = numbers * np.array(info["scales"], np.float32)[:, None]
        self.foods, self.info = info["foods"], info
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1  # main() looks at two photos at once instead
        self.vision, self.own = (
            ort.InferenceSession(str(folder / name), options, providers=["CPUExecutionProvider"])
            for name in ("vision.onnx", "model.onnx")
        )
        order = {label: index for index, label in enumerate(self.foods)}
        self.own_places = [order[label] for label in json.loads((folder / "labels.json").read_text())]

    def rank(self, path: Path) -> list:
        """Every food, likeliest first."""
        photo = sum(self.vision.run(None, {"photo": view[None]})[0][0] for view in views(path))
        photo /= np.linalg.norm(photo)
        scores = self.info["sharpness"] * (self.numbers[: len(self.foods)] @ photo)
        say = np.full(len(self.foods), self.info["others"], np.float32)
        logits = self.own.run(None, {self.own.get_inputs()[0].name: own_view(path)[None]})[0][0]
        say[self.own_places] = self.info["own_weight"] * log_softmax(logits)
        return [self.foods[index] for index in np.argsort(-(scores + say))]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--photos", type=Path, required=True, help="a CSV file with path, labels and group")
    parser.add_argument("--model-dir", type=Path, default=MODEL_DIR)
    parser.add_argument("--save", action="store_true", help="write the results in foods.json")
    args = parser.parse_args()

    scanner = Scanner(args.model_dir)
    with open(args.photos, encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    unknown = {label for row in rows for label in row["labels"].split()} - set(scanner.foods)
    if unknown:
        raise SystemExit(f"These aren't in dishes.csv: {', '.join(sorted(unknown))}")

    def place(row: dict) -> int:
        """Where the first right answer comes: 1 is the top guess."""
        guesses = scanner.rank(Path(row["path"]))
        return min(guesses.index(label) for label in row["labels"].split()) + 1

    places = defaultdict(list)
    with ThreadPoolExecutor(2) as pool:
        for number, (row, found) in enumerate(zip(rows, pool.map(place, rows)), 1):
            places[row["group"]].append(found)
            if number % 500 == 0:
                print(f"{number:,} of {len(rows):,}", flush=True)

    def share(found: list, count: int) -> float:
        return round(sum(at <= count for at in found) / len(found), 4)

    everything = [at for found in places.values() for at in found]
    for group, found in [*sorted(places.items()), ("everything", everything)]:
        shares = "  ".join(f"top {count}: {share(found, count):.1%}" for count in (1, 5, 10))
        print(f"{group:28} {len(found):6,} photos  {shares}")
    if args.save:
        path = args.model_dir / "foods.json"
        info = json.loads(path.read_text())
        info["metrics"] = {
            "photos": len(everything),
            "foods": len({label for row in rows for label in row["labels"].split()}),
            "top1": share(everything, 1),
            "top5": share(everything, 5),
            "groups": {
                group: {"photos": len(found), "top1": share(found, 1), "top5": share(found, 5)}
                for group, found in sorted(places.items())
            },
        }
        path.write_text(json.dumps(info, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
