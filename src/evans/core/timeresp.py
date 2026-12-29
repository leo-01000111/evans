"""
Time-domain response computation and metrics.
=============================================
Step, impulse, ramp responses with full metric extraction:
Mp, tp, ts (±2% and ±5%), tr (10–90% and 0–100%), Mu, y_inf, DC gain.
Also supports parameter sweeps for multi-curve overlay plots.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

import control as ctl
import numpy as np

from ..numerics import to_ss
from .tf_utils import dc_gain, stability_of_poles, strip_origin, without_dust

# ──────────────────────────────────────────────────────────────
#  Result dataclasses
# ──────────────────────────────────────────────────────────────

@dataclass
class TimeResponse:
    """Raw time-response data from one simulation."""
    t:          np.ndarray   # time vector
    y:          np.ndarray   # output (may be multi-row for multi-output)
    label:      str = ""
    input_type: str = "step"  # "step", "impulse", "ramp", "initial"
    amplitude:  float = 1.0
    metadata:   dict = field(default_factory=dict)


@dataclass
class StepMetrics:
    """
    Standard step-response metrics.
    All times in seconds; undefined values are NaN.
    """
    y_inf:       float    # DC gain / steady-state value
    dc_gain:     float    # = y_inf for unit step
    Mp_pct:      float    # percent overshoot  (nan if no overshoot)
    tp:          float    # peak time           (nan if monotone)
    Mu_abs:      float    # absolute undershoot (nan if none)
    tr_1090:     float    # 10% → 90% rise time (nan if non-monotone)
    tr_0100:     float    # 0% → 100% rise time (first crossing)
    ts_2pct:     float    # settling time ±2%
    ts_5pct:     float    # settling time ±5%
    y_max:       float    # absolute peak value
    steady_state_error: float  # 1 − y_inf  (for unit step)

    def as_dict(self) -> dict[str, float]:
        return {
            "y∞ (steady state)":     self.y_inf,
            "DC gain":               self.dc_gain,
            "Overshoot Mp (%)":      self.Mp_pct,
            "Peak time tp (s)":      self.tp,
            "Undershoot Mu":         self.Mu_abs,
            "Rise time tr 10–90%":   self.tr_1090,
            "Rise time tr 0–100%":   self.tr_0100,
            "Settling time ts ±2%":  self.ts_2pct,
            "Settling time ts ±5%":  self.ts_5pct,
            "Steady-state error":    self.steady_state_error,
        }


# ──────────────────────────────────────────────────────────────
#  Response computation
# ──────────────────────────────────────────────────────────────

def _auto_tspan(tf: ctl.TransferFunction, n_pts: int = 2000) -> np.ndarray:
    """
    A time window that actually frames the transient.

    The span is driven by the **settling time** of the slowest stable mode:
    a pole at ``−σ`` decays as ``e^{−σt}``, so it is within 2% of its final
    value after roughly ``4/σ``. Showing ``~1.4×`` that puts the interesting
    part across the plot with a little steady state for context.

    v1 used ``50/σ`` — twelve times the settling time — so a pole at −1 gave a
    50 s window and squeezed the whole response into the leftmost 5% of the
    axis. That is what every screenshot of the Time tab looked like.

    Oscillatory and unstable systems are handled separately: for a lightly
    damped pair the envelope, not the real part, sets the useful window, and
    an unstable system is shown for a few time constants of its growth before
    the axis becomes useless.
    """
    poles = np.atleast_1d(ctl.poles(tf))
    dt = _sample_time_of(tf)
    if dt:
        # A discrete model is simulated on its own sample grid. Its poles
        # z map to s = ln(z)/Ts, and the window is sized from those.
        with np.errstate(divide="ignore", invalid="ignore"):
            poles = np.array([np.log(complex(z)) / dt for z in poles
                              if abs(z) > 1e-12], dtype=complex)
        t_end = _window_end(poles)
        steps = int(np.clip(np.ceil(t_end / dt), 10, 100_000))
        return np.arange(steps + 1) * dt
    if len(poles) == 0:
        return np.linspace(0.0, 10.0, n_pts)
    return time_grid([tf], _window_end(poles), n_pts)


#: Samples per period of an oscillating mode and per time constant of a
#: decaying one, for as long as it lasts, and the most a grid may have.
_PER_PERIOD, _PER_TAU, _MOST = 40, 10, 40000
#: The most evenly spaced samples ``[y, t] = step(sys)`` returns.
_MOST_EVEN = 200_000


def time_grid(systems, t_end: float, n_pts: int = 2000) -> np.ndarray:
    """
    Times from 0 to ``t_end`` that show every mode of ``systems``.

    ``n_pts`` even samples when those follow the fastest mode. When they
    would step over one (a PI loop has poles at −50 ± 312j next to one at
    −0.05, whose window is 110 s), its own settling time gets as many samples
    as it needs and the even grid takes over after it. Discrete and MIMO
    models have the even grid.
    """
    even = np.linspace(0.0, t_end, n_pts)
    if n_pts < 2 or any(_sample_time_of(g) or g.ninputs * g.noutputs != 1
                        for g in systems):
        return even
    step = t_end / (n_pts - 1)
    fast = []                                  # (lasts until, sample time)
    for g in systems:
        poles = np.atleast_1d(ctl.poles(g))
        stable = [p for p in poles if p.real < 0]
        for p in poles:
            h = step
            if p.real:
                h = min(h, 1.0 / (_PER_TAU * abs(p.real)))
            if p.imag:
                h = min(h, 2 * np.pi / (_PER_PERIOD * abs(p.imag)))
            if h < step:
                lasts = t_end if p.real >= 0 else min(t_end, (
                    8.0 + 2 * (_multiplicity(p, stable) - 1)) / abs(p.real))
                fast.append((lasts, h))
    if not fast:
        return even

    ends = sorted({lasts for lasts, _ in fast} | {t_end})
    pieces = []
    start = 0.0
    for end in ends:
        if end > start:
            h = min([step, *(h for lasts, h in fast if lasts >= end)])
            pieces.append((start, end, (end - start) / h))
            start = end
    crowd = max(1.0, sum(n for *_, n in pieces) / _MOST)
    return np.concatenate([[0.0], *(
        np.linspace(a, b, int(np.ceil(n / crowd)) + 1)[1:]
        for a, b, n in pieces)])


def _sample_time_of(tf) -> float:
    """The sample time of a discrete model, 0.0 for a continuous one
    (an unspecified one, ``Ts = -1``, counts as 1)."""
    dt = getattr(tf, "dt", 0)
    if dt is True:
        return 1.0
    return float(dt) if dt else 0.0


def _multiplicity(pole, poles) -> int:
    """
    How many of ``poles`` are one repeated pole with ``pole``: the root finder
    scatters an m-fold root by about eps^(1/m), some percent for m = 10.
    """
    group = [pole]
    rest = list(poles)
    rest.remove(pole)
    for p in group:                              # grows as it is walked
        near = [q for q in rest if abs(q - p) <= 0.1 * max(abs(p), abs(q))]
        for q in near:
            rest.remove(q)
        group.extend(near)
    return len(group)


def _window_end(poles) -> float:
    """The end of the window that frames the transient of these s-plane
    poles (see :func:`_auto_tspan`)."""
    if len(poles) == 0:
        return 10.0

    edge = 1e-9 * min(1.0, max(abs(p) for p in poles))
    stable = [p for p in poles if p.real < -edge]
    unstable = [p for p in poles if p.real > edge]
    integrators = [p for p in poles if abs(p.real) <= edge]

    if unstable:
        # Show a handful of doubling times of the fastest-growing mode.
        growth = max(p.real for p in unstable)
        t_end = 7.0 / growth
    elif stable:
        # e^{-5.5} is well inside the ±2% band (about 1.4× the settling
        # time). An m-fold pole has t^(m-1) in front and needs about 2
        # time constants more for each.
        t_end = max((5.5 + 2 * (_multiplicity(p, stable) - 1)) / abs(p.real)
                    for p in stable)
        # An overshoot that can be seen (πσ/ω < 7, over 0.1 %) has its peak
        # in the window. A smaller imaginary part says nothing: a repeated
        # real pole comes out of the root finder with a tiny one.
        for p in stable:
            if abs(p.imag) * 7.0 > np.pi * abs(p.real):
                t_end = max(t_end, 1.2 * np.pi / abs(p.imag))
    elif integrators:
        t_end = 20.0                                # pure integrator: ramp away
    else:
        t_end = 10.0

    # A slow model gets as long as it needs. Only a fast oscillation that
    # hardly decays is cut off, where the samples could no longer follow it.
    fastest_swing = max((abs(p.imag) for p in poles), default=0.0)
    if fastest_swing:
        t_end = min(t_end, max(1000.0, 4000.0 * np.pi / fastest_swing))
    return float(np.clip(t_end, 1e-15, 1e15))


def _final_time_grid(sys, t):
    """A final time (``step(G, 5)``) as a grid: python-control cannot choose
    one for a model with no states."""
    if np.ndim(t) == 0 and not ctl.isdtime(sys, strict=True):
        return time_grid([sys], float(t), 500)
    return t


def _respond(kind: str, sys, t) -> tuple[np.ndarray, np.ndarray]:
    """
    ``(t, y)`` of the unit ``"step"``, ``"impulse"`` or ``"ramp"`` applied
    at 0, whatever the first of the times asked for.
    """
    if np.ndim(t):
        whole = from_zero(sys, t)
        if whole is not None:
            grid, asked, before = whole
            if sys.ninputs * sys.noutputs == 1:
                y = np.ravel(_respond(kind, sys, grid)[1])
            else:
                y = np.array([[np.ravel(_respond(kind, sys[i, j], grid)[1])
                               for j in range(sys.ninputs)]
                              for i in range(sys.noutputs)])
            y = y[..., asked]
            return np.asarray(t, float), np.where(before, 0.0, y)
    if np.ndim(t) and not ctl.isdtime(sys, strict=True) \
            and sys.ninputs == sys.noutputs == 1 and not _ordinary_speed(sys):
        # In units of the fastest pole, where the matrices keep their digits.
        pace = 2.0 ** np.round(np.log2(np.abs(ctl.poles(sys)).max()))
        y = _respond_uneven(kind, _at_pace(sys, pace),
                            np.asarray(t, float) * pace)
        return np.asarray(t, float), y * {"impulse": pace, "step": 1.0,
                                          "ramp": 1.0 / pace}[kind]
    simulate = ctl.impulse_response if kind == "impulse" else ctl.step_response
    if np.ndim(t) == 0 or ctl.isdtime(sys, strict=True) or (
            _is_even(t) and (len(t) <= 20_000      # it steps through them all
                             or sys.ninputs * sys.noutputs != 1)):
        if kind == "ramp":                     # a step through an integrator
            sys = sys * ctl.TransferFunction([1], [1, 0])
        out = simulate(to_ss(sys) if sys.ninputs == sys.noutputs == 1 else sys,
                       T=t)
        return out[0], out[1]
    return np.asarray(t, float), _respond_uneven(kind, sys, np.asarray(t, float))


def from_zero(sys, t):
    """
    ``(grid, asked, before)`` when the times ``t`` are not a run from 0, else
    None: a grid from 0 on that holds them, where they are in it, and which
    of them come before 0. A simulation takes its first time as the start, so
    one of ``2:0.5:4`` gave the response from 0 to 2. A sampled model runs
    through all its own samples, of which ``t`` may skip some.
    """
    t = np.asarray(t, dtype=float).reshape(-1)
    if not t.size or np.any(np.diff(t) <= 0):
        return None                             # an error, for others to say
    before = t < 0
    if ctl.isdtime(sys, strict=True):
        Ts = _sample_time_of(sys)
        k = np.round(t / Ts)
        if not np.allclose(k * Ts, t, rtol=1e-6, atol=1e-6 * Ts):
            return None
        k = k.astype(int)
        if k[0] == 0 and np.all(np.diff(k) == 1):
            return None
        grid = Ts * np.arange(max(k[-1], 1) + 1)
        return grid, np.maximum(k, 0), before
    if t[0] == 0:
        return None
    after = t[~before]
    if not after.size:
        return np.array([0.0, 1.0]), np.zeros(t.size, dtype=int), before
    lead = int(after[0] > 0)
    grid = np.concatenate([[0.0] * lead, after])
    asked = np.maximum(np.arange(t.size) - before.sum() + lead, 0)
    return grid, asked, before


def _ordinary_speed(sys) -> bool:
    """Whether every pole lies between 1e-4 and 1e5 rad/s (or at 0): past
    that python-control's unscaled states cost digits in the response."""
    size = np.abs(np.atleast_1d(ctl.poles(sys)))
    size = size[size > 1e-9 * size.max(initial=0.0)]
    return not size.size or bool(size.min() > 1e-4 and size.max() < 1e5)


