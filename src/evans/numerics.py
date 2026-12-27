"""Small calculations the console, the analysis and the blocks share."""

from __future__ import annotations

import control as ctl
import numpy as np


def round_half_away(x) -> np.ndarray:
    """The nearest whole numbers; exactly half way goes away from zero
    (NumPy's ``round`` goes to the even one)."""
    x = np.asarray(x, float)
    whole = np.trunc(x)
    # Not floor(x + 0.5): that sum is itself rounded, past 2^52 to a neighbour.
    with np.errstate(invalid="ignore"):
        return whole + np.where(np.abs(x - whole) >= 0.5, np.sign(x), 0.0)


def to_ss(sys) -> ctl.StateSpace:
    """
    ``sys`` in state space.

    python-control converts through SciPy, which drops the leading numerator
    coefficients of a model scaled to a monic denominator when they are under
    1e-14, however large the others: (4e-15 s + 5e-15)/(s² + 3s + 2) loses
    its zero. Such a model gets the same companion form from here, whole.
    """
    if not isinstance(sys, ctl.TransferFunction):
        return ctl.ss(sys)
    if sys.ninputs == sys.noutputs == 1:
        den = np.trim_zeros(np.asarray(sys.den[0][0], dtype=float), "f")
        num = np.trim_zeros(np.asarray(sys.num[0][0], dtype=float), "f")
        n = len(den) - 1
        if n > 0 and 0 < len(num) <= n + 1 and abs(num[0] / den[0]) < 1e-13:
            num = np.pad(num / den[0], (n + 1 - len(num), 0))
            den = den / den[0]
            A = np.eye(n, k=-1)
            A[0] = -den[1:]
            return ctl.ss(A, np.eye(n, 1), [num[1:] - num[0] * den[1:]],
                          [[num[0]]], sys.dt)
    return ctl.tf2ss(sys)
