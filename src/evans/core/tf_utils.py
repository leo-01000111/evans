"""
Transfer-function utilities: parsing, formatting, factoring, pole tables.
=========================================================================
All functions accept/return python-control TransferFunction objects.
"""

from __future__ import annotations

import ast
import cmath
import math
import re
from dataclasses import dataclass
from fractions import Fraction

import control as ctl
import numpy as np
import sympy as sp
from scipy.linalg import matrix_balance, solve_sylvester

# ──────────────────────────────────────────────────────────────
#  Pole / zero dataclasses
# ──────────────────────────────────────────────────────────────

@dataclass
class PoleInfo:
    """Rich information about a single pole."""
    value: complex          # exact pole location
    real: float
    imag: float
    wn: float               # natural frequency  |p|
    zeta: float             # damping ratio  −Re(p)/|p|; nan if wn=0
    tau: float              # time constant  −1/Re(p); inf if Re(p)=0
    stable: bool            # Re(p) < 0
    oscillatory: bool       # Im(p) ≠ 0
    kind: str               # "real-stable", "real-unstable", "complex-stable",
                            # "complex-unstable", "integrator", "oscillator"


@dataclass
class SystemInfo:
    """Aggregated information about a TF."""
    tf: ctl.TransferFunction
    poles: list[PoleInfo]
    zeros: list[complex]
    dc_gain: float | complex    # G(0); may be inf if integrators present
    system_type: int            # number of poles at origin (0,1,2,…)
    stable: bool
    minimum_phase: bool         # all zeros in OLHP
    factored_str: str           # human-readable factored form
    order: int


# ──────────────────────────────────────────────────────────────
#  Parsing
# ──────────────────────────────────────────────────────────────

def ss_to_tf(sys) -> ctl.TransferFunction:
    """
    ``ctl.ss2tf``, without the round-off it leaves in the numerator.

    Each numerator is ``poly(A - B*C) + (D - 1)*poly(A)``, so a coefficient
    that should be zero comes out as the difference of two nearly equal ones.
    Anything that small beside those two is that difference, not a value. An
    output far smaller than the dynamics is worked out in a larger unit: its
    whole numerator would be such a difference.
    """
    if not isinstance(sys, ctl.StateSpace) or not sys.nstates:
        return ctl.ss2tf(sys)
    unit = np.array([output_unit(sys.A, sys.B, row) for row in sys.C])
    D = np.asarray(sys.D, dtype=float) * unit[:, None]
    changed = bool(np.any(unit != 1))
    G = ctl.ss2tf(ctl.ss(sys.A, sys.B, sys.C * unit[:, None], D, sys.dt)
                  if changed else sys)
    num, den = [], []
    for i in range(G.noutputs):
        num.append([])
        den.append([])
        for j in range(G.ninputs):
            a = np.asarray(G.den[i][j], dtype=float)
            b = np.asarray(G.num[i][j], dtype=float)
            full = np.concatenate([np.zeros(max(a.size - b.size, 0)), b])
            if full.size == a.size:
                other = full + (1.0 - D[i, j]) * a
                noise = np.abs(full) <= 1e-14 * (np.abs(a) + np.abs(other))
                noise &= full != 0
                if noise.any():
                    full = np.where(noise, 0.0, full)
                    b, changed = full, True
            num[i].append(b / unit[i])
            den[i].append(a)
    if not changed:
        return G
    if G.noutputs == G.ninputs == 1:
        return ctl.tf(num[0][0], den[0][0], G.dt)
    return ctl.tf(num, den, G.dt)


def as_tf(sys) -> ctl.TransferFunction:
    """``ctl.tf`` of a model, a state-space one through :func:`ss_to_tf`."""
    return ss_to_tf(sys) if isinstance(sys, ctl.StateSpace) else ctl.tf(sys)


def output_unit(A, B, row) -> float:
    """A power of two that brings an output much smaller than ``A`` near it."""
    size = float(np.linalg.norm(B) * np.linalg.norm(row))
    if not size:
        return 1.0
    unit = float(np.linalg.norm(A)) / size
    return 2.0 ** np.round(np.log2(unit)) if 1e3 < unit < 1e300 else 1.0


def from_coefficients(num: list[float], den: list[float]) -> ctl.TransferFunction:
    """Build TF from polynomial coefficient lists (highest power first)."""
    return ctl.TransferFunction(num, den)


# Typed text is read as arithmetic and nothing else: it is never handed to
# eval or sympify, which would run any Python in it.
_TOKEN = re.compile(r"""
    (?P<space>\s+)
  | (?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)
  | (?P<name>[A-Za-z_]\w*)
  | (?P<op>\.\*|\./|\.\^|\*\*|[-+*/^(),;\[\]])
""", re.VERBOSE)
_FUNCTIONS = ("sqrt", "exp")
_MAX_POWER = 100