def _at_pace(sys, pace: float):
    """``sys`` with time counted in units of ``1/pace``: ``s = pace·σ``."""
    if isinstance(sys, ctl.StateSpace):
        return ctl.ss(sys.A / pace, sys.B / pace, sys.C, sys.D)
    num, den = (np.atleast_1d(np.asarray(p[0][0], dtype=float))
                for p in (sys.num, sys.den))
    n = len(den) - 1
    return ctl.tf(num * pace ** (np.arange(len(num) - 1.0, -1.0, -1.0) - n),
                  den * pace ** (np.arange(n, -1.0, -1.0) - n))


def _is_even(t) -> bool:
    steps = np.diff(np.asarray(t, dtype=float))
    return steps.size < 2 or bool(np.allclose(steps, steps[0], rtol=1e-6,
                                              atol=0.0))


def _respond_uneven(kind: str, sys, t: np.ndarray) -> np.ndarray:
    """
    The response at the times of :func:`time_grid`, which python-control
    does not take: they are evenly spaced only piece by piece. Exact at the
    samples, by the matrix exponential of the model with its input as a state.
    """
    from scipy.linalg import expm

    from .statespace import _scaled_states
    model = to_ss(sys)
    A, B, C, D = (np.atleast_2d(np.asarray(M, dtype=float))
                  for M in (model.A, model.B, model.C, model.D))
    A, B, C = _scaled_states(A, B, C)
    n = len(A)
    M = np.zeros((n + 2, n + 2))               # states, input, its slope
    M[:n, :n], M[:n, n:n + 1], M[n, n + 1] = A, B, 1.0
    out = np.hstack([C, D, [[0.0]]])
    z = np.zeros(n + 2)
    if kind == "impulse":
        z[:n] = B[:, 0]
    else:
        z[n if kind == "step" else n + 1] = 1.0

    steps = np.diff(t)
    # Where the spacing changes (rounding aside), a new piece begins.
    cuts = np.flatnonzero(np.abs(np.diff(steps))
                          > 1e-6 * np.minimum(steps[1:], steps[:-1])) + 1
    y = [out @ z]
    for piece in np.split(np.arange(len(steps)), cuts):
        span = t[piece[-1] + 1] - t[piece[0]]
        power = expm(M * (span / len(piece)))
        block = (power @ z).reshape(-1, 1)
        while block.shape[1] < len(piece):     # x(k + m) = Φᵐ x(k)
            block = np.hstack([block, power @ block])
            power = power @ power
        block = block[:, :len(piece)]
        y.extend(out @ block)
        z = block[:, -1]
    return np.concatenate([np.atleast_1d(part) for part in y])


