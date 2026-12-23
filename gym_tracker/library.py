"""The exercise library pages: every guide, filters, and one page per exercise."""

from __future__ import annotations

from typing import Dict

from flask import Blueprint, abort, g, render_template, request, url_for

from . import exercise_library as lib
from .accounts import require_login
from .context import get_db
from .lifts import Lift, load_lifts

bp = Blueprint("library", __name__)
bp.before_request(require_login)


def your_lifts() -> Dict[str, Lift]:
    """Your logged lifts that have a guide, by guide slug. The most recently trained wins."""
    found: Dict[str, Lift] = {}
    for lift in load_lifts(get_db(), g.user.id):
        guide = lib.find(lift.exercise.name)
        if guide and guide.slug not in found:
            found[guide.slug] = lift
    return found


def _choice(name: str, allowed) -> str:
    value = request.args.get(name, "")
    return value if value in allowed else ""


@bp.get("/library")
def index():
    group = _choice("group", lib.GROUP_NAMES)
    muscle = _choice("muscle", lib.MUSCLE_NAMES)
    equipment = _choice("equipment", lib.EQUIPMENT_NAMES)
    query = request.args.get("q", "")[:60].strip()
    shown = {guide.slug for guide in lib.filtered(group, muscle, equipment, query)}
    used_muscles = [(key, name) for key, name in lib.MUSCLES if any(key in g_.primary for g_ in lib.GUIDES)]
    filters = {"group": group, "muscle": muscle, "equipment": equipment, "q": query}

    def link(**changes: str) -> str:
        """This page with some filters changed. Picking the filter that's already on turns it off."""
        merged = dict(filters)
        for name, value in changes.items():
            merged[name] = "" if merged.get(name) == value else value
        return url_for("library.index", **{name: value for name, value in merged.items() if value})

    return render_template(
        "library.html",
        page="library",
        guides=lib.GUIDES,
        shown=shown,
        groups=lib.GROUPS,
        muscles=used_muscles,
        equipment_options=lib.EQUIPMENT,
        filters=filters,
        link=link,
        muscle_names=lib.MUSCLE_NAMES,
        yours=your_lifts(),
    )


@bp.get("/library/<slug>")
def guide(slug: str):
    found = lib.BY_SLUG.get(slug)
    if found is None:
        abort(404)
    lift = your_lifts().get(slug)
    return render_template(
        "guide.html",
        page="library",
        guide=found,
        lift=lift,
        related=lib.related(found),
        muscle_names=lib.MUSCLE_NAMES,
        log_name=lift.exercise.name if lift else found.name,
    )
