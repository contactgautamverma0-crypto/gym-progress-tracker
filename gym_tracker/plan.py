"""Your training week: what each day trains, and the exercises you do on it.

A day is made of parts, like back and biceps. Each part suggests its most
common exercises, in the exercise library's order, with the ones you already
do first. No database and no Flask here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence, Tuple

from . import exercise_library as library
from . import injuries
from .forms import name_key
from .lifts import Lift
from .week import PARTS, Part

MOST = 20  # exercises in a day
SUGGESTED = 14  # exercises to choose from for each part
MOST_ALSO = 4  # of those, for a part's "also" muscles


@dataclass(frozen=True)
class Option:
    name: str
    picture: str
    yours: bool  # you've logged it before


def _trains(guide: library.Guide, part: Part) -> bool:
    return guide.group == part.group and (not part.muscles or bool(part.muscles & set(guide.primary)))


def suggestions(lifts: Sequence[Lift], sore: Sequence[str] = ()) -> Dict[str, List[Option]]:
    """For each part but cardio, what to choose from: your own exercises, most done first, then the common ones.

    Any that load a sore spot are left out.
    """
    ordered = sorted(lifts, key=lambda lift: -len(lift.stats.sessions))
    known = [(lift.exercise.name, library.find(lift.exercise.name)) for lift in ordered]
    done = {guide.slug for _, guide in known if guide}
    fine = [guide for guide in library.GUIDES if not injuries.strains(guide, sore)] if sore else library.GUIDES
    known = [(name, guide) for name, guide in known if not injuries.strains(guide, sore)]
    found: Dict[str, List[Option]] = {}
    for part in PARTS:
        if not part.group:
            continue
        yours = [Option(name, guide.thumbnail, True) for name, guide in known if guide and _trains(guide, part)]
        common = [
            Option(guide.name, guide.thumbnail, False)
            for guide in fine
            if guide.slug not in done and _trains(guide, part)
        ]
        options = yours + common
        # Calves and hips, on a leg day: one of each is ticked, and a few more of each come next.
        extras = [
            [option for option in options if set(library.find(option.name).primary) <= muscles][:MOST_ALSO]
            for muscles in part.also
        ]
        extras = [extra for extra in extras if extra]
        rest = [option for option in options if not any(option in extra for extra in extras)]
        front = part.usual - len(extras)
        first = [extra[0] for extra in extras]
        more = [option for extra in extras for option in extra[1:]]
        found[part.key] = (rest[:front] + first + more + rest[front:])[: SUGGESTED + len(more)]
    return found


def clean(names: Iterable[str], longest: int) -> Tuple[str, ...]:
    """Exercise names without blanks or repeats, in order."""
    kept: Dict[str, str] = {}
    for name in names:
        tidy = " ".join(str(name).split())
        if tidy and len(tidy) <= longest:
            kept.setdefault(name_key(tidy), tidy)
    return tuple(kept.values())[:MOST]