def even_response(compute, sys, t=None) -> TimeResponse:
    """
    ``compute(sys, t=...)`` (:func:`step_response` or another) at evenly
    spaced times, as ``[y, t] = step(sys)`` returns them and ``lsim`` takes
    them, with as many samples as it takes to show what the response does.

    A transient so fast beside the window that ``_MOST_EVEN`` samples miss it
    leaves the times uneven: the curve is right then, and a command that
    needs even ones says so.
    """
    exact = compute(sys, t=t)
    if _is_even(exact.t):
        return exact
    y = np.asarray(exact.y).ravel()
    size = float(np.ptp(y)) or 1.0
    n = 500 if t is not None else 2000
    while True:
        grid = np.linspace(0.0, float(exact.t[-1]), n)
        seen = np.interp(exact.t, grid, np.interp(grid, exact.t, y))
        if np.max(np.abs(seen - y)) <= 5e-3 * size:
            return compute(sys, t=grid)
        if n == _MOST_EVEN:
            return exact
        n = min(2 * n, _MOST_EVEN)


def step_response(
    tf: ctl.TransferFunction,
    amplitude: float = 1.0,
    t: np.ndarray | None = None,
    label: str = "",
) -> TimeResponse:
    """
    Step response scaled by ``amplitude``.

    For a stable system the exact steady-state value ``amplitude·G(0)`` is
    recorded in ``metadata['y_inf_exact']`` so that
    :func:`compute_step_metrics` need not estimate it from the tail of the
    simulation — see that function for why the estimate biases every metric.
    One that does not settle is marked ``metadata['no_final_value']``.

    With no ``t`` given the window is extended until the response has
    settled, and gets more samples where the metrics are read if it bends
    sharply there.
    """
    chosen = t is None
    if chosen:
        t = _auto_tspan(tf)
    t = _final_time_grid(tf, t)
    t_out, y_out = _respond("step", tf, t)

    meta: dict[str, Any] = {}
    poles = _response_poles(tf)
    discrete = ctl.isdtime(tf, strict=True)
    # Between two samples a continuous response goes on, a discrete one holds.
    meta["continuous"] = not discrete
    settles = (all(abs(p) < 1 - 1e-12 for p in poles) if discrete
               else stability_of_poles(poles) == "stable")
    if not settles:
        meta["no_final_value"] = True
    elif len(np.atleast_1d(ctl.poles(tf))):
        # dc_gain reads coefficients, so a state-space model asks
        # python-control instead; a MIMO gain is a matrix, and has no one value.
        if isinstance(tf, ctl.TransferFunction):
            gain = dc_gain(tf)
        else:
            gain = np.real(np.asarray(ctl.dcgain(tf), dtype=complex))
            gain = float(gain) if gain.size == 1 else float("nan")
        if np.isfinite(gain):
            meta["y_inf_exact"] = float(gain) * amplitude
            if chosen and gain and not discrete \
                    and tf.ninputs * tf.noutputs == 1:
                t_out, y_out = _framed(tf, t_out, y_out, float(gain))

    return TimeResponse(
        t=t_out, y=y_out * amplitude,
        label=label or "step", input_type="step", amplitude=amplitude,
        metadata=meta,
    )


