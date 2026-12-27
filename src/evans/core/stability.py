"""
Stability analysis: Routh table, Nyquist criterion, root locus.
================================================================
Routh is implemented symbolically (sympy) so the user can enter a
free parameter K and the table shows which column entries change sign.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import control as ctl
import numpy as np
import sympy as sp
from scipy.optimize import brentq

# ──────────────────────────────────────────────────────────────
#  Routh table
# ──────────────────────────────────────────────────────────────

@dataclass
class RouthResult:
    """Result of Routh-Hurwitz analysis."""
    table:          list[list]    # 2-D list (sympy exprs or floats)
    poly_coeffs:    list          # input characteristic polynomial coefficients
    n_sign_changes: int           # number of sign changes in first column
    n_rhp_poles:    int           # = n_sign_changes
    stable:         bool
    K_stable_range: str           # human-readable range of K for stability
    first_col:      list          # first column of table (sympy expressions)
    is_symbolic:    bool          # True if K is a free parameter
    symbol:         sp.Symbol | None
    n_jw_poles:     int = 0       # roots on the jω axis (from a zero row)


def routh_table(
    char_poly_coeffs: list,       # highest-power first, may contain sympy expr
    symbol: sp.Symbol | None = None,
) -> RouthResult:
    """
    Build the Routh array for characteristic polynomial a_n s^n + … + a_0.

    coeffs may be a mix of floats and sympy expressions containing `symbol`.
    If symbol is None, coefficients are treated as pure numbers.
    """
    # Convert to sympy if needed
    coeffs = [sp.sympify(c) for c in char_poly_coeffs]
    if symbol is None:          # exact arithmetic, so a zero is a zero
        coeffs = [sp.nsimplify(c, rational=True) for c in coeffs]
    while len(coeffs) > 1 and coeffs[0] == 0:
        coeffs = coeffs[1:]
    n = len(coeffs) - 1  # polynomial degree

    # Build Routh array (n+1 rows × ceil((n+1)/2) cols)
    cols = (n + 2) // 2
    arr = [[sp.Integer(0)] * cols for _ in range(n + 1)]

    # Fill first two rows
    for i, c in enumerate(coeffs[0::2]):   # even powers
        if i < cols:
            arr[0][i] = c
    for i, c in enumerate(coeffs[1::2]):   # odd powers
        if i < cols:
            arr[1][i] = c

    # A row of zeros means the row above is an auxiliary polynomial that
    # divides the characteristic one; its roots mirror about the origin and
    # may sit on the jω axis, where the first column shows no sign change.
    # The textbook remedy: replace the zero row by the derivative of that
    # auxiliary polynomial, and count its jω-axis roots separately.
    aux_polys = []
    # A zero that leads a row that is not all zero stands as ε, a small
    # positive number, and the signs are read as ε goes to 0.
    eps = sp.Symbol("ε", positive=True)
    used_eps = False

    typical = _entry_sizes(coeffs, symbol)
    # How far off each entry may be, when the coefficients are good to a few
    # units in the last place: a small difference of large terms is not zero
    # only if it is larger than that.
    off = [[0.0] * cols for _ in range(n + 1)]
    if symbol is None:
        for i, c in enumerate(coeffs):
            off[i % 2][i // 2] = 2e-15 * abs(float(c))

    def round_off(row: int, col: int) -> float:
        a, b, c, p = (float(x) for x in (
            arr[row - 2][col + 1], arr[row - 2][0],
            arr[row - 1][col + 1], arr[row - 1][0]))
        return (off[row - 2][col + 1] + abs(c / p) * off[row - 2][0]
                + abs(b / p) * off[row - 1][col + 1]
                + abs(b * c / p / p) * off[row - 1][0]
                + 1e-16 * (abs(a) + abs(b * c / p)))

    def size(row: int, col: int = 0) -> float:
        return max(1e-12 * typical(row, col), off[row][col])

    def _fix_leading_zero(row: int) -> None:
        nonlocal used_eps
        if row < n and _is_zero(arr[row][0], size(row)) \
                and not _is_zero_row(arr[row], row, size):
            arr[row][0] = eps
            used_eps = True

    def _fix_zero_row(row: int) -> None:
        # A constant polynomial (a pure-gain loop) has one row only.
        if symbol is not None or row < 1 or row > n \
                or not _is_zero_row(arr[row], row, size) \
                or _is_zero_row(arr[row - 1], row - 1, size):
            return
        power = n - (row - 1)
        aux = [arr[row - 1][i] for i in range(cols) if power - 2 * i >= 0]
        aux_polys.append((power, aux))
        for i, c in enumerate(aux):
            arr[row][i] = c * (power - 2 * i)

    _fix_zero_row(1)
    if n:
        _fix_leading_zero(1)
    # Iteratively build remaining rows
    for row in range(2, n + 1):
        prev  = arr[row - 1]
        prev2 = arr[row - 2]
        # Leading term of previous row
        p0 = sp.simplify(prev[0]) if symbol else prev[0]
        if p0 == 0:                     # the last row: nothing follows it
            p0 = eps
            used_eps = True
        for col in range(cols - 1):
            if col + 1 < cols:
                num = prev2[col + 1] * p0 - prev2[0] * prev[col + 1]
                den = p0
                val = sp.simplify(num / den) if symbol else (num / den)
                if used_eps:
                    val = sp.cancel(sp.together(val))
                arr[row][col] = val
                if symbol is None and not used_eps:
                    off[row][col] = round_off(row, col)
            else:
                arr[row][col] = sp.Integer(0)
        _fix_zero_row(row)
        _fix_leading_zero(row)

    # First column
    first_col = [arr[row][0] for row in range(n + 1)]
    first_col_simplified = [sp.simplify(c) if symbol else c
                            for c in first_col]

    # Count sign changes in first column (numeric only for pure numeric)
    n_jw = 0
    limits = [_at_zero(c, eps) for c in first_col_simplified]
    if symbol is None:
        n_changes = _count_sign_changes_numeric(
            [0.0 if not used_eps and _is_zero(first_col[row], size(row))
             else float(sign) for row, (_, sign) in enumerate(limits)]
        )
        # A later zero row's auxiliary polynomial divides the first one,
        # so the first already holds every jω-axis root.
        if used_eps:            # ε can hide the axis roots: count them
            roots = np.roots([float(c) for c in coeffs])
            n_jw = int(sum(1 for r in roots
                           if abs(r.real) <= 1e-6 * abs(r)))
        else:
            n_jw = _jw_axis_roots(*aux_polys[0]) if aux_polys else 0
        repeated = _repeated_axis_root(coeffs)
        stable = n_changes == 0 and n_jw == 0 and not repeated
        if repeated and not n_changes:
            K_range = "unstable: repeated pole(s) on the jω axis"
        elif stable:
            K_range = "stable"
        elif n_changes:
            K_range = f"{n_changes} RHP pole(s)"
        else:
            K_range = f"marginally stable: {n_jw} pole(s) on the jω axis"
    else:
        n_changes = -1   # cannot count symbolically in general
        stable = False   # unknown
        K_range = _symbolic_stability_range(
            [value for value, _ in limits] if used_eps
            else first_col_simplified, symbol)

    return RouthResult(
        table=arr,
        poly_coeffs=char_poly_coeffs,
        n_sign_changes=max(n_changes, 0),
        n_rhp_poles=max(n_changes, 0),
        stable=stable,
        K_stable_range=K_range,
        first_col=first_col_simplified,
        is_symbolic=symbol is not None,
        symbol=symbol,
        n_jw_poles=n_jw,
    )


def _entry_sizes(coeffs: list, symbol):
    """
    ``size(row, col)``: how large an entry of the table is expected to be.

    With ``s = aσ``, ``a`` the geometric mean of the roots that are not 0,
    the coefficients are of order 1. An entry stands for a power of ``s``,
    so its own size is that power of ``a``: the coefficients of a circuit
    with poles at 1e6 rad/s run from 1 down to 1e-18, and none of them is 0.
    """
    values = [abs(complex(sp.N(c.subs(symbol, 1) if symbol else c)))
              for c in coeffs]
    n = len(values) - 1
    last = max((k for k, v in enumerate(values) if v), default=0)
    if not last or not values[0]:
        return lambda row, col=0: values[0] or 1.0
    log_a = (math.log(values[last]) - math.log(values[0])) / last
    log_c = math.log(values[0]) + n * log_a

    def size(row: int, col: int = 0) -> float:
        return math.exp(min(log_c - (n - row - 2 * col) * log_a, 700.0))
    return size


def _is_zero(entry, size: float) -> bool:
    """Zero, to a round-off of ``size``; a symbol is not."""
    entry = sp.sympify(entry)
    if entry.free_symbols:
        return sp.cancel(sp.together(entry)) == 0
    return abs(complex(sp.N(entry))) <= size


def _is_zero_row(entries: list, row: int, size) -> bool:
    """Every entry zero."""
    return all(_is_zero(c, size(row, col)) for col, c in enumerate(entries))


def _at_zero(entry, eps) -> tuple:
    """
    ``entry`` as ε → 0+: its value, and its sign from the lowest powers of ε
    (which a value that tends to 0 or to infinity still has).
    """
    entry = sp.sympify(entry)
    if not entry.has(eps):
        sign = 0 if entry.free_symbols else float(sp.sign(entry))
        return entry, sign
    num, den = sp.fraction(sp.cancel(sp.together(entry)))
    low_num = sp.Poly(num, eps).terms()[-1]
    low_den = sp.Poly(den, eps).terms()[-1]
    lead = sp.cancel(low_num[1] / low_den[1])
    order = low_num[0][0] - low_den[0][0]
    value = lead if order == 0 else sp.Integer(0) if order > 0 \
        else lead * sp.oo
    sign = 0 if lead.free_symbols else float(sp.sign(lead))
    return value, sign


def on_boundary(sys, poles) -> np.ndarray:
    """
    Which of ``poles`` are on the stability boundary but for round-off.

    An integrator discretised by ``c2d`` puts its pole at ``1 - 6e-15``. A
    pole counts as on the boundary only when the model's own polynomial (or
    ``A``) is singular at the nearest boundary point to working precision.
    """
    poles = np.atleast_1d(np.asarray(poles, dtype=complex))
    out = np.zeros(poles.shape, dtype=bool)
    discrete = bool(getattr(sys, "dt", 0))
    tiny = 64 * np.finfo(float).eps
    for k, p in enumerate(poles):
        if discrete:
            if not p or abs(abs(p) - 1) > 1e-9:
                continue
            at = p / abs(p)
        else:
            if abs(p.real) > 1e-9 * max(1.0, abs(p)):
                continue
            at = 1j * p.imag
        if isinstance(sys, ctl.StateSpace):
            A = np.asarray(sys.A, dtype=float)
            if A.size:
                # Row by row, so a fast mode does not hide a slow one.
                size = (np.abs(A) + abs(at) * np.eye(len(A))).sum(axis=1)
                M = (at * np.eye(len(A)) - A) / np.where(size, size, 1)[:, None]
                smallest = np.linalg.svd(M, compute_uv=False)[-1]
                out[k] = smallest <= tiny * len(A)
        elif isinstance(sys, ctl.TransferFunction):
            out[k] = any(
                abs(np.polyval(den, at))
                <= tiny * np.polyval(np.abs(den), abs(at))
                for row in sys.den for den in
                (np.asarray(d, dtype=float) for d in row) if len(den) > 1)
    return out


def inside_stable_region(sys, poles) -> np.ndarray:
    """Which of ``sys``'s ``poles`` are strictly stable."""
    poles = np.atleast_1d(poles)
    inside = (np.abs(poles) < 1 if getattr(sys, "dt", 0)
              else np.real(poles) < 0)
    return inside & ~on_boundary(sys, poles)


