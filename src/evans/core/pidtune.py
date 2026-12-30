"""
Automatic PID tuning by loop shaping — the PID Tuner's arithmetic.
==================================================================

MATLAB's PID Tuner gives you two sliders, **response time** and **transient
behaviour**, and hides what they do. They set a target crossover frequency and
a target phase margin; the tuner then picks controller gains that put the loop
exactly there.

That is what this module does, and it does it in closed form rather than by
search. At the target crossover ``ωc`` two conditions must hold:

    |C(jωc)·G(jωc)| = 1              (ωc is the gain crossover)
    ∠C(jωc) + ∠G(jωc) = −180° + φm   (the phase margin there is φm)

so the controller's required magnitude ``M = 1/|G(jωc)|`` and phase ``θ`` are
both known before any gains are chosen. A PI has exactly two free parameters,
so those two equations determine it outright. A PID has three, and the extra
freedom is spent on the classical ``Ti = 4·Td`` ratio.

The consequence worth stating: **the achieved margin is exact, not
approximate** — ``margin(C·G)`` returns the requested ``ωc`` and ``φm`` to
numerical precision. Where the design can fail it fails visibly: a PI cannot
add phase, so asking one for a crossover above the plant's own phase budget
returns an infeasible result that names the reason, rather than gains that
quietly do something else.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

import control as ctl
import numpy as np

from ..numerics import to_ss
from .freqresp import bode, response
from .tf_utils import (
    as_tf,
    lowest_term,
    origin_poles,
    stability_of_poles,
    strip_origin,
)
from .timeresp import StepMetrics, compute_step_metrics, step_response
from .tuning import PIDParams, discrete_pid_tf, pid_tf


class PIDKind(str, Enum):
    P = "P"
    PI = "PI"
    PD = "PD"
    PID = "PID"
    #: Integral only: ``pidtune`` has it, the tuners' lists do not.
    I = "I"  # noqa: E741 - MATLAB's name for the type


#: The kinds the tuners offer.
PANEL_KINDS = tuple(k for k in PIDKind if k is not PIDKind.I)


#: The ``Ti/Td`` ratio that spends a PID's third degree of freedom. Four is
#: the classical choice — it is what the Ziegler–Nichols PID rule produces
#: (``Ti = 2L``, ``Td = 0.5L``) and it keeps the two controller zeros real.
DEFAULT_TI_OVER_TD = 4.0

#: Phase margin at the two ends of the transient-behaviour slider.
PM_AGGRESSIVE = 45.0
PM_ROBUST = 75.0


def gains_text(params: PIDParams) -> str:
    """``Kp = 2   Ki = 0.5``: the gains, without those that are zero."""
    return (f"Kp = {params.Kp:.5g}"
            + (f"   Ki = {params.Ki:.5g}" if params.Ki else "")
            + (f"   Kd = {params.Kd:.5g}" if params.Kd else "")
            + (f"   Tf = {params.Tf:.5g}" if params.Tf else ""))


def pid_form(C) -> tuple[str, PIDParams] | None:
    """
    The type and gains of a controller that is ``Kp + Ki/s + Kd s/(Tf s+1)``,
    or None when it is something else (a lag, two leads).
    """
    num = np.trim_zeros(np.atleast_1d(np.asarray(C.num[0][0], float)), "f")
    den = np.trim_zeros(np.atleast_1d(np.asarray(C.den[0][0], float)), "f")
    if not num.size or C.dt:
        return None
    integral = bool(den.size > 1 and den[-1] == 0)
    lag = den[:-1] if integral else den              # Tf s + 1, times a number
    if lag.size > 2 or lag[-1] == 0 or num.size > 2 + integral:
        return None
    Tf = float(lag[0] / lag[1]) if lag.size == 2 else 0.0
    top = num if integral else np.append(num, 0.0)  # over s (Tf s + 1)
    n = np.pad(top, (3 - top.size, 0)) / lag[-1]
    Ki = float(n[2])
    Kp = float(n[1]) - Ki * Tf
    Kd = float(n[0]) - Kp * Tf
    size = float(np.max(np.abs(n)))
    Kp, Ki, Kd = (0.0 if abs(k) < 1e-12 * size else k for k in (Kp, Ki, Kd))
    if Tf < 0 or min(Kp, Ki, Kd) < 0 < max(Kp, Ki, Kd):
        return None
    name = "P" * bool(Kp) + "I" * bool(Ki) + "D" * bool(Kd)
    return name, PIDParams(Kp=Kp, Ki=Ki, Kd=Kd, Tf=Tf if Kd else 0.0)


@dataclass
class TuneResult:
    """A tuning attempt — successful or not, but always explained."""

    kind: PIDKind
    params: PIDParams
    C: ctl.TransferFunction
    L: ctl.TransferFunction
    T: ctl.TransferFunction
    target_wc: float
    target_pm_deg: float
    achieved_wc: float
    achieved_pm_deg: float
    achieved_gm_dB: float
    required_phase_deg: float
    feasible: bool
    stable: bool
    metrics: StepMetrics | None = None
    note: str = ""

    @property
    def response_time(self) -> float:
        """
        The slider's own units: roughly ``2/ωc`` seconds.

        An estimate of the closed-loop rise time from the bandwidth, exact
        only for a first-order loop. :attr:`metrics` carries the simulated
        value, which is the one to trust.
        """
        return float(2.0 / self.achieved_wc) if self.achieved_wc > 0 \
            else float("inf")

    def describe(self) -> str:
        if not self.feasible:
            return f"No {self.kind.value} controller meets this target.\n{self.note}"
        lines = [
            f"{self.kind.value}:  {gains_text(self.params)}",
            f"ωc = {self.achieved_wc:.4g} rad/s (target {self.target_wc:.4g})"
            f"    PM = {self.achieved_pm_deg:.1f}° "
            f"(target {self.target_pm_deg:.1f}°)"
            f"    GM = {self.achieved_gm_dB:.2f} dB",
        ]
        if self.metrics is not None:
            lines.append(
                f"overshoot {self.metrics.Mp_pct:.1f}%    "
                f"rise {self.metrics.tr_1090:.3g} s    "
                f"settle(±2%) {self.metrics.ts_2pct:.3g} s")
        if self.note:
            lines.append(self.note)
        return "\n".join(lines)


# ──────────────────────────────────────────────────────────────
#  The sliders
# ──────────────────────────────────────────────────────────────

def phase_margin_for(transient: float) -> float:
    """
    Transient-behaviour slider → target phase margin.

    ``0`` is aggressive (45°, fast and peaky), ``1`` is robust (75°, slow and
    smooth), and the default ``0.5`` lands on 60° — the textbook value.
    """
    b = float(np.clip(transient, 0.0, 1.0))
    return PM_AGGRESSIVE + b * (PM_ROBUST - PM_AGGRESSIVE)


#: The controller phase each structure is aimed at when it picks its own
#: crossover.
#:
#: Zero means "put the crossover where the plant already has the phase the
#: margin needs", which leaves the controller nothing to do but set the gain.
#: That is right for a PID, whose ``Ti = 4·Td`` ratio still gives it real
#: integral and derivative action there — but wrong for a PI, which would come
#: back with ``Ki ≈ 0``, a proportional controller wearing a PI's name and
#: none of its steady-state accuracy. So a PI aims a little below the neutral
#: frequency and a PD a little above, where each has something to contribute.
NEUTRAL_PHASE: dict[str, float] = {
    "P": 0.0,
    "PI": -25.0,
    "PD": +25.0,
    "PID": 0.0,
    "I": -90.0,
}


def default_crossover(G: ctl.TransferFunction, pm_deg: float = 60.0,
                      controller_phase_deg: float = 0.0) -> float:
    """
    A sensible starting crossover: where the plant's phase leaves the
    controller exactly ``controller_phase_deg`` to supply.

    With the default of zero that is where the plant *already* has the phase
    the target margin needs — the least strained place to close the loop, and
    a natural centre for the response-time slider to move around.

    Plants whose phase never reaches that value — a double integrator sits at
    −180° everywhere — fall back to the geometric mean of their non-zero pole
    and zero magnitudes, which is where their dynamics actually live.
    """
    roots = np.concatenate([np.atleast_1d(ctl.poles(G)),
                            np.atleast_1d(ctl.zeros(G))])
    sampled = ctl.isdtime(G, strict=True)
    if sampled:                 # each z is the sample of s = ln(z)/Ts
        roots = np.log(roots[np.abs(roots) > 1e-9].astype(complex)) / _period(G)
        roots = roots[np.abs(roots) * _period(G) > 1e-6]
    # As far as the plant's own speeds reach.
    fastest = float(np.abs(roots).max(initial=0.0))
    magnitudes = [abs(r) for r in roots if abs(r) > 1e-9 * fastest]
    low = min(-3.0, float(np.log10(min(magnitudes, default=1.0))) - 1.0)
    top = max(3.0, float(np.log10(max(magnitudes, default=1.0))) + 1.0)
    if sampled:                 # nothing above the Nyquist frequency
        top = min(top, float(np.log10(0.999 * np.pi / _period(G))))
        low = max(low, top - 6.0)       # below that z is 1 to the last digits
    low = min(low, top - 3.0)
    omega = np.logspace(low, top, int(np.ceil((top - low) / 6.0 * 2000)))
    _, phase = response(G, omega)
    phase_deg = np.degrees(np.unwrap(phase))
    target = -180.0 + float(pm_deg) - float(controller_phase_deg)

    crossings = np.nonzero(np.diff(np.sign(phase_deg - target)))[0]
    if len(crossings):
        i = int(crossings[0])
        x0, x1 = np.log10(omega[i]), np.log10(omega[i + 1])
        y0, y1 = phase_deg[i], phase_deg[i + 1]
        if abs(y1 - y0) > 1e-12:
            return float(10 ** (x0 + (target - y0) * (x1 - x0) / (y1 - y0)))
        return float(omega[i])

    if magnitudes:
        return float(np.clip(np.exp(np.mean(np.log(magnitudes))),
                             10.0 ** low, 10.0 ** top))
    return 1.0


def crossover_for(G: ctl.TransferFunction, speed: float,
                  pm_deg: float = 60.0,
                  kind: PIDKind | str = "PID") -> float:
    """
    Response-time slider → target crossover.

    ``speed`` runs −1 … +1 over two decades either side of
    :func:`default_crossover`, so one slider spans four decades of closed-loop
    bandwidth, and 0 leaves the plant where it naturally wants to be.
    """
    neutral = default_crossover(G, pm_deg,
                                NEUTRAL_PHASE[PIDKind(kind).value])
    return float(neutral * 10.0 ** (2.0 * float(speed)))


# ──────────────────────────────────────────────────────────────
#  Tuning
# ──────────────────────────────────────────────────────────────

def tune(G: ctl.TransferFunction, kind: PIDKind | str = PIDKind.PI,
         wc: float | None = None, pm_deg: float = 60.0,
         Tf: float = 0.0,
         ti_over_td: float = DEFAULT_TI_OVER_TD,
         sensor: ctl.TransferFunction | None = None,
         feedforward: ctl.TransferFunction | None = None) -> TuneResult:
    """
    Tune a controller of type ``kind`` for crossover ``wc`` and margin
    ``pm_deg``.

    ``Tf`` filters the derivative term. It is applied *after* the gains are
    solved, so it perturbs the achieved margin slightly; the result reports
    what was actually achieved, not what was asked for.

    ``sensor`` (H) and ``feedforward`` (K₁) place the controller in the
    2-DOF loop. The margins belong to the loop the controller
    actually closes, ``L = C·G·H``, and ``T`` is the true reference-to-output
    map ``K₁·C·G / (1 + C·G·H)`` — not ``L/(1+L)``, which is only the same
    thing when both are 1.
    """
    kind = PIDKind(kind)
    Ts = _period(G) if ctl.isdtime(G, strict=True) else 0.0
    H = sensor if sensor is not None else _unity(Ts)
    K1 = feedforward if feedforward is not None else _unity(Ts)
    sign = -1.0 if _negative_gain(G * H) else 1.0

    def attempt(at):
        result = _tune_signed(sign, G, kind, at, pm_deg, Tf, ti_over_td, H, K1)
        if not result.stable and _has_unstable_pole(G * H):
            # The gain at low frequency says nothing about the sign an
            # unstable plant needs: the other one, if only it is stable.
            other = _tune_signed(-sign, G, kind, at, pm_deg, Tf, ti_over_td,
                                 H, K1)
            if other.stable:
                return other
        return result

    result = attempt(wc)
    if wc is None and not (result.feasible and result.stable):
        # The crossover is ours to choose: look for one that works, the
        # nearest to the default first.
        for factor in (0.5, 2.0, 0.25, 4.0, 0.1, 10.0, 0.03, 30.0):
            other = attempt(result.target_wc * factor)
            if other.feasible and other.stable:
                return other
    return result


def _tune_signed(sign: float, G, kind: PIDKind, wc: float | None,
                 pm_deg: float, Tf: float, ti_over_td: float,
                 H, K1) -> TuneResult:
    """
    :func:`tune` for gains of one sign. A negative one tunes the loop with its
    sign turned round, then turns the gains back.
    """
    if sign > 0:
        return _tune_positive(G, kind, wc, pm_deg, Tf, ti_over_td, H, K1)
    result = _tune_positive(-G, kind, wc, pm_deg, Tf, ti_over_td, H, K1)
    if result.feasible:
        p = result.params
        result.params = PIDParams(Kp=-p.Kp, Ki=-p.Ki, Kd=-p.Kd, Tf=p.Tf)
        result.C = -result.C
    return result


def _has_unstable_pole(G) -> bool:
    poles = np.atleast_1d(ctl.poles(G))
    if ctl.isdtime(G, strict=True):
        return bool(np.any(np.abs(poles) > 1 + 1e-7))
    return bool(np.any(poles.real > 1e-7 * np.abs(poles)))


def _tune_positive(G, kind: PIDKind, wc: float | None, pm_deg: float,
                   Tf: float, ti_over_td: float, H, K1) -> TuneResult:
    Ts = _period(G) if ctl.isdtime(G, strict=True) else 0.0
    G_plant, G = G, G * H          # from here on, G is what the controller sees
    if wc is None:
        wc = default_crossover(G, pm_deg, NEUTRAL_PHASE[kind.value])
    wc = float(wc)
    if wc <= 0:
        raise ValueError(f"crossover must be positive, got {wc}")

    magnitude, phase = response(G, np.array([wc]))
    gain_G = float(magnitude[0])
    phase_G = float(np.degrees(phase[0]))
    if gain_G < 1e-300:
        return _infeasible(kind, G_plant, H, K1, wc, pm_deg, float("nan"),
                           "The plant has zero gain at this frequency, so no "
                           "finite controller gain can make it cross 0 dB.")

    M = 1.0 / gain_G
    theta = _wrap(-180.0 + float(pm_deg) - phase_G)

    if Ts:
        if wc >= np.pi / Ts:
            return _infeasible(
                kind, G_plant, H, K1, wc, pm_deg, theta,
                f"The crossover must be below the Nyquist frequency, "
                f"{np.pi / Ts:.4g} rad/s.")
        filtered = float(Tf) if kind in (PIDKind.PD, PIDKind.PID) else 0.0
        if 0 < filtered <= Ts / 2:
            return _infeasible(
                kind, G_plant, H, K1, wc, pm_deg, theta,
                f"The derivative filter must have Tf above half the sample "
                f"time, {Ts / 2:.4g} s, or the filter itself is unstable. "
                f"Use Tf = {Ts:.4g} s or more.")
        params, problem = _tune_sampled(kind, M, theta, wc, ti_over_td,
                                        Ts, filtered)
        if problem:
            return _infeasible(kind, G_plant, H, K1, wc, pm_deg, theta,
                               problem)
        params.Tf = filtered
        return _finish(kind, params, G_plant, H, K1, wc, pm_deg, theta)

    builder = {
        PIDKind.P: _tune_p,
        PIDKind.PI: _tune_pi,
        PIDKind.PD: _tune_pd,
        PIDKind.PID: _tune_pid,
        PIDKind.I: _tune_i,
    }[kind]
    params, problem = builder(M, theta, wc, ti_over_td)
    if problem:
        return _infeasible(kind, G_plant, H, K1, wc, pm_deg, theta, problem)

    params.Tf = float(Tf) if kind in (PIDKind.PD, PIDKind.PID) else 0.0
    return _finish(kind, params, G_plant, H, K1, wc, pm_deg, theta)


def _tune_p(M: float, theta: float, wc: float,
            _ratio: float) -> tuple[PIDParams, str]:
    """
    Proportional only: one free parameter, so only the crossover is honoured.

    The phase margin is whatever the plant gives at that frequency. It is
    reported rather than targeted — a P controller has no way to change it.
    """
    return PIDParams(Kp=M), ""


def _tune_i(M: float, theta: float, wc: float,
            _ratio: float) -> tuple[PIDParams, str]:
    """``C = Ki/s``: one free parameter, so only the crossover is honoured."""
    return PIDParams(Kp=0.0, Ki=M * wc), ""


def _tune_sampled(kind: PIDKind, M: float, theta: float, wc: float,
                  ratio: float, Ts: float,
                  Tf: float) -> tuple[PIDParams, str]:
    """
    The same two conditions on the sampled controller, whose integral is
    ``I = Ts/(z−1)`` and derivative ``D = (z−1)/(Tf·(z−1) + Ts)`` at
    ``z = e^{jωc·Ts}``.
    """
    z = np.exp(1j * wc * Ts)
    integral = Ts / (z - 1)
    slope = (z - 1) / (Tf * (z - 1) + Ts)
    want = M * np.exp(1j * np.radians(theta))
    cannot = (f"A sampled {kind.value} controller cannot supply "
              f"{theta:+.1f}° at ω = {wc:.4g} rad/s. Move the crossover or "
              f"the phase margin, or choose another type.")
    Kp = Ki = Kd = 0.0
    if kind is PIDKind.P:
        Kp = M
    elif kind is PIDKind.I:
        Ki = M / abs(integral)
    elif kind in (PIDKind.PI, PIDKind.PD):
        term = integral if kind is PIDKind.PI else slope
        gain = want.imag / term.imag
        Kp = want.real - gain * term.real
        if gain * abs(term) < -1e-12 * M or Kp < -1e-12 * M:
            return PIDParams(), cannot
        if kind is PIDKind.PI:
            Ki = gain
        else:
            Kd = gain
    else:
        turn = np.exp(-1j * np.radians(theta))
        roots = np.roots([(slope * turn).imag, turn.imag,
                          (integral * turn).imag / ratio])
        for Td in sorted((r.real for r in roots
                          if r.imag == 0 and r.real > 0),
                         reverse=True):
            shape = 1 + integral / (ratio * Td) + Td * slope
            if (shape * turn).real > 0:
                Kp = M / abs(shape)
                Ki, Kd = Kp / (ratio * Td), Kp * Td
                break
        else:
            return PIDParams(), cannot
    return PIDParams(Kp=float(Kp), Ki=float(Ki), Kd=float(Kd)), ""


def _tune_pi(M: float, theta: float, wc: float,
             _ratio: float) -> tuple[PIDParams, str]:
    """``C = Kp + Ki/s`` → ``C(jωc) = Kp − j·Ki/ωc``, so θ must be negative."""
    if theta > -1e-9:
        return PIDParams(), (
            f"A PI controller only ever *subtracts* phase, but this target "
            f"needs {theta:+.1f}° at ω = {wc:.4g} rad/s. Lower the crossover, "
            f"accept a smaller phase margin, or use a PID.")
    if theta <= -90.0:
        return PIDParams(), (
            f"This target needs {theta:+.1f}° from the controller; a PI can "
            f"supply at most −90°, and only with Kp = 0. The crossover is too "
            f"high for this plant.")
    rad = np.radians(theta)
    return PIDParams(Kp=M * np.cos(rad), Ki=-wc * M * np.sin(rad)), ""


def _tune_pd(M: float, theta: float, wc: float,
             _ratio: float) -> tuple[PIDParams, str]:
    """``C = Kp + Kd·s`` → ``C(jωc) = Kp + j·Kd·ωc``, so θ must be positive."""
    if theta < -1e-9:
        return PIDParams(), (
            f"A PD controller only ever *adds* phase, but this target needs "
            f"{theta:+.1f}° at ω = {wc:.4g} rad/s. Raise the crossover, or "
            f"use a PI or PID.")
    if theta >= 90.0:
        return PIDParams(), (
            f"This target needs {theta:+.1f}°; a PD can supply at most +90°.")
    rad = np.radians(theta)
    return PIDParams(Kp=M * np.cos(rad), Kd=M * np.sin(rad) / wc), ""


def _tune_pid(M: float, theta: float, wc: float,
              ratio: float) -> tuple[PIDParams, str]:
    """
    ``C = Kp(1 + 1/(Ti·s) + Td·s)`` with ``Ti = ratio·Td``.

    Writing ``x = ωc·Td``, the phase condition becomes
    ``tan θ = x − 1/(ratio·x)`` — one quadratic, whose positive root gives
    ``Td``. Both signs of θ are reachable, which is the whole point of having
    an integral and a derivative term at once.
    """
    if abs(theta) >= 90.0:
        return PIDParams(), (
            f"This target needs {theta:+.1f}° from the controller, and no PID "
            f"can exceed ±90°. Move the crossover to where the plant's own "
            f"phase is closer to what the margin needs.")
    rad = np.radians(theta)
    tan = np.tan(rad)
    x = (ratio * tan + np.sqrt(ratio ** 2 * tan ** 2 + 4.0 * ratio)) \
        / (2.0 * ratio)
    if not np.isfinite(x) or x <= 0:
        return PIDParams(), "The phase condition has no positive solution."

    Td = x / wc
    Ti = ratio * Td
    Kp = M * np.cos(rad)
    return PIDParams(Kp=Kp, Ki=Kp / Ti, Kd=Kp * Td), ""


# ──────────────────────────────────────────────────────────────
#  Assembling the result
# ──────────────────────────────────────────────────────────────

def _finish(kind: PIDKind, params: PIDParams, G: ctl.TransferFunction,
            H: ctl.TransferFunction, K1: ctl.TransferFunction,
            wc: float, pm_deg: float, theta: float) -> TuneResult:
    C = discrete_pid_tf(params, _period(G)) \
        if ctl.isdtime(G, strict=True) else pid_tf(params)
    L = _in_series(C, G) * H
    T = reference_to_output(C, G, H, K1)
    bd = bode(L)
    # Stability is the loop's, so K₁ (outside it) must not hide or add modes.
    # A sampled loop in state space: at a fast rate the product of the
    # polynomials in z puts poles outside the circle that are not there.
    exact = G
    if ctl.isdtime(G, strict=True) and isinstance(G, ctl.TransferFunction):
        try:
            exact = to_ss(G)
        except Exception:                                   # noqa: BLE001
            pass                                            # not proper
    poles = np.atleast_1d(ctl.poles(ctl.feedback(_in_series(C, exact) * H, 1)))
    stable = bool(len(poles)) and all(
        # A pole on the boundary is not stable, round-off apart.
        abs(p) < 1 - 1e-9 if ctl.isdtime(L, strict=True)
        else p.real < -1e-9 * max(abs(p), wc)
        for p in poles)

    metrics = None
    note = ""
    if stable:
        try:
            metrics = compute_step_metrics(step_response(
                T if exact is G else reference_to_output(C, exact, H, K1)))
        except Exception as exc:                            # noqa: BLE001
            note = f"step metrics unavailable: {exc}"
    else:
        note = ("These gains meet the margin at the target crossover, but the "
                "closed loop is still unstable — the loop must be crossing "
                "0 dB more than once. Try a lower crossover.")

    if kind is PIDKind.P:
        note = (note + "  " if note else "") + (
            f"A P controller has one free parameter, so the crossover is met "
            f"and the margin is whatever the plant gives there "
            f"({bd.pm_deg:.1f}°).")
    elif params.Ki and _has_integrator(G * H):
        note = (note + "  " if note else "") + (
            "The plant already contains an integrator, so the controller's "
            "adds a second one and the loop starts at −180°. That is why the "
            "crossover lands so low: every degree of phase margin has to come "
            "back from the PI zero. Steady-state error to a ramp is now zero, "
            "which is usually the reason for doing it.")

    return TuneResult(
        kind=kind, params=params, C=C, L=L, T=T,
        target_wc=wc, target_pm_deg=pm_deg,
        achieved_wc=bd.wc, achieved_pm_deg=bd.pm_deg, achieved_gm_dB=bd.gm_dB,
        required_phase_deg=theta, feasible=True, stable=stable,
        metrics=metrics, note=note.strip(),
    )


def _infeasible(kind: PIDKind, G: ctl.TransferFunction,
                H: ctl.TransferFunction, K1: ctl.TransferFunction, wc: float,
                pm_deg: float, theta: float, why: str) -> TuneResult:
    unity = _unity(_period(G) if ctl.isdtime(G, strict=True) else 0.0)
    return TuneResult(
        kind=kind, params=PIDParams(Kp=0.0), C=unity, L=G * H,
        T=reference_to_output(unity, G, H, K1),
        target_wc=wc, target_pm_deg=pm_deg,
        achieved_wc=float("nan"), achieved_pm_deg=float("nan"),
        achieved_gm_dB=float("nan"), required_phase_deg=theta,
        feasible=False, stable=False, note=why,
    )


def reference_to_output(C: ctl.TransferFunction, G: ctl.TransferFunction,
                        H: ctl.TransferFunction | None = None,
                        K1: ctl.TransferFunction | None = None
                        ) -> ctl.TransferFunction:
    """
    ``r → y`` of the 2-DOF loop with controller ``C``:
    ``K₁·C·G / (1 + C·G·H)``.

    The one formula both the tuner's "before" and "after" curves go through,
    so the two are always drawn for the same architecture.
    """
    H = H if H is not None else _unity()
    K1 = K1 if K1 is not None else _unity()
    loop = ctl.feedback(_in_series(C, G), H)
    return _in_series(K1, loop)


def _in_series(C, G):
    """``C·G``, in state space for a sampled ``ss`` plant: as a transfer
    function in ``z`` it may have too few digits at a fast rate."""
    if isinstance(G, ctl.StateSpace) and ctl.isdtime(G, strict=True) \
            and len(C.num[0][0]) <= len(C.den[0][0]):
        return G * C
    return C * G


def _unity(Ts: float = 0.0) -> ctl.TransferFunction:
    return ctl.TransferFunction([1], [1], Ts)


def _period(G) -> float:
    """A discrete model's sample time, 1 s when it has none set."""
    return 1.0 if G.dt is True else float(G.dt)


