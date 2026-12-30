"""Warm-ups for any workout: a few minutes to get warm, moves for what you're about to train, then lighter sets.

Moves that load a sore spot are left out. No database and no Flask here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Tuple

from . import exercise_library as library
from . import injuries

MOST = 5
BAR = 20.0  # kg


@dataclass(frozen=True)
class Move:
    name: str
    amount: str
    how: str
    slug: str = ""  # its exercise in the library, for the picture and the steps
    sore: Tuple[str, ...] = ()  # spots it isn't for, when it isn't in the library

    @property
    def guide(self) -> Optional[library.Guide]:
        return library.BY_SLUG.get(self.slug)

    def strains(self, sore: Iterable[str]) -> bool:
        sore = tuple(sore)
        return bool(set(self.sore) & set(sore) or injuries.strains(self.guide, sore))


MOVES = {
    "arms": Move("Arm circles", "10 each way", "Start small and make them bigger.", sore=("shoulder",)),
    "rolls": Move("Shoulder rolls", "10 each way", "Up, back and down, slowly.", sore=("neck",)),
    "open": Move(
        "Open books",
        "6 each side",
        "Lie on your side with your knees bent. Open your top arm across to the floor behind you, eyes on your hand.",
        sore=("shoulder", "hip"),
    ),
    "wall": Move("Wall push-ups", "10", "Hands on a wall, body straight.", slug="wall-push-up"),
    "pushup": Move("Easy push-ups", "8", "On your knees is fine. Stop well before it's hard.", slug="knee-push-up"),
    "squeeze": Move("Shoulder blade squeezes", "10", "Pull them back and down, and hold for a second."),
    "traise": Move("Prone T raises", "10", "Face down, no weight, thumbs up.", slug="prone-t-raise"),
    "birddog": Move("Bird dogs", "6 each side", "Slowly, keeping your hips level.", slug="bird-dog"),
    "deadbug": Move("Dead bugs", "6 each side", "Keep your lower back on the floor.", slug="dead-bug"),
    "plank": Move("Short plank", "20 seconds", "Squeeze your glutes and breathe.", slug="plank"),
    "bridge": Move("Glute bridges", "10", "Squeeze at the top for a second.", slug="glute-bridge"),
    "squat": Move("Bodyweight squats", "10", "Go a little deeper each time.", slug="bodyweight-squat"),
    "lunge": Move("Reverse lunges", "5 each leg", "Small steps are fine.", slug="bodyweight-reverse-lunge"),
    "swings": Move(
        "Leg swings", "10 each leg", "Hold something. Forward and back, loose.", sore=("hip", "ankle", "lower_back")
    ),
    "hinge": Move(
        "Hip hinges", "10", "Hands on hips, push them back with a flat back, then stand.", sore=("lower_back", "hip")
    ),
    "ankles": Move("Ankle circles", "10 each way", "Sitting or holding something.", sore=("ankle",)),
    "wrists": Move("Wrist circles", "10 each way", "Loose fists.", sore=("wrist",)),
    "elbows": Move("Slow arm bends", "10", "No weight. Straighten them all the way.", sore=("elbow",)),
    "march": Move("Marching on the spot", "30 seconds", "Lift your knees and swing your arms.", sore=("hip", "ankle")),
    "sidesteps": Move("Side steps", "10 each way", "Stay a little low.", sore=("knee", "hip", "ankle")),
}
FOR_PART = {
    "chest": "arms wall pushup squeeze wrists open",
    "back": "arms squeeze birddog traise hinge open",
    "shoulders": "arms rolls traise wall squeeze open",
    "biceps": "elbows wrists arms squeeze",
    "triceps": "elbows wrists arms wall",
    "forearms": "wrists elbows arms squeeze",
    "legs": "swings squat bridge lunge ankles hinge",
    "abs": "deadbug birddog plank bridge",
    "full": "arms squat hinge bridge wall birddog lunge",
    "cardio": "march swings ankles sidesteps bridge",
}


@dataclass(frozen=True)
class Warmup:
    easy: str  # what to get warm with
    moves: Tuple[Move, ...]
    minutes: int


def easy_cardio(sore: Sequence[str]) -> str:
    for kind, words in (
        ("walk", "Walk fast, or go easy on a bike or treadmill"),
        ("bike", "Go easy on an exercise bike"),
    ):
        if not injuries.cardio_strains(kind, sore):
            return words
    return "Move gently in any way that doesn't hurt"


def warmup(parts: Sequence[str], sore: Sequence[str] = ()) -> Warmup:
    """What to do before training these parts of the body, a move for each in turn."""
    lists = [FOR_PART[part].split() for part in parts if part in FOR_PART] or [FOR_PART["full"].split()]
    if len(lists) > 1 and "cardio" in parts:  # the lifting comes first, so its moves do
        lists = [FOR_PART[part].split() for part in parts if part in FOR_PART and part != "cardio"]
    chosen: List[str] = []
    for turn in range(max(map(len, lists))):
        for each in lists:
            if turn < len(each) and each[turn] not in chosen and not MOVES[each[turn]].strains(sore):
                chosen.append(each[turn])
    moves = tuple(MOVES[key] for key in chosen[:MOST])
    return Warmup(easy_cardio(sore), moves, 5 + max(1, round(len(moves) * 0.7)))


@dataclass(frozen=True)
class LightSet:
    weight: float
    reps: int


def lighter_sets(weight: Optional[float], equipment: str) -> List[LightSet]:
    """Sets on the way up to the first heavy one: about half, then three quarters, and one more if it's very heavy."""
    if not weight or weight < (30 if equipment == "barbell" else 12):
        return []
    steps = [(0.5, 8), (0.75, 4)] + ([(0.9, 1)] if weight >= 100 else [])
    out: List[LightSet] = []
    for share, reps in steps:
        kg = round(weight * share / 2.5) * 2.5
        if equipment == "barbell":
            kg = max(kg, BAR)
        if 0 < kg < weight and (not out or kg > out[-1].weight):
            out.append(LightSet(kg, reps))
    return out