def _tokens(text: str) -> list[tuple[str, str, bool]]:
    """``(kind, text, space before it)`` for each token of ``text``."""
    out, at, spaced = [], 0, False
    text = text.replace("\u2212", "-")
    while at < len(text):
        found = _TOKEN.match(text, at)
        if not found:
            raise ValueError(f"unexpected character {text[at]!r}")
        at = found.end()
        kind = found.lastgroup
        if kind == "space":
            spaced = True
            continue
        value = found.group()
        if kind == "op":
            value = {".*": "*", "./": "/", ".^": "**", "^": "**"}.get(
                value, value)
        out.append((kind, value, spaced))
        spaced = False
    return out


def _ends_value(token) -> bool:
    return token[0] in ("num", "name") or token[1] == ")"


def _evaluate(tokens: list, names: dict, number):
    """The value of one expression; ``2s`` and ``2(s+1)`` multiply."""
    parts = []
    for i, (kind, value, _) in enumerate(tokens):
        if i and _ends_value(tokens[i - 1]) \
                and (kind in ("num", "name") or value == "(") \
                and tokens[i - 1][1] not in _FUNCTIONS:
            if kind == "num" and tokens[i - 1][0] == "num":
                raise ValueError("an operator is missing between two numbers")
            parts.append("*")
        parts.append(f"_{len(parts)}" if kind == "num" else value)
        if kind == "num":
            names = {**names, parts[-1]: number(value)}
    source = " ".join(parts)

    def walk(node):
        if isinstance(node, ast.Name) and node.id in names:
            return names[node.id]
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub):
                return -walk(node.operand)
            if isinstance(node.op, ast.UAdd):
                return walk(node.operand)
        if isinstance(node, ast.BinOp):
            a, b = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(node.op, ast.Div):
                if b == 0:
                    raise ValueError("division by zero")
                return a / b
            if isinstance(node.op, ast.Pow):
                power = complex(b)
                if power.imag or abs(power.real) > _MAX_POWER:
                    raise ValueError(f"a power must be a real number up to "
                                     f"{_MAX_POWER}")
                return a ** b
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in _FUNCTIONS and len(node.args) == 1 \
                and not node.keywords:
            x = walk(node.args[0])
            if number is complex_number:
                return getattr(cmath, node.func.id)(x)
            return getattr(sp, node.func.id)(x)
        raise ValueError("only numbers, s and the operators + - * / ^ "
                         "are allowed")

    try:
        return walk(ast.parse(source, mode="eval").body)
    except (SyntaxError, RecursionError, OverflowError, ZeroDivisionError):
        raise ValueError("not an arithmetic expression") from None


def complex_number(text: str) -> complex:
    return complex(float(text))


def parse_values(text: str) -> list[complex]:
    """
    Numbers typed as MATLAB takes them: ``1 2``, ``[1, 2]``, ``-1+2i``,
    ``-2 + 1j``, ``2*pi``. As in brackets there, ``1 -2`` is two numbers and
    ``1 - 2`` is one.
    """
    text = str(text).strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    tokens = _tokens(text)
    items, current, depth = [], [], 0
    for i, token in enumerate(tokens):
        kind, value, spaced = token
        if depth == 0 and value in (",", ";"):
            items.append(current)
            current = []
            continue
        if depth == 0 and spaced and current and _ends_value(current[-1]):
            after = tokens[i + 1] if i + 1 < len(tokens) else None
            signed = value in ("+", "-") and after is not None \
                and not after[2]
            if signed or kind in ("num", "name") or value == "(":
                items.append(current)
                current = []
        depth += {"(": 1, ")": -1}.get(value, 0)
        current.append(token)
    items.append(current)
    names = {"pi": complex(math.pi), "i": 1j, "j": 1j}
    out = []
    for item in items:
        if not item:
            continue
        number = complex(_evaluate(item, names, complex_number))
        if not cmath.isfinite(number):
            raise ValueError("every value must be finite")
        out.append(number)
    return out


_TIGHT_COMMA = re.compile(r"(?<![\d.,])(\d+),(\d+)(?![\d.,])")


def refuse_decimal_comma(text: str) -> None:
    """
    ``1 0,5`` typed for ``1 0.5`` would be the three values 1, 0 and 5. A
    comma separates values here, so one that can only be meant as a decimal
    point is an error: a tight one among spaces, or after a lone 0.
    """
    spaced = re.search(r"[\d.)ij]\s+[-+.\d(]", text)
    for found in _TIGHT_COMMA.finditer(text):
        if spaced or found[1] == "0":
            raise ValueError(
                f"use a point for decimals: {found[1]}.{found[2]}, not "
                f"{found[0]}. (For two values, put a space after the comma.)")


