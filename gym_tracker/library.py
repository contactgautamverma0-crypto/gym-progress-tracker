"""The exercise pages: a finder that searches and filters every guide, and one page per exercise."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from functools import lru_cache
from typing import Dict, List, Tuple

from flask import Blueprint, Response, abort, current_app, g, render_template, request, url_for

from . import cardio
from . import exercise_library as lib
from .accounts import require_login
from .context import get_db
from .delivery import YEAR
from .lifts import Lift, load_lifts
from .plan import GEAR, gear

bp = Blueprint("library", __name__)
bp.before_request(require_login)

SECTION_ROWS = 4  # how many of each body part to show before "Show all"
# Every muscle and body-map area a filter can name.
FILTER_MUSCLES = {**lib.MUSCLE_NAMES, **lib.AREA_NAMES}
GEAR_NAMES = dict(GEAR)  # Smith machines are a filter of their own
AREA_COUNTS = {key: sum(key in guide.fits for guide in lib.GUIDES) for key, _, _ in lib.PICKER_AREAS}


def your_lifts(lifts: List[Lift]) -> Dict[str, Lift]:
    """Your logged lifts that have a guide, by guide slug. The most recently trained wins."""
    found: Dict[str, Lift] = {}
    for lift in lifts:
        guide = lib.find(lift.exercise.name)
        if guide and guide.slug not in found:
            found[guide.slug] = lift
    return found


def _choice(name: str, allowed) -> str:
    value = request.args.get(name, "")
    return value if value in allowed else ""


# ---------- What the finder's script searches ----------
#
# Every exercise is a lot to send with every page, so the page has the first few of each body part
# and the script asks for the rest. They're the same for everyone, so a browser only needs them once.


def _macros():
    return current_app.jinja_env.get_template("_macros.html").module


@lru_cache(maxsize=4)
def _everything(root: str, debug: bool) -> Tuple[str, str]:
    """Every exercise in the library, with its row on the page, as JSON. And a version that changes when it does."""
    row = _macros().exercise_row
    exercises = [
        {
            "id": guide.slug,
            "names": "|".join(guide.names),
            "tags": "|".join(guide.tags),
            "fits": guide.fits,
            "group": guide.group,
            "equipment": guide.equipment,
            "gear": gear(guide),
            "row": str(row(guide, lib.MUSCLE_NAMES)),
        }
        for guide in lib.GUIDES
    ] + [
        {
            "id": f"cardio-{kind.key}",
            "names": "|".join((kind.name, *kind.aliases)),
            "tags": "cardio fitness fat loss|",
            "fits": {},
            "group": "cardio",
            "equipment": "",
            "row": str(_macros().cardio_row(kind)),
        }
        for kind in cardio.KINDS
    ]
    body = json.dumps(exercises, separators=(",", ":"), ensure_ascii=False)
    return body, hashlib.sha256(body.encode()).hexdigest()[:10]


@bp.get("/library/exercises.json")
def exercises():
    body, version = _everything(request.script_root, current_app.debug)
    response = Response(body, mimetype="application/json")
    if request.args.get("v") == version:
        response.headers["Cache-Control"] = f"public, max-age={YEAR}, immutable"
    return response


def picker_data(names: List[str], with_cardio: bool = False) -> dict:
    """What the exercise drop-down needs: your own exercises, and where to get the rest."""
    return {
        "yours": names,
        "library": url_for("library.exercises", v=_everything(request.script_root, current_app.debug)[1]),
        "skip": sorted(lib.SKIP_WORDS),
        "groups": {**lib.GROUP_NAMES, **({"cardio": "Cardio"} if with_cardio else {})},
        "cardio": with_cardio,
    }


def _yours(own: List[Lift], yours: Dict[str, Lift]) -> dict:
    """The rows only you have: library exercises you log, marked as yours, and exercises the library doesn't have."""
    macros = _macros()
    return {
        "marked": {
            slug: str(macros.exercise_row(lib.BY_SLUG[slug], lib.MUSCLE_NAMES, log_name=lift.exercise.name))
            for slug, lift in yours.items()
        },
        "own": [
            {
                "id": f"lift-{lift.exercise.id}",
                "names": lift.exercise.name,
                "tags": lib.name_key(
                    f"yours mine {lift.exercise.equipment} {lib.EQUIPMENT_WORDS.get(lift.exercise.equipment, '')}"
                ),
                "fits": {},
                "group": "own",
                "equipment": lift.exercise.equipment,
                "row": str(macros.own_exercise_row(lift)),
            }
            for lift in own
        ],
    }


