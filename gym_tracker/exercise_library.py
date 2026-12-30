"""The exercise library: common gym exercises, how to do them, and what they train.

Each guide has a short description, three steps, a tip, the muscles it
works, and pictures of a model at the start and finish of the movement.
Guides are matched to logged exercises by name, so "Bench press",
"Barbell bench press" and "Flat bench" all find the same guide.

The guides themselves are in data/exercises.txt. The text there is the app's
own. The pictures in static/exercises are from the free tier of RepDB
(repdb.co), used with the credit link its license asks for. The ones RepDB
doesn't have are from Open Exercise Illustrations, which is public domain.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


def name_key(name: str) -> str:
    """How names are matched: case, spaces, hyphens and punctuation don't matter."""
    return " ".join(re.findall(r"[a-z0-9]+", (name or "").lower()))


GROUPS = (
    ("chest", "Chest"),
    ("back", "Back"),
    ("shoulders", "Shoulders"),
    ("arms", "Arms"),
    ("legs", "Legs"),
    ("core", "Core"),
    ("full", "Full body"),
)
GROUP_NAMES = dict(GROUPS)

EQUIPMENT = (
    ("barbell", "Barbell"),
    ("dumbbell", "Dumbbells"),
    ("cable", "Cable"),
    ("machine", "Machine"),
    ("bodyweight", "Bodyweight"),
    ("kettlebell", "Kettlebell"),
    ("band", "Bands"),
    ("gear", "Other gear"),
)
EQUIPMENT_NAMES = dict(EQUIPMENT)
EQUIPMENT_ICONS = {
    "barbell": "barbell",
    "dumbbell": "dumbbells",
    "cable": "cable",
    "machine": "machine",
    "bodyweight": "person-standing",
    "kettlebell": "kettlebell",
    "band": "band",
    "gear": "ball",
}
LOG_EQUIPMENT = {"barbell": "barbell", "dumbbell": "dumbbell"}  # everything else logs as "other"

MUSCLES = (
    ("chest", "Chest"),
    ("front_delts", "Front shoulders"),
    ("side_delts", "Side shoulders"),
    ("rear_delts", "Rear shoulders"),
    ("traps", "Traps"),
    ("lats", "Lats"),
    ("upper_back", "Upper back"),
    ("lower_back", "Lower back"),
    ("biceps", "Biceps"),
    ("brachialis", "Brachialis"),
    ("triceps", "Triceps"),
    ("forearms", "Forearms"),
    ("abs", "Abs"),
    ("obliques", "Obliques"),
    ("deep_core", "Deep core"),
    ("hip_flexors", "Hip flexors"),
    ("glutes", "Glutes"),
    ("side_glutes", "Side glutes"),
    ("quads", "Quads"),
    ("hamstrings", "Hamstrings"),
    ("adductors", "Inner thighs"),
    ("calves", "Calves"),
    ("soleus", "Soleus"),
)
MUSCLE_NAMES = dict(MUSCLES)

# The areas you pick from on the body map, front then back. Each is a shape in static/body.svg.
AREAS = (
    ("chest", "Chest"),
    ("shoulders", "Shoulders"),
    ("biceps", "Biceps"),
    ("forearms", "Forearms"),
    ("abs", "Abs"),
    ("obliques", "Obliques"),
    ("quads", "Quads"),
    ("adductors", "Inner thighs"),
    ("traps", "Traps"),
    ("back", "Back"),
    ("triceps", "Triceps"),
    ("lower_back", "Lower back"),
    ("glutes", "Glutes"),
    ("hamstrings", "Hamstrings"),
    ("calves", "Calves"),
)
AREA_NAMES = dict(AREAS)
# Which areas you can see from each side.
BODY_SIDES = {
    "front": frozenset(AREA_NAMES) - {"back", "lower_back", "glutes", "hamstrings"},
    "back": frozenset(AREA_NAMES) - {"chest", "biceps", "abs", "obliques", "quads"},
}
# The muscle buttons in the finder, most-wanted first: the area, the side it's drawn from, and the part of
# body.svg to zoom in on.
PICKER_AREAS = (
    ("chest", "front", "190 250 350 270"),
    ("back", "back", "160 250 410 316"),
    ("shoulders", "front", "150 222 430 332"),
    ("biceps", "front", "392 342 230 177"),
    ("triceps", "back", "400 366 230 177"),
    ("abs", "front", "200 405 330 254"),
    ("quads", "front", "190 660 350 270"),
    ("hamstrings", "back", "190 730 350 270"),
    ("glutes", "back", "190 580 350 270"),
    ("calves", "back", "180 960 370 285"),
    ("traps", "back", "180 225 370 285"),
    ("forearms", "front", "62 512 230 177"),
    ("obliques", "front", "200 405 330 254"),
    ("lower_back", "back", "190 470 350 270"),
    ("adductors", "front", "190 660 350 270"),
)
MUSCLE_AREAS = {
    "chest": "chest",
    "front_delts": "shoulders",
    "side_delts": "shoulders",
    "rear_delts": "shoulders",
    "traps": "traps",
    "lats": "back",
    "upper_back": "back",
    "lower_back": "lower_back",
    "biceps": "biceps",
    "brachialis": "biceps",
    "triceps": "triceps",
    "forearms": "forearms",
    "abs": "abs",
    "obliques": "obliques",
    "deep_core": "abs",
    "hip_flexors": "abs",
    "glutes": "glutes",
    "side_glutes": "glutes",
    "quads": "quads",
    "hamstrings": "hamstrings",
    "adductors": "adductors",
    "calves": "calves",
    "soleus": "calves",
}