def _repeated_axis_root(coeffs: list) -> bool:
    """Whether the polynomial has a root of multiplicity two or more on the
    jω axis, which grows with time (exact: by square-free factorisation)."""
    s = sp.Symbol("s")
    poly = sp.Poly(coeffs, s)
    if poly.degree() < 2:
        return False
    for factor, multiplicity in poly.sqf_list()[1]:
        if multiplicity < 2 or factor.degree() < 1:
            continue
        roots = np.roots([float(c) for c in factor.all_coeffs()])
        if any(abs(r.real) <= 1e-6 * abs(r) for r in roots):
            return True
    return False


def _jw_axis_roots(power: int, aux: list) -> int:
    """Roots on the jω axis of an auxiliary polynomial in s of degree power."""
    coeffs = []
    for c in aux:                       # powers m, m−2, …: fill the gaps
        coeffs.extend([float(c), 0.0])
    roots = np.roots(coeffs[:power + 1])
    return int(sum(1 for r in roots
                   if abs(r.real) <= 1e-6 * abs(r)))


def routh_from_closed_loop(
    G: ctl.TransferFunction,
    K2: ctl.TransferFunction | None = None,
    symbol: sp.Symbol | None = None,
    K_sym: sp.Symbol | None = None,
) -> RouthResult:
    """
    Build Routh table for the closed-loop characteristic polynomial 1 + K·K2·G.
    If K_sym is provided, it appears symbolically in the table.
    """
    if K2 is None:
        K2 = ctl.TransferFunction([1], [1])

    L = K2 * G
    # Characteristic polynomial = den(L) + num(L)  (for unity feedback)
    num = L.num[0][0]
    den = L.den[0][0]
    # char poly = den + num (since 1 + L = 0)
    # Handle length difference
    max_len = max(len(num), len(den))
    num_pad = np.pad(num, (max_len - len(num), 0))
    den_pad = np.pad(den, (max_len - len(den), 0))
    char_poly = (den_pad + num_pad).tolist()

    if K_sym is not None:
        # Re-derive symbolically with K as a free symbol
        # num_sym = K_sym * (num part from K2*G)
        # This requires symbolic poly manipulation
        K = K_sym
        num_K = [K * c for c in num]
        max_l = max(len(num_K), len(den))
        np_K  = [sp.Integer(0)] * (max_l - len(num_K)) + [sp.sympify(c) for c in num_K]
        dp    = [sp.Integer(0)] * (max_l - len(den))   + [sp.sympify(c) for c in den]
        char_poly_sym = [a + b for a, b in zip(dp, np_K, strict=True)]
        return routh_table(char_poly_sym, symbol=K_sym)

    return routh_table(char_poly, symbol=symbol)


