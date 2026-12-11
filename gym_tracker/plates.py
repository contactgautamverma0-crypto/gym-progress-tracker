"""Work out which plates to load on each side of a barbell.

The same greedy algorithm runs in the browser (``static/js/app.js``) so the
barbell picture can update as you type. Both versions work in whole
quarter-kilograms to avoid floating-point surprises such as 0.1 + 0.2.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Tuple

BAR_WEIGHT = 20.0
PLATE_SIZES = (25.0, 20.0, 15.0, 10.0, 5.0, 2.5, 1.25, 0.5, 0.25)
MAX_TARGET = 10_000.0  # far above any real lift; stops absurd input building huge lists

_BAR_QUARTERS = int(BAR_WEIGHT * 4)
_PLATE_QUARTERS = tuple(int(size * 4) for size in PLATE_SIZES)


@dataclass(frozen=True)
class BarLoad:
    """The plates for one side of the bar, and the total they make."""

    target: float
    per_side: Tuple[float, ...]
    loaded: Optional[float]  # None when the target is lighter than the bar

    @property
    def below_bar(self) -> bool:
        return self.loaded is None

    @property
    def exact(self) -> bool:
        return self.loaded is not None and abs(self.loaded - self.target) < 1e-9


def load_bar(target: float) -> BarLoad:
    """Return the plates per side for ``target`` kg on a 20 kg bar.

    Uses the fewest plates possible. When standard plates can't make the
    exact weight, ``loaded`` holds the nearest weight they can make.
    """
    if isinstance(target, bool) or not isinstance(target, (int, float)) or not math.isfinite(target):
        raise ValueError("target must be a number")
    if not 0 <= target <= MAX_TARGET:
        raise ValueError(f"target must be between 0 and {MAX_TARGET:,.0f} kg")

    if target < BAR_WEIGHT:
        return BarLoad(float(target), (), None)

    total_quarters = math.floor(target * 4 + 0.5)  # same rounding as JavaScript's Math.round
    remaining = (total_quarters - _BAR_QUARTERS) // 2
    plates = []
    for size in _PLATE_QUARTERS:
        count, remaining = divmod(remaining, size)
        plates.extend([size / 4] * count)

    loaded = BAR_WEIGHT + 2 * sum(plates)
    return BarLoad(float(target), tuple(plates), loaded)
