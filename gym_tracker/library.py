"""The exercise pages: a finder that searches and filters every guide, and one page per exercise."""

from __future__ import annotations

from typing import Dict, List, Tuple

from flask import Blueprint, abort, g, render_template, request, url_for

from . import exercise_library as lib
from .accounts import require_login
from .context import get_db
from .lifts import Lift, load_lifts

bp = Blueprint("library", __name__)
bp.before_request(require_login)

SECTION_ROWS = 4  # how many of each body part to show before "Show all"
# Every muscle and body-map area a filter can name.
FILTER_MUSCLES = {**lib.MUSCLE_NAMES, **lib.AREA_NAMES}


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


def _finder_index(own: List[Lift]) -> Dict[str, dict]:
    """What the page's script searches: each exercise's names, tags, muscles, body part and equipment."""
    index = {
        guide.slug: {
            "names": "|".join(guide.names),
            "tags": guide.tags,
            "fits": guide.fits,
            "group": guide.group,
            "equipment": guide.equipment,
        }
        for guide in lib.GUIDES
    }
    for lift in own:
        kind = lift.exercise.equipment
        index[f"lift-{lift.exercise.id}"] = {
            "names": lift.exercise.name,
            "tags": lib.name_key(f"yours mine {kind} {lib.EQUIPMENT_WORDS.get(kind, '')}"),
            "fits": [],
            "group": "own",
            "equipment": kind,
        }
    return index


@bp.get("/library")
def index():
    group = _choice("group", lib.GROUP_NAMES)
    muscle = _choice("muscle", FILTER_MUSCLES)
    equipment = tuple(key for key in lib.EQUIPMENT_NAMES if key in request.args.getlist("equipment"))
    query = request.args.get("q", "")[:60].strip()
    filters = {"group": group, "muscle": muscle, "equipment": equipment, "q": query}
    filtering = any(filters.values())
    results = lib.filtered(group, muscle, equipment, query) if filtering else []

    lifts = load_lifts(get_db(), g.user.id)
    own = [lift for lift in lifts if lib.find(lift.exercise.name) is None]

    def link(**changes) -> str:
        """This page with some filters changed. Picking one that's already on turns it off."""
        merged = dict(filters)
        for name, value in changes.items():
            if name == "equipment" and value:
                kinds = [key for key in equipment if key != value] if value in equipment else [*equipment, value]
                merged[name] = tuple(kinds)
            else:
                merged[name] = "" if merged.get(name) == value else value
        return url_for("library.index", **{name: value for name, value in merged.items() if value})

    sections: List[Tuple[str, str, List[lib.Guide]]] = [
        (key, name, [guide for guide in lib.GUIDES if guide.group == key]) for key, name in lib.GROUPS
    ]
    index_ = _finder_index(own)
    return render_template(
        "library.html",
        page="library",
        total=len(lib.GUIDES),
        filters=filters,
        filtering=filtering,
        results=results,
        sections=sections,
        section_rows=SECTION_ROWS,
        areas=lib.PICKER_AREAS,
        equipment_options=lib.EQUIPMENT,
        link=link,
        muscle_names=lib.MUSCLE_NAMES,
        filter_name=FILTER_MUSCLES.get(muscle) or lib.GROUP_NAMES.get(group, ""),
        lifts=lifts,
        own=own,
        yours=your_lifts(lifts),
        finder={
            "exercises": index_,
            "order": list(index_),  # JSON objects come out sorted by key
            "muscles": FILTER_MUSCLES,
            "groups": lib.GROUP_NAMES,
            "equipment": lib.EQUIPMENT_NAMES,
            "skip": sorted(lib.SKIP_WORDS),
            "logUrl": url_for("main.log_set"),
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