@bp.get("/library")
def index():
    group = _choice("group", lib.GROUP_NAMES)
    muscle = _choice("muscle", FILTER_MUSCLES)
    equipment = tuple(key for key in GEAR_NAMES if key in request.args.getlist("equipment"))
    query = request.args.get("q", "")[:60].strip()
    filters = {"group": group, "muscle": muscle, "equipment": equipment, "q": query}
    filtering = any(filters.values())
    any_equipment = lib.filtered(group, muscle, (), query) if filtering else list(lib.GUIDES)
    results = [guide for guide in any_equipment if not equipment or gear(guide) in equipment] if filtering else []

    lifts = load_lifts(get_db(), g.user.id)
    own = [lift for lift in lifts if lib.find(lift.exercise.name) is None]
    yours = your_lifts(lifts)

    def link(**changes) -> str:
        """This page with some filters changed. Picking one that's already on turns it off."""
        merged = dict(filters)
        for name, value in changes.items():
            if name == "equipment" and value:
                kinds = [key for key in equipment if key != value] if value in equipment else [*equipment, value]
                merged[name] = tuple(kinds)
            elif name == "equipment":
                merged[name] = ()
            else:
                merged[name] = "" if merged.get(name) == value else value
        return url_for("library.index", **{name: value for name, value in merged.items() if value})

    sections: List[Tuple[str, str, List[lib.Guide]]] = [
        (key, name, [guide for guide in lib.GUIDES if guide.group == key]) for key, name in lib.GROUPS
    ]
    return render_template(
        "library.html",
        page="library",
        total=len(lib.GUIDES),
        filters=filters,
        filtering=filtering,
        results=results,
        sections=sections,
        section_rows=SECTION_ROWS,
        cardio_kinds=cardio.KINDS,
        areas=lib.PICKER_AREAS,
        area_counts=AREA_COUNTS,
        equipment_options=GEAR,
        equipment_found=Counter(gear(guide) for guide in any_equipment),
        equipment_chosen=", ".join(GEAR_NAMES[key] for key in equipment) or "Any",
        link=link,
        muscle_names=lib.MUSCLE_NAMES,
        filter_name=FILTER_MUSCLES.get(muscle) or lib.GROUP_NAMES.get(group, ""),
        lifts=lifts,
        own=own,
        yours=yours,
        finder={
            "library": url_for("library.exercises", v=_everything(request.script_root, current_app.debug)[1]),
            "yours": _yours(own, yours),
            "muscles": FILTER_MUSCLES,
            "groups": lib.GROUP_NAMES,
            "equipment": GEAR_NAMES,
            "skip": sorted(lib.SKIP_WORDS),
            "logUrl": url_for("training.workout"),
        },
    )


@bp.get("/library/<slug>")
def guide(slug: str):
    found = lib.BY_SLUG.get(slug)
    if found is None:
        abort(404)
    yours = your_lifts(load_lifts(get_db(), g.user.id))
    lift = yours.get(slug)
    return render_template(
        "guide.html",
        page="library",
        guide=found,
        lift=lift,
        yours=yours,
        related=lib.related(found),
        muscle_names=lib.MUSCLE_NAMES,
        log_name=lift.exercise.name if lift else found.name,
        main_areas=found.areas,
        helped_areas=found.helped_areas,
    )
