"""Make the files the iPhone app shares with the website, so the two can't drift apart.

    python tools/build_app_files.py

``ios/App/Body.json`` is the body map from static/body.svg. The app draws lines and curves, not arcs, so the
arcs become curves here. A test checks that the file is up to date.

``ios/App/Studio.bundle`` is the photo page's drawing code, with the fonts and pictures it uses, so a photo made
in the app looks the same as one made on the website. ``index.html`` and ``studio.js`` in there are the app's own.
``Scanner.bundle`` has the food scanner's code in the same way. Its models are too big to keep twice, so the app
downloads those from the website the first time you scan something.

``ios/Shared/Fonts`` is the website's font at the weights the app uses, one file each, because an app can't use
a web font. That part needs ``pip install fonttools brotli``, and is only run with ``--fonts``.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "gym_tracker" / "static"
BODY = STATIC / "body.svg"
BODY_OUT = ROOT / "ios" / "App" / "Body.json"
STUDIO = ROOT / "ios" / "App" / "Studio.bundle"
STUDIO_FILES = (
    "js/photo-styles.js",
    "js/photo-studio.js",
    "js/touch-move.js",
    "body.svg",
    "brand.svg",
    "img/gym-rack.webp",
    "img/gym-neon.webp",
    "fonts/archivo-latin-wdth-normal.woff2",
    *(
        f"fonts/photo-{name}.woff2"
        for name in ("brush", "hand", "manga", "mono", "pen", "serif", "serif-italic", "tall")
    ),
)
SCANNER = ROOT / "ios" / "App" / "Scanner.bundle"
LICENCES = STATIC / "vendor" / "LICENSES.md"
# Each weight and width the app uses. Narrow is for the numbers on medals.
WEIGHTS = (("Regular", 450, 100), ("Bold", 700, 100), ("ExtraBold", 850, 96), ("Narrow", 800, 72))
_TOKEN = re.compile(r"[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)")
_TAKES = {"M": 2, "L": 2, "Q": 4, "C": 6, "A": 7, "Z": 0}


def _short(*numbers: float) -> str:
    return " ".join(f"{round(number, 1) + 0:g}" for number in numbers)


def _arc(x0: float, y0: float, rx: float, ry: float, turn: float, large: float, sweep: float, x: float, y: float):
    """An SVG arc as cubic curves, the way appendix B.2.4 of the SVG 2 standard works out its centre."""
    if (x0, y0) == (x, y) or not rx or not ry:
        return [(x0, y0, x, y, x, y)]
    phi = math.radians(turn)
    cos, sin = math.cos(phi), math.sin(phi)
    dx, dy = (x0 - x) / 2, (y0 - y) / 2
    x1, y1 = cos * dx + sin * dy, -sin * dx + cos * dy
    grow = math.sqrt(max(1.0, x1**2 / rx**2 + y1**2 / ry**2))
    rx, ry = rx * grow, ry * grow
    under = rx**2 * y1**2 + ry**2 * x1**2
    size = math.sqrt(max(0.0, (rx**2 * ry**2 - under) / under)) * (-1 if large == sweep else 1)
    cx1, cy1 = size * rx * y1 / ry, -size * ry * x1 / rx
    cx, cy = cos * cx1 - sin * cy1 + (x0 + x) / 2, sin * cx1 + cos * cy1 + (y0 + y) / 2
    start = math.atan2((y1 - cy1) / ry, (x1 - cx1) / rx)
    sweep_angle = math.atan2((-y1 - cy1) / ry, (-x1 - cx1) / rx) - start
    if sweep and sweep_angle < 0:
        sweep_angle += 2 * math.pi
    elif not sweep and sweep_angle > 0:
        sweep_angle -= 2 * math.pi
    parts = max(1, math.ceil(abs(sweep_angle) / (math.pi / 2) - 1e-9))
    step = sweep_angle / parts
    pull = 4 / 3 * math.tan(step / 4)

    def place(px: float, py: float) -> Tuple[float, float]:
        return cos * rx * px - sin * ry * py + cx, sin * rx * px + cos * ry * py + cy

    curves = []
    for at in range(parts):
        a, b = start + at * step, start + (at + 1) * step
        first = place(math.cos(a) - pull * math.sin(a), math.sin(a) + pull * math.cos(a))
        second = place(math.cos(b) + pull * math.sin(b), math.sin(b) - pull * math.cos(b))
        curves.append((*first, *second, *place(math.cos(b), math.sin(b))))
    return curves


def without_arcs(path: str, across: float = 0) -> str:
    """The same path with curves for its arcs, moved ``across``."""
    tokens, at, out, here, start, command = _TOKEN.findall(path), 0, [], (0.0, 0.0), (0.0, 0.0), ""
    while at < len(tokens):
        if tokens[at].isalpha():
            command, at = tokens[at], at + 1
        count = _TAKES[command]
        numbers = [float(token) for token in tokens[at : at + count]]
        at += count
        for x in range(5, 6) if command == "A" else range(0, count, 2):
            numbers[x] += across
        if command == "Z":
            out.append("Z")
            here = start
            continue
        if command == "A":
            out += ["C" + _short(*curve) for curve in _arc(*here, *numbers)]
        else:
            out.append(command + _short(*numbers))
        here = (numbers[-2], numbers[-1])
        if command == "M":
            start, command = here, "L"  # more numbers after a move are lines
            continue
    return "".join(out)


def licence(name: str) -> str:
    """The licence that has to travel with something, from the list the website keeps."""
    section = LICENCES.read_text(encoding="utf-8").split(f"## {name}", 1)[1]
    return section.split("```", 2)[1].strip()


def body() -> str:
    svg = BODY.read_text(encoding="utf-8")
    view = [int(number) for number in re.search(r'viewBox="([^"]+)"', svg).group(1).split()]
    sides: Dict[str, Dict[str, str]] = {"front": {}, "back": {}}
    for name, more, path in re.findall(r'<path id="([^"]+)"([^>]*) d="([^"]+)"', svg):
        side, area = name.split("-", 1)
        moved = re.search(r"translate\((-?[\d.]+) 0\)", more)
        sides[side][area] = without_arcs(path, float(moved.group(1)) if moved else 0)
    return json.dumps({"licence": licence("react-native-body-highlighter"), "view": view, **sides}, indent=1) + "\n"


def make_fonts() -> None:
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    source = STATIC / "fonts" / "archivo-latin-wdth-normal.woff2"
    for name, weight, width in WEIGHTS:
        font = instancer.instantiateVariableFont(TTFont(source, recalcTimestamp=False), {"wght": weight, "wdth": width})
        font.flavor = None
        names = {1: f"SpotArchivo {name}", 2: "Regular", 3: f"SpotArchivo-{name}", 4: f"SpotArchivo {name}"}
        names.update({6: f"SpotArchivo-{name}", 16: "SpotArchivo", 17: name})
        for number, text in names.items():  # Archivo is a reserved name, so a changed copy needs its own
            font["name"].setName(text, number, 3, 1, 0x409)
            font["name"].setName(text, number, 1, 0, 0)
        font.save(ROOT / "ios" / "Shared" / "Fonts" / f"SpotArchivo-{name}.ttf")


def plain(path: Path) -> bytes:
    """What's in a file, with the same line endings whichever computer it's on."""
    data = path.read_bytes()
    return data.replace(b"\r\n", b"\n") if path.suffix in (".js", ".json", ".svg") else data


def files() -> List[Tuple[Path, bytes]]:
    copies = [(STUDIO / Path(name).name, plain(STATIC / name)) for name in STUDIO_FILES]
    copies.append((SCANNER / "food-model.js", plain(STATIC / "js" / "food-model.js")))
    return [(BODY_OUT, body().encode()), *copies]


if __name__ == "__main__":
    if "--fonts" in sys.argv:
        make_fonts()
    for path, data in files():
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(data)
        print(f"{path.relative_to(ROOT)}: {len(data):,} bytes")
