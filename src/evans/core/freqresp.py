"""
Frequency-domain analysis: Bode, Nyquist, Nichols, stability margins.
======================================================================
Provides rich annotated data for every plot (gain/phase crossover
frequencies, gain margin, phase margin, delay margin, −3 dB bandwidth,
resonant peak Mr, M-circles for Nyquist and Nichols, modulus margin).

All frequency vectors are **raw ω in rad/s**. The plotting layer owns the
log-axis conversion; see :mod:`evans.ui.plots`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import control as ctl
import numpy as np

from .margins import loop_margins
from .tf_utils import dc_gain, origin_poles, ss_to_tf, stability

# ──────────────────────────────────────────────────────────────
#  Result dataclasses
# ──────────────────────────────────────────────────────────────

@dataclass
class BodeData:
    """Bode plot data with annotated margins and frequency characteristics."""
    omega:   np.ndarray     # rad/s
    mag_dB:  np.ndarray     # 20·log10|G(jω)|
    phase_deg: np.ndarray   # arg G(jω) in degrees, unwrapped
    # Margins
    gm_dB:   float    # gain margin in dB  (inf → no phase crossover)
    pm_deg:  float    # phase margin in degrees
    dm_s:    float    # delay margin in s: the least (PM mod 360°, in rad, / ω)
    #                   of all the gain crossovers
    wc:      float    # gain crossover frequency (0-dB crossing), rad/s
    w180:    float    # phase crossover frequency (−180° crossing), rad/s;
    #                   inf when that is the high-frequency limit
    # Bandwidth / closed-loop peak
    bw_3dB:  float    # −3 dB bandwidth of closed-loop T, rad/s
    bw_0dB:  float    # = wc (gain crossover), kept for clarity
    Mr:      float    # resonant peak of |T(jω)|, magnitude (not dB); NaN if |T| has no resonance
    wr:      float    # frequency at which Mr occurs, rad/s
    Ms:      float    # peak of |S(jω)| — modulus margin is 1/Ms
    ws:      float    # frequency at which Ms occurs, rad/s
    # Stability
    stable:  bool     # of the *closed loop*, from its poles where known
    stability_known: bool = True
    note:    str = ""
    #: "stable", "marginally stable" or "unstable"; empty when not known.
    verdict: str = ""

    @property
    def plot_dB(self) -> np.ndarray:
        """``mag_dB`` as a plot can show it, see :func:`plottable_dB`."""
        return plottable_dB(self.mag_dB)


@dataclass
class NyquistData:
    """Nyquist plot data (L(jω) for ω ∈ (−∞, +∞))."""
    omega:       np.ndarray   # positive ω half (0+, …)
    H_pos:       np.ndarray   # L(jω)   complex
    H_neg:       np.ndarray   # L(−jω)  complex  (conjugate of H_pos)
    encirclements: int        # N = number of CW encirclements of −1
    P:           int          # open-loop unstable poles (those on the axis
    #                           are passed on their right, so not counted)
    Z:           int          # closed-loop RHP poles  Z = N + P
    modulus_margin: float     # shortest distance |L(jω) − (−1)|
    w_modulus:   float        # frequency where that shortest distance occurs
    #                           (inf: the high-frequency limit)
    gm_dB:       float
    pm_deg:      float
    wc:          float
    w180:        float
    # M-circle contours (iso-|T| loci) in the L-plane
    m_circles: list[tuple[float, np.ndarray]]  # list of (M_value, complex_path)
    on_axis:     int = 0      # closed-loop poles on the stability boundary


@dataclass
class NicholsData:
    """Nichols chart data: open-loop phase (x) against magnitude in dB (y)."""
    omega:     np.ndarray
    mag_dB:    np.ndarray
    phase_deg: np.ndarray
    #: (M_value, Nx2 array of [phase_deg, mag_dB]) — true Nichols M-contours.
    m_circles: list[tuple[float, np.ndarray]]


# ──────────────────────────────────────────────────────────────
#  Raw frequency response
# ──────────────────────────────────────────────────────────────

def response(tf: ctl.TransferFunction,
             omega: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    ``(magnitude, phase_rad)`` of ``tf`` at each ω.

    Uses ``control.frequency_response``; the older ``control.bode(plot=False)``
    tuple return is deprecated in python-control 0.10 and emits a
    ``FutureWarning`` on every call.
    """
    fr = ctl.frequency_response(tf, omega)
    mag = np.atleast_1d(np.squeeze(fr.magnitude)).astype(float)
    phase = np.atleast_1d(np.squeeze(fr.phase)).astype(float)
    return mag, phase


