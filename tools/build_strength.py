"""Make gym_tracker/data/strength.csv: the middle lift of people who compete, by sex, age and bodyweight.

The results are OpenPowerlifting's, which are in the public domain. Get them with:

    git clone --depth 1 https://github.com/sstangl/openpowerlifting
    python tools/build_strength.py openpowerlifting/meet-data

It takes each lifter's latest full meet in raw equipment (no squat suits, bench
shirts or knee wraps), so people who compete often don't count more than once,
and takes the median squat, bench press and deadlift of everyone within a few
kilograms of each bodyweight. Groups with too few people are left out.
"""

import csv
import re
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median

OUT = Path(__file__).resolve().parent.parent / "gym_tracker" / "data" / "strength.csv"
AGES = ((18, 39), (40, 49), (50, 59), (60, 100))
WEIGHTS = {"M": range(50, 161, 5), "F": range(40, 131, 5)}
WITHIN = 5.0  # kg of bodyweight either way
FEWEST = 100  # lifters in a group
LIFTS = ("Best3SquatKg", "Best3BenchKg", "Best3DeadliftKg")


def number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return 0.0


def age_of(row, year):
    if row.get("Age"):
        return number(row["Age"])  # "23.5" means 23 or 24
    born = row.get("BirthYear") or (row.get("BirthDate") or "")[:4]
    return year - number(born) if born else 0.0


def latest_meets(meet_data):
    latest = {}
    for path in sorted(meet_data.rglob("entries.csv")):
        meet = path.with_name("meet.csv")
        if not meet.exists():
            continue
        with open(meet, newline="", encoding="utf-8") as file:
            day = next(csv.DictReader(file))["Date"]
        with open(path, newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                if row.get("Equipment") != "Raw" or row.get("Event") != "SBD" or row.get("Sex") not in WEIGHTS:
                    continue
                if not re.fullmatch(r"\d+", row.get("Place", "")):
                    continue  # disqualified, or didn't show up
                lifts = tuple(number(row.get(lift)) for lift in LIFTS)
                bodyweight, age = number(row.get("BodyweightKg")), age_of(row, int(day[:4]))
                if min(lifts) <= 0 or not bodyweight or not age:
                    continue
                known = latest.get(row["Name"])
                if known is None or day > known[0]:
                    latest[row["Name"]] = (day, row["Sex"], age, bodyweight, lifts)
    return latest


def main():
    latest = latest_meets(Path(sys.argv[1]))
    groups = defaultdict(list)
    for _, sex, age, bodyweight, lifts in latest.values():
        for low, high in AGES:
            if low <= int(age) <= high:
                groups[sex, low].append((bodyweight, lifts))
    counted = 0
    with open(OUT, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["sex", "age_from", "bodyweight", "lifters", "squat", "bench", "deadlift"])
        for sex, weights in WEIGHTS.items():
            for low, _ in AGES:
                people = groups[sex, low]
                counted += len(people)
                for weight in weights:
                    near = [lifts for bodyweight, lifts in people if abs(bodyweight - weight) <= WITHIN]
                    if len(near) >= FEWEST:
                        name = {"M": "male", "F": "female"}[sex]
                        writer.writerow([name, low, weight, len(near), *(f"{median(x):g}" for x in zip(*near))])
    print(f"{counted:,} lifters")


if __name__ == "__main__":
    main()
