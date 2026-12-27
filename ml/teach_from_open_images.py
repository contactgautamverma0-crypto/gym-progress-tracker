"""Teach the food scanner from openly licensed photos, for free, on Google Colab.

teach_scanner_colab.ipynb runs this for you. On any computer with a good connection it's:

    pip install -r requirements.txt
    python teach_from_open_images.py --out taught

The photos are from Google's Open Images V7 (https://storage.googleapis.com/openimages/web), which people
have checked and labelled. Only ones listed as CC BY are used, and every one that teaches is credited in
the photos.csv this writes. The photos themselves aren't kept: each becomes 512 numbers, made by the same
model that runs on the phone.

1. open_images_foods.csv says which Open Images labels go with which of the scanner's foods.
2. A few photos of each food, by different people, become numbers. One in five is put aside for the test.
3. The foods' numbers are nudged towards their photos, as in build_scanner.py, along with the photos
   that taught the scanner before.
4. The photos put aside show whether it helped. Then it all goes in scanner.zip.

It can be stopped and started again: it carries on from where it was.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import random
import re
import shutil
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import onnxruntime as ort
from build_scanner import DISHES, NUMBERS, teach, unit, write_scanner
from shrink_vision import HERE, views

MODEL_DIR = HERE.parent / "gym_tracker" / "data" / "food_model"
FOODS = HERE / "open_images_foods.csv"
# Where Open Images keeps its lists and its photos. A test can point these at stand-ins.
LISTS = os.environ.get("OPEN_IMAGES_LISTS", "https://storage.googleapis.com/openimages")
PHOTOS = os.environ.get("OPEN_IMAGES_PHOTOS", "https://open-images-dataset.s3.amazonaws.com")
NAMES = "v7/oidv7-class-descriptions.csv"
# Each part of Open Images: what its labels file calls it, then the lists of photos to try, smallest first
PARTS = {
    "validation": ("val", ["2018_04/validation/validation-images-with-rotation.csv"]),
    "test": ("test", ["2018_04/test/test-images-with-rotation.csv"]),
    "train": (
        "train",
        ["2018_04/train/train-images-boxable-with-rotation.csv", "v6/oidv6-train-images-with-labels-with-rotation.csv"],
    ),
}

EACH = 40  # photos of each food
FEWEST = 10  # a food with fewer isn't taught
PER_PERSON = 3  # photos of one food by the same person
TEST_SHARE = 0.2
# Some labels are wrong, or the food is a speck in the background. A photo the scanner, going by words alone,
# puts this far down its list of 700 for the right food isn't used at all.
FURTHEST = 60


def plain(name: str) -> str:
    """Names match whatever their case, accents, hyphens and plurals: "Crème brûlée" is "creme brulee"."""
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().replace("&", " and ")
    words = []
    for word in re.findall(r"[a-z0-9]+", text):
        if len(word) > 4 and word.endswith("ies"):
            word = word[:-3] + "y"
        elif len(word) > 4 and word.endswith("oes"):
            word = word[:-2]
        elif len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        words.append(word)
    return " ".join(words)


def fetch(address: str, tries: int = 3) -> bytes:
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(address, timeout=30) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            if error.code < 500:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(1 + attempt)
    raise OSError(f"Couldn't download {address}")


def lines(address: str):
    """A big file a line at a time, without keeping it. Says how far it's got."""
    with urllib.request.urlopen(address, timeout=60) as response:
        size, read, said = int(response.headers.get("Content-Length") or 0), 0, time.time()
        for line in response:
            read += len(line)
            if size and time.time() - said > 15:
                said = time.time()
                print(f"    {read / size:.0%} of {size / 1e6:,.0f} MB", flush=True)
            yield line


# ---------- Finding photos ----------