def _framed(tf, t, y, y_inf: float) -> tuple[np.ndarray, np.ndarray]:
    """
    The step response ``y`` with a window and samples that fit it.

    The slowest pole sets the window, but a zero near it can make the
    response settle well after that: the window doubles until twice as long
    a one would show it in the ±2 % band and no higher peak. Then
    the crossings and the peak are looked at. Where a straight line between
    the samples is off by more than 0.1 % of the final value, 16 take the
    place of one.
    """
    y = np.asarray(y, dtype=float).ravel()
    for _ in range(6):
        end = float(t[-1])
        further = time_grid([tf], 2.0 * end, 500)
        ahead = _respond_uneven("step", tf, further)[further >= end] / y_inf
        if (np.all(np.abs(ahead - 1.0) <= 0.02)
                and np.max(ahead) <= max(1.001, np.max(y / y_inf))) \
                or len(t) > _MOST // 2:
            break
        t, y = _respond("step", tf, time_grid([tf], 2.0 * end))
        y = np.asarray(y, dtype=float).ravel()

    z = y / y_inf
    bend = np.zeros(len(t))                 # off the chord, about sample i
    bend[1:-1] = np.abs(z[1:-1] - z[:-2] - (z[2:] - z[:-2])
                        * (t[1:-1] - t[:-2]) / (t[2:] - t[:-2]))
    places = {int(np.argmax(z)), int(np.argmax(z)) + 1}
    places |= {_first_crossing(z, level) for level in (0.1, 0.9, 1.0)}
    for band in (0.02, 0.05):
        outside = np.flatnonzero(np.abs(z - 1.0) > band)
        places |= {int(outside[-1]) + 1} if outside.size else set()
    extra = [np.linspace(t[i - 1], t[i], 17)[1:-1] for i in places
             if i and i < len(t) and max(bend[i - 1], bend[i]) > 4e-3]
    if extra:
        t, y = _respond("step", tf, np.unique(np.concatenate([t, *extra])))
    return t, y