def _negative_gain(G) -> bool:
    """Whether the plant's gain at low frequency is negative."""
    try:
        # An integrator is judged by the rounding of the coefficients: the
        # sign of their sum at z = 1 is that of the last digit.
        G = G if isinstance(G, ctl.StateSpace) else as_tf(G)
        order, gain = lowest_term(G)
        if ctl.isdtime(G, strict=True) and not order:
            # With a zero at z = 1 the gain there is only rounding, and
            # the sign is the one just beside it.
            beside = _just_above_one(G)
            if abs(gain) < 1e-6 * abs(beside):
                return beside < 0
        if gain:
            return gain < 0
        tf = as_tf(G)           # a zero there: the sign it leaves with
        num = np.asarray(tf.num[0][0], dtype=float)
        den = np.asarray(tf.den[0][0], dtype=float)
    except Exception:                                       # noqa: BLE001
        return False
    if ctl.isdtime(G, strict=True):     # about z = 1
        shift = np.poly1d([1.0, 1.0])
        num = np.atleast_1d(np.poly1d(num)(shift).coeffs)
        den = np.atleast_1d(np.poly1d(den)(shift).coeffs)

    def lowest(c):
        c = np.trim_zeros(strip_origin(np.trim_zeros(c, "f")))
        return c[-1] if c.size else 0.0

    return bool(lowest(num) * lowest(den) < 0)


