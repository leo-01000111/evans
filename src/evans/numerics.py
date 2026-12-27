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
    if not (sys.isdtime(strict=True) and sys.ninputs == sys.noutputs == 1):
        return to_ss(sys)
    if isinstance(sys, ctl.StateSpace):
        return _from_nearly_equal_states(sys)
    den = np.trim_zeros(np.asarray(sys.den[0][0], dtype=float), "f")
    num = np.trim_zeros(np.asarray(sys.num[0][0], dtype=float), "f")
    n = len(den) - 1
    if n < 2 or not len(num) or len(num) > n + 1:
        return to_ss(sys)
    h = power_of_two(np.abs(np.roots(den) - 1).max())
    den, num = (_about_one(p, h) for p in (den, np.pad(num, (n + 1 - len(num), 0))))
    return _around_one(num, den, h, sys.dt)


def _around_one(num, den, h: float, dt) -> ctl.StateSpace:
    """The model ``num/den`` of ``x``, with ``z = 1 + h*x``."""
    n = len(den) - 1
    num, den = num / den[0], den / den[0]
    A = np.eye(n, k=-1)
    A[0] = -den[1:]
    B = np.eye(n, 1)
    return ctl.ss(np.eye(n) + h * A, h * B, [num[1:] - num[0] * den[1:]],
                  [[num[0]]], dt)


def _from_nearly_equal_states(sys: ctl.StateSpace) -> ctl.StateSpace:
    """
    A discrete model whose states are nearly equal (``ss`` of a transfer
    function sampled fast) with states of its own size, or ``sys`` as it is.

    Such a model has ``A - 1`` far larger than its eigenvalues. Its transfer
    function in ``z - 1`` is worked out with exact fractions, by the method
    of Faddeev and LeVerrier: in floating point nothing would be left.
    """
    from fractions import Fraction

    n = sys.nstates
    if not 2 <= n <= 10:
        return sys
    small = own_units(sys)[0]
    moves = np.asarray(small.A, dtype=float) - np.eye(n)
    h = power_of_two(np.abs(np.linalg.eigvals(moves)).max())
    if np.linalg.norm(moves, 2) < 4 * h:
        return sys

    def exact(M):
        return [[Fraction(float(v)) for v in row] for row in np.atleast_2d(M)]

    def times(X, Y):
        columns = list(zip(*Y, strict=True))
        return [[sum(a * b for a, b in zip(row, col, strict=True) if a and b)
                 for col in columns] for row in X]

    A, B, C = exact(np.asarray(sys.A, dtype=float)), exact(sys.B), exact(sys.C)
    for i in range(n):
        A[i][i] -= 1
    d = Fraction(float(np.asarray(sys.D)[0, 0]))
    den, num = [Fraction(1)], [d]
    N = [[Fraction(i == j) for j in range(n)] for i in range(n)]
    for k in range(1, n + 1):
        gain = times(times(C, N), B)[0][0]
        AN = times(A, N)
        a = -sum(AN[i][i] for i in range(n)) / k
        den.append(a)
        num.append(gain + d * a)
        N = [[AN[i][j] + (a if i == j else 0) for j in range(n)] for i in range(n)]
    step = Fraction(h)
    num, den = ([float(c / step ** k) for k, c in enumerate(p)] for p in (num, den))
    return _around_one(np.array(num), np.array(den), h, sys.dt)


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
    if ctl.isdtime(sys, strict=True):
        # What moves the states is A - 1: sampled fast, that is what is small.
        pace, still = 1.0, np.eye(len(A))
    else:
        pace, still = power_of_two(np.abs(np.linalg.eigvals(A)).max()), 0.0
    A, (size, _) = matrix_balance(A / pace - still, permute=False, separate=True)
    A = A + still
    B, C = B / size[:, None] / pace, C * size
    b, c = (power_of_two(np.linalg.norm(M)) for M in (B, C))
    gain = b * c
    return (ctl.ss(A, B / b, C / c, D / gain, sys.dt), pace, gain, size * b)


def as_continuous(sys: ctl.StateSpace) -> ctl.StateSpace:
    """
    A continuous model with the frequency response of the discrete ``sys``,
    the whole circle ``z = (1 + s)/(1 - s)`` laid along the ``s`` axis. The
    largest gain is the same, and poles near ``z = 1`` or at 0 are no trouble.
    """
    n = sys.nstates
    A, B, C, D = (np.array(M, dtype=float) for M in (sys.A, sys.B, sys.C, sys.D))
    back = np.linalg.inv(A + np.eye(n))
    return ctl.ss(back @ (A - np.eye(n)), 2 * back @ B, C @ back,
                  D - C @ back @ B)


def response_peak(sys: ctl.StateSpace) -> float:
    """
    The largest gain seen along the frequency axis, looked for around every
    pole. A lower bound of the peak gain that needs no equation solved, so it
    holds where a solver loses its digits.
    """
    A, B, C, D = (np.array(M, dtype=float) for M in (sys.A, sys.B, sys.C, sys.D))
    discrete = ctl.isdtime(sys, strict=True)
    poles = np.linalg.eigvals(A).astype(complex)
    if discrete:
        poles = np.log(np.where(np.abs(poles) > 1e-9, poles, 1e-9))
    size = np.abs(poles[poles != 0])
    if not len(size):
        return float(np.linalg.norm(D, 2))
    top = np.pi if discrete else size.max() * 100

    def gain(w):
        x = np.exp(1j * w) if discrete else 1j * w
        inner = x[:, None, None] * np.eye(len(A)) - A
        return np.linalg.norm(D + C @ np.linalg.solve(inner, B[None] + 0j), 2,
                              axis=(1, 2))

    w = np.unique(np.minimum(np.concatenate([
        [0.0, top], np.geomspace(size.min() / 100, top, 200), size,
        np.abs(poles.imag),
        *(np.abs(p.imag) + p.real * np.linspace(-3, 3, 13) for p in poles)]), top))
    w = w[w >= 0]
    found = gain(w)
    for _ in range(6):
        k = int(found.argmax())
        w = np.linspace(w[max(k - 1, 0)], w[min(k + 1, len(w) - 1)], 21)
        found, best = gain(w), found[k]
    return float(max(best, found.max()))


def power_of_two(size: float) -> float:
    """The power of two nearest ``size``: a scale that costs no digits."""
    return float(2.0 ** np.round(np.log2(size))) if size > 0 else 1.0
