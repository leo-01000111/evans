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


def to_ss_response(sys) -> ctl.StateSpace:
    """
    ``sys`` in state space for work that only looks at its response.

    A discrete model sampled fast has its poles crowded at ``z = 1``, where
    the companion form keeps its states nearly equal and a Gramian loses
    every digit. This one is a companion form in ``(z - 1)/h``, with ``h``
    the distance of the farthest pole from 1.
    """
    if not (isinstance(sys, ctl.TransferFunction) and sys.isdtime(strict=True)
            and sys.ninputs == sys.noutputs == 1):
        return to_ss(sys)
    den = np.trim_zeros(np.asarray(sys.den[0][0], dtype=float), "f")
    num = np.trim_zeros(np.asarray(sys.num[0][0], dtype=float), "f")
    n = len(den) - 1
    if n < 2 or not len(num) or len(num) > n + 1:
        return to_ss(sys)
    h = power_of_two(np.abs(np.roots(den) - 1).max())
    if h > 0.25:
        return to_ss(sys)
    den, num = (_about_one(p, h) for p in (den, np.pad(num, (n + 1 - len(num), 0))))
    num, den = num / den[0], den / den[0]
    A = np.eye(n, k=-1)
    A[0] = -den[1:]
    B = np.eye(n, 1)
    return ctl.ss(np.eye(n) + h * A, h * B, [num[1:] - num[0] * den[1:]],
                  [[num[0]]], sys.dt)


def _about_one(coefficients, h: float) -> np.ndarray:
    """The polynomial in ``x``, where ``z = 1 + h*x``. The sums cancel nearly
    all of their digits, so they are done exactly."""
    from fractions import Fraction
    c = [Fraction(float(v)) for v in coefficients]
    out = []
    for k in range(len(c)):                 # divide by (z - 1), again and again
        for i in range(1, len(c)):
            c[i] += c[i - 1]
        out.append(float(c.pop() * Fraction(h) ** k))
    return np.array(out[::-1])


def own_units(sys: ctl.StateSpace):
    """
    ``(small, pace, gain, size)``: the model in units of its own.

    ``small`` counts time in ``1/pace`` seconds (a continuous model only) and
    its output in ``gain``, with states of about one size, so ``sys(s)`` is
    ``gain*small(s/pace)`` and a state of ``sys`` is ``size`` times one of
    ``small``. In companion form a plant at 1e7 rad/s has entries from 1 to
    1e21, and an equation solved with them loses every digit.
    """
    from scipy.linalg import matrix_balance

    A, B, C, D = (np.array(M, dtype=float) for M in (sys.A, sys.B, sys.C, sys.D))
    if not len(A):
        return sys, 1.0, 1.0, np.ones(0)
    pace = 1.0
    if not ctl.isdtime(sys, strict=True):
        pace = power_of_two(np.abs(np.linalg.eigvals(A)).max())
    A, (size, _) = matrix_balance(A / pace, permute=False, separate=True)
    B, C = B / size[:, None] / pace, C * size
    b, c = (power_of_two(np.linalg.norm(M)) for M in (B, C))
    gain = b * c
    return (ctl.ss(A, B / b, C / c, D / gain, sys.dt), pace, gain, size * b)


def power_of_two(size: float) -> float:
    """The power of two nearest ``size``: a scale that costs no digits."""
    return float(2.0 ** np.round(np.log2(size))) if size > 0 else 1.0