# ──────────────────────────────────────────────────────────────
#  Bode
# ──────────────────────────────────────────────────────────────

def bode(
    tf: ctl.TransferFunction,
    omega: np.ndarray | None = None,
    closed_loop_tf: ctl.TransferFunction | None = None,
    sensitivity_tf: ctl.TransferFunction | None = None,
) -> BodeData:
    """
    Bode data for ``tf`` — normally the open-loop ``L(s)``.

    ``closed_loop_tf`` supplies Mr and the −3 dB bandwidth, ``sensitivity_tf``
    supplies Ms. Both are derived as ``feedback(tf, 1)`` / ``1 − T`` when not
    given, which is only right for unity feedback — so callers that have the
    exact ones (the architecture does) should pass them.
    """
    given = closed_loop_tf
    if closed_loop_tf is None:
        closed_loop_tf = _safe_unity_feedback(tf)
    if omega is None:
        omega = _auto_omega(tf, closed=given)

    mag, phase = response(tf, omega)
    mag_dB = 20.0 * np.log10(np.maximum(mag, 1e-300))
    phase_deg = _unwrapped_degrees(mag, phase)

    pm_deg, gm_dB, wpc, wgc, dm_s = _margins(tf, mag, phase_deg, omega)

    bw_3dB, Mr, wr = _closed_loop_shape(closed_loop_tf, omega)

    if sensitivity_tf is None and closed_loop_tf is not None:
        sensitivity_tf = _safe_sensitivity(tf)
    Ms, ws = _peak(sensitivity_tf, omega)

    verdict, note = _closed_loop_stability(tf, closed_loop_tf,
                                           gm_dB, pm_deg)

    return BodeData(
        omega=omega, mag_dB=mag_dB, phase_deg=phase_deg,
        gm_dB=gm_dB, pm_deg=pm_deg, dm_s=dm_s,
        wc=float(wgc), w180=float(wpc),
        bw_3dB=bw_3dB, bw_0dB=float(wgc),
        Mr=Mr, wr=wr, Ms=Ms, ws=ws,
        stable=verdict == "stable", stability_known=bool(verdict),
        note=note, verdict=verdict,
    )


#: Below this a sample is a zero on the axis itself, not a small response.
_ZERO_GAIN = 1e-12


def _unwrapped_degrees(mag: np.ndarray, phase: np.ndarray) -> np.ndarray:
    """The phase in degrees, unwrapped. Where the response is exactly zero it
    has no phase (rounding noise would add a turn), so the last one holds."""
    phase = np.array(phase, dtype=float)
    known = np.flatnonzero(mag > _ZERO_GAIN)
    if known.size and known.size < phase.size:
        last = np.searchsorted(known, np.arange(phase.size), side="right") - 1
        phase = phase[known[np.maximum(last, 0)]]
    return np.degrees(np.unwrap(phase))


def plottable_dB(mag_dB: np.ndarray) -> np.ndarray:
    """``mag_dB`` with the bottomless dip of a zero on the axis cut off a
    little below the rest of the curve, so it does not set the y-range."""
    mag_dB = np.array(mag_dB, dtype=float)
    deep = mag_dB <= 20.0 * np.log10(_ZERO_GAIN)
    if deep.any() and not deep.all():
        mag_dB[deep] = mag_dB[~deep].min() - 20.0
    return mag_dB


def stability_margins(tf) -> tuple[float, float, float, float, float, float]:
    """
    ``(pm_deg, gm_dB, w180, wc, sm, w_sm)`` of the loop ``tf``, each margin
    the one nearest to instability; ``inf`` and a NaN frequency without a
    crossing. See :func:`evans.core.margins.loop_margins` for all of them.

    ``w180`` and ``w_sm`` are ``inf`` when it is the limit at high frequency
    that comes nearest.
    """
    found = loop_margins(tf)
    (gm, w180), (pm, wc) = found.gm, found.pm
    gm_dB = float(20.0 * np.log10(gm)) if np.isfinite(gm) else float("inf")
    return pm, gm_dB, w180, wc, found.modulus, found.w_modulus


