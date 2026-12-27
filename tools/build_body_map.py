"""Build static/body.svg, the front and back body map, from react-native-body-highlighter.

The drawing is by HichamELBSI and contributors, under the MIT licence (see
static/vendor/LICENSES.md). This groups its shapes into the areas the app
filters by, so one path is one muscle. Pages draw a whole side with #front or
#back, then light up muscles on top with #front-chest and so on.

    npm pack react-native-body-highlighter && tar xf react-native-body-highlighter-*.tgz
    python tools/build_body_map.py package/dist/assets
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).parent.parent / "gym_tracker" / "static" / "body.svg"
# The library's shapes -> the app's areas. Everything else is drawn as plain body.
AREAS = {
    "chest": "chest",
    "deltoids": "shoulders",
    "trapezius": "traps",
    "upper-back": "back",
    "lower-back": "lower_back",
    "biceps": "biceps",
    "triceps": "triceps",
    "forearm": "forearms",
    "abs": "abs",
    "obliques": "obliques",
    "gluteal": "glutes",
    "quadriceps": "quads",
    "hamstring": "hamstrings",
    "adductors": "adductors",
    "calves": "calves",
}
FADED = {"rest": 0.6, "hair": 0.35}
SIDES = {"front": ("bodyFront", 0), "back": ("bodyBack", -720)}


def shapes(folder: Path, name: str) -> list:
    code = f"console.log(JSON.stringify(require({json.dumps(str((folder / (name + '.js')).resolve()))}).{name}))"
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
SPACE = re.compile(r"[\s,]*")
# The numbers each command takes: an x or y position, a plain number, or an arc's on/off flag.
COMMANDS = {"M": "xy", "L": "xy", "C": "xyxyxy", "Q": "xyxy", "A": "nnnffxy", "Z": ""}


def short(value: float) -> str:
    return f"{round(value, 1) + 0:g}"


def tidy(path: str) -> str:
    """The same path in whole-page positions, to one decimal place.

    Rounding each position, rather than each step from the last point, keeps
    the errors from adding up along a long outline.
    """
    out = []
    x = y = 0.0
    start = (x, y)
    command = ""
    at = SPACE.match(path).end()
    while at < len(path):
        if path[at].isalpha():
            command = path[at]
            at += 1
        elif command in ("M", "m"):  # More pairs after a move are lines.
            command = "L" if command == "M" else "l"
        numbers = []
        end = (x, y)
        for kind in COMMANDS[command.upper()]:
            at = SPACE.match(path, at).end()
            if kind == "f":  # Flags can run straight into the next number.
                numbers.append(path[at])
                at += 1
                continue
            found = NUMBER.match(path, at)
            at = found.end()
            value = float(found.group())
            if kind == "x":
                value += x if command.islower() else 0
                end = (value, end[1])
            elif kind == "y":
                value += y if command.islower() else 0
                end = (end[0], value)
            numbers.append(short(value))
        x, y = start if command in "Zz" else end
        if command in "Mm":
            start = (x, y)
        out.append(command.upper() + " ".join(numbers))
        at = SPACE.match(path, at).end()
    return "".join(out)


def main(folder: Path) -> None:
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="44 88 640 1262">']
    for side, (name, shift) in SIDES.items():
        areas: dict = {}
        for part in shapes(folder, name):
            key = "hair" if part["slug"] == "hair" else AREAS.get(part["slug"], "rest")
            for paths in part["path"].values():
                areas.setdefault(key, []).extend(paths)
        move = f' transform="translate({shift} 0)"' if shift else ""
        lines.append(f'  <g id="{side}">')
        for key in sorted(areas, key=lambda key: (key not in FADED, key)):
            # Hands, feet, face and hair are fainter, so the muscles stand out in one colour.
            faded = f' fill-opacity="{FADED[key]}"' if key in FADED else ""
            lines.append(f'    <path id="{side}-{key}"{faded}{move} d="{" ".join(map(tidy, areas[key]))}"/>')
        lines.append("  </g>")
    lines.append("</svg>")
    OUT.write_text("\n".join(lines) + "\n")
    print(f"{OUT.name}: {OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
