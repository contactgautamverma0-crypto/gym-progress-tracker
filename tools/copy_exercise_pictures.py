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

from PIL import Image, ImageChops, ImageFilter, ImageOps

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


def subject(picture: Image.Image) -> tuple:
    """Where the person and the machine are. The backgrounds are nearly black, and the floor isn't much lighter."""
    bright = picture.convert("L").filter(ImageFilter.GaussianBlur(2)).point(lambda level: 255 if level > 62 else 0)
    return bright.getbbox() or (0, 0, *picture.size)


def square(picture: Image.Image, box: tuple) -> Image.Image:
    """The square with the box in the middle. Past the picture's own edges, the background carries on."""
    side = round(max(box[2] - box[0], box[3] - box[1]) * 1.14)
    left, top = (box[0] + box[2] - side) // 2, (box[1] + box[3] - side) // 2
    # No need to go past an edge if there's picture on the other side
    if side <= picture.width:
        left = min(max(left, 0), picture.width - side)
    if side <= picture.height:
        top = min(max(top, 0), picture.height - side)
    inside = (max(left, 0), max(top, 0), min(left + side, picture.width), min(top + side, picture.height))
    part = picture.crop(inside)
    # The rest fades into the backdrop: dark at the top, the floor's grey at the bottom
    canvas = Image.new("RGB", (1, side))
    x, y = inside[0] - left, inside[1] - top
    rows = []
    for row in range(part.height):
        darkest = sorted(part.crop((0, row, part.width, row + 1)).get_flattened_data(), key=sum)
        rows.append(darkest[len(darkest) // 4])  # the backdrop, not the person lying in front of it
    for row in range(side):
        canvas.putpixel((0, row), rows[min(max(row - y, 0), part.height - 1)])
    canvas = canvas.filter(ImageFilter.GaussianBlur(12)).resize((side, side))
    fade = side // 14
    mask = Image.new("L", part.size, 255)
    edges = ((x, "left"), (y, "top"), (side - x - part.width, "right"), (side - y - part.height, "bottom"))
    for gap, edge in edges:
        for step in range(fade if gap > 0 else 0):
            level = 255 * step // fade
            across = edge in ("left", "right")
            at = step if edge in ("left", "top") else (part.width if across else part.height) - 1 - step
            line = (at, 0, at + 1, part.height) if across else (0, at, part.width, at + 1)
            shade = Image.new("L", (line[2] - line[0], line[3] - line[1]), level)
            mask.paste(ImageChops.darker(mask.crop(line), shade), line)
    canvas.paste(part, (x, y), mask)
    return canvas.resize((512, 512), Image.LANCZOS)


def copy_open(folder: Path, name: str, slug: str) -> dict:
    """The start and end from Open Exercise Illustrations, cut to a square and made a little brighter."""
    pictures = {}
    for position, which in (("start", "start"), ("peak", "end")):
        with Image.open(folder / "images" / name / f"{which}.webp") as picture:
            # Some have a thin light line down one side
            pictures[position] = ImageOps.crop(picture.convert("RGB"), 10)
    boxes = [subject(picture) for picture in pictures.values()]  # one frame for both, so nothing jumps
    box = (*(min(edge) for edge in list(zip(*boxes))[:2]), *(max(edge) for edge in list(zip(*boxes))[2:]))
    targets = {}
    for position, picture in pictures.items():
        targets[position] = OUT / f"{slug}-{position}.webp"
        brighter = square(picture, box).point(lambda level: round(255 * (level / 255) ** 0.72))
        brighter.save(targets[position], "WEBP", quality=84, method=6)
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
            if block.get("backwards") == "yes":
                sources = {"start": sources["peak"], "peak": sources["start"]}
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