# The body part each area's own exercises are listed under. The rest are legs.
AREA_HOMES = {
    "chest": "chest",
    "shoulders": "shoulders",
    "biceps": "arms",
    "triceps": "arms",
    "forearms": "arms",
    "abs": "core",
    "obliques": "core",
    "traps": "back",
    "back": "back",
    "lower_back": "back",
}

# What people type for each area and kind of equipment, besides its name.
AREA_WORDS = {
    "chest": "pecs pectorals",
    "shoulders": "delts deltoids",
    "biceps": "bis guns arms",
    "forearms": "grip arms",
    "abs": "core stomach six pack",
    "obliques": "core sides",
    "quads": "quadriceps thighs legs",
    "adductors": "adductors groin legs",
    "traps": "trapezius",
    "back": "",
    "triceps": "tris arms",
    "lower_back": "erectors spine",
    "glutes": "butt bum booty hips legs",
    "hamstrings": "hams legs",
    "calves": "calf legs",
}
EQUIPMENT_WORDS = {
    "barbell": "bb bar",
    "dumbbell": "db dbs",
    "cable": "pulley cables",
    "machine": "machines",
    "bodyweight": "calisthenics home none",
    "kettlebell": "kb",
    "band": "banded resistance loop",
    "gear": "trx suspension straps rings ball rope sled plate sandbag wheel",
}
# Words that don't narrow a search, like the "for" in "exercises for chest".
SKIP_WORDS = frozenset(
    (
        "a", "an", "and", "at", "best", "day", "do", "exercise", "exercises", "for", "good", "gym", "how", "in", "my",
        "of", "on", "or", "some", "the", "to", "train", "training", "using", "with", "workout", "workouts",
    )
)  # fmt: skip

CREDIT_URL = "https://repdb.co"


@dataclass(frozen=True)
class Guide:
    slug: str
    name: str
    group: str
    equipment: str
    primary: Tuple[str, ...]
    secondary: Tuple[str, ...]
    summary: str
    steps: Tuple[str, str, str]
    tip: str
    aliases: Tuple[str, ...] = ()
    pictures: Tuple[str, ...] = ("start", "peak")  # files are static/exercises/<slug>-<picture>.webp
    logged_as: str = ""  # what it logs as, if not its own equipment
    open_pictures: bool = False  # from Open Exercise Illustrations, not RepDB

    @property
    def log_equipment(self) -> str:
        return self.logged_as or LOG_EQUIPMENT.get(self.equipment, "other")

    @property
    def equipment_name(self) -> str:
        return EQUIPMENT_NAMES[self.equipment]

    @property
    def group_name(self) -> str:
        return GROUP_NAMES[self.group]

    @property
    def muscles(self) -> Tuple[str, ...]:
        return self.primary + self.secondary

    @cached_property
    def areas(self) -> Tuple[str, ...]:
        """The body-map areas this mainly trains."""
        return _areas(self.primary)

    @cached_property
    def helped_areas(self) -> Tuple[str, ...]:
        """The areas that only help."""
        return tuple(area for area in _areas(self.secondary) if area not in self.areas)

    @property
    def names(self) -> Tuple[str, ...]:
        return (self.name,) + self.aliases

    @cached_property
    def fits(self) -> Dict[str, int]:
        """Every muscle and body-map area this counts for in the finder, and where it goes in the list for it."""
        places = {key: rank(self, key) for key in dict.fromkeys((*MUSCLE_NAMES, *AREA_NAMES))}
        return {key: place for key, place in places.items() if place is not None}

    @cached_property
    def tags(self) -> Tuple[str, ...]:
        """Words a search can use besides the name: what it's for and done with, then what else it trains."""
        first = [self.group_name, self.equipment_name, self.equipment, EQUIPMENT_WORDS[self.equipment]]
        then: List[str] = []
        for muscle in self.primary:
            (then if self.fits[muscle] else first).append(MUSCLE_NAMES[muscle])
        for area, name in AREAS:
            if area in self.fits:
                (then if self.fits[area] else first).extend((name, AREA_WORDS[area]))
        words = dict.fromkeys(name_key(" ".join(first)).split())
        more = dict.fromkeys(word for word in name_key(" ".join(then)).split() if word not in words)
        return " ".join(words), " ".join(more)

    def picture(self, which: str) -> str:
        return f"exercises/{self.slug}-{which}.webp"

    @property
    def thumbnail(self) -> str:
        """The small picture for lists: the finish position, which shows the move best."""
        return f"exercises/small/{self.slug}.webp"


