"""Rounding as MATLAB does it, for the console and the blocks."""

from __future__ import annotations

import numpy as np


def round_half_away(x) -> np.ndarray:
    """The nearest whole numbers; exactly half way goes away from zero
    (NumPy's ``round`` goes to the even one)."""
    x = np.asarray(x, float)
    whole = np.trunc(x)
    # Not floor(x + 0.5): that sum is itself rounded, past 2^52 to a neighbour.
    with np.errstate(invalid="ignore"):
        return whole + np.where(np.abs(x - whole) >= 0.5, np.sign(x), 0.0)