def _margins(tf, mag, phase_deg, omega):
    """
    ``(pm_deg, gm_dB, w_phase_cross, w_gain_cross, delay_margin)``.

    From :func:`~evans.core.margins.loop_margins`, which searches the exact
    rational function rather than a sampled grid, so a crossover falling
    between two samples is still found. Falls back to interpolating the
    sampled curves if that raises.
    """
    try:
        pm_deg, gm_dB, wpc, wgc, _sm, _wms = stability_margins(tf)
        return pm_deg, gm_dB, wpc, wgc, loop_margins(tf).dm[0]
    except Exception:  # noqa: BLE001
        pm_deg, gm_dB, wpc, wgc = _margins_from_samples(mag, phase_deg, omega)
        delay = np.radians(pm_deg % 360.0) / wgc if wgc > 0 else np.inf
        return pm_deg, gm_dB, wpc, wgc, float(delay)


def _margins_from_samples(mag: np.ndarray, phase_deg: np.ndarray,
                          omega: np.ndarray):
    """Interpolated crossovers from the sampled curves (fallback path)."""
    gc_idxs = np.where(np.diff(np.sign(mag - 1.0)))[0]
    if len(gc_idxs):
        wgc = _interp_zero_cross(omega, mag - 1.0, gc_idxs[0])
        pm_deg = float(180.0 + np.interp(wgc, omega, phase_deg))
    else:
        wgc, pm_deg = float("nan"), float("inf")

    ph_shifted = phase_deg + 180.0
    pc_idxs = np.where(np.diff(np.sign(ph_shifted)))[0]
    if len(pc_idxs):
        wpc = _interp_zero_cross(omega, ph_shifted, pc_idxs[0])
        mag_at_pc = float(np.interp(wpc, omega, mag))
        gm_dB = -20.0 * np.log10(mag_at_pc) if mag_at_pc > 1e-300 else float("inf")
    else:
        wpc, gm_dB = float("nan"), float("inf")

    return pm_deg, gm_dB, wpc, wgc


def _interp_zero_cross(x: np.ndarray, y: np.ndarray, idx: int) -> float:
    """Linear interpolation to find the zero crossing between idx and idx+1."""
    x1, x2 = x[idx], x[idx + 1]
    y1, y2 = y[idx], y[idx + 1]
    if abs(y2 - y1) < 1e-300:
        return float(x1)
    return float(x1 + (x2 - x1) * (-y1) / (y2 - y1))


RESONANCE_MARGIN = 1.02   # |T| peak must exceed |T(0)| by 2 % (about 0.17 dB)


def _closed_loop_shape(cl_tf, omega) -> tuple[float, float, float]:
    """``(bw_3dB, Mr, wr)`` of the closed loop, all NaN if unavailable."""
    if cl_tf is None:
        return float("nan"), float("nan"), float("nan")
    try:
        mag, _ = response(cl_tf, omega)
    except Exception:  # noqa: BLE001
        return float("nan"), float("nan"), float("nan")

    # A resonant peak exists only if the maximum of |T| is interior to the
    # sampled band and clearly above |T(0)|; a monotonic |T| has its maximum at
    # the first sample, which is not a resonance.
    Mr, wr = float("nan"), float("nan")
    peak_idx = int(np.argmax(mag))
    if 0 < peak_idx < len(mag) - 1 and mag[peak_idx] > RESONANCE_MARGIN * mag[0]:
        Mr, wr = float(mag[peak_idx]), float(omega[peak_idx])

    # −3 dB bandwidth is measured relative to the DC gain, not to 1: a loop
    # with |T(0)| = 0.5 has its −3 dB point at 0.354, not at 0.707.
    dc = float(mag[0])
    bw = float("nan")
    if dc > 1e-12 * float(np.max(mag)):
        threshold = dc / np.sqrt(2.0)
        below = np.where(mag < threshold)[0]
        if len(below) and below[0] > 0:
            i = below[0] - 1
            bw = _interp_zero_cross(omega, mag - threshold, i)
    return bw, Mr, wr


