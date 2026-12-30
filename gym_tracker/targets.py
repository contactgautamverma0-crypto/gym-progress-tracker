"""A suggested daily calorie and macro target, from someone's size, age, activity and goal.

Calories start from the Mifflin-St Jeor equation for the energy a body uses at
rest (Am J Clin Nutr, 1990), times the usual activity factors. The goal then
moves that up or down by a modest share. Protein stays within the 1.4 to 2.0 g
per kg a day that the International Society of Sports Nutrition gives for
people who train (2017), a quarter of the calories come from fat, and carbs
fill the rest.

It's an estimate for healthy adults. Under-18s get no target, nobody is told
to eat less than their body uses at rest, and nobody who is already underweight
gets a target for losing weight. No database and no Flask here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, Optional, Sequence, Tuple

ADULT = 18
CM_PER_INCH = 2.54
HEALTHY_BMI = 18.5  # below this is underweight for an adult (WHO)
PROTEIN_BMI = 30.0  # past this, protein goes by the weight at this BMI, as extra fat doesn't need it

# What the resting equation adds for each sex. Without one, it's halfway between.
SEXES = {"male": "Male", "female": "Female"}
SEX_TERM = {"male": 5.0, "female": -161.0, None: -78.0}

# Least calories to suggest, unless you use fewer than this in a day.
LEAST_KCAL = {"male": 1500, "female": 1200, None: 1500}

ACTIVITIES = {
    "low": ("Mostly sitting", "Little or no exercise"),
    "light": ("Lightly active", "Train 1 to 3 days a week"),
    "moderate": ("Active", "Train 3 to 5 days a week"),
    "high": ("Very active", "Train 6 or 7 days, or a job on your feet"),
}
ACTIVITY_FACTOR = {"low": 1.2, "light": 1.375, "moderate": 1.55, "high": 1.725}


@dataclass(frozen=True)
class Goal:
    name: str
    detail: str
    share: float  # how far to move from the calories you use, as a share of them
    most: int  # and the furthest to move, in kcal
    protein: float  # g per kg of bodyweight


GOALS: Dict[str, Goal] = {
    "lose": Goal("Lose weight", "Eat a little less, keep your muscle", -0.20, 500, 2.0),
    "muscle": Goal("Build muscle", "A small extra, with less fat gained", 0.10, 300, 1.8),
    "gain": Goal("Gain weight", "A bigger extra, to put on size", 0.15, 500, 1.6),
    "strength": Goal("Get stronger", "Just enough extra to lift more", 0.05, 200, 1.8),
    "maintain": Goal("Stay at my weight", "Keep fit and hold steady", 0.0, 0, 1.6),
}


WEIGHT_GOALS = ("lose", "gain", "maintain")  # only one of these at a time, as they pull in different directions


def tidy_goals(sent: Iterable[str]) -> Tuple[str, ...]:
    """The goals that exist, in our order."""
    chosen = set(sent)
    return tuple(key for key in GOALS if key in chosen)


def clash(goals: Sequence[str]) -> bool:
    return sum(key in WEIGHT_GOALS for key in goals) > 1


def combined(goals: Sequence[str]) -> Optional[Goal]:
    """One aim for everything someone is after. Lifting goals change how far their weight goal moves the calories.

    Losing fat while building muscle needs a smaller cut and more protein than only losing weight.
    """
    goals = tidy_goals(goals)
    if not goals or clash(goals):
        return None
    if len(goals) == 1:
        return GOALS[goals[0]]
    names = [GOALS[key].name for key in goals]
    names = [names[0]] + [name.lower() for name in names[1:]]
    name = f"{', '.join(names[:-1])} and {names[-1]}"
    if "lose" in goals:
        return Goal(name, "Eat a little less, with plenty of protein, and let lifting do the rest", -0.10, 300, 2.0)
    if "gain" in goals:
        return Goal(name, "A bigger extra, with enough protein to make it muscle", 0.15, 500, 1.8)
    if "maintain" in goals:
        return Goal(name, "Eat what you use, with plenty of protein", 0.0, 0, 1.8)
    return Goal(name, "A small extra, to grow and lift more", 0.10, 300, 1.8)


@dataclass(frozen=True)
class Plan:
    goal: Goal
    resting: int  # kcal a day at rest
    used: int  # kcal a day with your activity
    kcal: int
    protein: int  # g
    carbs: int
    fat: int
    underweight: bool = False  # asked to lose weight, but there's none to lose

    @property
    def change(self) -> int:
        """How many kcal a day this is over or under what you use."""
        return self.kcal - self.used

    @property
    def targets(self) -> Dict[str, Optional[int]]:
        return {"kcal": self.kcal, "protein": self.protein, "carbs": self.carbs, "fat": self.fat}


def _to_nearest(value: float, step: int) -> int:
    return int(step * round(value / step))


def suggest(
    *,
    bodyweight: Optional[float],
    height: Optional[int],  # inches
    age: Optional[int],
    sex: Optional[str],
    activity: Optional[str],
    goals: Sequence[str],
) -> Optional[Plan]:
    """A daily target, or None if something it needs is missing or they're under 18."""
    aim = combined(goals)
    if not (bodyweight and height and age and activity in ACTIVITY_FACTOR and aim) or age < ADULT:
        return None
    sex = sex if sex in SEXES else None
    centimetres = height * CM_PER_INCH
    square_metres = (centimetres / 100) ** 2

    resting = 10 * bodyweight + 6.25 * centimetres - 5 * age + SEX_TERM[sex]
    used = resting * ACTIVITY_FACTOR[activity]
    underweight = "lose" in goals and bodyweight / square_metres < HEALTHY_BMI
    change = 0.0 if underweight else max(-aim.most, min(aim.most, used * aim.share))
    least = min(used, max(resting, LEAST_KCAL[sex]))
    kcal = _to_nearest(max(used + change, least), 10)

    protein = _to_nearest(min(aim.protein * min(bodyweight, PROTEIN_BMI * square_metres), kcal * 0.35 / 4), 5)
    fat = _to_nearest(kcal * 0.25 / 9, 5)
    carbs = round((kcal - protein * 4 - fat * 9) / 4)
    return Plan(aim, _to_nearest(resting, 10), _to_nearest(used, 10), kcal, protein, carbs, fat, underweight)
