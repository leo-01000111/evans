"""
Every stability margin of a SISO loop, from its coefficients.
=============================================================
One routine for the console and the analysis panes, continuous and discrete.

On the imaginary axis ``|L| = 1``, ``Im L = 0`` and the extrema of ``|1 + L|``
are the positive real roots of three polynomials in ``u = v²``. A discrete loop
is first moved there by ``x = (z − 1)/(z + 1)``, which maps the unit circle
onto the axis: ``x = jv`` with ``v = tan(ωTs/2)``, so ``z = 1`` is ``v = 0``
and ``z = −1`` is ``v = ∞``. The ends of the axis are looked at as well:
``L(−1)``, or ``L(∞)`` of a loop with as many zeros as poles, can be the only
place the locus meets the negative real axis.

The polynomials are formed in integers, without rounding. At a fast sample
rate the poles crowd round ``z = 1`` and ``den(z)`` there is ``Tsⁿ`` small: in
floating point its value is mostly round-off.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from fractions import Fraction

import control as ctl
import numpy as np
from scipy.optimize import brentq

from .tf_utils import ROUND_OFF, ss_to_tf, strip_origin, strip_root


@dataclass
class LoopMargins:
    """The margins of ``L`` at every crossing, frequencies in rad/s."""
    #: ``(factor, ω)`` wherever ``L`` is real and negative.
    gain: list[tuple[float, float]] = field(default_factory=list)
    #: ``(degrees, ω)`` wherever ``|L| = 1``, from −180 up to 180.
    phase: list[tuple[float, float]] = field(default_factory=list)
    #: The shortest distance from ``L`` to −1, and where (``inf``: the limit).
    modulus: float = math.nan
    w_modulus: float = math.nan

    @property
    def gm(self) -> tuple[float, float]:
        """The gain margin nearest to 1, and its frequency."""
        return min(self.gain, key=lambda m: abs(math.log(m[0])),
                   default=(math.inf, math.nan))

    @property
    def pm(self) -> tuple[float, float]:
        """The phase margin nearest to 0, and its frequency."""
        return min(self.phase, key=lambda m: abs(m[0]),
                   default=(math.inf, math.nan))

    @property
    def dm(self) -> tuple[float, float]:
        """
        The least delay in seconds that puts ``L`` on −1, and the crossover
        it does so at. That need not be the crossover of the phase margin: a
        faster one turns further for the same delay.
        """
        return min(((math.radians(pm % 360.0) / w, w)
                    for pm, w in self.phase), default=(math.inf, math.nan))


def loop_margins(sys) -> LoopMargins:
    """All the margins of the SISO loop ``sys``."""
    if sys.ninputs != 1 or sys.noutputs != 1:
        raise ValueError("margins need a loop with one input and one output")
    if isinstance(sys, ctl.StateSpace):
        sys = ss_to_tf(sys)
    num = np.trim_zeros(np.asarray(sys.num[0][0], dtype=float), "f")
    den = np.trim_zeros(np.asarray(sys.den[0][0], dtype=float), "f")
    if not num.size:
        return LoopMargins(modulus=1.0, w_modulus=0.0)
    if not (np.all(np.isfinite(num)) and np.all(np.isfinite(den))):
        raise ValueError("the loop has coefficients that are not finite")

    ts = (1.0 if sys.dt is True else float(sys.dt)) \
        if ctl.isdtime(sys, strict=True) else 0.0
    if ts:
        N, D = _on_axis(num, den)
    else:
        N, D = _integers(strip_origin(num), strip_origin(den))
    while len(N) > 1 and len(D) > 1 and not N[0] and not D[0]:
        N, D = N[1:], D[1:]                         # a shared factor s

    def omega(v: float) -> float:
        return 2.0 * math.atan(v) / ts if ts else v

    n_even, n_odd = _split(N)
    d_even, d_odd = _split(D)
    n_size = _add(_mul(n_even, n_even), [0, *_mul(n_odd, n_odd)])
    d_size = _add(_mul(d_even, d_even), [0, *_mul(d_odd, d_odd)])
    unit_gain = _add(n_size, d_size, -1)
    real_axis = _add(_mul(n_odd, d_even), _mul(n_even, d_odd), -1)
    distance = _add(_add(n_size, d_size),
                    _twice_real(n_even, n_odd, d_even, d_odd))

    top = max(abs(c) for c in (*N, *D))
    n_float = [float(Fraction(c, top)) for c in reversed(N)]
    d_float = [float(Fraction(c, top)) for c in reversed(D)]

    def at(v: float) -> complex | None:
        """``L`` there, or None on one of its own poles or zeros."""
        x, tiny = 1j * v, 2 * ROUND_OFF
        n, d = np.polyval(n_float, x), np.polyval(d_float, x)
        if ts:
            # Judged on the coefficients in z, which carry the rounding.
            z = (1 + x) / (1 - x)
            on_axis = (abs(np.polyval(den, z)) <= tiny * np.abs(den).sum()
                       or abs(np.polyval(num, z))
                       <= tiny * np.abs(num).sum())
        else:
            on_axis = (abs(d) <= tiny * np.polyval(np.abs(d_float), v)
                       or abs(n) <= tiny * np.polyval(np.abs(n_float), v))
        return None if on_axis else complex(n / d)

    out = LoopMargins()
    start = Fraction(N[0], D[0]) if D[0] else None
    end = _limit(N, D)
    if start is not None and start < 0:
        out.gain.append((float(-1 / start), 0.0))
    for v in _crossings(real_axis):
        value = at(v)
        if value is not None and value.real < 0:
            out.gain.append((-1.0 / value.real, omega(v)))
    if end is not None and end < 0 and not (
            ts and abs(np.polyval(num, -1.0)) <= ROUND_OFF * np.abs(den).sum()):
        out.gain.append((float(-1 / end), math.pi / ts if ts else math.inf))
    for v in _crossings(unit_gain):
        value = at(v)
        if value is not None:
            pm = math.degrees(math.atan2(value.imag, value.real)) % 360 - 180
            out.phase.append((pm, omega(v)))

    # The distance to −1 is smallest at a stationary point or at an end.
    near = []
    if start is not None:
        near.append((abs(1.0 + float(start)), 0.0))
    if end is not None:
        near.append((abs(1.0 + float(end)),
                     math.pi / ts if ts else math.inf))
    slope = _add(_mul(_slope(distance), d_size),
                 _mul(distance, _slope(d_size)), -1)
    for v in _candidates(slope):
        value = at(v)
        if value is not None:
            near.append((abs(1.0 + value), omega(v)))
    if near:
        out.modulus, out.w_modulus = min(near)
    return out


# ──────────────────────────────────────────────────────────────
#  Exact polynomials: lists of integers, lowest power first
# ──────────────────────────────────────────────────────────────

def _integers(num, den) -> tuple[list[int], list[int]]:
    """Both polynomials times one common factor that makes them integer."""
    N = [Fraction(float(c)) for c in reversed(num)]
    D = [Fraction(float(c)) for c in reversed(den)]
    common = max(c.denominator for c in (*N, *D))       # powers of two
    return ([int(c * common) for c in N], [int(c * common) for c in D])


def _on_axis(num, den) -> tuple[list[int], list[int]]:
    """``num(z)/den(z)`` as a ratio of polynomials in ``(z − 1)/(z + 1)``."""
    N, D = _integers(num, den)
    n = max(len(N), len(D)) - 1
    return _bilinear(N, n), _bilinear(D, n)


def _bilinear(p: list[int], n: int) -> list[int]:
    """
    ``(1 − x)ⁿ·p((1 + x)/(1 − x))``.

    Roots at ``z = 1`` and ``z = −1`` that rounding has moved a little are
    put back first, so an integrator stays one.
    """
    rest, ones = strip_root(p, 1)
    rest, minus = strip_root(rest, -1)
    m = len(rest) - 1
    plus, less = [[1]], [[1]]
    for _ in range(n):
        plus.append(_mul(plus[-1], [1, 1]))
        less.append(_mul(less[-1], [1, -1]))
    out = [0]
    for k, c in enumerate(rest):
        if c:
            out = _add(out, [c * v for v in _mul(plus[k], less[m - k])])
    # z − 1 = 2x/(1 − x) and z + 1 = 2/(1 − x).
    out = [0] * ones + [v * 2 ** (ones + minus) for v in out]
    return _mul(out, less[n - m - ones - minus])


def _split(p: list[int]) -> tuple[list[int], list[int]]:
    """``p(jv) = even(u) + jv·odd(u)`` with ``u = v²``."""
    signed = [-c if k % 4 > 1 else c for k, c in enumerate(p)]
    return signed[0::2], signed[1::2] or [0]


def _twice_real(n_even, n_odd, d_even, d_odd) -> list[int]:
    """``2·Re(N·conj D)``, so that ``|N + D|² = |N|² + |D|² + `` this."""
    real = _add(_mul(n_even, d_even), [0, *_mul(n_odd, d_odd)])
    return [2 * c for c in real]


def _mul(a: list[int], b: list[int]) -> list[int]:
    out = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x:
            for j, y in enumerate(b):
                out[i + j] += x * y
    return out


def _add(a: list[int], b: list[int], sign: int = 1) -> list[int]:
    size = max(len(a), len(b))
    return [(a[k] if k < len(a) else 0) + sign * (b[k] if k < len(b) else 0)
            for k in range(size)]


def _slope(p: list[int]) -> list[int]:
    return [k * c for k, c in enumerate(p)][1:] or [0]


def _limit(N: list[int], D: list[int]) -> Fraction | None:
    """``L`` at the far end of the axis, None when it is infinite there."""
    n = max((k for k, c in enumerate(N) if c), default=-1)
    d = max(k for k, c in enumerate(D) if c)
    if n > d:
        return None
    return Fraction(N[n], D[d]) if n == d else Fraction(0)


# ──────────────────────────────────────────────────────────────
#  Real roots
# ──────────────────────────────────────────────────────────────

def _scaled(p: list[int]) -> tuple[np.ndarray, float] | None:
    """
    ``p`` in floating point, highest power first, in ``u / scale``; the scale
    makes the first and last coefficients alike. None without a root ``> 0``.
    """
    while p and not p[-1]:
        p = p[:-1]
    while p and not p[0]:
        p = p[1:]                                   # roots at u = 0
    if len(p) < 2:
        return None
    n = len(p) - 1
    shift = round((_log2(p[0]) - _log2(p[-1])) / n)
    size = Fraction(2) ** shift
    terms = [c * size ** k for k, c in enumerate(p)]
    top = max(abs(c) for c in terms)
    return (np.array([float(c / top) for c in reversed(terms)]),
            float(size))


def _log2(c: int) -> float:
    c = abs(c)
    drop = max(c.bit_length() - 60, 0)
    return math.log2(c >> drop) + drop


def _candidates(p: list[int]) -> list[float]:
    """``v = √u`` at the real part of every root ``u`` that is positive."""
    found = _scaled(p)
    if found is None:
        return []
    coeffs, scale = found
    return [math.sqrt(r.real * scale) for r in np.roots(coeffs) if r.real > 0]


def _crossings(p: list[int]) -> list[float]:
    """
    ``v = √u`` at each positive real root ``u`` of ``p``.

    The computed roots only say where to look: between two of them the sign
    of ``p`` decides, which a root's stray imaginary part cannot upset. A
    root ``p`` touches without changing sign is kept as well.
    """
    found = _scaled(p)
    if found is None:
        return []
    coeffs, scale = found

    def f(u: float) -> float:
        return float(np.polyval(coeffs, u))

    roots = np.roots(coeffs)
    centres = sorted({float(r.real) for r in roots if r.real > 0})
    if not centres:
        return []
    edges = [centres[0] / 4,
             *(math.sqrt(a) * math.sqrt(b)
               for a, b in zip(centres, centres[1:], strict=False)),
             centres[-1] * 4]
    out = []
    for low, high, centre in zip(edges, edges[1:], centres, strict=False):
        a, b = f(low), f(high)
        if a * b < 0:
            out.append(math.exp(brentq(lambda t: f(math.exp(t)),
                                       math.log(low), math.log(high),
                                       xtol=1e-15, maxiter=500)))
        elif abs(f(centre)) <= ROUND_OFF * np.polyval(np.abs(coeffs), centre):
            out.append(centre)
    return [math.sqrt(u * scale) for u in out]