def _peak(tf, omega) -> tuple[float, float]:
    """``(peak_magnitude, frequency)`` of a transfer function."""
    if tf is None:
        return float("nan"), float("nan")
    try:
        mag, _ = response(tf, omega)
    except Exception:  # noqa: BLE001
        return float("nan"), float("nan")
    i = int(np.argmax(mag))
    return float(mag[i]), float(omega[i])


def _closed_loop_stability(L, cl_tf, gm_dB, pm_deg) -> tuple[str, str]:
    """
    Closed-loop stability verdict, empty when it is not known, and a note.

    Positive margins do **not** imply stability when the open loop already has
    RHP poles — v1 reported ``stable=True`` for ``L = 1/(s−1)`` on exactly that
    reasoning. Decide from the closed-loop poles whenever we have them, and say
    so when we cannot.
    """
    if cl_tf is not None:
        try:
            if len(np.atleast_1d(ctl.poles(cl_tf))):
                # The status bar's rule: rounding does not decide at the edge.
                return stability(cl_tf), ""
        except Exception:  # noqa: BLE001
            pass
    try:
        P = _outside(L)
    except Exception:                                      # noqa: BLE001
        return "", (
            "The poles could not be computed, so the margins alone do not "
            "say whether the closed loop is stable.")
    margins_ok = bool(gm_dB > 0 and pm_deg > 0)
    if P > 0:
        return "", (
            f"Open loop has {P} RHP pole(s): gain and phase margins alone do "
            f"not decide stability here — use the Nyquist criterion (Z = N + P)."
        )
    return "stable" if margins_ok else "unstable", ""


def _outside(sys) -> int:
    """How many poles are in the unstable region, round-off apart."""
    poles = np.atleast_1d(ctl.poles(sys))
    if ctl.isdtime(sys, strict=True):
        return int(np.sum(np.abs(poles) > 1 + 1e-7))
    return int(np.sum(poles.real > 1e-7 * np.abs(poles)))


def _safe_unity_feedback(tf):
    try:
        return ctl.feedback(tf, ctl.TransferFunction([1], [1]))
    except Exception:  # noqa: BLE001
        return None


def _safe_sensitivity(tf):
    try:
        return ctl.feedback(ctl.TransferFunction([1], [1]), tf)
    except Exception:  # noqa: BLE001
        return None


# ──────────────────────────────────────────────────────────────
#  Nyquist
# ──────────────────────────────────────────────────────────────

def nyquist(
    tf: ctl.TransferFunction,
    omega: np.ndarray | None = None,
    m_circle_values: list[float] | None = None,
) -> NyquistData:
    """
    Nyquist data for the loop TF ``L(s)``, with the encirclement count.

    The count uses the winding number of the full contour about −1, and the
    verdict ``Z = N + P`` is the Nyquist criterion.
    """
    if omega is None:
        omega = _auto_omega(tf, min_pts=2000)
    if m_circle_values is None:
        m_circle_values = [0.5, 0.707, 1.0, 1.3, 2.0, 3.0, 5.0]

    mag, phase = response(tf, omega)
    phase_deg = _unwrapped_degrees(mag, phase)
    H_pos = mag * np.exp(1j * phase)
    H_neg = np.conj(H_pos)                 # L(−jω) = conj L(jω) for real coefficients

    pm_deg, gm_dB, wpc, wgc, _dm = _margins(tf, mag, phase_deg, omega)

    # Modulus (shortest-distance) margin. Prefer the exact
    # value from the rational function; fall back to the sampled minimum.
    modulus = np.abs(H_pos + 1.0)
    i_min = int(np.argmin(modulus))
    modulus_margin = float(modulus[i_min])
    w_modulus = float(omega[i_min])
    try:
        _pm, _gm, _wpc, _wgc, sm, wms = stability_margins(tf)
        if np.isfinite(sm):
            modulus_margin, w_modulus = float(sm), float(wms)
    except Exception:  # noqa: BLE001
        pass

    N, P, on_axis = _encirclements(tf)

    circles = [(m, m_circle(m)) for m in m_circle_values]

    return NyquistData(
        omega=omega, H_pos=H_pos, H_neg=H_neg,
        encirclements=N, P=P, Z=N + P,
        modulus_margin=modulus_margin, w_modulus=w_modulus,
        gm_dB=gm_dB, pm_deg=pm_deg, wc=float(wgc), w180=float(wpc),
        m_circles=circles, on_axis=on_axis,
    )