def parse_coefficients(text: str) -> list[float]:
    """:func:`parse_values` for polynomial coefficients, which are real."""
    refuse_decimal_comma(text)
    values = parse_values(text)
    if not values:
        raise ValueError("no coefficients were given")
    if any(v.imag for v in values):
        raise ValueError("coefficients must be real numbers")
    return [v.real for v in values]


def in_s(text: str) -> bool:
    """Whether ``text`` is a polynomial typed in s, not a coefficient list."""
    return re.search(r"(?<![A-Za-z_])s(?![A-Za-z_])", text) is not None


def parse_polynomial(text: str) -> list[float]:
    """
    One side of a transfer function as a lab sheet writes it: a polynomial in
    s, such as ``s(s+1)(s+5)``, or the coefficients (:func:`parse_coefficients`).
    """
    if not in_s(text):
        return parse_coefficients(text)
    refuse_decimal_comma(text)
    if re.search(r"(?<![A-Za-z_])s\s+[\d.]", text):    # "s 2" is not 2s
        raise ValueError("an operator is missing after s")
    s = sp.Symbol("s")
    powers = text.replace("²", "^2").replace("³", "^3")
    value = sp.sympify(_evaluate(
        _tokens(powers), {"s": s, "pi": sp.pi},
        lambda number: sp.Integer(int(number)) if number.isdigit()
        else sp.Float(number)))
    value = sp.expand(value)
    if not value.is_polynomial(s):
        raise ValueError("this has to be a polynomial in s: put the "
                         "denominator in its own field")
    return _sympy_poly_to_coeffs(value, s)


def from_expression(expr: str) -> ctl.TransferFunction:
    """
    Parse a string like '(s+1)/(s**2 + 2*s + 1)' into a TF.
    Uses sympy to expand, then extracts poly coefficients.
    Supports '^' as exponentiation.
    """
    s = sp.Symbol('s')
    try:
        sym_expr = _evaluate(
            _tokens(expr), {"s": s, "pi": sp.pi},
            lambda text: sp.Integer(int(text)) if text.isdigit()
            else sp.Float(text))
    except ValueError as exc:
        raise ValueError(f"Cannot parse expression '{expr}': {exc}") from exc

    # Bring to canonical N(s)/D(s)
    sym_expr = sp.cancel(sym_expr)
    n_sym, d_sym = sp.fraction(sym_expr)
    n_sym = sp.expand(n_sym)
    d_sym = sp.expand(d_sym)
    if not (n_sym.is_polynomial(s) and d_sym.is_polynomial(s)):
        raise ValueError(
            f"Cannot use expression '{expr}': it has to be a ratio of "
            f"polynomials in s, so no exp, sqrt or fractional power of s. "
            f"For a delay exp(-T*s), use a Pade approximation.")

    num = _sympy_poly_to_coeffs(n_sym, s)
    den = _sympy_poly_to_coeffs(d_sym, s)
    return ctl.TransferFunction(num, den)


def from_zpk(zeros: list[complex], poles: list[complex],
             gain: float) -> ctl.TransferFunction:
    """Build TF from zero-pole-gain description."""
    num = np.atleast_1d(gain if not zeros else gain * np.poly(zeros))
    den = np.atleast_1d(np.poly(poles) if poles else [1.0])
    if not (is_real(num) and is_real(den)):
        raise ValueError("Complex poles and zeros must come in conjugate "
                         "pairs: add the missing conjugate.")
    return ctl.TransferFunction(np.real(num).astype(float).tolist(),
                                np.real(den).astype(float).tolist())


def is_real(coefficients) -> bool:
    """Whether polynomial coefficients are real, round-off apart."""
    c = np.atleast_1d(np.asarray(coefficients, dtype=complex))
    return bool(np.all(np.abs(c.imag) <= 1e-8 * np.maximum(np.abs(c), 1.0)))


def first_order(K: float = 1.0, tau: float = 1.0) -> ctl.TransferFunction:
    """K / (tau·s + 1)"""
    return ctl.TransferFunction([K], [tau, 1.0])


def second_order(K: float = 1.0, zeta: float = 0.5,
                 wn: float = 1.0) -> ctl.TransferFunction:
    """K·ωn² / (s² + 2·ζ·ωn·s + ωn²)"""
    return ctl.TransferFunction([K * wn**2], [1.0, 2 * zeta * wn, wn**2])


def integrator(K: float = 1.0) -> ctl.TransferFunction:
    """K/s"""
    return ctl.TransferFunction([K], [1.0, 0.0])