def _just_above_one(G) -> float:
    """``G(z)`` on the real axis, as far from ``z = 1`` as the nearest pole
    that is not on it. Of two zeros at ``s = 0`` the hold moves one a little off 1,
    and what is that near does not count."""
    away = np.abs(np.atleast_1d(ctl.poles(G)) - 1.0)
    step = float(np.min(away[away > 1e-6], initial=1.0))
    return float(np.real(G(1.0 + step)))


def _has_integrator(G: ctl.TransferFunction) -> bool:
    if ctl.isdtime(G, strict=True):
        return bool(any(abs(p - 1) < 1e-6 for p in np.atleast_1d(ctl.poles(G))))
    return origin_poles(G) > 0


def _wrap(degrees: float) -> float:
    """Fold an angle into (−180°, 180°]."""
    return float((degrees + 180.0) % 360.0 - 180.0)


# ──────────────────────────────────────────────────────────────
#  The tuner's two-slider front end
# ──────────────────────────────────────────────────────────────

def tune_by_sliders(G: ctl.TransferFunction, kind: PIDKind | str = PIDKind.PI,
                    speed: float = 0.0, transient: float = 0.5,
                    Tf: float = 0.0) -> TuneResult:
    """
    Tune from the two slider positions the app shows.

    ``speed`` runs −1 (slow) … +1 (fast); ``transient`` runs 0 (aggressive) …
    1 (robust). Both defaults give the balanced design.
    """
    kind = PIDKind(kind)
    pm = phase_margin_for(transient)
    return tune(G, kind, wc=crossover_for(G, speed, pm, kind),
                pm_deg=pm, Tf=Tf)