def _encirclements(tf) -> tuple[int, int, int]:
    """
    ``(N, P, on_axis)``: the clockwise encirclements of −1 by the whole
    contour, the open-loop unstable poles it encloses, and the closed-loop
    poles on the stability boundary.

    The contour passes to the right of poles on the axis, so those are not
    enclosed. Counting the turns of the sampled curve cannot see the arcs
    this makes at infinity, nor what lies beyond the grid; the argument
    principle gives the same count exactly: ``N = Z − P``, with ``Z`` the
    unstable zeros of ``1 + L``.
    """
    discrete = bool(ctl.isdtime(tf, strict=True))
    if isinstance(tf, ctl.StateSpace):
        tf = ss_to_tf(tf)
    num = np.atleast_1d(np.asarray(tf.num[0][0], dtype=float))
    den = np.atleast_1d(np.asarray(tf.den[0][0], dtype=float))
    P, _ = _count_roots(den, discrete)
    Z, on_axis = _count_roots(np.polyadd(num, den), discrete)
    return Z - P, P, on_axis


def _count_roots(poly: np.ndarray, discrete: bool) -> tuple[int, int]:
    """How many roots are unstable, and how many are on the boundary but for
    round-off (a repeated root there is found only to about ``eps**(1/n)``)."""
    poly = np.trim_zeros(np.asarray(poly, dtype=float), "f")
    if poly.size < 2:
        return 0, 0
    unstable = boundary = 0
    tiny = 64 * np.finfo(float).eps
    for r in np.roots(poly):
        if discrete:
            at = r / abs(r) if r else 0.0
            outside = abs(r) > 1
        else:
            at = 1j * r.imag
            outside = r.real > 0
        near = (not discrete or r) and abs(r - at) <= 1e-4 * max(1.0, abs(r))
        if near and abs(np.polyval(poly, at)) \
                <= tiny * np.polyval(np.abs(poly), abs(at)):
            boundary += 1
        elif outside:
            unstable += 1
    return unstable, boundary


def nyquist_radius(curves) -> float | None:
    """
    How far from the origin to show the Nyquist ``curves``, a list of
    ``(x, y)``, or None for all of it.

    A loop with an integrator runs off to infinity, and showing all of the
    curve squeezes what matters, the part near −1, into a point.
    """
    reach = [np.hypot(np.asarray(x, float), np.asarray(y, float))
             for x, y in curves if len(x)]
    if not reach:
        return None
    crossing = 1.0
    for x, y in curves:
        x, y = np.asarray(x, float), np.asarray(y, float)
        turns = np.flatnonzero((y[:-1] * y[1:] < 0) & (x[:-1] < 0))
        crossing = max([crossing, *(r for r in np.abs(x[turns]) if r < 50)])
    radius = 3.0 * crossing
    return radius if max(np.nanmax(r) for r in reach) > 5 * radius else None


def m_circle(M: float, n: int = 400) -> np.ndarray:
    """
    The locus ``|L/(1+L)| = M`` in the ``L``-plane.

    A circle centred at ``(−M²/(M²−1), 0)`` with radius ``M/|M²−1|``; for
    ``M = 1`` it degenerates to the vertical line ``Re L = −½``.
    """
    if abs(M - 1.0) < 1e-8:
        return -0.5 + 1j * np.linspace(-10, 10, n)
    theta = np.linspace(0, 2 * np.pi, n)
    centre = -M ** 2 / (M ** 2 - 1.0)
    radius = abs(M / (M ** 2 - 1.0))
    return centre + radius * np.exp(1j * theta)


# ──────────────────────────────────────────────────────────────
#  Nichols
# ──────────────────────────────────────────────────────────────

def nichols(
    tf: ctl.TransferFunction,
    omega: np.ndarray | None = None,
    m_circle_values: list[float] | None = None,
) -> NicholsData:
    """Nichols chart: open-loop phase (x) against open-loop magnitude in dB (y)."""
    if omega is None:
        omega = _auto_omega(tf, min_pts=1000)
    if m_circle_values is None:
        m_circle_values = [0.25, 0.5, 0.707, 1.0, 1.3, 2.0, 3.0, 6.0]

    mag, phase = response(tf, omega)
    mag_dB = 20.0 * np.log10(np.maximum(mag, 1e-300))
    phase_deg = _unwrapped_degrees(mag, phase)

    circles = [(M, nichols_m_contour(M)) for M in m_circle_values]
    return NicholsData(omega=omega, mag_dB=mag_dB, phase_deg=phase_deg,
                       m_circles=circles)


