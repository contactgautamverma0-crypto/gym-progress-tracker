"""Make the site installable as an app, and serve the food scanner's model and engine.

- /manifest.webmanifest tells phones the app's name, icons and colours.
- /sw.js is the service worker: it caches the app's files so pages open fast and the app works offline.
- /app explains how to add the app to your home screen.
- /credits thanks the people whose photos, data and tools the app uses.
- /privacy and /terms are the privacy policy and the terms of use.
- /runtime/... serves ONNX Runtime Web, gzipped, and /food-model/... what the food scanner needs.

None of these need you to be logged in.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from flask import Blueprint, Response, abort, current_app, render_template, request, send_file, url_for

from . import APP_NAME, __version__, db, foods
from .context import get_db
from .formatting import asset

bp = Blueprint("pwa", __name__)

PACKAGE = Path(__file__).parent
RUNTIME_DIR = PACKAGE / "runtime" / "ort"
BARCODE_READER = PACKAGE / "runtime" / "barcode" / "zxing_reader.wasm.gz"
DEFAULT_MODEL_DIR = PACKAGE / "data" / "food_model"
# vision.onnx turns a photo into numbers, foods.bin has the numbers for every food, foods.json says
# which is which, and model.onnx is this app's own model, which knows the dishes in labels.json best.
MODEL_FILES = ("vision.onnx", "foods.bin", "foods.json", "model.onnx", "labels.json")
RUNTIME_TYPES = {".mjs": "text/javascript", ".wasm": "application/wasm"}
YEAR = 31536000
APP_START = "/?source=app"

# What nearly every page is written in, fetched early and kept for offline.
MAIN_FONTS = [f"fonts/barlow-{cut}.woff2" for cut in ("latin-400", "latin-600", "latin-700", "condensed-latin-800")]


@bp.get("/manifest.webmanifest")
def manifest():
    data = {
        "id": "/",
        "name": APP_NAME,
        "short_name": APP_NAME,
        "description": "Log your sets and meals, watch your strength grow and share your workouts.",
        "start_url": APP_START,
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#0b0f14",
        "theme_color": "#0b0f14",
        "categories": ["health", "fitness", "sports"],
        "icons": [
            {"src": asset("icons/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": asset("icons/icon-512.png"), "sizes": "512x512", "type": "image/png"},
            {
                "src": asset("icons/icon-maskable-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
        "shortcuts": [
            {"name": "Start workout", "url": "/today"},
            {"name": "Workout photo", "url": "/photo"},
            {"name": "Find an exercise", "url": "/library"},
            {"name": "Scan food", "url": "/food/scan"},
        ],
    }
    response = Response(json.dumps(data), mimetype="application/manifest+json")
    response.headers["Cache-Control"] = "no-cache"
    return response


@bp.get("/sw.js")
def service_worker():
    precache = [
        url_for("pwa.offline"),
        asset("css/app.css"),
        asset("js/app.js"),
        asset("js/outbox.js"),
        asset("js/page-transitions.js"),
        asset("js/fast-pages.js"),
        asset("favicon.svg"),
        asset("brand.svg"),
        asset("icons.svg"),
        asset("body.svg"),
        asset("icons/icon-192.png"),
        *(url_for("static", filename=name) for name in MAIN_FONTS),
    ]
    body = render_template(
        "sw.js",
        version=__version__,
        precache=precache,
        offline=url_for("pwa.offline"),
        lists=[url_for("library.exercises"), url_for("food.quick")],
        app_start=APP_START,
    )
    response = Response(body, mimetype="text/javascript")
    response.headers["Cache-Control"] = "no-cache"  # so phones notice a new version straight away
    return response


@bp.get("/offline")
def offline():
    return render_template("offline.html")


@bp.get("/app")
def get_app():
    return render_template("app.html", page="app")


# Where people can ask about their privacy or the terms.
CONTACT_URL = "https://github.com/contactgautamverma0-crypto/gym-progress-tracker/issues"

LICENCE_LINKS = {
    "CC0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "Unsplash License": "https://unsplash.com/license",
    "Public domain": "https://unlicense.org",
    "MIT License": "https://github.com/marcusklasson/GroceryStoreDataset/blob/master/LICENSE",
}


def _licence_link(name: str) -> str:
    """Where to read a photo's licence: "CC BY-SA 4.0" is at creativecommons.org/licenses/by-sa/4.0/."""
    if name.startswith("CC BY"):
        kind, version = name[3:].lower().split()
        return f"https://creativecommons.org/licenses/{kind}/{version}/"
    return LICENCE_LINKS.get(name, "")


@bp.get("/credits")
def credits():
    photos = [{**photo, "licence_link": _licence_link(photo["licence"])} for photo in foods.photo_credits().values()]
    return render_template("credits.html", page="credits", photos=photos)


def contact_email() -> str:
    """The address on the privacy page, once whoever runs the site has set one."""
    return db.site_setting(get_db(), "contact_email")


@bp.get("/privacy")
def privacy():
    return render_template("privacy.html", page="privacy", contact_url=CONTACT_URL, contact_email=contact_email())


@bp.get("/terms")
def terms():
    return render_template("terms.html", page="terms", contact_url=CONTACT_URL, contact_email=contact_email())


def _send(path: Path, mimetype: str, immutable: bool, name: Optional[str] = None) -> Response:
    """``name`` is what the file is called once it's unpacked. The iPhone app would get a ".gz" still packed."""
    age = YEAR if immutable else 0
    response = send_file(path, mimetype=mimetype, download_name=name or path.name, conditional=True, max_age=age)
    if immutable:
        response.headers["Cache-Control"] = f"public, max-age={YEAR}, immutable"
    return response


