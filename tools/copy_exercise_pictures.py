"""Copy the exercise pictures into the app from a download of RepDB's free set, and make the small ones for lists.

    git clone --depth 1 https://github.com/sergei-argutin/exercise-dataset
    git clone --depth 1 https://github.com/hitmanrepo/open-exercise-illustrations
    pip install pillow
    python tools/copy_exercise_pictures.py path/to/exercise-dataset path/to/open-exercise-illustrations

gym_tracker/data/exercises.txt says which pictures each exercise uses. RepDB's license lets an app show
them with a visible credit, but not republish them as a dataset: see static/exercises/CREDITS.md.
"""

import shutil
import sys
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from gym_tracker.exercise_library import GUIDES_FILE, read_blocks  # noqa: E402

OUT = ROOT / "gym_tracker" / "static" / "exercises"
SMALL = 224  # pixels, for a 76 px picture on a sharp phone screen


def find(folder: Path, name: str, position: str) -> Path:
    """One picture. Exercises you hold still have a single "main" one, which can stand in for either end."""
    for which in (position, "main"):
        path = folder / f"{name}-{which}.webp"
        if path.is_file():
            return path
    raise SystemExit(f"There's no {position} picture for {name} in {folder}")


def copy_open(folder: Path, name: str, slug: str) -> dict:
    """The start and end from Open Exercise Illustrations. They're dark, so they're made a little brighter."""
    targets = {}
    for position, which in (("start", "start"), ("peak", "end")):
        targets[position] = OUT / f"{slug}-{position}.webp"
        with Image.open(folder / "images" / name / f"{which}.webp") as picture:
            picture = ImageOps.fit(picture.convert("RGB"), (512, 512), Image.LANCZOS)
            picture.point(lambda level: round(255 * (level / 255) ** 0.72)).save(targets[position], "WEBP", quality=86)
    return targets


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    folder = Path(sys.argv[1]) / "images" / "flat"
    (OUT / "small").mkdir(parents=True, exist_ok=True)
    kept = set()
    for block in read_blocks(GUIDES_FILE.read_text(encoding="utf-8")):
        slug = block["slug"]
        if "open" in block:
            sources = copy_open(Path(sys.argv[2]), block["open"], slug)
        elif "picture" in block:
            sources = {"main": find(folder, block["picture"], "main")}
        else:
            names = [name.strip() for name in block["pictures"].split("+")]
            sources = {"start": find(folder, names[0], "start"), "peak": find(folder, names[-1], "peak")}
        for position, source in sources.items():
            target = OUT / f"{slug}-{position}.webp"
            if source != target:
                shutil.copyfile(source, target)
            kept.add(target)
        small = OUT / "small" / f"{slug}.webp"
        with Image.open(source) as picture:  # the last one, which shows the move best
            picture = picture.convert("RGB").resize((SMALL, SMALL), Image.LANCZOS)
            picture.save(small, "WEBP", quality=78, method=6)
        kept.add(small)
    for path in [*OUT.glob("*.webp"), *(OUT / "small").glob("*.webp")]:
        if path not in kept:
            path.unlink()
    size = sum(path.stat().st_size for path in kept)
    print(f"{len(kept)} pictures, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