def nichols_m_contour(M: float, n: int = 721) -> np.ndarray:
    """
    The true constant-|T| contour in Nichols coordinates.

    v1 took the Nyquist M-circle and read off its own phase and magnitude,
    which traces a different curve entirely. The contour is found properly
    here: at each open-loop phase θ, solve ``|L/(1+L)| = M`` for ``x = |L|``::

        x²(1 − M²) − 2M²·cos θ·x − M² = 0

    and keep the positive root. For ``M > 1`` both roots are positive
    wherever either is, and the contour is a closed loop round the
    critical point: the larger root is its upper half, the smaller its
    lower, and keeping only one left an open arc. Returns an ``N×2`` array
    of ``[phase_deg, mag_dB]``, with NaN rows separating disjoint branches so
    a plot does not join them with a stray line.
    """
    theta_deg = np.linspace(-359.0, -1.0, n)
    theta = np.radians(theta_deg)
    cos_t = np.cos(theta)

    if M > 1.0:
        a, c = 1.0 - M ** 2, -M ** 2
        b = -2.0 * M ** 2 * cos_t
        disc = b * b - 4 * a * c
        # The roots share a sign (their product is positive): both positive
        # only where cos θ < 0, i.e. on the critical point's side.
        ok = (disc >= 0) & (cos_t < 0)
        if not ok.any():
            return np.empty((0, 2))
        sq = np.sqrt(disc[ok])
        upper = (-b[ok] - sq) / (2 * a)          # a < 0: this is the larger
        lower = (-b[ok] + sq) / (2 * a)
        phase = np.concatenate([theta_deg[ok], theta_deg[ok][::-1],
                                theta_deg[ok][:1]])
        x = np.concatenate([upper, lower[::-1], upper[:1]])
        return np.column_stack([phase, 20.0 * np.log10(x)])

    out: list[tuple[float, float]] = []
    a = 1.0 - M ** 2
    for td, ct in zip(theta_deg, cos_t, strict=True):
        b = -2.0 * M ** 2 * ct
        c = -M ** 2
        if abs(a) < 1e-12:                      # M = 1 → linear in x
            if abs(b) < 1e-12:
                continue
            roots = [-c / b]
        else:
            disc = b * b - 4 * a * c
            if disc < 0:
                out.append((np.nan, np.nan))    # branch gap
                continue
            sq = np.sqrt(disc)
            roots = [(-b + sq) / (2 * a), (-b - sq) / (2 * a)]
        positive = [r for r in roots if r > 1e-12]
        if not positive:
            out.append((np.nan, np.nan))
            continue
        x = min(positive)
        out.append((td, 20.0 * np.log10(x)))

    return np.array(out, dtype=float) if out else np.empty((0, 2))


def nichols_n_contour(phi_deg: float, n: int = 721) -> np.ndarray:
    """
    The constant-``arg T`` contour in Nichols coordinates, ``ngrid``'s
    other family.

    With ``L = x·e^{jθ}``, ``1/T = 1 + 1/L``, and ``arg T = φ`` asks that
    ``(1 + e^{−jθ}/x)·e^{jφ}`` be real and positive, so::

        x = −sin(φ − θ) / sin φ

    The root also satisfies ``arg T = φ + 180°``; those points belong to the
    other contour and are dropped. Same ``N×2`` ``[phase_deg, mag_dB]``
    layout as :func:`nichols_m_contour`, NaN rows between branches.
    """
    phi = np.radians(phi_deg)
    if abs(np.sin(phi)) < 1e-9:                 # 0° and ±180°: straight lines
        return np.empty((0, 2))
    theta_deg = np.linspace(-359.5, -0.5, n)
    theta = np.radians(theta_deg)
    x = -np.sin(phi - theta) / np.sin(phi)
    with np.errstate(divide="ignore", invalid="ignore"):
        L = x * np.exp(1j * theta)
        T = L / (1.0 + L)
        off = np.abs(np.angle(T * np.exp(-1j * phi)))
        mag_dB = 20.0 * np.log10(x)
    keep = (x > 1e-12) & (off < 1e-6)
    pts = np.column_stack([theta_deg, mag_dB])
    pts[~keep] = np.nan
    return pts