def pure_delay_pade(T: float, order: int = 2) -> ctl.TransferFunction:
    """
    Padé approximation of a pure delay ``e^{−Ts}``.

    ``control.pade`` returns a ``(num, den)`` tuple, so the result must be
    wrapped. (v1 returned the raw tuple — the wrapping code sat below an
    unconditional ``return`` and never ran.)

    The approximation is good to roughly ``ω·T < order``; above that the phase
    stops tracking the true delay, which is why the Frequency tab reports the
    delay margin from the exact ``PM/ω_c`` rather than from this model.
    """
    if T < 0:
        raise ValueError(f"delay must be non-negative, got {T}")
    if T == 0:
        return unity()
    if order < 1:
        raise ValueError(f"Padé order must be at least 1, got {order}")
    result = ctl.pade(T, order)
    if isinstance(result, ctl.TransferFunction):
        return result
    num, den = result
    return ctl.TransferFunction(num, den)


def unity() -> ctl.TransferFunction:
    """TF = 1."""
    return ctl.TransferFunction([1], [1])


# ──────────────────────────────────────────────────────────────
#  System analysis
# ──────────────────────────────────────────────────────────────

def dc_gain(tf: ctl.TransferFunction) -> float:
    """
    ``G(0)`` — the steady-state gain (``G(1)`` for a discrete model).

    Returns ``±inf`` for a system with integrators.

    v1 guarded this with ``except ZeroDivisionError``, which never fires:
    numpy divides floats by zero to ``inf`` with a ``RuntimeWarning`` rather
    than raising, so every integrator produced a warning and an unguarded
    value.

    A discrete model is at rest where ``z = 1``, not ``z = 0``. Factors
    common to numerator and denominator at that point (``s·1/(s(s+1))``,
    which ``*`` does not cancel) are divided out first: the gain is the
    limit, 1 there, not ``0/0``.

    At a fast sample rate ``den(1)`` is ``Tsⁿ`` small without being zero:
    2.4e-11 for four poles near 1 rad/s sampled at 1 ms. It is summed without
    rounding, and is a pole at ``z = 1`` only when it is as small as the
    rounding of the coefficients themselves.
    """
    num = np.trim_zeros(np.atleast_1d(np.asarray(tf.num[0][0], float)), "f")
    den = np.trim_zeros(np.atleast_1d(np.asarray(tf.den[0][0], float)), "f")
    if not num.size:
        return 0.0
    if not (np.all(np.isfinite(num)) and np.all(np.isfinite(den))):
        return float("nan")
    if tf.dt:
        top, zeros = strip_root([Fraction(c) for c in num[::-1].tolist()], 1)
        bottom, poles = strip_root([Fraction(c) for c in den[::-1].tolist()],
                                   1)
        top, bottom = sum(top), sum(bottom)
    else:
        num, den = strip_origin(num), strip_origin(den)
        zeros, poles = (len(p) - len(np.trim_zeros(p, "b"))
                        for p in (num, den))
        top, bottom = num[len(num) - zeros - 1], den[len(den) - poles - 1]
    if poles > zeros:
        return math.inf if (top > 0) == (bottom > 0) else -math.inf
    if zeros > poles:
        return 0.0
    return float(top / bottom)


def steady_gain(sys) -> np.ndarray:
    """
    The ``ny × nu`` steady-state gains of any model, ``±inf`` through an
    integrator.
    """
    if isinstance(sys, ctl.TransferFunction):
        return np.array([[dc_gain(ctl.tf(sys.num[i][j], sys.den[i][j], sys.dt))
                          for j in range(sys.ninputs)]
                         for i in range(sys.noutputs)])
    if not isinstance(sys, ctl.StateSpace) or not np.all(np.isfinite(sys.A)):
        with np.errstate(all="ignore"):
            gain = np.real(np.asarray(ctl.dcgain(sys), dtype=complex))
        return gain.reshape(sys.noutputs, sys.ninputs)
    gain, *powers = _around_rest(sys)
    for term in powers:                         # from 1/s up: the last wins
        gain = np.where(term != 0, np.copysign(np.inf, term), gain)
    return gain


def lowest_term(sys) -> tuple[int, float]:
    """
    ``(n, K)`` with ``sys → K/sⁿ`` as ``s → 0``, ``n = 0`` when it is finite
    there: the type of a loop and its error constant. A discrete model is
    taken in ``z − 1``.
    """
    if isinstance(sys, ctl.StateSpace):
        terms = [float(term[0, 0]) for term in _around_rest(sys)]
        n = max((k for k, term in enumerate(terms) if term), default=0)
        return n, terms[n]
    num, den = (np.trim_zeros(np.atleast_1d(np.asarray(p[0][0], float)), "f")
                for p in (sys.num, sys.den))
    if not num.size:
        return 0, 0.0
    if sys.dt:
        (top, zeros), (bottom, poles) = (
            strip_root([Fraction(c) for c in p[::-1].tolist()], 1)
            for p in (num, den))
        ratio = float(sum(top) / sum(bottom))
    else:
        num, den = strip_origin(num), strip_origin(den)
        zeros, poles = (len(p) - len(np.trim_zeros(p, "b"))
                        for p in (num, den))
        ratio = float(num[len(num) - zeros - 1] / den[len(den) - poles - 1])
    return (0, 0.0) if zeros > poles else (poles - zeros, ratio)