def food_codes() -> dict:
    """Open Images' code for each label, like /m/0663v, and the scanner's foods it stands for."""
    named = defaultdict(set)
    for code, name in csv.reader(io.StringIO(fetch(f"{LISTS}/{NAMES}").decode("utf-8"))):
        if code.startswith("/"):
            named[plain(name)].add(code)
    codes = defaultdict(list)
    with open(FOODS, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            for name in row["names"].split(";"):
                found = named.get(plain(name), set())
                if len(found) == 1:  # two labels with one name means one of them is something else
                    codes[found.pop()].append(row["food"])
    return dict(codes)


def labelled(part: str, codes: dict) -> dict:
    """The photos people said show one of the foods: {photo: its foods}."""
    wanted = {code.encode(): foods for code, foods in codes.items()}
    found = defaultdict(set)
    for line in lines(f"{LISTS}/v7/oidv7-{PARTS[part][0]}-annotations-human-imagelabels.csv"):
        cells = line.rstrip().split(b",")
        if len(cells) >= 4 and cells[2] in wanted and cells[3] in (b"1", b"1.0"):
            found[cells[0].decode()].update(wanted[cells[2]])
    return found


def openly_licensed(part: str, photos: dict) -> list:
    """Who took each photo and its licence, leaving out any that aren't CC BY."""
    for address in PARTS[part][1]:
        rows = []
        try:
            source = (line.decode("utf-8") for line in lines(f"{LISTS}/{address}"))
            for row in csv.DictReader(source):
                if row["ImageID"] in photos and "creativecommons.org/licenses/by/" in row["License"]:
                    rows.append(
                        {
                            "id": row["ImageID"],
                            "part": part,
                            "foods": sorted(photos[row["ImageID"]]),
                            "author": row["Author"],
                            "profile": row["AuthorProfileURL"],
                            "licence": row["License"],
                            "link": row["OriginalLandingURL"],
                        }
                    )
            return rows
        except (urllib.error.URLError, KeyError) as error:
            print(f"    {address} didn't work ({error})")
    return []


def pick(rows: list) -> list:
    """Up to EACH photos of every food, plus some spare, by different people where there's a choice."""
    random.seed(0)
    random.shuffle(rows)
    rows.sort(key=lambda row: len(row["foods"]))  # photos of just one food teach the most
    count, people, chosen = defaultdict(int), defaultdict(int), []
    for row in rows:
        useful = [
            food for food in row["foods"] if count[food] < EACH * 1.5 and people[food, row["profile"]] < PER_PERSON
        ]
        if not useful or len(row["foods"]) > 4:
            continue
        chosen.append(row)
        for food in useful:
            count[food] += 1
            people[food, row["profile"]] += 1
    enough = {food for food, number in count.items() if number >= FEWEST}
    return [row for row in chosen if enough & set(row["foods"])]


# ---------- Turning them into numbers ----------


def to_numbers(rows: list, folder: Path) -> dict:
    """Downloads each photo, puts it through the model the phone runs, and throws it away."""
    store = folder / "photo_numbers.npz"
    done = {}
    if store.exists():
        with np.load(store) as kept:
            done = dict(zip(kept["ids"].tolist(), kept["numbers"]))
        print(f"  {len(done):,} are done already")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    session = ort.InferenceSession(str(MODEL_DIR / "vision.onnx"), options, providers=["CPUExecutionProvider"])

    def one(row: dict):
        try:
            photo = fetch(f"{PHOTOS}/{row['part']}/{row['id']}.jpg")
            both = views(io.BytesIO(photo))
        except (OSError, ValueError, SyntaxError):  # gone, or not a photo any more
            return row["id"], None
        return row["id"], unit(sum(session.run(None, {"photo": view[None]})[0][0] for view in both))

    def save():
        if done:
            part = store.with_suffix(".part.npz")
            np.savez(part, ids=np.array(list(done)), numbers=np.stack(list(done.values())).astype(np.float16))
            part.replace(store)

    left = [row for row in rows if row["id"] not in done]
    start, missing = time.time(), 0
    with ThreadPoolExecutor(max(8, 4 * (os.cpu_count() or 2))) as pool:
        for number, (name, numbers) in enumerate(pool.map(one, left), 1):
            if numbers is None:
                missing += 1
            else:
                done[name] = numbers
            if number % 250 == 0:
                save()
                minutes = (time.time() - start) / number * (len(left) - number) / 60
                print(f"    {number:,} of {len(left):,}, about {minutes:.0f} minutes left", flush=True)
    save()
    if missing:
        print(f"  {missing:,} photos couldn't be downloaded")
    return done


# ---------- Teaching and testing ----------


def places(foods: np.ndarray, photos: np.ndarray, answers: list) -> np.ndarray:
    """Where the first right answer comes for each photo: 1 is the top guess."""
    out = []
    for photo, right in zip(photos, answers):
        scores = foods @ photo
        out.append(1 + int((scores > scores[right].max()).sum()))
    return np.array(out)


def scores(found: np.ndarray) -> dict:
    return {
        "photos": len(found),
        "top1": round(float((found <= 1).mean()), 4),
        "top5": round(float((found <= 5).mean()), 4),
    }


def shipped(folder: Path) -> np.ndarray:
    info = json.loads((folder / "foods.json").read_text())
    numbers = np.fromfile(folder / "foods.bin", np.int8).reshape(-1, info["size"]).astype(np.float32)
    return unit(numbers * np.array(info["scales"], np.float32)[:, None])[: len(info["foods"])]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, required=True, help="a folder for the results")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    with open(DISHES, encoding="utf-8", newline="") as file:
        labels = [row["label"] for row in csv.DictReader(file)]
    order = {label: index for index, label in enumerate(labels)}
    with np.load(NUMBERS) as kept:
        words, not_food = (unit(kept[key].astype(np.float32)) for key in ("words", "not_food"))
        old_photos, old_right, old_also = unit(kept["photos"].astype(np.float32)), kept["right"], kept["also"]
    if len(words) != len(labels):
        raise SystemExit("dishes.csv has changed since scanner_numbers.npz was made. Run build_scanner.py first.")

    chosen = args.out / "chosen.json"
    if chosen.exists():
        rows = json.loads(chosen.read_text())
        print(f"1 of 4: found {len(rows):,} photos last time")
    else:
        print("1 of 4: finding photos of food in Open Images")
        codes = food_codes()
        known = {food for each in codes.values() for food in each}
        print(f"  {len(codes)} labels for {len(known)} of the scanner's foods")
        found = []
        for part in PARTS:
            print(f"  looking through the {part} photos")
            found += openly_licensed(part, labelled(part, codes))
        rows = pick(found)
        if not rows:
            raise SystemExit("No photos were found. Open Images may have moved its files.")
        chosen.write_text(json.dumps(rows))
        by = len({row["profile"] for row in rows})
        print(f"  {len(found):,} are openly licensed. Using {len(rows):,}, by {by:,} people")

    print("2 of 4: looking at each photo with the phone's own model")
    numbers = to_numbers(rows, args.out)

    print("3 of 4: teaching")
    good, count = [], defaultdict(int)
    for row in rows:
        if row["id"] not in numbers:
            continue
        photo = unit(numbers[row["id"]].astype(np.float32))
        near = words @ photo
        ranks = {food: int((near > near[order[food]]).sum()) for food in row["foods"]}
        food = min((each for each in ranks if count[each] < EACH), key=ranks.get, default=None)
        if food is None or ranks[food] >= FURTHEST:
            continue
        count[food] += 1
        good.append({**row, "food": food, "numbers": photo})
    good = [row for row in good if count[row["food"]] >= FEWEST]
    # Each person's photos are all for teaching or all for the test, so it isn't marked on what it has seen.
    people = sorted({row["profile"] for row in good})
    random.Random(1).shuffle(people)
    testers = set(people[: round(len(people) * TEST_SHARE)])
    lessons = [row for row in good if row["profile"] not in testers]
    test = [row for row in good if row["profile"] in testers]
    if not lessons or not test:
        raise SystemExit("There weren't enough photos to teach from.")

    def others(row: dict) -> list:
        return [order[food] for food in row["foods"] if food != row["food"]]

    def learn(from_rows: list) -> np.ndarray:
        photos = np.concatenate([old_photos, np.stack([row["numbers"] for row in from_rows])])
        right = np.array([order[food] for food in old_right] + [order[row["food"]] for row in from_rows])
        also = [[order[food] for food in each.split()] for each in old_also] + [others(row) for row in from_rows]
        return teach(words, photos, right, also)

    taught = learn(lessons)
    print(f"  {len({row['food'] for row in lessons})} foods from {len(lessons):,} photos")

    print("4 of 4: testing on photos it hasn't seen, by people it hasn't seen")
    photos, answers = np.stack([row["numbers"] for row in test]), [[order[row["food"]], *others(row)] for row in test]
    before, after = (scores(places(foods, photos, answers)) for foods in (shipped(MODEL_DIR), unit(taught)))
    print(f"  {'':8}{'first guess right':>20}{'in the first five':>20}")
    for name, each in (("before", before), ("after", after)):
        print(f"  {name:8}{each['top1']:>20.1%}{each['top5']:>20.1%}")
    print(f"  (on {len(test):,} photos, with the first of the app's two models)")

    shutil.copyfile(MODEL_DIR / "foods.json", args.out / "foods.json")  # for its earlier test results
    write_scanner(learn(good), not_food, labels, args.out)  # for keeps, the test photos teach it too
    with open(args.out / "photos.csv", "w", encoding="utf-8", newline="") as file:
        columns = ["food", "also", "id", "author", "licence", "link"]
        writer = csv.DictWriter(file, columns, extrasaction="ignore", lineterminator="\n")
        writer.writeheader()
        for row in sorted(good, key=lambda row: (row["food"], row["id"])):
            writer.writerow({**row, "also": " ".join(food for food in row["foods"] if food != row["food"])})
    np.savez_compressed(
        args.out / "lessons.npz",
        ids=np.array([row["id"] for row in good]),
        foods=np.array([row["food"] for row in good]),
        also=np.array([" ".join(food for food in row["foods"] if food != row["food"]) for row in good]),
        numbers=np.stack([row["numbers"] for row in good]).astype(np.float16),
        test=np.array([row["profile"] in testers for row in good]),
    )
    foods = {food: number for food, number in sorted(count.items()) if number >= FEWEST}
    report = {"before": before, "after": after, "lessons": len(good), "foods": foods}
    (args.out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    with tempfile.TemporaryDirectory() as folder:
        for name in ("foods.bin", "foods.json", "photos.csv", "lessons.npz", "report.json"):
            shutil.copyfile(args.out / name, Path(folder) / name)
        shutil.make_archive(str(args.out / "scanner"), "zip", folder)
    print(f"\nDone. {args.out / 'scanner.zip'} has everything.")


if __name__ == "__main__":
    main()