def _count_sign_changes_numeric(first_col: list[float]) -> int:
    """Count sign changes in a list of floats, ignoring zeros."""
    signs = [np.sign(v) for v in first_col if v]
    return sum(1 for i in range(len(signs) - 1) if signs[i] * signs[i + 1] < 0)


def _symbolic_stability_range(first_col: list, symbol: sp.Symbol) -> str:
    """
    The range of ``symbol`` for which the system is stable, like
    ``0 < K < 6`` or ``0 < K < 2 or K > 9``, or a sentence when there is none.

    Routh–Hurwitz: with a positive leading coefficient, the system is stable
    exactly when every first-column entry is positive. The entries are ratios
    of polynomials, so their signs change only at the roots of those: one gain
    tried in each interval between the roots settles the whole interval.
    """
    entries = [sp.cancel(sp.together(expr)) for expr in first_col]
    if entries[0].is_number and entries[0] < 0:  # the polynomial, times −1
        entries = [-expr for expr in entries]
    for expr in entries:
        if expr.is_number and expr <= 0:
            # A constant entry that is already non-positive: no value of the
            # free parameter can rescue it.
            return (f"Unstable for every {symbol}: the first column contains "
                    f"the constant {expr}, which is not positive.")
    entries = [expr for expr in entries if not expr.is_number]
    if not entries:
        return (f"The first column does not depend on {symbol}; "
                f"stability is independent of it.")

    try:
        parts = [sp.Poly(part, symbol) for expr in entries
                 for part in sp.fraction(expr)]
        turns = sorted({float(root.real) for poly in parts
                        for root in np.roots([float(c) for c in
                                              poly.all_coeffs()])
                        if abs(root.imag) <= 1e-9 * abs(root)})
    except (sp.PolynomialError, TypeError, ValueError) as exc:
        return (f"Could not reduce the stability conditions symbolically "
                f"({exc}). The {symbol}-dependent entries are shown in the "
                f"table.")

    def stable(gain: float) -> bool:
        at = sp.Float(gain, 30)
        return all(bool(expr.subs(symbol, at) > 0) for expr in entries)

    beyond = max((abs(turn) for turn in turns), default=0.0) or 1.0
    edges = [-math.inf, *turns, math.inf]
    ranges: list[tuple[float, float]] = []
    for low, high in itertools.pairwise(edges):
        if high - low <= 1e-7 * max(abs(low), abs(high)) < math.inf:
            continue                    # the same root, from two entries
        inside = (0.0 if math.isinf(low) and math.isinf(high)
                  else high - beyond if math.isinf(low)
                  else low + beyond if math.isinf(high)
                  else (low + high) / 2)
        if not stable(inside):
            continue
        if ranges and ranges[-1][1] == low and stable(low):
            ranges[-1] = (ranges[-1][0], high)
        else:
            ranges.append((low, high))

    if not ranges:
        return f"No value of {symbol} makes the system stable."
    if ranges == [(-math.inf, math.inf)]:
        return f"Stable for every {symbol}."
    return " or ".join(_range_text(low, high, symbol) for low, high in ranges)