def _response_poles(tf) -> np.ndarray:
    """The poles that show in the response: a factor ``s`` that a transfer
    function's numerator and denominator share is no integrator."""
    if isinstance(tf, ctl.TransferFunction) and tf.ninputs == tf.noutputs == 1 \
            and not ctl.isdtime(tf, strict=True):
        num = np.atleast_1d(tf.num[0][0])
        den = np.atleast_1d(tf.den[0][0])
        while num.size > 1 and den.size > 1 and num[-1] == 0 and den[-1] == 0:
            num, den = num[:-1], den[:-1]
        return np.roots(strip_origin(den))
    poles = np.atleast_1d(ctl.poles(tf))
    return poles if ctl.isdtime(tf, strict=True) else without_dust(poles)


def impulse_response(
    tf: ctl.TransferFunction,
    amplitude: float = 1.0,
    t: np.ndarray | None = None,
    label: str = "",
) -> TimeResponse:
    """Compute impulse response scaled by amplitude."""
    if t is None:
        t = _auto_tspan(tf)
    t = _final_time_grid(tf, t)
    t_out, y_out = _respond("impulse", tf, t)
    return TimeResponse(
        t=t_out, y=y_out * amplitude,
        label=label or "impulse", input_type="impulse", amplitude=amplitude,
    )


