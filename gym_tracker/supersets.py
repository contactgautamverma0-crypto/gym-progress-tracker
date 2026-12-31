"""Supersets: two exercises back to back, then a rest.

Suggested ones pair opposite muscles, like biceps and triceps, so one rests while the other works. A 2025 review
(Zhang and others, Sports Medicine 55:953) found supersets save time and build as much strength and muscle, while
pairing two exercises for the same muscles cuts what you can lift. Heavy barbell lifts are left on their own.
No database and no Flask here.
"""

from __future__ import annotations

import re
from typing import Iterable, List, Optional, Sequence, Tuple

from . import exercise_library as library
from .forms import name_key

Pair = Tuple[str, str]
MOST = 2  # suggested for one day
OPPOSITE = {"biceps": "triceps", "quads": "hams", "chest": "back"}  # the ones best suited to it first
OPPOSITE.update({other: side for side, other in list(OPPOSITE.items())})
_SIDES = (
    ("biceps", {"biceps", "brachialis"}, {"forearms"}),
    ("triceps", {"triceps"}, set()),
    ("quads", {"quads"}, set()),
    ("hams", {"hamstrings"}, set()),
    ("chest", {"chest"}, {"front_delts"}),
    ("back", {"lats", "upper_back"}, {"rear_delts"}),
)
_ALONE = re.compile(r"one-arm|single-|nordic|deadlift|muscle-up|weighted")  # one side at a time takes twice as long


def side(name: str) -> str:
    """Which of the opposite muscles an exercise is for, or nothing if it's better done on its own."""
    guide = library.find(name)
    if guide is None or guide.equipment in ("barbell", "kettlebell") or _ALONE.search(guide.slug):
        return ""
    trains = set(guide.primary)
    return next((key for key, main, also in _SIDES if trains & main and trains <= main | also), "")


def suggest(names: Sequence[str], taken: Iterable[str] = (), most: int = MOST) -> List[Pair]:
    """Pairs worth doing together, out of a day's exercises."""
    busy = {name_key(name) for name in taken}
    free = [(name, side(name)) for name in names if name_key(name) not in busy]
    found: List[Pair] = []
    for want in ("biceps", "quads", "chest"):
        first = [name for name, at in free if at == want]
        second = [name for name, at in free if at == OPPOSITE[want]]
        found += [(a, b) if names.index(a) < names.index(b) else (b, a) for a, b in zip(first, second)]
    return found[:most]


def tidy(names: Sequence[str], pairs: Iterable[Sequence[str]]) -> Tuple[Tuple[str, ...], Tuple[Pair, ...]]:
    """Exercises with each pair next to each other, and only the pairs that still make sense."""
    known = {name_key(name): name for name in names}
    partner, kept = {}, []
    for pair in pairs:
        keys = [name_key(str(name)) for name in pair]
        if len(set(keys)) == 2 == len(keys) and all(key in known and key not in partner for key in keys):
            partner.update({keys[0]: keys[1], keys[1]: keys[0]})
    order: List[str] = []
    for key in known:
        if key in order:
            continue
        order.append(key)
        if key in partner:
            order.append(partner[key])
            kept.append((known[key], known[partner[key]]))
    return tuple(known[key] for key in order), tuple(kept)


def partner_of(name: str, pairs: Iterable[Pair]) -> Optional[str]:
    key = name_key(name)
    return next((b if name_key(a) == key else a for a, b in pairs if key in (name_key(a), name_key(b))), None)