def _range_text(low: float, high: float, symbol: sp.Symbol) -> str:
    def num(value: float) -> str:
        whole = round(value)
        return (f"{value:g}" if abs(value - whole) > 1e-12 * abs(value)
                else f"{whole}")

    if math.isinf(low):
        return f"{symbol} < {num(high)}"
    if math.isinf(high):
        return f"{symbol} > {num(low)}"
    return f"{num(low)} < {symbol} < {num(high)}"


# ──────────────────────────────────────────────────────────────
#  Root locus
# ──────────────────────────────────────────────────────────────

@dataclass
class RootLocusData:
    """Root locus data for varying gain K."""
    K_values:  np.ndarray
    roots:     np.ndarray      # shape (n_K, n_poles)  complex
    K_marginal: float          # gain at which locus crosses imaginary axis
    omega_marginal: float      # crossing frequency
    n_open_loop_poles: int
    n_open_loop_zeros: int
    # Asymptotes (for n_poles > n_zeros)
    asymptote_angles: list[float]   # degrees
    asymptote_centroid: float       # real part


def root_locus(
    G:     ctl.TransferFunction,
    K2:    ctl.TransferFunction | None = None,
    K_min: float = 0.0,
    K_max: float | None = None,
    n_pts: int = 400,
    K_values: np.ndarray | None = None,
    smooth: bool | None = None,
) -> RootLocusData:
    """
    Root locus of ``1 + K·L(s) = 0`` with ``L = K₂·G``, for K in [K_min, K_max].

    ``K_values`` gives the gains outright instead, as ``rlocus(G, k)`` does.
    ``smooth`` adds gains where the poles move fast, so the curve is not a
    polygon there; the default is to do so unless the gains were given.

    Branches are tracked by **continuity**, not by sorting. ``np.roots``
    returns roots in arbitrary order, so v1's ``np.sort_complex`` at each gain
    re-ordered them and produced branches that teleported between physical
    poles. Every branch was therefore discontinuous, which is why
    ``K_marginal`` came back ``nan`` for every system tested and Ziegler–
    Nichols could never find an ultimate gain.
    """
    if K2 is None:
        K2 = ctl.TransferFunction([1], [1])
    L = K2 * G

    if K_values is not None:
        K_values = np.atleast_1d(np.asarray(K_values, float)).reshape(-1)
        smooth = bool(smooth)
    else:
        smooth = smooth is not False
        if K_max is None:
            K_max = _estimate_max_K(L)
        K_values = np.linspace(K_min, K_max, n_pts)

    num_coeffs = np.atleast_1d(L.num[0][0])
    den_coeffs = np.atleast_1d(L.den[0][0])
    max_len = max(len(num_coeffs), len(den_coeffs))
    num_pad = np.pad(num_coeffs, (max_len - len(num_coeffs), 0))
    den_pad = np.pad(den_coeffs, (max_len - len(den_coeffs), 0))

    n_poles = max(len(den_pad) - 1, 0)
    K_values, roots = _trace(den_pad, num_pad, n_poles, K_values, smooth)

    K_marginal, w_marginal = (np.nan, np.nan) if L.dt else \
        _find_marginal_gain(roots, K_values)
    # Prefer the exact imaginary-axis crossing when it can be found.
    exact = marginal_gain(L)
    if exact is not None:
        K_marginal, w_marginal = exact
    elif (still := _real_crossing_gain(L)) is not None:
        K_marginal, w_marginal = still, 0.0

    # Asymptotes
    poles_L = ctl.poles(L)
    zeros_L = ctl.zeros(L)
    n_p = len(poles_L)
    n_z = len(zeros_L)
    n_asym = n_p - n_z

    asym_angles = []
    asym_centroid = 0.0
    if n_asym > 0:
        centroid = (sum(p.real for p in poles_L) -
                    sum(z.real for z in zeros_L)) / n_asym
        asym_centroid = float(centroid)
        # sⁿ = −K·(ratio of the leading coefficients): odd multiples of
        # 180°/n, or even ones when that ratio is negative, as for a plant
        # written with a (2 − s) zero.
        first = 1 if num_coeffs[0] * den_coeffs[0] > 0 else 0
        asym_angles = [(180.0 * (2 * k + first)) / n_asym
                       for k in range(n_asym)]

    return RootLocusData(
        K_values=K_values, roots=roots,
        K_marginal=K_marginal, omega_marginal=w_marginal,
        n_open_loop_poles=n_p, n_open_loop_zeros=n_z,
        asymptote_angles=asym_angles, asymptote_centroid=asym_centroid,
    )