def _areas(muscles: Sequence[str]) -> Tuple[str, ...]:
    return tuple(dict.fromkeys(MUSCLE_AREAS[muscle] for muscle in muscles))


def read_blocks(text: str) -> List[Dict[str, str]]:
    """The blocks of data/exercises.txt, each as its parts by name. The top of that file explains them."""
    blocks = []
    for chunk in re.split(r"\n\s*\n", text):
        lines = [line for line in chunk.splitlines() if line.strip() and not line.startswith("#")]
        if not lines:
            continue
        slug, name, group, equipment = (part.strip() for part in lines[0].split("|"))
        block = {"slug": slug, "name": name, "group": group, "equipment": equipment}
        for line in lines[1:]:
            key, _, value = line.partition(":")
            block[key.strip()] = value.strip()
        blocks.append(block)
    return blocks


def _listed(text: str, mark: str) -> Tuple[str, ...]:
    return tuple(part.strip() for part in text.split(mark) if part.strip())


def _guide(block: Dict[str, str]) -> Guide:
    return Guide(
        slug=block["slug"],
        name=block["name"],
        group=block["group"],
        equipment=block["equipment"],
        primary=_listed(block["main"], ","),
        secondary=_listed(block.get("helps", ""), ","),
        summary=block["about"],
        steps=(block["1"], block["2"], block["3"]),
        tip=block["tip"],
        aliases=_listed(block.get("also", ""), ";"),
        pictures=("main",) if "picture" in block else ("start", "peak"),
        logged_as=block.get("log", ""),
        open_pictures="open" in block,
    )


GUIDES_FILE = Path(__file__).resolve().parent / "data" / "exercises.txt"
GUIDES: Tuple[Guide, ...] = tuple(_guide(block) for block in read_blocks(GUIDES_FILE.read_text(encoding="utf-8")))

# Which muscles, and areas of the body map, are the main one for some exercise.
_MAIN_MUSCLES = frozenset(muscle for guide in GUIDES for muscle in guide.primary)
_MAIN_AREAS = frozenset(area for guide in GUIDES for area in guide.areas)

BY_SLUG: Dict[str, Guide] = {guide.slug: guide for guide in GUIDES}
_BY_NAME: Dict[str, Guide] = {}
for _guide in GUIDES:
    for _name in _guide.names:
        _BY_NAME.setdefault(name_key(_name), _guide)


def find(name: str) -> Optional[Guide]:
    """The guide for an exercise name, if there is one."""
    return _BY_NAME.get(name_key(name))


def rank(guide: Guide, muscle: str) -> Optional[int]:
    """Where an exercise goes in the list for a muscle, or an area of the body map: 0 for the ones that are for it.

    Chin-ups train your biceps too, but curls come first. It's None if the exercise doesn't count at all:
    muscles that only help, like your abs keeping you straight in a push-up, don't make it an exercise for
    them, unless no exercise has that muscle as a main one.
    """
    if muscle in AREA_NAMES:
        area, trained = muscle, guide.areas if muscle in _MAIN_AREAS else guide.helped_areas
    else:
        area, trained = MUSCLE_AREAS[muscle], guide.primary if muscle in _MAIN_MUSCLES else guide.muscles
    if muscle not in trained:
        return None
    return trained.index(muscle) * 2 + (guide.group != AREA_HOMES.get(area, "legs"))


