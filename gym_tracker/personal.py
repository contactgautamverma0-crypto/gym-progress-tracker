"""What someone eats, where they live and what hurts: the answers that shape their diet plan and workouts.

Only they ever see these. No database and no Flask here.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Dict, Iterable, Mapping, Optional, Sequence, Tuple

from . import injuries

# What someone eats, and which foods that leaves out, as tags in data/diet.txt.
MEAT = ("chicken", "beef", "pork", "lamb")
SEAFOOD = ("fish", "shellfish")
DIETS: Dict[str, Tuple[str, str, Tuple[str, ...]]] = {
    "all": ("Non-veg", "Meat, fish, eggs, everything", ()),
    "veg": ("Veg", "No meat, fish or eggs", (*MEAT, *SEAFOOD, "egg")),
    "egg": ("Veg + eggs", "No meat or fish", (*MEAT, *SEAFOOD)),
    "vegan": ("Vegan", "Nothing from animals", (*MEAT, *SEAFOOD, "egg", "dairy")),
}
CUISINES = {
    "indian": "Indian",
    "western": "Western",
    "asian": "Asian",
    "mediterranean": "Mediterranean and Middle Eastern",
    "mexican": "Mexican",
}
# Where someone lives, and what's everyday food there: easy to find, and usually cheaper.
REGIONS: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "south_asia": ("India or South Asia", ("indian",)),
    "australia": ("Australia or New Zealand", ("western", "asian", "mediterranean")),
    "north_america": ("USA or Canada", ("western", "mexican")),
    "europe": ("UK or Europe", ("western", "mediterranean")),
    "middle_east": ("Middle East or North Africa", ("mediterranean", "indian")),
    "east_asia": ("East or Southeast Asia", ("asian",)),
    "latin_america": ("Mexico, Central or South America", ("mexican", "western")),
    "africa": ("Africa", ("western", "mediterranean")),
    "elsewhere": ("Somewhere else", ()),
}
LIKES = {
    "chicken": "Chicken",
    "fish": "Fish",
    "egg": "Eggs",
    "beef": "Beef",
    "lamb": "Lamb",
    "paneer": "Paneer",
    "beans": "Dal and beans",
    "tofu": "Tofu",
    "rice": "Rice",
    "roti": "Roti and naan",
    "bread": "Bread",
    "oats": "Oats",
    "pasta": "Pasta",
    "noodles": "Noodles",
    "potato": "Potatoes",
    "salad": "Salad",
    "yoghurt": "Yoghurt",
    "fruit": "Fruit",
}
AVOIDS: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "beef": ("Beef", ("beef",)),
    "pork": ("Pork", ("pork",)),
    "fish": ("Fish", ("fish",)),
    "shellfish": ("Shellfish", ("shellfish",)),
    "egg": ("Eggs", ("egg",)),
    "dairy": ("Milk and dairy", ("dairy",)),
    "nuts": ("Nuts and seeds", ("nuts",)),
    "gluten": ("Wheat and gluten", ("gluten",)),
    "soy": ("Soy", ("soy",)),
}


@dataclass(frozen=True)
class Personal:
    diet: str = ""  # a key of DIETS, or empty if they haven't said
    region: str = ""
    cuisines: Tuple[str, ...] = ()
    likes: Tuple[str, ...] = ()
    avoids: Tuple[str, ...] = ()
    injuries: Optional[Tuple[str, ...]] = None  # None if they haven't said, and empty if nothing hurts
    # What they asked for when a plan was made for them. coach.py has what each can be.
    level: str = ""
    days: int = 0
    place: str = ""
    split: str = ""
    focus: Tuple[str, ...] = ()

    @property
    def sore(self) -> Tuple[str, ...]:
        """The spots to work round."""
        return tuple(key for key in self.injuries or () if key in injuries.BY_KEY)

    @property
    def never(self) -> frozenset:
        """Food tags that can't be in anything we suggest."""
        out = set(DIETS[self.diet][2]) if self.diet in DIETS else set()
        for key in self.avoids:
            out.update(AVOIDS[key][1])
        return frozenset(out)


def _known(sent: Iterable[str], known: Mapping[str, object]) -> Tuple[str, ...]:
    chosen = set(sent)
    return tuple(key for key in known if key in chosen)


def food_answers(before: Personal, diet: str, region: str, **lists: Sequence[str]) -> Personal:
    """Their food answers, with anything that isn't a real choice dropped."""
    never = set(DIETS[diet][2]) if diet in DIETS else set()
    likes = tuple(key for key in _known(lists.get("likes", ()), LIKES) if key not in never)
    return replace(
        before,
        diet=diet if diet in DIETS else "",
        region=region if region in REGIONS else "",
        cuisines=_known(lists.get("cuisines", ()), CUISINES),
        likes=likes,
        avoids=_known(lists.get("avoids", ()), AVOIDS),
    )


def injury_answers(before: Personal, sent: Sequence[str]) -> Personal:
    return replace(before, injuries=_known(sent, injuries.NAMES))