#: A smooth locus has no step longer than this part of its whole extent, as
#: long as that takes no more gains than ``_MOST_GAINS``.
_LONGEST_STEP = 0.01
_MOST_GAINS = 1500


def _trace(den: np.ndarray, num: np.ndarray, n_poles: int,
           gains: np.ndarray, smooth: bool) -> tuple[np.ndarray, np.ndarray]:
    """
    ``(gains, roots)`` with one column a branch. Smooth, it halves the gain
    steps over which a pole jumps: next to a breakaway point poles move as
    the square root of the gain, infinitely fast at the point itself, and an
    even spacing cuts the corner.
    """
    known: dict[float, np.ndarray] = {}

    def at(K: float) -> np.ndarray:
        if K not in known:
            found = np.roots(den + K * num)[:n_poles]
            # A branch escaped to infinity (degree dropped): pad so the array
            # stays rectangular and the others keep their identity.
            known[K] = np.concatenate([found, np.full(
                n_poles - len(found), np.nan + 0j)])
        return known[K]

    while True:
        roots = np.full((len(gains), n_poles), np.nan + 0j, dtype=complex)
        previous: np.ndarray | None = None
        for i, K in enumerate(gains):
            previous = roots[i] = _match_branches(previous, at(float(K)))
        if not smooth or n_poles == 0 or len(gains) < 2:
            return gains, roots
        finite = roots[np.isfinite(roots)]
        if not finite.size:
            return gains, roots
        extent = max(np.ptp(finite.real), np.ptp(finite.imag))
        steps = np.abs(np.diff(roots, axis=0))
        steps = np.where(np.isfinite(steps), steps, 0.0).max(axis=1)
        spread = float(gains[-1] - gains[0])
        long = np.flatnonzero((steps > _LONGEST_STEP * extent)
                              & (np.diff(gains) > 1e-7 * spread))
        if not long.size or len(gains) + long.size > _MOST_GAINS:
            return gains, roots
        gains = np.sort(np.concatenate(
            [gains, (gains[long] + gains[long + 1]) / 2]))


