"""What to do instead when a machine's taken: exercises for the same muscles, on a mix of gear. No database here."""

from __future__ import annotations

from typing import Dict, Iterable, List, Sequence

from . import exercise_library as library
from . import injuries

MOST = 6
MOST_EACH = 2  # of one kind of gear, as the next machine along may be taken too


def options(
    guide: library.Guide, sore: Sequence[str] = (), taken: Iterable[str] = (), known: Iterable[str] = ()
) -> List[library.Guide]:
    """The closest exercises first, on other gear if they're as close, then ones they've done before."""
    avoid, wanted, done = {*taken, guide.slug}, set(guide.primary), set(known)
    found = [
        other
        for other in library.GUIDES
        if other.slug not in avoid
        and other.group == guide.group
        and wanted & set(other.primary)
        and not injuries.strains(other, sore)
    ]

    def far(other: library.Guide):
        different = len(wanted ^ set(other.primary)) + (other.equipment == guide.equipment)
        shared = len(set(guide.secondary) & set(other.secondary))
        return different, other.slug not in done, -shared

    kept: List[library.Guide] = []
    gear: Dict[str, int] = {}
    for other in sorted(found, key=far):
        if gear.get(other.equipment, 0) < MOST_EACH:
            gear[other.equipment] = gear.get(other.equipment, 0) + 1
            kept.append(other)
    return kept[:MOST]
