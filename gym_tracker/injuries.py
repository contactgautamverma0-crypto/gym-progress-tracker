"""Sore spots and old injuries: which exercises to leave out of what we suggest.

It errs on the side of leaving out. For each spot, whole kinds of exercise that load it go, apart from the
ones listed as usually easier on it. This is a way to train round something, not treatment: every page that
uses it says to stop if it hurts and to see a doctor or physio. No database and no Flask here.
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

from . import exercise_library as library

ADVICE = (
    "This is general guidance, not medical advice. If something hurts, stop doing it. "
    "See a doctor or physio before training an injury, and do what they say over anything here."
)
SEE_SOMEONE = (
    "Get it checked before you train if it's new, swollen, numb or tingling, gets worse, "
    "or you can't move it or put weight on it."
)


def _words(text: str) -> FrozenSet[str]:
    return frozenset(text.split())


@dataclass(frozen=True)
class Spot:
    key: str
    name: str
    muscles: FrozenSet[str]  # exercises that mainly train any of these are left out
    helpers: FrozenSet[str]  # and ones where any of these even helps
    pattern: str  # and ones with this in their slug
    fine: FrozenSet[str]  # apart from these
    cardio: FrozenSet[str]  # cardio.KINDS to leave out


JUMPS = r"jump|burpee|squat-thrust|box-jump|skater|clap-|tuck|wall-ball|slam"
OLYMPIC = r"clean|snatch|jerk|thruster|get-up"
OVERHEAD = (
    r"overhead|shoulder-press|push-press|arnold|kettlebell-press|landmine-press|handstand|pike-push|halo|windmill|"
    r"snatch|jerk|thruster|get-up|clean-and|curl-and-press|military|wall-ball|battle-rope|y-raise|y-fly"
)
HANGING = r"pull-up|chin-up|muscle-up|hang$|dead-hang|hanging|toes-to-bar|rope-climb|front-lever|captains"
ON_HANDS = (
    r"push-up|plank|bear|crawl|inchworm|mountain|handstand|rollout|pike|l-sit|"
    r"v-sit|bench-dip|burpee|squat-thrust|walkout|knee-tuck|renegade|donkey-kick|fire-hydrant|bird-dog|table-row"
)
SIDE_ON_ELBOW = _words("plank side-plank side-plank-hip-dip side-plank-leg-lift copenhagen-plank")

SPOTS: Tuple[Spot, ...] = (
    Spot(
        "neck",
        "Neck",
        _words("traps"),
        frozenset(),
        rf"{OVERHEAD}|{OLYMPIC}|shrug|upright-row|crunch|sit-up|v-up|back-squat|pause-squat|box-squat|good-morning|barbell-lunge|barbell-step|swing|battle|{JUMPS}|carry|farmers|hollow|dragon|windshield|deadlift|rack-pull|front-squat|zercher|overhead-squat|muscle-up|dumbbell-shoulder-press|toe-touch",
        _words("single-leg-box-squat"),
        _words("run jog rope rower"),
    ),
    Spot(
        "shoulder",
        "Shoulder",
        _words("chest front_delts side_delts"),
        frozenset(),
        rf"{OVERHEAD}|{HANGING}|{OLYMPIC}|{ON_HANDS}|dip|pullover|upright-row|pulldown|swing|back-squat|pause-squat|box-squat|good-morning|barbell-lunge|barbell-step|low-to-high|high-pull|side-plank|copenhagen|woodchopper|skull|slam|throw|incline-dumbbell-curl|incline-hammer|close-grip-bench|behind-the-back|trx-triceps|farmers|carry",
        _words(
            "floor-press dumbbell-floor-press kettlebell-floor-press close-grip-dumbbell-press machine-chest-press "
            "dumbbell-squeeze-press wall-push-up band-external-rotation "
            "single-leg-box-squat dumbbell-floor-press close-grip-lat-pulldown"
        ),
        _words("rope rower"),
    ),
    Spot(
        "elbow",
        "Elbow",
        _words("biceps triceps brachialis forearms"),
        frozenset(),
        rf"{HANGING}|{OLYMPIC}|dip|push-up|close-grip|upright-row|carry|farmers|battle|swing|handstand|plank-up-down|overhead-press|shoulder-press|push-press|bench-press|floor-press|kettlebell-press|kettlebell-row|renegade|sandbag|halo|spoto|wheel|sled",
        _words("smith-machine-bench-press machine-shoulder-press wall-push-up"),
        _words("rope rower"),
    ),
    Spot(
        "wrist",
        "Wrist or hand",
        _words("forearms"),
        frozenset(),
        rf"{ON_HANDS}|{HANGING}|{OLYMPIC}|front-squat|barbell-curl|reverse-curl|zottman|dip|carry|farmers|battle|swing|kettlebell-press|halo|windmill|wrist|bottoms-up|barbell-front|zercher|overhead-squat|bench-press|floor-press|deadlift|barbell-row|pendlay|shrug|slam|throw|high-pull|skull|triceps-kickback|reverse-plank|overhead-press$|push-press|upright-row|spoto|good-morning|barbell-lunge|barbell-step|landmine|t-bar|meadows|kettlebell-curl|curl-and-press|sled|wall-ball",
        SIDE_ON_ELBOW | _words(" smith-machine-bench-press machine-shoulder-press smith-machine-front-squat plank"),
        _words("rope rower cycle"),
    ),
    Spot(
        "upper_back",
        "Upper back",
        _words("upper_back traps rear_delts"),
        _words("traps"),
        rf"{OLYMPIC}|{HANGING}|deadlift|rack-pull|back-squat|pause-squat|box-squat|front-squat|overhead-squat|zercher|good-morning|barbell-lunge|barbell-step|swing|carry|farmers|row$|slam|throw|battle|twist|woodchopper|landmine-rotation|superman|snow-angel|reverse-plank",
        _words("single-leg-box-squat"),
        _words("rower rope"),
    ),
    Spot(
        "lower_back",
        "Lower back",
        _words("lower_back"),
        _words("lower_back"),
        rf"{OLYMPIC}|{JUMPS}|deadlift|rack-pull|good-morning|swing|squat$|barbell-lunge|barbell-step|barbell-reverse-lunge|crunch|sit-up|v-up|leg-raise|toes-to-bar|flutter|twist|woodchopper|landmine|side-bend|windmill|windshield|rollout|dragon|l-sit|v-sit|hollow|carry|farmers|hyperextension|back-extension|superman|glute-ham|sled|sandbag|battle|throw|pull-through|high-pull|overhead-press$|push-press|reverse-plank|walkout|pike|knee-tuck|barbell-front-raise|meadows|upright-row|barbell-shrug|sissy|renegade|halo|handstand|lever|kettlebell-press|nordic|muscle-up|rope-climb|inchworm|bear-crawl|curl-and-press|barbell-curl",
        _words(
            "side-lying-leg-raise bodyweight-squat bird-dog wall-sit stability-ball-wall-squat  belt-squat heel-tap"
        ),
        _words("run jog rope rower stairs"),
    ),
    Spot(
        "hip",
        "Hip or groin",
        _words("adductors hip_flexors"),
        _words("hip_flexors"),
        rf"{JUMPS}|{OLYMPIC}|squat|lunge|deadlift|step-up|step-down|leg-press|swing|pull-through|good-morning|copenhagen|crawl|mountain|leg-raise|kickback$|donkey|fire-hydrant|side-walk|hip-abduction|hip-thrust|march|frog|sled|knee-tuck|walkout|curtsy|flutter|v-up|sit-up|hyperextension|glute-ham|carry|farmers|windmill|inchworm|nordic",
        _words(
            "standing-calf-raise triceps-kickback cable-triceps-kickback one-arm-kettlebell-triceps-kickback "
            "leg-press-calf-raise hack-squat-calf-raise "
        ),
        _words("run jog rope stairs incline-walk rower"),
    ),
    Spot(
        "knee",
        "Knee",
        _words("quads"),
        frozenset(),
        rf"{JUMPS}|{OLYMPIC}|squat|lunge|step-up|step-down|leg-press$|nordic|glute-ham|crawl|mountain|donkey-kick|fire-hydrant|bird-dog|knee-push-up|rollout|sled|leg-curl|lying-curl|walkout|calf-raise-machine|farmers|carry|copenhagen",
        _words("leg-press-calf-raise hack-squat-calf-raise seated-leg-curl lying-leg-curl standing-leg-curl "),
        _words("run jog rope stairs rower incline-walk"),
    ),
    Spot(
        "ankle",
        "Ankle or foot",
        _words("calves soleus"),
        frozenset(),
        rf"{JUMPS}|{OLYMPIC}|squat|lunge|step-up|step-down|single-leg-romanian|b-stance|carry|farmers|crawl|mountain|side-walk|sled|swing|inchworm|calf|push-press|stair|overhead-press$|walkout",
        _words(""),
        _words("run jog rope stairs incline-walk walk treadmill elliptical"),
    ),
)
BY_KEY: Dict[str, Spot] = {spot.key: spot for spot in SPOTS}
OTHER = "other"  # somewhere that isn't listed: nothing is left out, and we say so
NAMES: Dict[str, str] = {**{spot.key: spot.name for spot in SPOTS}, OTHER: "Somewhere else"}


def _loads(spot: Spot, guide: library.Guide) -> bool:
    if guide.slug in spot.fine:
        return False
    return bool(
        spot.muscles & set(guide.primary) or spot.helpers & set(guide.secondary) or re.search(spot.pattern, guide.slug)
    )


@functools.cache
def _left_out(key: str) -> FrozenSet[str]:
    spot = BY_KEY.get(key)
    return frozenset(guide.slug for guide in library.GUIDES if spot and _loads(spot, guide))


def strains(guide: Optional[library.Guide], sore: Iterable[str]) -> List[str]:
    """Which of someone's sore spots an exercise loads, as keys."""
    return [key for key in sore if guide is not None and guide.slug in _left_out(key)]


def cardio_strains(kind: str, sore: Iterable[str]) -> List[str]:
    return [key for key in sore if key in BY_KEY and kind in BY_KEY[key].cardio]


def named(keys: Sequence[str]) -> str:
    """Like "knee and lower back"."""
    names = [NAMES[key].lower() for key in NAMES if key in keys and key != OTHER]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} and {names[-1]}" if names else ""


def instead(guide: library.Guide, sore: Sequence[str], taken: Iterable[str] = ()) -> Optional[library.Guide]:
    """The nearest exercise that's easier on them: same main muscles, then as much the same gear as possible."""
    avoid, wanted = set(taken) | {guide.slug}, set(guide.primary)
    found = [
        other
        for other in library.GUIDES
        if other.slug not in avoid and wanted & set(other.primary) and not strains(other, sore)
    ]
    return max(
        found,
        key=lambda other: (len(wanted & set(other.primary)), other.equipment == guide.equipment),
        default=None,
    )