def _match_branches(previous: np.ndarray | None,
                    current: np.ndarray) -> np.ndarray:
    """
    Reorder ``current`` so each root continues the nearest branch of
    ``previous``.

    Uses optimal (Hungarian) assignment rather than greedy nearest-neighbour:
    where two branches approach a breakaway point, greedy matching assigns
    both to the same predecessor and the branches swap identity.
    """
    if previous is None:
        return np.asarray(current)

    prev = np.asarray(previous)
    cur = np.asarray(current)
    finite = np.isfinite(prev) & np.isfinite(cur)
    if not finite.any():
        return cur

    cost = np.abs(prev[:, None] - cur[None, :])
    cost = np.where(np.isfinite(cost), cost, 1e6)
    try:
        from scipy.optimize import linear_sum_assignment
        _, order = linear_sum_assignment(cost)
        return cur[order]
    except Exception:  # noqa: BLE001
        return cur


def marginal_gain(L: ctl.TransferFunction) -> tuple[float, float] | None:
    """
    ``(K_u, ω_u)`` where ``1 + K·L(s)`` first has roots on the imaginary
    axis — the ultimate gain and frequency the Ziegler–Nichols oscillation
    method needs.

    Substituting ``s = jω`` into ``den(s) + K·num(s) = 0`` and splitting into
    real and imaginary parts gives ``Dr + K·Nr = 0`` and ``Di + K·Ni = 0``.
    Eliminating K leaves one real polynomial, ``Dr·Ni − Di·Nr = 0``, whose
    positive real roots are the candidate ω; each is polished by Newton's
    method and K read back from ``−D(jω)/N(jω)``. Returns ``None`` when the
    locus never crosses the axis for ``K > 0`` — a genuinely valid answer,
    which the caller should report rather than treat as a failure.

    This used to hand the two equations to sympy with the coefficients made
    exact rationals. For a loop with float coefficients (a tuned PID times a
    third-order plant) the rationals had huge denominators and the solve ran
    for minutes, freezing the root-locus pane; the elimination above is the
    same answer to 1e-12 in milliseconds.

    For a sampled loop the axis is the unit circle: see
    :func:`_gain_at_unit_circle`.
    """
    if L.dt:
        return _gain_at_unit_circle(L)
    num = np.atleast_1d(np.asarray(L.num[0][0], dtype=float))
    den = np.atleast_1d(np.asarray(L.den[0][0], dtype=float))
    num_re, num_im = _split_on_axis(num)
    den_re, den_im = _split_on_axis(den)
    eliminated = np.polysub(np.polymul(den_re, num_im),
                            np.polymul(den_im, num_re))
    eliminated = np.trim_zeros(eliminated, "f")
    if eliminated.size < 2 or not np.all(np.isfinite(eliminated)):
        return None
    slope = np.polyder(eliminated)

    best: tuple[float, float] | None = None
    roots = np.roots(eliminated)
    for root in roots:
        if abs(root.imag) > 1e-6 * max(1.0, abs(root.real)):
            continue
        w = abs(float(root.real))
        if w <= 1e-13 * np.abs(roots).max():                                   # the trivial ω = 0
            continue
        for _ in range(4):                              # polish
            d = np.polyval(slope, w)
            if d == 0 or not np.isfinite(d):
                break
            step = np.polyval(eliminated, w) / d
            w -= step
            if abs(step) <= 1e-15 * abs(w):
                break
        n_jw = np.polyval(num, 1j * w)
        d_jw = np.polyval(den, 1j * w)
        if abs(n_jw) < 1e-12 * np.polyval(np.abs(num), w) \
                or abs(d_jw) < 1e-9 * np.polyval(np.abs(den), w):
            continue                    # a zero or a pole of L there: K = ∞, 0
        k = -d_jw / n_jw
        if abs(k.imag) > 1e-6 * abs(k.real):
            continue
        k_val = float(k.real)
        if k_val <= 0:
            continue
        if best is None or k_val < best[0]:             # the *first* crossing
            best = (k_val, float(w))
    return best


