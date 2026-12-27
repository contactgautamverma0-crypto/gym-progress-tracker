"""Cut the big photos of the example meals out of the originals.

    python tools/build_meal_pictures.py DIR

DIR is the same folder of originals that tools/build_food_pictures.py --sources takes. Which photo each
meal uses is in gym_tracker/data/meals.txt, and who took it in gym_tracker/data/food_photos.csv.
"""

import csv
import re
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "gym_tracker" / "data"
OUT = ROOT / "gym_tracker" / "static" / "img" / "meals"
SIZES = {"": (480, 600), "-wide": (1080, 810)}
# Where to look in the tall and the wide cut, if not the middle of the food picture's own crop.
FOCUS = {"banana_shake": (0.68, 0.6), "hummus": (0.45, 0.5), "acai_bowl": (0.5, 0.6)}


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    originals = Path(sys.argv[1])
    with open(DATA / "food_photos.csv", encoding="utf-8", newline="") as file:
        photos = {row["picture"]: row for row in csv.DictReader(file)}
    text = (DATA / "meals.txt").read_text(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    size = 0
    for picture in sorted(set(re.findall(r"^[a-z0-9-]+ \| [^|]+ \| \w+ \| (\w+)$", text, re.M))):
        x, y, _ = (float(number) for number in photos[picture]["crop"].split())
        with Image.open(originals / photos[picture]["file"]) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
        for ending, box in SIZES.items():
            cut = ImageOps.fit(image, box, Image.LANCZOS, centering=FOCUS.get(picture, (x, y)))
            path = OUT / f"{picture}{ending}.webp"
            cut.save(path, "WEBP", quality=72, method=6)
            size += path.stat().st_size
    print(f"{len(list(OUT.glob('*.webp')))} pictures, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
