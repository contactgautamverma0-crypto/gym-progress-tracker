"""Work out what the food scanner compares a photo with: 512 numbers for each food it knows.

TinyCLIP puts photos and words in the same space, so a food can be recognised from its description
alone. That's how the scanner knows 700 foods without a labelled photo of each:

1. Words. Every description in gym_tracker/data/dishes.csv goes through TinyCLIP's text half, in a
   few phrasings ("a photo of ...", "a bowl of ..."), and a food's numbers are their average.
2. Photos. Some Southeast Asian dishes also have openly licensed photos (scanner_photos.csv). Their
   numbers are nudged until those photos match better. At every step a random half of them go back to
   words alone, so a taught food can't win just because it has been taught.
3. Not food. The phrases in not_food.txt let the scanner say it can't see any food.

To add a food, add it to dishes.csv with a description or two of how it looks, and run this again:

    python build_scanner.py --tinyclip TinyCLIP --weights TinyCLIP-ViT-40M-32-Text-19M-LAION400M.pt \\
        --photos malaysian-food-dataset --model-dir ../gym_tracker/data/food_model
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from shrink_vision import HERE, licensed_photos, load_tinyclip, views

DISHES = HERE.parent / "gym_tracker" / "data" / "dishes.csv"
# The numbers before any teaching, so teach_from_open_images.py can teach from more photos without TinyCLIP.
NUMBERS = HERE / "scanner_numbers.npz"
PHRASINGS = (
    "a photo of {}, a type of food.",
    "a photo of {}.",
    "a close-up photo of {} on a plate.",
    "{}",
    "homemade {}.",
    "a bowl of {}.",
    "delicious {} served at a restaurant.",
)
NOT_FOOD_PHRASINGS = ("a photo of {}.", "{}", "a blurry photo of {}.")

# How the two models share the decision. Chosen on half of the test photos, then checked on the other half.
SHARPNESS = 45.0  # how much closer numbers count for
OWN_WEIGHT = 0.6  # this app's own model's say on the dishes it was trained on
OTHERS = -3.0  # what every other food gets instead

# "I can't see any food" needs the closest thing that isn't food to be nearly as close as the closest food, or
# closer. This much catches 96% of pictures of other things, and turns away 1 food photo in 500.
NOT_FOOD_LEAD = -0.03

NUDGE = 0.6  # how far to move from the words towards what the photos teach
STEPS = 300


def unit(values: np.ndarray) -> np.ndarray:
    return values / np.linalg.norm(values, axis=-1, keepdims=True)


def words_to_numbers(tinyclip, descriptions: list, phrasings: tuple) -> np.ndarray:
    """One row for each list of descriptions."""
    import open_clip

    rows = []
    for words in descriptions:
        texts = [phrasing.format(word) for word in words for phrasing in phrasings]
        with torch.inference_mode():
            rows.append(unit(tinyclip.encode_text(open_clip.tokenize(texts)).numpy()).mean(0))
    return unit(np.stack(rows))


def photos_to_numbers(vision: Path, paths: list) -> np.ndarray:
    """Photos through the model the phone runs, looked at both ways and averaged."""
    session = ort.InferenceSession(str(vision), providers=["CPUExecutionProvider"])
    rows = [sum(session.run(None, {"photo": view[None]})[0][0] for view in views(path)) for path in paths]
    return unit(np.stack(rows))


def teach(words: np.ndarray, photos: np.ndarray, right: np.ndarray, also: list) -> np.ndarray:
    """Nudges the foods that have photos. also: other answers that are just as right for each photo."""
    torch.manual_seed(0)
    taught = np.unique(right)
    place = torch.full((len(words),), -1)
    place[torch.from_numpy(taught)] = torch.arange(len(taught))
    base, x, y = torch.from_numpy(words), torch.from_numpy(photos), torch.from_numpy(right)
    ignore = torch.zeros(len(photos), len(words), dtype=torch.bool)
    for i, others in enumerate(also):
        ignore[i, others] = True
    weight = torch.from_numpy(1 / np.sqrt(np.bincount(right)[right])).float()
    weight /= weight.mean()
    nudge = torch.nn.Parameter(torch.zeros(len(taught), words.shape[1]))
    sharpness = torch.nn.Parameter(torch.tensor(4.3))
    optimiser = torch.optim.AdamW([nudge, sharpness], lr=2e-3, weight_decay=0)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, STEPS)
    for _ in range(STEPS):
        batch = torch.randint(0, len(x), (512,))
        taught_now = (torch.rand(len(taught)) > 0.5).float()
        numbers = base.index_add(0, torch.from_numpy(taught), nudge * taught_now[:, None])
        scores = (sharpness.exp() * x[batch] @ numbers.T).masked_fill(ignore[batch], -1e4)
        # Photos of foods that are back on words alone count three times: they stand for all the untaught foods
        counts = weight[batch] * torch.where(taught_now[place[y[batch]]] > 0, 1.0, 3.0)
        loss = (torch.nn.functional.cross_entropy(scores, y[batch], reduction="none") * counts).mean()
        loss = loss + nudge.pow(2).sum() / len(taught)
        optimiser.zero_grad()
        loss.backward()
        optimiser.step()
        schedule.step()
    out = words.copy()
    out[taught] += NUDGE * nudge.detach().numpy()
    return out


def write_scanner(foods: np.ndarray, others: np.ndarray, labels: list, folder: Path) -> None:
    """foods.bin has the numbers, rounded to a byte each, and foods.json says what they are."""
    numbers = np.concatenate([foods, others])
    scales = np.abs(numbers).max(1) / 127
    np.round(numbers / scales[:, None]).astype(np.int8).tofile(folder / "foods.bin")
    path = folder / "foods.json"
    metrics = json.loads(path.read_text())["metrics"] if path.exists() else {}
    scanner = {
        "size": numbers.shape[1],
        "sharpness": SHARPNESS,
        "own_weight": OWN_WEIGHT,
        "others": OTHERS,
        "foods": labels,
        "not_food": len(others),
        "not_food_lead": NOT_FOOD_LEAD,
        "scales": [float(f"{scale:.5g}") for scale in scales],
        "metrics": metrics,  # from test_scanner.py
    }
    path.write_text(json.dumps(scanner, separators=(",", ":")) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--tinyclip", required=True, help="a copy of github.com/wkcn/TinyCLIP")
    parser.add_argument("--weights", required=True, help="TinyCLIP-ViT-40M-32-Text-19M-LAION400M.pt")
    parser.add_argument("--photos", required=True, help="a copy of github.com/codeazura666/malaysian-food-dataset")
    parser.add_argument("--model-dir", type=Path, required=True, help="where vision.onnx is and foods.bin goes")
    args = parser.parse_args()

    with open(DISHES, encoding="utf-8", newline="") as file:
        dishes = list(csv.DictReader(file))
    labels = [dish["label"] for dish in dishes]
    order = {label: index for index, label in enumerate(labels)}
    lines = (HERE / "not_food.txt").read_text(encoding="utf-8").splitlines()
    not_food = [phrase.strip() for line in lines if line and line[0] != "#" for phrase in line.split(";")]

    tinyclip = load_tinyclip(args.tinyclip, args.weights)
    descriptions = [[phrase.strip() for phrase in dish["looks_like"].split(";")] for dish in dishes]
    foods = words_to_numbers(tinyclip, descriptions, PHRASINGS)
    others = words_to_numbers(tinyclip, [[phrase] for phrase in not_food], NOT_FOOD_PHRASINGS)
    count = sum(map(len, descriptions))
    print(f"{len(foods)} foods from {count:,} descriptions, and {len(others)} things that aren't food")

    rows = [row for row in licensed_photos(args.photos) if row["food"]]
    photos = photos_to_numbers(args.model_dir / "vision.onnx", [row["path"] for row in rows])
    right = np.array([order[row["food"]] for row in rows])
    also = [" ".join(row["also"].split()) for row in rows]
    np.savez_compressed(
        NUMBERS,
        words=foods.astype(np.float16),
        not_food=others.astype(np.float16),
        photos=photos.astype(np.float16),
        right=np.array([row["food"] for row in rows]),
        also=np.array(also),
    )
    foods = teach(foods, photos, right, [[order[label] for label in each.split()] for each in also])
    print(f"{len(np.unique(right))} foods nudged by {len(rows)} openly licensed photos")
    write_scanner(foods, others, labels, args.model_dir)
    print(f"Wrote foods.bin and foods.json in {args.model_dir}. Now run test_scanner.py.")


if __name__ == "__main__":
    main()