def _around_rest(sys) -> list[np.ndarray]:
    """
    ``[G₀, G₁, G₂, …]`` of a state-space model that goes as
    ``G₀ + G₁/s + G₂/s² + …`` near ``s = 0`` (``s = z − 1`` if discrete).

    ``−C A⁻¹B`` of a matrix that is singular but for rounding is some number
    near 1e16, or infinite, by the last digit of the machine's own linear
    algebra. The integrators are split off first, in the state space: at a
    fast sample rate the coefficients in ``z`` do not hold the answer. Their
    part is ``Σ Cₙ Nʲ Bₙ/sʲ⁺¹``; the other states give ``G₀``. A term that is
    only rounding is 0.
    """
    D = np.asarray(sys.D, float)
    if not sys.nstates:
        return [D]
    # Each state in a unit that suits it, so that small means small.
    A, (unit, _) = matrix_balance(np.asarray(sys.A, float), permute=False,
                                  separate=True)
    B, C = np.asarray(sys.B, float) / unit[:, None], np.asarray(sys.C) * unit
    held = np.abs(A)                            # what its rounding goes by
    M = A - np.eye(len(A)) if ctl.isdtime(sys, strict=True) else A

    into, out = np.abs(B), np.abs(C)            # what theirs goes by
    n = done = 0                # states of the integrators, all states split
    while n < len(M):
        null = _null_space(M[n:, n:], held[n:, n:])
        if not null.shape[1]:
            break
        Q = np.eye(len(M))
        Q[n:, n:] = np.linalg.qr(null, mode="complete")[0]
        M, B, C = Q.T @ M @ Q, Q.T @ B, C @ Q
        held = np.abs(Q.T) @ held @ np.abs(Q)
        into, out = np.abs(Q.T) @ into, out @ np.abs(Q)
        done, n = n, n + null.shape[1]
        M[done:, done:n] = 0.0
    if not n:
        return [D - C @ np.linalg.solve(M, B)]

    # [N X; 0 R]: the integrators' own part, decoupled from the rest.
    N, X, R = M[:n, :n], M[:n, n:], M[n:, n:]
    Bn, Br, Cn, Cr = B[:n], B[n:], C[:, :n], C[:, n:]
    gain, slack = D.copy(), 1.0
    into, rest, out = into[:n], into[n:], out[:, :n]
    if len(R):
        Y = solve_sylvester(N, -R, -X)
        into = into + np.abs(Y) @ rest
        Bn, Cr = Bn - Y @ Br, Cr + Cn @ Y
        gain = gain - Cr @ np.linalg.solve(R, Br)
        slack = max(1.0, np.linalg.norm(held)
                    / np.linalg.svd(R, compute_uv=False)[-1])
    dust = min(64 * len(M) * np.finfo(float).eps * slack, 1e-6)
    terms = [gain]
    for _ in range(n):
        term = Cn @ Bn
        terms.append(np.where(np.abs(term) > dust * (out @ into), term, 0.0))
        Bn, into = N @ Bn, np.abs(N) @ into
    return terms


def _null_space(M, held) -> np.ndarray:
    """A basis of the null space of ``M``, whose entries are as uncertain as
    the rounding of ``held``. Rows and columns are brought to size 1 first: a
    slow state beside a fast one is no integrator."""
    rows = np.linalg.norm(M, axis=1)
    rows = 1 / np.where(rows > 0, rows, 1.0)
    cols = np.linalg.norm(rows[:, None] * M, axis=0)
    cols = 1 / np.where(cols > 0, cols, 1.0)
    size, Vh = np.linalg.svd(rows[:, None] * M * cols)[1:]
    tiny = 32 * np.finfo(float).eps * max(
        len(M), np.linalg.norm(rows[:, None] * held * cols))
    return cols[:, None] * Vh[size <= tiny].T


#: What rounding leaves of a coefficient that should be zero, beside the
#: terms it is the sum of. ``c2d`` of 3000 random plants with integrators
#: left at most half an eps; products and loops of models add a few more.
ROUND_OFF = 8 * float(np.finfo(float).eps)