@bp.get("/runtime/ort/<name>")
def runtime(name: str):
    """ONNX Runtime Web. The big .wasm file is stored gzipped and sent that way to browsers that accept it."""
    suffix = Path(name).suffix
    if suffix not in RUNTIME_TYPES or "/" in name or name.startswith("."):
        abort(404)
    plain = RUNTIME_DIR / name
    packed = RUNTIME_DIR / (name + ".gz")
    if plain.is_file():
        return _send(plain, RUNTIME_TYPES[suffix], immutable=True)
    if not packed.is_file():
        abort(404)
    return _send_packed(packed, name)


@bp.get("/runtime/barcode/zxing_reader.wasm")
def barcode_reader():
    """What reads barcodes, for the page that scans them."""
    return _send_packed(BARCODE_READER, "zxing_reader.wasm")


def _send_packed(packed: Path, name: str) -> Response:
    suffix = Path(name).suffix
    if "gzip" in request.headers.get("Accept-Encoding", ""):
        response = _send(packed, RUNTIME_TYPES[suffix], immutable=True, name=name)
        response.headers["Content-Encoding"] = "gzip"
        response.headers["Vary"] = "Accept-Encoding"
        return response
    response = Response(gzip.decompress(packed.read_bytes()), mimetype=RUNTIME_TYPES[suffix])
    response.headers["Cache-Control"] = f"public, max-age={YEAR}, immutable"
    return response


def model_dir() -> Path:
    """Where the scanner's models live. Tests point FOOD_MODEL_DIR somewhere else."""
    return Path(current_app.config.get("FOOD_MODEL_DIR") or DEFAULT_MODEL_DIR)


@bp.get("/food-model/<name>")
def model_file(name: str):
    folder = model_dir()
    if name == "choices.json":
        response = Response(_choices(request.script_root)[0], mimetype="application/json")
        if request.args.get("v"):
            response.headers["Cache-Control"] = f"public, max-age={YEAR}, immutable"
        return response
    if name not in MODEL_FILES or not (folder / name).is_file():
        abort(404)
    mimetype = "application/json" if name.endswith(".json") else "application/octet-stream"
    return _send(folder / name, mimetype, immutable=bool(request.args.get("v")))


@lru_cache(maxsize=4)
def _choices(root: str) -> Tuple[str, str]:
    """What the scanner shows for each food, as JSON, and a version that changes when it does."""
    choices = {
        label: {**choice, "picture": asset(f"img/foods/{choice['picture']}.webp"), "icon": "/" in choice["picture"]}
        for label, choice in foods.scan_choices().items()
    }
    body = json.dumps(choices, separators=(",", ":"), ensure_ascii=False)
    return body, hashlib.sha256(body.encode()).hexdigest()[:10]


@lru_cache(maxsize=4)
def _model_info(folder: str, stamps: tuple) -> Optional[dict]:
    path = Path(folder)
    try:
        labels = json.loads((path / "labels.json").read_text(encoding="utf-8"))
        scanner = json.loads((path / "foods.json").read_text(encoding="utf-8"))
        known = scanner["foods"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not all(isinstance(names, list) and names for names in (labels, known)) or not set(labels) <= set(known):
        return None
    return {
        "foods": len(known),
        "metrics": scanner.get("metrics") or {},
        "megabytes": sum(size for _, size in stamps) / 1e6,
        "model_bytes": sum(size for name, (_, size) in zip(MODEL_FILES, stamps) if name.endswith(".onnx")),
        "versions": {name: hashlib.sha256((path / name).read_bytes()).hexdigest()[:10] for name in MODEL_FILES},
    }


@lru_cache(maxsize=1)
def _engine() -> List[Dict[str, Any]]:
    """ONNX Runtime Web's own files, under the names the browser asks for."""
    files = []
    for path in sorted(RUNTIME_DIR.iterdir()):
        name = path.name[: -len(".gz")] if path.suffix == ".gz" else path.name
        if Path(name).suffix in RUNTIME_TYPES:
            data = path.read_bytes() if name == path.name else gzip.decompress(path.read_bytes())
            version = hashlib.sha256(data).hexdigest()[:10]
            files.append({"name": name, "version": version, "bytes": path.stat().st_size})
    return files


def scanner_files(model: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Everything the scanner needs, for the iPhone app to keep: how big each file is to download, and its version,
    which is the start of its SHA-256 so the app can tell whether it arrived in one piece."""
    sizes = {name: (model_dir() / name).stat().st_size for name in MODEL_FILES}
    choices = _choices(request.script_root)[0].encode()
    versions = {**model["versions"], "choices.json": model["choices_version"]}
    sizes["choices.json"] = len(choices)
    known = [
        {
            "name": name,
            "version": version,
            "bytes": sizes[name],
            "path": url_for("pwa.model_file", name=name, v=version),
        }
        for name, version in versions.items()
    ]
    return known + [
        {**each, "path": url_for("pwa.runtime", name=each["name"], v=each["version"])} for each in _engine()
    ]


def food_model() -> Optional[dict]:
    """How many foods the scanner knows, its accuracy and its files' versions, or None without a model."""
    paths = [model_dir() / name for name in MODEL_FILES]
    if not all(path.is_file() for path in paths):
        return None
    stats = [path.stat() for path in paths]
    info = _model_info(str(model_dir()), tuple((stat.st_mtime_ns, stat.st_size) for stat in stats))
    return info and {**info, "choices_version": _choices(request.script_root)[1]}