# ──────────────────────────────────────────────────────────────
#  P gain from an M-contour (Nichols tangency)
# ──────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class PeakTuneResult:
    """The gain that makes ``K·G`` touch the closed-loop ``|T| = M`` contour."""
    K: float
    peak: float          # achieved max |T|, linear
    peak_db: float
    omega_peak: float    # where the Nichols curve touches the contour


def _closed_loop_stable(num: np.ndarray, den: np.ndarray, K: float) -> bool:
    n = max(len(num), len(den))
    poly = np.pad(den, (n - len(den), 0)) + K * np.pad(num, (n - len(num), 0))
    poly = np.trim_zeros(poly, "f")
    return len(poly) < 2 or stability_of_poles(
        np.roots(poly)) == "stable"


def tune_p_for_peak(G: ctl.TransferFunction, M: float,
                    n_omega: int = 4000) -> PeakTuneResult:
    """
    The proportional gain ``K`` at which the Nichols curve of ``K·G`` is
    tangent to the ``|T| = M`` contour (``M`` linear, > 0).

    ``max|KG/(1+KG)|`` grows with ``K`` over the stable range, so the answer
    is the largest stable ``K`` whose peak is still ``M``: scan ``K`` upward
    until the peak passes ``M`` (or the loop goes unstable), then bisect.
    Raises ``ValueError`` when no gain does it, e.g. an integrating plant has
    ``|T(0)| = 1`` already, so a contour below 0 dB is never reached.
    """
    from .freqresp import _auto_omega
    if M <= 0:
        raise ValueError("M must be positive")
    num = np.atleast_1d(np.squeeze(G.num[0][0])).astype(float)
    den = np.atleast_1d(np.squeeze(G.den[0][0])).astype(float)
    if M < 1.0 and origin_poles(G) > 0:
        raise ValueError(
            f"no P gain puts the Nichols curve on the {20*np.log10(M):.3g} dB "
            "contour: an integrator has |T| = 0 dB at DC for every gain.")
    omega = _auto_omega(G, min_pts=n_omega)
    mag, phase = response(G, omega)
    g = mag * np.exp(1j * phase)

    def peak(K: float) -> tuple[float, float]:
        L = K * g
        T = np.abs(L / (1.0 + L))
        i = int(np.nanargmax(T))
        return float(T[i]), float(omega[i])

    def ok(K: float) -> bool:
        return _closed_loop_stable(num, den, K) and peak(K)[0] <= M

    scale = 1.0 / float(np.max(mag))
    grid = scale * np.logspace(-6, 8, 1500)
    if not ok(grid[0]):
        raise ValueError(
            f"no P gain puts the Nichols curve on the {20*np.log10(M):.3g} dB "
            "contour: the loop already peaks above it at the lowest gain "
            "(an integrator gives 0 dB at DC, for example).")
    lo = grid[0]
    hi = None
    for K in grid[1:]:
        if ok(K):
            lo = K
        else:
            hi = K
            break
    if hi is None:
        raise ValueError("the closed-loop peak never reaches that contour "
                         "for any stable gain, so P control cannot touch it.")
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if ok(mid):
            lo = mid
        else:
            hi = mid
    pk, w = peak(lo)
    return PeakTuneResult(K=lo, peak=pk, peak_db=20 * np.log10(pk), omega_peak=w)