# ──────────────────────────────────────────────────────────────
#  Helpers
# ──────────────────────────────────────────────────────────────

def _auto_omega(tf: ctl.TransferFunction,
                min_pts: int = 500,
                decades_before: float = 2.0,
                decades_after:  float = 2.0,
                closed=None) -> np.ndarray:
    """
    Frequency grid spanning the system's features with margin either side.

    The features are the poles and zeros, and the poles of the closed loop
    (unity feedback, and ``closed`` when given): at high gain the crossover
    lies far above them. A lightly damped one gets points of its own, since
    an even grid steps over a sharp resonance or notch.

    A discrete model's poles and zeros are mapped to the s-plane first
    (``ln(z)/Ts``) for their frequencies, and the grid stops at the Nyquist
    frequency ``π/Ts``: above it the response only repeats, mirrored.
    """
    poles = np.atleast_1d(ctl.poles(tf)).astype(complex)
    zeros = np.atleast_1d(ctl.zeros(tf)).astype(complex)
    loop = _closed_loop_poles(tf, closed)
    w_nyquist = None
    if ctl.isdtime(tf, strict=True):
        ts = 1.0 if tf.dt is True else float(tf.dt)
        w_nyquist = np.pi / ts
        with np.errstate(divide="ignore", invalid="ignore"):
            poles = np.log(poles[np.abs(poles) > 1e-12]) / ts
            zeros = np.log(zeros[np.abs(zeros) > 1e-12]) / ts
            loop = np.log(loop[np.abs(loop) > 1e-12]) / ts
    sizes = np.abs(np.concatenate([poles, zeros]))
    # A root at the origin comes back as round-off beside the others.
    freqs = list(sizes[sizes > 1e-6 * min(1.0, sizes.max(initial=0.0))])
    if freqs:
        w_lo = min(freqs) / 10 ** decades_before
        w_hi = max(freqs) * 10 ** decades_after
    else:
        w_lo, w_hi = 1e-2, 1e3
    # The margins stop at 1e-4 and 1e6 rad/s, unless a feature is out there.
    slowest, fastest = min(freqs, default=1.0), max(freqs, default=1.0)
    w_lo = max(w_lo, min(1e-4, slowest / 10))
    w_hi = min(max(w_hi, w_lo * 10), max(1e6, fastest * 10))
    reach = [abs(p) for p in loop
             if min(1e-6, slowest / 100) < abs(p) < max(1e8, fastest * 100)]
    if reach and min(reach) < 3 * w_lo:
        w_lo = max(min(reach) / 10, min(1e-6, slowest / 1000))
    if reach and max(reach) > w_hi / 3:
        w_hi = max(w_hi, max(reach) * 10)
    if w_nyquist is not None:
        w_hi = w_nyquist
        w_lo = min(w_lo, w_hi / 1e3)
    grid = np.logspace(np.log10(w_lo), np.log10(w_hi), min_pts)
    extra = np.array(
        [w for r in zeros for w in _sharp_points(r, zero=True)]
        + [w for r in (*poles, *loop) for w in _sharp_points(r, zero=False)])
    if extra.size:
        extra = extra[(extra >= w_lo) & (extra <= w_hi)]
        # Never on a pole of the plant's: the response is infinite there.
        for p in poles:
            if abs(p.real) <= 1e-9 * abs(p):
                extra = extra[np.abs(extra - abs(p.imag)) > 1e-6 * abs(p)]
        grid = np.unique(np.concatenate([grid, extra]))
    # logspace's last point can round a hair above π/Ts.
    return grid if w_nyquist is None else np.minimum(grid, w_nyquist)


def _closed_loop_poles(tf, closed) -> np.ndarray:
    """The poles of the unity loop round ``tf`` and of ``closed``."""
    poles = []
    if getattr(tf, "ninputs", 1) == 1 and getattr(tf, "noutputs", 1) == 1 \
            and isinstance(tf, ctl.TransferFunction):
        poles.extend(np.roots(np.polyadd(tf.num[0][0], tf.den[0][0])))
    if closed is not None:
        poles.extend(np.atleast_1d(ctl.poles(closed)))
    return np.asarray(poles, dtype=complex)