def _real_crossing_gain(L: ctl.TransferFunction) -> float | None:
    """
    The ``K > 0`` at which a real pole of the closed loop crosses at zero
    frequency (``s = 0``, or ``z = 1`` for a sampled loop): the least gain
    that stabilises ``1/(s − 1)``. Nothing oscillates there, so
    :func:`marginal_gain` leaves it out.
    """
    at = 1.0 if L.dt else 0.0
    num = np.atleast_1d(L.num[0][0]).astype(float)
    den = np.atleast_1d(L.den[0][0]).astype(float)
    for poly in (num, den):
        roots = np.roots(poly)
        if np.any(np.abs(roots - at) <= 1e-12 * np.abs(roots).max(initial=at)):
            return None                 # a zero or an integrator there
    above, below = float(np.polyval(num, at)), float(np.polyval(den, at))
    if not above or not below or below / above > 0:
        return None
    return -below / above


def _gain_at_unit_circle(L: ctl.TransferFunction) -> tuple[float, float] | None:
    """
    ``(K_u, ω_u)`` of a sampled loop: the smallest positive gain with a
    closed-loop pole at ``z = e^(jωT)``, ``0 < ωT ≤ π``.

    There ``K = −D(z)/N(z)`` must be real, so the sign changes of
    ``Im(D·conj N)`` around the upper half of the circle are the candidates,
    and ``z = −1`` is always one.
    """
    num = np.atleast_1d(np.asarray(L.num[0][0], dtype=float))
    den = np.atleast_1d(np.asarray(L.den[0][0], dtype=float))

    def twist(angle):
        z = np.exp(1j * angle)
        return (np.polyval(den, z) * np.conj(np.polyval(num, z))).imag

    angles = np.linspace(1e-6, np.pi - 1e-6, 4001)
    values = twist(angles)
    crossings = [np.pi]
    for i in np.flatnonzero(values[:-1] * values[1:] < 0):
        crossings.append(float(brentq(twist, angles[i], angles[i + 1],
                                      xtol=1e-14)))
    found = []
    for angle in crossings:
        z = np.exp(1j * angle)
        below = np.polyval(num, z)
        if abs(below) <= 1e-12 * np.abs(num).sum():     # a zero there: K = ∞
            continue
        gain = float((-np.polyval(den, z) / below).real)
        if gain > 0 and abs(np.polyval(den, z)) > 1e-12 * np.abs(den).sum():
            found.append((gain, angle / (1.0 if L.dt is True else L.dt)))
    return min(found, default=None)