def strip_origin(p: np.ndarray) -> np.ndarray:
    """
    ``p`` with exact zeros for the trailing coefficients that are round-off.

    An integrator that went through a state-space model comes back as a pole
    at about eps times the fastest one. The test is relative to that pole, so
    it does not depend on the unit of time, and a merely slow pole passes.

    Round-off left on top instead, ``4e-15 s³ + 5 s² + 20 s + 10``, reads as
    a root near 1e15 rad/s, beside which the 10 would look like nothing. It
    is set aside first: the constant term is then a value, not round-off.
    """
    p = np.array(p, dtype=float)
    size = np.abs(p[::-1])                            # lowest power first
    n = len(size) - 1
    least = ROUND_OFF * float(np.max(size, initial=0.0))
    if n > 1 and 0 < size[n] <= least < size[0]:
        p[1:] = strip_origin(p[1:])
        return p
    if n < 1 or not size[n]:
        return p
    with np.errstate(over="ignore", under="ignore"):
        fastest = max(float(size[m] / size[n]) ** (1.0 / (n - m))
                      for m in range(n))
        for k in range(n, 0, -1):
            if size[k] and all(
                    size[j] <= ROUND_OFF * size[k] * fastest ** (k - j)
                    for j in range(k)):
                p[len(p) - k:] = 0.0
                break
    return p


def origin_poles(tf) -> int:
    """How many poles of a SISO model are at s = 0 but for round-off: a slow
    pole, however slow, is not one."""
    if isinstance(tf, ctl.StateSpace):
        tf = ss_to_tf(tf)
    den = np.trim_zeros(np.atleast_1d(np.asarray(tf.den[0][0], float)), "f")
    den = strip_origin(den)
    return len(den) - len(np.trim_zeros(den, "b"))


def strip_root(p: list, at: int) -> tuple[list, int]:
    """
    ``p`` without its roots at ``at`` (1 or −1), and how many there were.

    ``p`` holds integers or fractions, lowest power first, so the division is
    exact; what counts as a root is judged by the rounding ``p`` came with.
    """
    weights = [abs(c) for c in p]
    count = 0
    while len(p) > 1:
        quotient, carry = [], 0
        for c in reversed(p):
            carry = c + at * carry
            quotient.append(carry)
        rest = quotient.pop()
        # The round-off in the count-th derivative at ``at``.
        if abs(rest) > ROUND_OFF * float(sum(
                w * math.comb(k, count) for k, w in enumerate(weights))):
            break
        p, count = quotient[::-1], count + 1
    return p, count


def pole_info(p: complex) -> PoleInfo:
    """Compute rich info for a single pole."""
    r, im = float(p.real), float(p.imag)
    wn = float(abs(p))
    if wn < 1e-14:
        zeta = float('nan')
        kind = "integrator"
    else:
        zeta = -r / wn
        if abs(im) < 1e-8 * wn:
            kind = "real-stable" if r < 0 else "real-unstable"
        else:
            kind = "complex-stable" if r < 0 else "complex-unstable"
        if abs(r) < 1e-10 * min(1.0, wn) and im:
            kind = "oscillator"

    tau = (-1.0 / r) if abs(r) > 1e-10 * min(1.0, wn) else float('inf')
    return PoleInfo(
        value=p, real=r, imag=im, wn=wn, zeta=zeta, tau=tau,
        stable=r < 0,
        oscillatory=abs(im) > 1e-8 * wn,
        kind=kind,
    )


def analyse(tf: ctl.TransferFunction) -> SystemInfo:
    """Return a comprehensive SystemInfo for a TF."""
    poles = [pole_info(p) for p in ctl.poles(tf)]
    zeros_raw = list(ctl.zeros(tf))
    stable = all(p.stable for p in poles)

    dc = dc_gain(tf)

    # System type = multiplicity of root s=0 in denominator
    sys_type = _count_zero_poles(tf)

    # Minimum phase = all zeros in OLHP
    min_phase = all(z.real < 0 for z in zeros_raw) if zeros_raw else True

    factored = factored_str(tf)
    order = max(len(tf.den[0][0]) - 1, 0)

    return SystemInfo(
        tf=tf, poles=poles, zeros=zeros_raw,
        dc_gain=dc, system_type=sys_type, stable=stable,
        minimum_phase=min_phase, factored_str=factored, order=order,
    )


#: A pole counts as on the stability boundary within this share of its size,
#: and two of them as one double pole within the square root of rounding.
_ON_AXIS = 1e-7
_SAME_POLE = 1e-5


def stability_of_poles(poles, dt=0) -> str:
    """
    "stable", "marginally stable" or "unstable", as a course puts it.

    Marginal is a pole, or a pair, on the imaginary axis that is not repeated:
    the response neither dies out nor grows. A double one grows, so 1/s² is
    unstable. A discrete model (``dt``) is judged against the unit circle.
    """
    poles = np.atleast_1d(np.asarray(poles, dtype=complex))
    if dt:
        outside = np.abs(poles) - 1.0
        size = np.ones(len(poles))
    else:
        outside = poles.real
        size = np.abs(poles)
    if np.any(outside > _ON_AXIS * size):
        return "unstable"
    edge = poles[outside >= -_ON_AXIS * size]
    for i, pole in enumerate(edge):
        near = _SAME_POLE * max(abs(pole), 1e-300)
        if np.any(np.abs(edge[i + 1:] - pole) <= near):
            return "unstable"
    return "marginally stable" if len(edge) else "stable"


