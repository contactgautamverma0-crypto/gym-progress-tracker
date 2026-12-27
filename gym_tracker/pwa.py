"""Make the site installable as an app, and serve the food scanner's model and engine.

- /manifest.webmanifest tells phones the app's name, icons and colours.
- /sw.js is the service worker: it caches the app's files so pages open fast and the app works offline.
- /app explains how to add the app to your home screen.
- /runtime/... serves ONNX Runtime Web, gzipped, and /food-model/... the trained model.

None of these need you to be logged in.
"""

from __future__ import annotations

import gzip
import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

from flask import Blueprint, Response, abort, current_app, render_template, request, send_file, url_for

from . import APP_NAME, __version__

bp = Blueprint("pwa", __name__)

PACKAGE = Path(__file__).parent
RUNTIME_DIR = PACKAGE / "runtime" / "ort"
DEFAULT_MODEL_DIR = PACKAGE / "data" / "food_model"
MODEL_FILES = ("model.onnx", "labels.json", "ingredients.json", "metrics.json")
RUNTIME_TYPES = {".mjs": "text/javascript", ".wasm": "application/wasm"}
YEAR = 31536000
APP_START = "/?source=app"


def asset_url(filename: str) -> str:
    return url_for("static", filename=filename, v=__version__)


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
            {"src": asset_url("icons/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": asset_url("icons/icon-512.png"), "sizes": "512x512", "type": "image/png"},
            {
                "src": asset_url("icons/icon-maskable-512.png"),
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
        "shortcuts": [
            {"name": "Log a set", "url": "/log"},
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
        asset_url("css/app.css"),
        asset_url("js/app.js"),
        asset_url("js/page-transitions.js"),
        asset_url("js/fast-pages.js"),
        asset_url("favicon.svg"),
        asset_url("brand.svg"),
        asset_url("icons.svg"),
        asset_url("body.svg"),
        asset_url("icons/icon-192.png"),
        url_for("static", filename="fonts/archivo-latin-wdth-normal.woff2"),
    ]
    body = render_template(
        "sw.js", version=__version__, precache=precache, offline=url_for("pwa.offline"), app_start=APP_START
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


def _send(path: Path, mimetype: str, immutable: bool) -> Response:
    response = send_file(path, mimetype=mimetype, conditional=True, max_age=YEAR if immutable else 0)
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
    if "gzip" in request.headers.get("Accept-Encoding", ""):
        response = _send(packed, RUNTIME_TYPES[suffix], immutable=True)
        response.headers["Content-Encoding"] = "gzip"
        response.headers["Vary"] = "Accept-Encoding"
        return response
    response = Response(gzip.decompress(packed.read_bytes()), mimetype=RUNTIME_TYPES[suffix])
    response.headers["Cache-Control"] = f"public, max-age={YEAR}, immutable"
    return response


def model_dir() -> Path:
    """Where the trained model lives. Tests point FOOD_MODEL_DIR somewhere else."""
    return Path(current_app.config.get("FOOD_MODEL_DIR") or DEFAULT_MODEL_DIR)


@bp.get("/food-model/<name>")
def model_file(name: str):
    folder = model_dir()
    if name not in MODEL_FILES or not (folder / name).is_file():
        abort(404)
    mimetype = "application/octet-stream" if name.endswith(".onnx") else "application/json"
    return _send(folder / name, mimetype, immutable=bool(request.args.get("v")))


@lru_cache(maxsize=4)
def _model_info(folder: str, stamp: tuple) -> Optional[dict]:
    path = Path(folder)
    try:
        labels = json.loads((path / "labels.json").read_text())
    except (OSError, ValueError):
        return None
    try:
        metrics = json.loads((path / "metrics.json").read_text())
    except (OSError, ValueError):
        metrics = {}
    if not isinstance(labels, list) or not labels or not all(isinstance(label, str) for label in labels):
        return None
    try:  # a model trained with FoodSeg103 also says which foods it can see
        ingredients = json.loads((path / "ingredients.json").read_text())
    except (OSError, ValueError):
        ingredients = []
    if not isinstance(ingredients, list) or not all(isinstance(label, str) for label in ingredients):
        ingredients = []
    return {"labels": labels, "ingredients": ingredients, "metrics": metrics, "version": f"{stamp[0]:x}{stamp[1]:x}"}


def food_model() -> Optional[dict]:
    """The trained model's labels, accuracy and version, or None if it hasn't been added yet."""
    folder = model_dir()
    model = folder / "model.onnx"
    if not model.is_file() or not (folder / "labels.json").is_file():
        return None
    stat = model.stat()
    return _model_info(str(folder), (stat.st_mtime_ns, stat.st_size))