def filtered(group: str = "", muscle: str = "", equipment: Sequence[str] = (), query: str = "") -> List[Guide]:
    """Guides matching every filter given: the best match for a search first, then the most about the muscle."""
    kinds = (equipment,) if isinstance(equipment, str) else tuple(equipment)
    kinds = tuple(kind for kind in kinds if kind)
    searching = bool(search_words(query))
    found = []
    for guide in GUIDES:
        if group and guide.group != group:
            continue
        if muscle and muscle not in guide.fits:
            continue
        if kinds and guide.equipment not in kinds:
            continue
        score = match_score(guide, query) if searching else 1
        if score:
            found.append((-score, guide.fits.get(muscle, 0), guide))
    return [guide for _, _, guide in sorted(found, key=lambda item: item[:2])]


# ---------- Search ----------
#
# static/js/exercise-search.js does the same thing as you type. tests/test_search.py
# checks that the two agree.


def search_words(query: str) -> List[str]:
    """The words of a search that matter. If none do, they all count."""
    words = name_key(query).split()
    return [word for word in words if word not in SKIP_WORDS] or words


def _typo(word: str, other: str) -> bool:
    """Whether two words are the same but for a slip: one letter wrong, missing, extra or swapped.

    Long words are allowed two. Short ones have to be right, or everything would match.
    """
    allowed = 0 if len(word) < 4 else 1 if len(word) < 8 else 2
    if not allowed or abs(len(word) - len(other)) > allowed:
        return False
    previous2: List[int] = []
    previous = list(range(len(other) + 1))
    for i, letter in enumerate(word, 1):
        current = [i]
        for j, against in enumerate(other, 1):
            cost = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (letter != against))
            if i > 1 and j > 1 and letter == other[j - 2] and word[i - 2] == against:
                cost = min(cost, previous2[j - 2] + 1)
            current.append(cost)
        previous2, previous = previous, current
    return previous[-1] <= allowed


def _word_score(
    word: str, name: Sequence[str], aliases: Sequence[str], tags: Sequence[str], more: Sequence[str]
) -> int:
    if word in name:
        return 10
    if any(other.startswith(word) for other in name):
        return 8
    if word in tags:
        return 7
    if word in aliases:
        return 6
    if word in more or (len(word) >= 3 and any(other.startswith(word) for other in tags)):
        return 5
    if any(other.startswith(word) for other in aliases):
        return 4
    if len(word) >= 3 and any(other.startswith(word) for other in more):
        return 4
    if len(word) >= 3 and any(word in other for other in [*name, *aliases]):
        return 3
    if any(_typo(word, other) for other in [*name, *aliases]):
        return 2
    return 1 if any(_typo(word, other) for other in [*tags, *more]) else 0


def match_score(guide: Guide, query: str) -> int:
    """How well a guide fits a search, or 0 if any of its words don't fit at all."""
    words = search_words(query)
    names = [name_key(each) for each in guide.names]
    aliases = " ".join(names[1:]).split()
    tags, more = (words_.split() for words_ in guide.tags)
    scores = [_word_score(word, names[0].split(), aliases, tags, more) for word in words]
    if not scores or not all(scores):
        return 0
    typed = name_key(query)
    bonus = 20 if typed in names else 10 if any(each.startswith(typed) for each in names) else 0
    return sum(scores) * 10 // len(scores) + bonus


def related(guide: Guide, count: int = 4) -> List[Guide]:
    """What to do instead: the exercises that train the most of the same muscles, the most common first."""

    def shares(each: Guide) -> Dict[str, int]:
        return {**dict.fromkeys(each.secondary, 1), **dict.fromkeys(each.primary, 3)}  # main muscles matter more

    mine = shares(guide)

    def likeness(other: Guide) -> Tuple[float, bool]:
        theirs = shares(other)
        both = [(mine.get(muscle, 0), theirs.get(muscle, 0)) for muscle in {*mine, *theirs}]
        return sum(map(min, both)) / sum(map(max, both)), other.group == guide.group

    return sorted((other for other in GUIDES if other is not guide), key=likeness, reverse=True)[:count]