def ramp_response(
    tf: ctl.TransferFunction,
    slope: float = 1.0,
    t: np.ndarray | None = None,
    label: str = "",
) -> TimeResponse:
    """
    Compute ramp response y(t) for input u(t) = slope·t.
    Implemented via step response of tf/s.
    """
    if t is None:
        t = _auto_tspan(tf)
    try:
        t_out, y_out = _respond("ramp", tf, t)
    except Exception:  # noqa: BLE001
        # Fallback: simulate via scipy
        u = slope * t
        resp = _simulate(tf, t, u)
        return TimeResponse(t=t, y=resp, label=label or "ramp",
                            input_type="ramp", amplitude=slope)
    return TimeResponse(
        t=t_out, y=y_out * slope,
        label=label or "ramp", input_type="ramp", amplitude=slope,
    )


def _simulate(tf: ctl.TransferFunction,
              t: np.ndarray, u: np.ndarray) -> np.ndarray:
    """Generic simulation via forced_response."""
    t_out, y_out = ctl.forced_response(to_ss(tf), T=t, U=u)
    return y_out


# ──────────────────────────────────────────────────────────────
#  Metrics
# ──────────────────────────────────────────────────────────────

def compute_step_metrics(resp: TimeResponse) -> StepMetrics:
    """
    Extract step-response metrics from a TimeResponse.

    A system that does not settle (unstable, or on the stability boundary)
    has none: every value is NaN, as in ``stepinfo``. Anything read off the
    end of the window would only say where the simulation stopped.
    """
    if resp.metadata.get("no_final_value"):
        return StepMetrics(*[float("nan")] * len(fields(StepMetrics)))
    t = resp.t
    y = np.asarray(resp.y).ravel()
    amp = resp.amplitude

    # --- Steady-state value ---
    # Prefer the exact amplitude·G(0) recorded by step_response(). Estimating
    # y∞ from the tail of a finite simulation biases every metric that depends
    # on it: for 1/(s+1) over a 5.5 s window the tail mean is ~0.9945, which
    # shifts the ±2% band down and reports ts = 3.68 s instead of 3.91 s. The
    # tail mean is kept only for a response given as samples, where it is the
    # best available answer.
    y_inf = resp.metadata.get("y_inf_exact")
    if y_inf is None:
        tail_start = int(0.90 * len(y))
        y_inf = float(np.mean(y[tail_start:])) if tail_start < len(y) \
            else float(y[-1])
    y_inf = float(y_inf)
    dc_gain = y_inf / amp if amp else float('nan')
    # A final value that is zero but for round-off, whatever the unit of y.
    settles_at_zero = not abs(y_inf) > 1e-12 * float(
        np.max(np.abs(y), initial=0.0))

    # A negative final value is measured on -y, the way the response goes:
    # overshoot is past y∞ away from zero, undershoot is the far side of zero.
    sign = -1.0 if y_inf < 0 and not settles_at_zero else 1.0
    z, z_inf = sign * y, sign * y_inf

    # --- Overshoot ---
    peak_idx = int(np.argmax(z))
    y_max = float(y[peak_idx])
    if not settles_at_zero:
        Mp_pct = max(0.0, (float(z[peak_idx]) - z_inf) / z_inf * 100.0)
    else:
        Mp_pct = float('nan')

    # --- Peak time ---
    tp = float(t[peak_idx]) if Mp_pct > 0.1 else float('nan')

    # --- Undershoot ---
    z_min = float(np.min(z))
    Mu_abs = abs(z_min) if z_min < 0 else float('nan')

    # --- Rise time tr 0→100% (first crossing of y_inf) ---
    # A continuous response crosses a level between two samples.
    between = bool(resp.metadata.get("continuous"))
    if not settles_at_zero:
        crossings = np.where(np.diff(np.sign(y - y_inf)))[0]
        if not len(crossings):
            tr_0100 = float('nan')
        elif between:
            tr_0100 = crossing_time(t, y, y_inf, int(crossings[0]) + 1)
        else:
            tr_0100 = float(t[crossings[0]])
    else:
        tr_0100 = float('nan')

    # --- Rise time tr 10→90% ---
    if not settles_at_zero:
        idx10 = _first_crossing(z, 0.10 * z_inf)
        idx90 = _first_crossing(z, 0.90 * z_inf)
        if idx10 is not None and idx90 is not None and between:
            tr_1090 = (crossing_time(t, z, 0.90 * z_inf, idx90)
                       - crossing_time(t, z, 0.10 * z_inf, idx10))
        elif idx10 is not None and idx90 is not None and idx90 > idx10:
            tr_1090 = float(t[idx90] - t[idx10])
        else:
            tr_1090 = float('nan')
    else:
        tr_1090 = float('nan')

    # --- Settling times ±2% and ±5% ---
    ts_2pct = _settling_time(t, y, y_inf, 0.02, between)
    ts_5pct = _settling_time(t, y, y_inf, 0.05, between)

    sse = 1.0 * amp - y_inf  # steady-state error for step input = amp

    return StepMetrics(
        y_inf=y_inf, dc_gain=dc_gain,
        Mp_pct=Mp_pct, tp=tp, Mu_abs=Mu_abs,
        tr_1090=tr_1090, tr_0100=tr_0100,
        ts_2pct=ts_2pct, ts_5pct=ts_5pct,
        y_max=y_max,
        steady_state_error=sse,
    )