def _sharp_points(root: complex, zero: bool) -> list[float]:
    """Where to sample round a lightly damped pole or zero; none for a well
    damped one, which the even grid follows."""
    size, damping, w = abs(root), abs(root.real), abs(root.imag)
    if not size or damping >= 0.5 * size:
        return []
    near = [w * (1 + k) for k in (-1e-2, -1e-4, 1e-4, 1e-2)]
    if damping <= 1e-9 * size:                 # on the axis itself
        return [w, *near] if zero else []
    return [w + k * damping for k in (-4, -2, -1, -0.5, 0, 0.5, 1, 2, 4)] + [
        size, float(np.sqrt(w * w - damping * damping))]


# ──────────────────────────────────────────────────────────────
#  Bandwidth and peak of a system itself
# ──────────────────────────────────────────────────────────────

def _steady_gain(sys) -> float:
    """``|G(0)|`` (``|G(1)|``): infinite with an integrator."""
    if isinstance(sys, ctl.TransferFunction):
        return abs(dc_gain(sys))
    if origin_poles(sys) and not sys.dt:
        return math.inf
    with np.errstate(all="ignore"):
        return abs(complex(np.ravel(ctl.dcgain(sys))[0]))


def bandwidth(sys, dbdrop: float = -3.0) -> float:
    """
    The first frequency at which the gain of ``sys`` falls ``dbdrop`` dB below
    its DC gain. ``inf`` if it never does, ``nan`` if the DC gain is infinite
    or zero. The console's ``bandwidth`` and the mark on a Bode plot.
    """
    dc = _steady_gain(sys)
    if not np.isfinite(dc) or dc == 0.0:
        return math.nan
    target = dc * 10 ** (dbdrop / 20)
    dt = sys.dt if ctl.isdtime(sys, strict=True) else None
    w_max = math.pi / dt if dt else None

    def gain(w) -> np.ndarray:
        w = np.atleast_1d(np.asarray(w, dtype=float))
        return np.abs(np.ravel(sys(1j * w if dt is None
                                   else np.exp(1j * w * dt))))

    # Bracket the first crossing on a dense log grid spanning every pole and
    # zero, then refine it; a grid alone would be accurate to its spacing.
    corners = np.abs(np.concatenate([ctl.poles(sys), ctl.zeros(sys)]))
    corners = corners[corners > 0]
    lo = (corners.min() if corners.size else 1.0) / 1e3
    hi = w_max or (corners.max() if corners.size else 1.0) * 1e3
    if lo >= hi:
        lo = hi / 1e6
    omega = np.logspace(np.log10(lo), np.log10(hi), 4000)
    if dt:
        omega = omega[omega <= w_max]
    below = np.nonzero(gain(omega) < target)[0]
    if not below.size:
        return math.inf
    i = int(below[0])
    if i == 0:
        return float(omega[0])
    from scipy.optimize import brentq

    return float(brentq(lambda w: float(gain(w)[0]) - target,
                        omega[i - 1], omega[i], xtol=1e-14, rtol=1e-12))


def gain_is_bounded(sys) -> bool:
    """
    Whether ``|G|`` has a largest value over frequency. It has none with a
    pole on the axis (an integrator, an undamped pair) or with more zeros
    than poles: a peak read off a plot would then be the plot's own edge.
    """
    if not np.isfinite(_steady_gain(sys)):
        return False
    if isinstance(sys, ctl.TransferFunction):
        num, den = (np.trim_zeros(np.atleast_1d(np.asarray(c[0][0], float)), "f")
                    for c in (sys.num, sys.den))
        if not sys.dt and num.size > den.size:
            return False
    poles = np.atleast_1d(ctl.poles(sys))
    if sys.dt:                                  # at z = 1 the DC gain told
        poles = poles[np.abs(poles - 1) > 1e-6]
        return not np.any(np.abs(np.abs(poles) - 1) < 1e-9)
    turning = poles[np.abs(poles.imag) > 0]
    return not np.any(np.abs(turning.real) <= 1e-9 * np.abs(turning))