def stability(tf: ctl.TransferFunction) -> str:
    """:func:`stability_of_poles` of a model, round-off at s = 0 cleaned."""
    if isinstance(tf, ctl.StateSpace):
        return stability_of_poles(without_dust(ctl.poles(tf)) if not tf.dt
                                  else ctl.poles(tf), tf.dt)
    if tf.dt:
        return stability_of_poles(ctl.poles(tf), tf.dt)
    den = np.trim_zeros(np.atleast_1d(np.asarray(tf.den[0][0], float)), "f")
    return stability_of_poles(np.roots(strip_origin(den)))


def settles(sys) -> bool:
    """
    Whether a transient of ``sys`` dies out. A model on the edge of stability
    does not, though rounding puts its poles a little to either side.
    """
    poles = ctl.poles(sys)                      # an error if it is no model
    if ctl.isdtime(sys, strict=True):
        # Only rounding is let through: at a fast rate a slow pole that does
        # settle is as near to the circle as 1 − 1e-7.
        return bool(np.all(np.abs(poles) < 1 - 1e-12))
    if isinstance(sys, ctl.TransferFunction) \
            and sys.ninputs == sys.noutputs == 1:
        return stability(sys) == "stable"
    return stability_of_poles(without_dust(poles)) == "stable"


def without_dust(poles) -> np.ndarray:
    """An integrator among eigenvalues is round-off beside the fastest."""
    poles = np.atleast_1d(np.asarray(poles, dtype=complex))
    fastest = float(np.max(np.abs(poles), initial=0.0))
    return np.where(np.abs(poles) <= 1e-14 * fastest, 0.0, poles)


def _count_zero_poles(tf: ctl.TransferFunction) -> int:
    """Count poles at s=0 (system type)."""
    return origin_poles(tf)


# ──────────────────────────────────────────────────────────────
#  Formatting
# ──────────────────────────────────────────────────────────────

def factored_str(tf: ctl.TransferFunction,
                 var: str = 's',
                 precision: int = 4) -> str:
    """
    Return a human-readable factored representation:
    K · (s - z1)(s - z2)… / [(s - p1)(s - p2)…]
    Complex conjugate pairs are written as quadratics.
    """
    num_roots = _clean_roots(ctl.zeros(tf))
    den_roots = _clean_roots(ctl.poles(tf))
    # Leading gain = ratio of leading coefficients
    num_coeffs = tf.num[0][0]
    den_coeffs = tf.den[0][0]
    if len(den_coeffs) == 0 or den_coeffs[0] == 0:
        return str(tf)
    gain = num_coeffs[0] / den_coeffs[0]

    def fmt_num(v: float, prec: int) -> str:
        """Format a number, dropping trailing zeros."""
        return f"{v:.{prec}g}"

    fastest = max((abs(r) for r in num_roots + den_roots), default=0.0)

    def roots_to_factors(roots: list[complex]) -> str:
        used = [False] * len(roots)
        parts: list[str] = []
        for i, r in enumerate(roots):
            if used[i]:
                continue
            # Find conjugate pair
            if abs(r.imag) > 1e-6 * abs(r):
                conj_idx = None
                for j in range(i + 1, len(roots)):
                    if not used[j] and abs(roots[j] - r.conjugate()) < 1e-6 * abs(r):
                        conj_idx = j
                        break
                if conj_idx is not None:
                    used[i] = used[conj_idx] = True
                    # (s - r)(s - r*) = s² - 2·Re(r)·s + |r|²
                    a = -2 * r.real
                    b = abs(r) ** 2
                    s_term = f"({var}²"
                    if abs(a) > 1e-8 * abs(r):
                        s_term += f" {'+' if a >= 0 else '-'} {fmt_num(abs(a), precision)}{var}"
                    s_term += f" + {fmt_num(b, precision)}"
                    parts.append(s_term + ")")
                    continue
            # Real root
            used[i] = True
            if abs(r) <= 1e-12 * fastest:
                parts.append(var)
            else:
                sign = '+' if -r.real >= 0 else '-'
                parts.append(f"({var} {sign} {fmt_num(abs(r.real), precision)})")
        return _collapse_powers(parts) if parts else "1"

    num_str = roots_to_factors(num_roots)
    den_str = roots_to_factors(den_roots)
    gain_str = fmt_num(gain, precision)

    gain_part = "" if abs(gain - 1.0) < 1e-8 else gain_str + " · "

    if num_str == "1" and not gain_part:
        top = "1"
    else:
        top = gain_part + num_str if num_str != "1" else gain_str

    # A constant is a constant — "1 / 1" and "2.5 / 1" read as mistakes.
    if den_str == "1":
        return top
    return f"{top} / {den_str}"