def _first_crossing(y: np.ndarray, level: float) -> int | None:
    """Index of first sample where y crosses level (from below)."""
    below = y < level
    for i in range(len(below) - 1):
        if below[i] and not below[i + 1]:
            return i + 1
    return None


def crossing_time(t: np.ndarray, y: np.ndarray, level: float,
                  i: int) -> float:
    """When ``y`` goes through ``level`` between samples ``i − 1`` and ``i``,
    on the straight line that joins them."""
    rise = float(y[i] - y[i - 1])
    part = float(level - y[i - 1]) / rise if rise else 1.0
    return float(t[i - 1] + min(max(part, 0.0), 1.0) * (t[i] - t[i - 1]))


def _settling_time(t: np.ndarray, y: np.ndarray, y_inf: float, band: float,
                   between: bool = False) -> float:
    """
    Time at which y enters ±band·|y_inf| and never leaves.
    Returns t[-1] (last time point) if not settled.
    """
    if not abs(y_inf) > 1e-12 * float(np.max(np.abs(y), initial=0.0)):
        return float('nan')
    tol = band * abs(y_inf)
    in_band = np.abs(y - y_inf) <= tol
    # Walk backwards from the end to find where it last left the band
    for i in range(len(in_band) - 1, -1, -1):
        if not in_band[i]:
            # y left the band at index i; settled at i+1
            idx = i + 1
            if between and idx < len(t):
                edge = y_inf + np.copysign(tol, y[i] - y_inf)
                return crossing_time(t, y, edge, idx)
            return float(t[idx]) if idx < len(t) else float(t[-1])
    # Never left band → already settled at t[0]
    return float(t[0])


# ──────────────────────────────────────────────────────────────
#  Parameter sweep
# ──────────────────────────────────────────────────────────────

@dataclass
class SweepResult:
    """Collection of responses for different parameter values."""
    responses: list[TimeResponse]
    param_name: str
    param_values: list[float]


def parameter_sweep(
    tf_factory,                 # callable(param_value) → TransferFunction
    param_values: list[float],
    param_name: str = "K",
    response_type: str = "step",
    amplitude: float = 1.0,
    t: np.ndarray | None = None,
) -> SweepResult:
    """
    Compute step/impulse/ramp responses for a list of parameter values.

    tf_factory is a callable that takes a scalar and returns a TF.
    Example:
        sweep = parameter_sweep(
            lambda K: ctl.feedback(K * G, 1),
            param_values=[0.5, 1.0, 2.0, 5.0],
            param_name="K",
        )
    """
    responses = []
    for val in param_values:
        tf = tf_factory(val)
        label = f"{param_name} = {val:g}"
        if response_type == "step":
            resp = step_response(tf, amplitude=amplitude, t=t, label=label)
        elif response_type == "impulse":
            resp = impulse_response(tf, amplitude=amplitude, t=t, label=label)
        elif response_type == "ramp":
            resp = ramp_response(tf, slope=amplitude, t=t, label=label)
        else:
            raise ValueError(f"Unknown response_type '{response_type}'")
        responses.append(resp)
    return SweepResult(responses=responses, param_name=param_name,
                       param_values=param_values)