def _split_on_axis(coeffs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    ``p(jω) = R(ω) + j·I(ω)``: the real and imaginary parts of a polynomial
    on the imaginary axis, as polynomials in ω (highest power first).
    """
    degree = len(coeffs) - 1
    real = np.zeros(len(coeffs))
    imag = np.zeros(len(coeffs))
    for index, c in enumerate(coeffs):
        power = degree - index
        # j^power cycles 1, j, −1, −j.
        real[index] = c * (1, 0, -1, 0)[power % 4]
        imag[index] = c * (0, 1, 0, -1)[power % 4]
    return real, imag


def root_locus_through(L: ctl.TransferFunction, K: float) -> RootLocusData:
    """
    :func:`root_locus`, carried on to the gain ``K`` when its own range stops
    short of it, so the closed-loop poles at ``K`` lie on the curve.
    """
    locus = root_locus(L)
    end = float(locus.K_values[-1])
    if not np.isfinite(K) or K <= end or end <= 0:
        return locus
    return root_locus(L, K_values=np.concatenate(
        [np.linspace(0.0, end, 300), np.geomspace(end, 1.05 * K, 200)[1:]]),
        smooth=True)


def _estimate_max_K(L: ctl.TransferFunction) -> float:
    """
    A gain range wide enough to show the interesting part of the locus.

    Anchored on the marginal gain when one exists (so the imaginary-axis
    crossing is always on screen), otherwise on the open-loop pole spread.
    """
    marginal = marginal_gain(L)
    if marginal is not None:
        return float(marginal[0] * 2.5)
    try:
        poles = np.atleast_1d(ctl.poles(L))
        zeros = np.atleast_1d(ctl.zeros(L))
        spread = max([abs(p) for p in poles] + [abs(z) for z in zeros] + [1.0])
        order_excess = max(len(poles) - len(zeros), 1)
        return float(max(10.0 * spread ** order_excess, 10.0,
                         2.5 * (_real_crossing_gain(L) or 0.0)))
    except Exception:  # noqa: BLE001
        return 50.0


def _find_marginal_gain(
    roots: np.ndarray,
    K_values: np.ndarray,
) -> tuple[float, float]:
    """Find the K where a root first crosses the imaginary axis."""
    for i in range(1, len(K_values)):
        for j in range(roots.shape[1]):
            r_prev = roots[i - 1, j]
            r_curr = roots[i,     j]
            if r_prev.real < 0 <= r_curr.real:
                # Linear interpolation
                alpha = -r_prev.real / (r_curr.real - r_prev.real)
                K_marg = K_values[i - 1] + alpha * (K_values[i] - K_values[i - 1])
                w_marg = abs((r_prev + alpha * (r_curr - r_prev)).imag)
                return float(K_marg), float(w_marg)
    return float('nan'), float('nan')