def _clean_roots(roots, tol: float = 1e-4) -> list[complex]:
    """
    Snap numerically-real roots onto the real axis, and round near-equal ones
    together, for display.

    ``np.roots`` splits a repeated real root into a near-conjugate cluster:
    the triple root of ``(s+1)³`` comes back as ``-1 ± 5.7e-6j`` plus
    ``-1.000007``. Without this, the factored form of ``1/(s+1)³`` prints as
    ``(s² + 2s + 1)(s + 1)`` — correct arithmetic, unreadable algebra. The
    error in an ``m``-fold root grows like ``eps^(1/m)``, so the tolerance has
    to be far looser than machine precision.

    Display only — analysis keeps the raw roots.
    """
    cleaned: list[complex] = []
    for r in np.atleast_1d(roots):
        r = complex(r)
        if abs(r.imag) < tol * abs(r):
            r = complex(r.real, 0.0)
        cleaned.append(r)

    # Merge clusters so repeated roots compare equal and collapse to a power.
    merged: list[complex] = []
    for r in cleaned:
        for seen in merged:
            if abs(r - seen) <= tol * abs(seen):
                r = seen
                break
        merged.append(r)
    return merged


def _collapse_powers(parts: list[str]) -> str:
    """
    ``(s+1)(s+1)(s)(s)`` → ``(s+1)² s²``.

    Repeated factors are common (a double integrator, a critically damped
    pair) and writing them out is noise, not information.
    """
    out: list[str] = []
    i = 0
    while i < len(parts):
        j = i
        while j < len(parts) and parts[j] == parts[i]:
            j += 1
        count = j - i
        out.append(parts[i] if count == 1 else parts[i] + _superscript(count))
        i = j
    # Space out bare variables so "s s" does not read as one symbol.
    return "".join(
        part if part.startswith("(") else f"{part} " for part in out
    ).strip()


def _superscript(n: int) -> str:
    digits = {"0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
              "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹"}
    return "".join(digits[ch] for ch in str(n))


def coefficients_str(tf: ctl.TransferFunction, var: str = 's') -> str:
    """Return TF as 'num_poly / den_poly' string."""
    def poly_str(coeffs: np.ndarray) -> str:
        terms = []
        n = len(coeffs) - 1
        # Round-off is small next to what the fastest root makes of a term.
        pace = float(np.abs(np.roots(coeffs)).max(initial=0.0)) or 1.0
        sizes = np.abs(coeffs) / pace ** np.arange(n + 1.0)
        for i, c in enumerate(coeffs):
            power = n - i
            if sizes[i] <= 1e-14 * sizes.max():
                continue
            c_str = f"{c:.4g}" if abs(c - 1.0) > 1e-8 or power == 0 else ""
            if power == 0:
                terms.append(f"{c:.4g}")
            elif power == 1:
                terms.append(f"{c_str}{var}")
            else:
                terms.append(f"{c_str}{var}^{power}")
        return " + ".join(terms) if terms else "0"

    n = poly_str(tf.num[0][0])
    d = poly_str(tf.den[0][0])
    return f"({n}) / ({d})"


# ──────────────────────────────────────────────────────────────
#  Helpers
# ──────────────────────────────────────────────────────────────

def _sympy_poly_to_coeffs(poly_expr: sp.Expr, var: sp.Symbol) -> list[float]:
    """Convert a sympy polynomial expression to a coefficient list (high→low)."""
    poly = sp.Poly(sp.expand(poly_expr), var)
    return [float(c) for c in poly.all_coeffs()]


# ──────────────────────────────────────────────────────────────
#  Preset library (useful for demos and quick starts)
# ──────────────────────────────────────────────────────────────

PRESETS: dict[str, tuple[str, ctl.TransferFunction]] = {
    "first_order":        ("K/(τs+1)",     first_order(1.0, 1.0)),
    "second_order_under": ("ωn²/(s²+2ζωns+ωn²)",  second_order(1.0, 0.3, 1.0)),
    "second_order_crit":  ("ωn²/(s+ωn)²", second_order(1.0, 1.0, 1.0)),
    "second_order_over":  ("ωn²/(s²+2ζωns+ωn²)",  second_order(1.0, 2.0, 1.0)),
    "integrator":         ("K/s",          integrator(1.0)),
    "double_integrator":  ("K/s²",         ctl.TransferFunction([1], [1, 0, 0])),
    "non_min_phase":      ("(-s+1)/(s+1)", ctl.TransferFunction([-1, 1], [1, 1])),
    "unstable_first":     ("1/(s-1)",      ctl.TransferFunction([1], [1, -1])),
}
