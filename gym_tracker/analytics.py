"""Strength calculations for logged sets.

Estimated one-rep max (1RM) uses the Epley formula, which is a common
approximation for comparing sets done at different weights and rep counts.
"""

import math
from dataclasses import dataclass

EPLEY_DIVISOR = 30
PLATEAU_WINDOW = 3  # number of recent sessions to look at
PLATEAU_MIN_GAIN_PCT = 1.0  # improvement needed to count as progress


@dataclass(frozen=True)
class SetRecord:
    session_date: str  # ISO date, YYYY-MM-DD
    weight: float  # kilograms
    reps: int


def estimated_1rm(weight: float, reps: int) -> float:
    """Estimate the one-rep max for a set of `weight` kg for `reps` reps."""
    if not math.isfinite(weight) or weight <= 0:
        raise ValueError("weight must be a positive number")
    if reps < 1:
        raise ValueError("reps must be at least 1")
    if reps == 1:
        return float(weight)
    return weight * (1 + reps / EPLEY_DIVISOR)


def best_per_session(sets: list[SetRecord]) -> list[tuple[str, float]]:
    """Return (date, best estimated 1RM) for each session, oldest first."""
    best: dict[str, float] = {}
    for record in sets:
        value = estimated_1rm(record.weight, record.reps)
        if value > best.get(record.session_date, 0.0):
            best[record.session_date] = value
    return sorted(best.items())


def is_plateau(
    session_bests: list[tuple[str, float]],
    window: int = PLATEAU_WINDOW,
    min_gain_pct: float = PLATEAU_MIN_GAIN_PCT,
) -> bool:
    """True if the last `window` sessions failed to beat earlier bests by `min_gain_pct`."""
    if window < 1:
        raise ValueError("window must be at least 1")
    if len(session_bests) <= window:
        return False
    values = [value for _, value in session_bests]
    prior_best = max(values[:-window])
    recent_best = max(values[-window:])
    return recent_best < prior_best * (1 + min_gain_pct / 100)
