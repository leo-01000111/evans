"""
The MATLAB-shaped namespace.
============================
Every name a control script is likely to type, behaving the way MATLAB's
version behaves — including the small things that make transcription work:
``stepinfo`` returns a struct-like mapping with MATLAB's field names,
``margin`` returns ``(Gm, Pm, Wcg, Wcp)`` with ``Gm`` in absolute units,
``damp`` prints a table, and the plotting commands draw instead of returning.

The language
------------
These are Python functions. MATLAB syntax — ``[1 2 1]``, ``s^2``, ``x(end)``
— is read by the translator in :mod:`.matlab`, which the console and the
Script tab both run; Python reaches the same names directly.
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

import control as ctl
import numpy as np

from ..core import discrete as _discrete
from ..core import freqresp as _freq
from ..core import interconnect as _ic
from ..core import margins as _margins
from ..core import minphase as _minphase
from ..core import observers as _obs
from ..core import performance as _perf
from ..core import stability as _stab
from ..core import statefbk as _fbk
from ..core import statespace as _ss
from ..core import structural as _struct
from ..core import tf_utils as _tfu
from ..core import timeresp as _time
from ..numerics import to_ss as _to_ss
from ..numerics import to_ss_response as _to_ss_response
from .figures import FigureSpec, emit
from .mfile import read_m

# ──────────────────────────────────────────────────────────────
#  Construction
# ──────────────────────────────────────────────────────────────

def tf(num, den=None, dt=None):
    """
    Transfer function. ``tf([1], [1, 2, 1])``, or ``tf('s')`` for the variable.

    ``tf('s')`` returns the Laplace variable so an expression can be written
    the way it is written on paper: ``G = 1/(s^2 + 2*s + 1)``.
    """
    if dt is not None:
        _sample_time(dt)                  # a scalar, or an error
    if isinstance(num, str):
        if num.strip() == "s":
            return ctl.tf([1, 0], [1])
        if num.strip() == "z":
            return ctl.tf([1, 0], [1], _sample_time(den) if den else True)
        raise ValueError(
            f"tf({num!r}) is not understood; use tf('s'), tf('z', Ts), or "
            f"tf(num, den) with coefficient lists")
    if den is None:
        raise ValueError("tf needs a denominator: tf(num, den)")
    return ctl.tf(num, den, _sample_time(dt)) if dt else ctl.tf(num, den)


def ss(A, B=None, C=None, D=None, dt=None):
    """
    State-space model, or a conversion when given one system.

    ``ss(A, B, C, D, Ts)`` is MATLAB's: the matrices already *are* the
    discrete ones, ``x[k+1] = A x[k] + B u[k]``, and ``Ts`` is only recorded.
    To discretise a continuous model use ``c2d(ss(A, B, C, D), Ts)``.
    """
    if dt is not None:
        _sample_time(dt)                  # a scalar, or an error
    if B is None:
        if _ic.is_transfer_matrix(A):
            return _realised(A)
        return _to_ss(A) if isinstance(A, ctl.TransferFunction) else A
    sys = _ss.state_space(A, B, C, D)
    return ctl.ss(sys.A, sys.B, sys.C, sys.D, _sample_time(dt)) if dt         else sys


def _realised(sys):
    """A transfer matrix in state space; any other model as it is."""
    try:
        return _ic.realised(sys)
    except ValueError as exc:
        raise _matlab_error(str(exc)[0].upper() + str(exc)[1:]) from None


def _sample_time(dt):
    """MATLAB's ``Ts = -1`` (unspecified) is python-control's ``True``."""
    if dt is not True and np.size(dt) != 1:
        raise _matlab_error("The sample time must be a scalar.")
    return True if dt is True or float(dt) == -1 else float(dt)


def zpk(zeros, poles, gain, dt=None):
    """Zero-pole-gain model."""
    if dt is not None:
        _sample_time(dt)
    num = gain * np.atleast_1d(np.poly(zeros)) if len(np.atleast_1d(zeros)) \
        else np.atleast_1d(gain)
    den = np.atleast_1d(np.poly(poles)) if len(np.atleast_1d(poles)) \
        else np.array([1.0])
    if not (_tfu.is_real(num) and _tfu.is_real(den)):
        raise _matlab_error(
            "zpk: Evans models have real coefficients; give each complex pole "
            "or zero with its conjugate.")
    num, den = np.real(num).astype(float), np.real(den)
    return ctl.tf(num, den, _sample_time(dt)) if dt else ctl.tf(num, den)


def tf2ss(sys, den=None):
    """
    State-space realisation of a transfer function.

    ``tf2ss(num, den)`` is MATLAB's matrix form: ``(A, B, C, D)`` in
    controller canonical form, the first row of ``A`` being ``-den(2:end)``.
    """
    if den is None:
        return _to_ss(sys)
    num = np.atleast_2d(np.asarray(sys, dtype=float))
    den = np.trim_zeros(np.asarray(den, dtype=float).reshape(-1), "f")
    if not den.size:
        raise ValueError("The denominator must not be all zeros.")
    n = den.size - 1
    if num.shape[1] > den.size:
        raise ValueError("The order of the denominator must be at least "
                         "the order of the numerator.")
    num = np.hstack([np.zeros((num.shape[0], den.size - num.shape[1])), num])
    num, den = num / den[0], den / den[0]
    D = num[:, :1]
    C = num[:, 1:] - D * den[1:]
    A = np.vstack([-den[1:].reshape(1, -1), np.eye(max(n - 1, 0), n)])         if n else np.zeros((0, 0))
    B = np.eye(n, 1)
    return A, B, C, D


def ss2tf(sys, B=None, C=None, D=None, iu=1):
    """
    Transfer function of a state-space model.

    ``ss2tf(A, B, C, D, iu)`` is MATLAB's matrix form: ``(num, den)`` for
    input ``iu``, one row of ``num`` per output.
    """
    if B is None:
        return _tfu.ss_to_tf(sys)
    A = np.atleast_2d(np.asarray(sys, dtype=float))
    B, C, D = (np.atleast_2d(np.asarray(v, dtype=float)) for v in (B, C, D))
    if A.size == 0:
        A = np.zeros((0, 0))
    k = int(iu) - 1
    if not 0 <= k < B.shape[1]:
        raise ValueError(f"The input index must be between 1 and "
                         f"{B.shape[1]}.")
    den = np.real(np.poly(A)) if A.size else np.array([1.0])
    b = B[:, k:k + 1]
    unit = np.array([_tfu.output_unit(A, b, row) if A.size else 1.0
                     for row in C])[:, None]
    num = np.vstack([
        np.real(np.poly(A - b @ C[i:i + 1, :] * unit[i]))
        + (D[i, k] * unit[i] - 1) * den
        if A.size else D[i, k:k + 1]
        for i in range(C.shape[0])])
    # poly() of a matrix leaves rounding noise where MATLAB's answer is an
    # exact zero (integer data): clear what is far below the coefficients.
    scale = max(float(np.max(np.abs(num))), float(np.max(np.abs(den))), 1.0)
    num = np.where(np.abs(num) < 1e-13 * scale, 0.0, num)
    near = np.abs(num - np.round(num)) < 1e-13 * scale
    num = np.where(near, np.round(num), num)
    return num / unit, den


# ──────────────────────────────────────────────────────────────
#  Interconnection
# ──────────────────────────────────────────────────────────────

def _improper(sys) -> bool:
    """A transfer function with more zeros than poles: it has no states."""
    return isinstance(sys, ctl.TransferFunction) and any(
        np.trim_zeros(np.asarray(sys.num[i][j]), "f").size
        > np.trim_zeros(np.asarray(sys.den[i][j]), "f").size
        for i in range(sys.noutputs) for j in range(sys.ninputs))


def _rank_up(a, b):
    """
    Models of different kinds combine as the higher one: ss over tf. An
    ideal PD or PID has no state-space form, so with one the other side is
    taken as a transfer function instead.
    """
    for x, y in ((a, b), (b, a)):
        if _improper(x) and isinstance(y, ctl.StateSpace) \
                and y.ninputs == 1 and y.noutputs == 1:
            y = _tfu.ss_to_tf(y)
            return (x, y) if x is a else (y, x)
    if isinstance(a, ctl.StateSpace) and isinstance(b, ctl.TransferFunction):
        b = _to_ss(_realised(b))
    elif isinstance(b, ctl.StateSpace) and isinstance(
            a, ctl.TransferFunction):
        a = _to_ss(_realised(a))
    return a, b


def _indices_after_two(systems) -> bool:
    """MATLAB's ``series(sys1, sys2, outputs1, inputs2)``: read as gains, the
    indices multiplied the answer without a word."""
    return (all(isinstance(s, ctl.LTI) for s in systems[:2])
            and not any(isinstance(s, ctl.LTI) for s in systems[2:])
            and any(set(np.ravel(s).tolist()) != {1} for s in systems[2:]))


def series(*systems):
    """Cascade. ``series(G, H)`` is ``H·G`` — MATLAB's order, not the product's."""
    if len(systems) == 4 and _indices_after_two(systems):
        raise _matlab_error("series: index vectors are not supported in Evans; index "
                            "the models instead, sys2(:, inputs2) * sys1(outputs1, :).")
    systems = tuple(_real_gain(s, "series") for s in systems)
    result = systems[0]
    for nxt in systems[1:]:
        result = nxt * result
    return result


def parallel(*systems):
    """Sum of systems."""
    if len(systems) == 6 and all(isinstance(s, ctl.LTI) for s in systems[:2]) \
            and not any(isinstance(s, ctl.LTI) for s in systems[2:]):
        raise _matlab_error("parallel: index vectors are not supported in Evans; index "
                            "the models instead, sys1(1, 1) + sys2(1, 1).")
    systems = tuple(_real_gain(s, "parallel") for s in systems)
    result = systems[0]
    for nxt in systems[1:]:
        result, nxt = _rank_up(result, nxt)
        result = result + nxt
    return result


def feedback(forward, back=1, sign=-1):
    """Closed loop ``forward / (1 ∓ forward·back)``. Negative feedback by default."""
    if not isinstance(forward, ctl.LTI) and np.size(forward) == 0:
        raise _matlab_error("feedback: the forward path must be a model or a "
                            "numeric gain, not an empty array.")
    if not isinstance(back, (ctl.TransferFunction, ctl.StateSpace)) \
            and np.size(back) == 0:
        from .matlab_runtime import MatlabError
        raise MatlabError("feedback: the feedback path must be a model or "
                          "a numeric gain, not an empty array.")
    if np.size(sign) != 1 or float(np.real(sign)) not in (1.0, -1.0):
        from .matlab_runtime import MatlabError
        raise MatlabError("feedback: the sign must be +1 (positive "
                          "feedback) or -1 (negative feedback).")
    forward = _real_gain(forward, "feedback")
    back = _real_gain(back, "feedback")
    (ny, nu), size = (
        (g.noutputs, g.ninputs) if isinstance(g, ctl.LTI)
        else np.atleast_2d(g).shape for g in (forward, back))
    if size != (nu, ny):
        raise _matlab_error(
            f"feedback: the feedback path must be {nu} by {ny} here (outputs "
            f"by inputs), and it is {size[0]} by {size[1]}."
            + (f" For unit feedback of every output write "
               f"feedback(G, eye({ny}))." if ny == nu else ""))
    if ny * nu > 1 and isinstance(forward, ctl.TransferFunction) \
            and not isinstance(back, ctl.StateSpace):
        closed = ctl.feedback(_realised(forward), _ic.to_state_space(
            back, forward.dt), sign=int(np.real(sign)))
        out = _ic.transfer_matrix(closed)
        out.input_labels, out.output_labels = (list(forward.input_labels),
                                               list(forward.output_labels))
        return out
    forward, back = (_realised(g) for g in _rank_up(forward, back))
    return ctl.feedback(forward, back, sign=int(np.real(sign)))


def minreal(sys, tol=None):
    """
    Minimal realisation.

    A transfer function loses its coinciding pole-zero pairs, those within
    ``tol`` of each other (relative; ``sqrt(eps)`` by default, as in MATLAB).
    A state-space model loses its uncontrollable and unobservable states.
    Both are in :mod:`evans.core.statespace` rather than taken from
    ``control.minreal``, which needs slycot.
    """
    if isinstance(sys, ctl.TransferFunction):
        if sys.ninputs == sys.noutputs == 1:
            return _ss.cancel_common(sys, tol)
        return _ic.each_entry(lambda g: _ss.cancel_common(g, tol), sys)
    return _ss.minimal(sys, _ss.SQRT_EPS if tol is None else tol)


# ──────────────────────────────────────────────────────────────
#  Properties
# ──────────────────────────────────────────────────────────────

def pole(sys):
    """Poles of a system, as an array."""
    return np.real_if_close(np.atleast_1d(ctl.poles(sys)))


def zero(sys):
    """Zeros of a system, as an array."""
    found = np.real_if_close(_ss.zeros_of(_realised(sys)))
    return found if found.size else np.zeros((0, 1))     # none: 0×1


def dcgain(sys):
    """
    Steady-state gain: ``G(0)``, or ``G(1)`` for a discrete model.

    A MIMO model gives the whole ``ny × nu`` matrix, as MATLAB does.
    """
    if not isinstance(sys, ctl.LTI):           # a plain gain
        return sys
    if sys.ninputs == 1 and sys.noutputs == 1:
        if isinstance(sys, ctl.TransferFunction):
            return _tfu.dc_gain(sys)
        return float(_tfu.steady_gain(sys)[0, 0])
    return _tfu.steady_gain(sys)


class DampTable(tuple):
    """
    ``(wn, zeta, poles)`` that displays as MATLAB's damping table.

    MATLAB decides between printing a table and returning three arrays by
    counting output arguments, which Python cannot see. Returning a tuple
    whose ``repr`` *is* the table gives both behaviours from one call:
    ``damp(G)`` shows the table, ``wn, z, p = damp(G)`` unpacks it.
    """

    def __repr__(self) -> str:
        wn, zeta, poles = self
        rows = [f"{'Pole':>24s} {'Damping':>10s} {'Frequency':>12s} "
                f"{'Time Constant':>15s}",
                f"{'':>24s} {'':>10s} {'(rad/s)':>12s} {'(s)':>15s}"]
        for p, z, w in zip(poles, zeta, wn, strict=False):
            # ζωn is −Re of the s-plane pole, for a discrete model too.
            sigma = abs(z * w) if np.isfinite(w) else math.inf
            tau = 1.0 / sigma if sigma > 1e-12 * w else math.inf
            rows.append(f"{_fmt_complex(p):>24s} {z:>10.4g} {w:>12.4g} "
                        f"{_inf_text(tau):>15s}")
        return "\n".join(rows)


def _inf_text(x: float) -> str:
    """``%.4g`` of a number, with MATLAB's ``Inf`` for an infinite one."""
    return "Inf" if math.isinf(x) else f"{x:.4g}"


def damp(sys):
    """
    Poles with their damping ratio, natural frequency and time constant.

    A discrete model's poles are listed as they are, in the z-plane, but ζ and
    ωn belong to the s-plane pole each one samples, ``s = ln(z)/Ts`` — the
    same mapping MATLAB uses. ``z`` itself has no damping ratio.
    """
    poles = np.atleast_1d(ctl.poles(sys)).astype(complex)
    s_poles = poles
    if ctl.isdtime(sys, strict=True):
        ts = 1.0 if sys.dt is True else float(sys.dt)   # True: Ts unspecified
        with np.errstate(divide="ignore"):
            s_poles = np.log(poles) / ts
    # MATLAB lists them by ascending natural frequency.
    order = np.argsort(np.abs(s_poles), kind="stable")
    poles, s_poles = poles[order], s_poles[order]
    wn = np.abs(s_poles)
    with np.errstate(invalid="ignore"):
        zeta = np.where((wn > 0) & np.isfinite(wn),
                        -np.real(s_poles) / np.maximum(wn, 1e-300), 1.0)
    # -0 is no damping at all: MATLAB prints 0, not -0.
    return DampTable((wn, zeta + 0.0, poles + 0.0))


class MinPhasePair(tuple):
    """
    ``(G_allpass, G_mp)`` whose ``repr`` is the explanation.

    Same device as :class:`DampTable`: ``mpsplit(G)`` on its own prints what
    was split and why, ``Gap, Gmp = mpsplit(G)`` unpacks the two systems. The
    full :class:`~evans.core.minphase.MinPhaseSplit` is on ``.split``.
    """

    split = None

    def __repr__(self) -> str:
        gap, gmp = self
        return "\n".join([
            self.split.explanation,
            f"  G_allpass = {_tfu.factored_str(gap)}",
            f"  G_mp      = {_tfu.factored_str(gmp)}",
        ])


def mpsplit(sys):
    """
    Dissolve ``G`` into ``G_allpass * G_mp``.

    ``Gap, Gmp = mpsplit(G)``: ``|Gap(jw)| = 1`` and ``Gmp`` is minimum phase,
    so ``|G| = |Gmp|`` while ``Gap`` carries the extra phase lag.
    """
    split = _minphase.minimum_phase_split(sys)
    pair = MinPhasePair((split.allpass, split.minphase))
    pair.split = split
    return pair


def stepinfo(sys, t=None, **kwargs) -> dict[str, float]:
    """
    Step-response metrics, with MATLAB's field names.

    Accepts a system or a ``(t, y)`` pair, and returns a mapping whose keys
    are ``RiseTime``, ``SettlingTime``, ``Overshoot`` … so a snippet reading
    ``info.SettlingTime`` needs only ``info['SettlingTime']``.
    """
    if isinstance(sys, ctl.LTI) and not _settles(sys):
        # MATLAB: "If sys is unstable, then all step-response characteristics
        # are NaN, except for Peak and PeakTime, which are Inf." Any finite
        # number here would only be where the simulation happened to stop.
        nan = float("nan")
        return {"RiseTime": nan, "TransientTime": nan, "SettlingTime": nan,
                "SettlingMin": nan, "SettlingMax": nan, "Overshoot": nan,
                "Undershoot": nan, "Peak": math.inf, "PeakTime": math.inf,
                "SteadyState": nan}
    if isinstance(sys, tuple) and len(sys) == 2:
        time_vector, y = sys
        response = _time.TimeResponse(t=np.asarray(time_vector),
                                      y=np.asarray(y), input_type="step")
    else:
        response = _time.step_response(sys, t=t)
    y_raw = np.asarray(response.y, float).reshape(-1)
    t_raw = np.asarray(response.t, float).reshape(-1)
    m = _time.compute_step_metrics(response)
    y_inf = m.y_inf
    nothing = 1e-12 * float(np.max(np.abs(y_raw), initial=0.0))
    if np.isfinite(y_inf) and y_inf < -nothing:
        # MATLAB works on the response normalised by its final value
        # (yinit = 0): a negative-gain system is measured on -y.
        flipped = _time.TimeResponse(
            t=response.t, y=-np.asarray(response.y), input_type="step",
            metadata={"y_inf_exact": -y_inf})
        m = _time.compute_step_metrics(flipped)
    if np.isfinite(m.y_inf) and abs(m.y_inf) > nothing:
        scale = abs(m.y_inf)
        y_n = (y_raw * (1.0 if y_inf > 0 else -1.0)) / scale
        # Undershoot (percent): how far the normalised response dips below 0.
        under = max(0.0, -100.0 * float(np.min(y_n)))
    else:
        under = 0.0 if np.isnan(m.Mu_abs) else m.Mu_abs
    k = int(np.argmax(np.abs(y_raw))) if y_raw.size else 0
    return {
        "RiseTime": m.tr_1090,
        "TransientTime": m.ts_2pct,
        "SettlingTime": m.ts_2pct,
        "SettlingMin": float(np.min(y_raw)),
        "SettlingMax": float(np.max(y_raw)),
        "Overshoot": m.Mp_pct,
        "Undershoot": under,
        "Peak": float(abs(y_raw[k])) if y_raw.size else m.y_max,
        "PeakTime": float(t_raw[k]) if y_raw.size else m.tp,
        "SteadyState": y_inf,
    }


def _settles(sys) -> bool:
    """Every pole strictly inside the stable region, so the step settles."""
    return _tfu.settles(sys)


def _need_siso(sys, name: str) -> None:
    """``name`` answers for one input and one output: with more it says so,
    instead of a number that belongs to one of them or to none."""
    if isinstance(sys, ctl.LTI) and (sys.ninputs != 1 or sys.noutputs != 1):
        raise _matlab_error(
            f"{name}: this is a MIMO model ({sys.noutputs} by {sys.ninputs}), "
            f"and {name} works on one input and one output. Pick them first, "
            f"such as G(1, {min(2, sys.ninputs)}).")


def margin(sys):
    """
    ``(Gm, Pm, Wcg, Wcp)`` — MATLAB's order, with ``Gm`` in absolute units.

    Note the field order: the gain margin's frequency comes *before* the phase
    margin's, which is the opposite of what the names suggest and a reliable
    source of confusion. ``allmargin`` below returns a labelled mapping.
    """
    _need_siso(sys, "margin")
    found = _margins.loop_margins(sys)
    (gm, wpc), (pm, wgc) = found.gm, found.pm
    if not np.isfinite(wgc) and not ctl.isdtime(sys, strict=True):
        # The gain is exactly 1 at DC and falls from there: the crossover
        # sits at 0 rad/s and Pm is -180 there.
        try:
            dc = complex(sys(0.0))
        except Exception:  # noqa: BLE001
            dc = None
        if dc is not None and abs(dc - 1.0) < 1e-9:
            pm, wgc = -180.0, 0.0
    return gm, pm, wpc, wgc


def allmargin(sys) -> dict[str, float]:
    """
    Every margin, named — including the modulus margin MATLAB omits.

    ``DelayMargin`` is in seconds, or in samples for a discrete loop, as
    MATLAB gives it.
    """
    _need_siso(sys, "allmargin")
    pm, gm_dB, w180, wc, sm, wms = _freq.stability_margins(sys)
    delay, w_delay = _margins.loop_margins(sys).dm
    closed = ctl.feedback(sys, 1)
    stable = bool(np.all(_stab.inside_stable_region(closed, closed.poles())))
    return {
        # MATLAB's fields (one value each, the smallest margin) ...
        "GainMargin": 10 ** (gm_dB / 20) if np.isfinite(gm_dB) else gm_dB,
        "GMFrequency": w180,
        "PhaseMargin": pm,
        "PMFrequency": wc,
        "DelayMargin": delay / _samples(sys),
        "DMFrequency": w_delay,
        "Stable": stable,
        # ... and Evans's, with the units in their names.
        "GainMargin_dB": gm_dB,
        "PhaseMargin_deg": pm,
        "ModulusMargin": sm,
        "MMFrequency": wms,
    }


def _samples(sys) -> float:
    """MATLAB gives a discrete delay margin in samples: seconds per sample."""
    if ctl.isdtime(sys, strict=True):
        return 1.0 if sys.dt is True else float(sys.dt)
    return 1.0


def bandwidth(sys, dbdrop: float = -3.0) -> float:
    """
    Bandwidth of ``sys`` itself in rad/s, as MATLAB defines it: the first
    frequency at which the gain falls ``dbdrop`` dB (default −3) below the
    DC gain. ``inf`` if it never falls that far, ``nan`` if the DC gain is
    infinite or zero (an integrator, a differentiator). For a closed-loop
    bandwidth, pass the closed loop: ``bandwidth(feedback(L, 1))``.
    """
    _need_siso(sys, "bandwidth")
    dbdrop = float(dbdrop)
    if not dbdrop < 0:
        raise ValueError("bandwidth: dbdrop must be negative, e.g. -3.")
    if not isinstance(sys, ctl.LTI):           # a plain gain
        sys = ctl.tf(float(sys), 1)
    return _freq.bandwidth(sys, dbdrop)


def routh(sys_or_coeffs, K=None):
    """Routh table. Pass a symbol for ``K`` to keep it free."""
    _need_siso(sys_or_coeffs, "routh")
    K = getattr(K, "expr", K)                  # a console symbol
    if getattr(sys_or_coeffs, "_ml_sym", False):
        sys_or_coeffs = list(sys_or_coeffs.matrix())
        free = set().union(*(c.free_symbols for c in sys_or_coeffs))
        if len(free) > 1:
            raise _matlab_error("routh: the coefficients may hold one free "
                                "symbol, such as K.")
        K = free.pop() if free else None
    if hasattr(sys_or_coeffs, "den"):
        return _stab.routh_from_closed_loop(sys_or_coeffs, K_sym=K)
    return _stab.routh_table(sys_or_coeffs, symbol=K)


def jury(sys_or_coeffs):
    """Jury table — the discrete counterpart of Routh."""
    _need_siso(sys_or_coeffs, "jury")
    if hasattr(sys_or_coeffs, "den"):
        return _discrete.jury_from_system(sys_or_coeffs)
    return _discrete.jury(sys_or_coeffs)


# ──────────────────────────────────────────────────────────────
#  Time response (plotting)
# ──────────────────────────────────────────────────────────────

class PlotResult(tuple):
    """
    The data a plotting command computed, with a one-line display.

    MATLAB switches between drawing and returning data by counting output
    arguments. Python cannot see that, so the commands always return the data
    *and* draw — but echo a summary rather than two thousand numbers, which is
    what makes ``step(T)`` at a prompt behave the way it should. Unpacking
    still works: ``t, y = step(T)``.
    """

    __slots__ = ()
    _what = "result"

    def __repr__(self) -> str:
        first = self[0]
        try:
            span = f"{float(first[0]):g}…{float(first[-1]):g}"
            return (f"<{self._what}: {len(first)} points over {span}"
                    f"  —  unpack with  a, b = ...>")
        except Exception:                                  # noqa: BLE001
            return f"<{self._what}>"


class _TimeResult(PlotResult):
    __slots__ = ()
    _what = "time response"


class _FreqResult(PlotResult):
    """``(magnitude, phase, omega)`` — the span quoted is the frequency one."""

    __slots__ = ()
    _what = "frequency response"

    def __repr__(self) -> str:
        omega = self[2]
        return (f"<frequency response: {len(omega)} points over "
                f"ω = {float(omega[0]):g}…{float(omega[-1]):g} rad/s"
                f"  —  unpack with  mag, phase, w = ...>")


class _PlotPair(tuple):
    """A pair of arrays with a named one-line display."""

    def __new__(cls, values, what: str):
        obj = super().__new__(cls, values)
        obj._what = what
        return obj

    def __repr__(self) -> str:
        return f"<{self._what}: {len(self[1])} gains  —  unpack with a, b = ...>"


def _split_trailing(systems, given, keyword: str):
    """
    Separate MATLAB's positional grid from the systems.

    MATLAB writes ``step(G, t)``, ``step(G, Tfinal)`` and ``bode(G, w)`` with
    the time or frequency grid as the last positional argument. Everything
    after the systems that is not a system is taken as that grid; line-style
    strings such as ``'r--'`` are accepted and ignored.
    """
    systems = list(systems)
    while systems and isinstance(systems[-1], str):
        systems.pop()
    if systems and not isinstance(systems[-1], ctl.LTI):
        if given is not None:
            raise TypeError(f"the grid was given twice — positionally and "
                            f"as {keyword}=")
        given = systems.pop()
    if not systems:
        raise TypeError("no system given")
    for sys in systems:
        if not isinstance(sys, ctl.LTI):
            raise TypeError(f"expected a system (tf or ss), got "
                            f"{type(sys).__name__}")
    if given is not None and not np.isscalar(given):
        given = np.asarray(given, dtype=float).ravel()
    if keyword == "t" and given is not None:
        arr = np.atleast_1d(np.asarray(given, dtype=float))
        if not np.all(np.isfinite(arr)):
            raise _matlab_error("The time vector or final time must be "
                                "finite.")
        if arr.size == 1 and arr[0] <= 0:
            raise _matlab_error("The final time must be positive.")
        if arr.size > 1:
            steps = np.diff(arr)
            if np.any(steps <= 0) or not np.allclose(
                    steps, steps[0], rtol=1e-6, atol=0.0):
                raise _matlab_error("The time vector must be evenly spaced "
                                    "and increasing.")
    return systems, given


def offset_response(sys, offset: float):
    """
    ``(y, x)`` of a model at rest with every input held at ``offset``: the
    level a step response with an InputOffset starts from. ``x`` is None for a
    transfer function.
    """
    u = np.full(sys.ninputs, float(offset))
    x = None
    if isinstance(sys, ctl.StateSpace):
        A, B, C, D = (np.atleast_2d(np.asarray(M, dtype=float))
                      for M in (sys.A, sys.B, sys.C, sys.D))
        E = np.eye(len(A)) - A if ctl.isdtime(sys, strict=True) else -A
        x = np.zeros(0)
        if A.size:
            try:
                x = np.linalg.solve(E, B @ u)
            except np.linalg.LinAlgError:
                x = None
        y = C @ x + D @ u if x is not None else None
    else:
        y = np.real(np.atleast_2d(ctl.dcgain(sys))) @ u
    if y is None or not np.all(np.isfinite(y)):
        raise _matlab_error(
            "step: the model has a pole at the origin (an integrator), so it "
            "cannot be at rest with a nonzero InputOffset.")
    return y, x


def _grid_of(sys, t, grid):
    """
    The times of one curve: ``t``, or else ``grid``, which several curves
    share and :func:`~evans.core.timeresp.time_grid` spaced as they need. A
    sampled model is drawn at its own samples up to the end of that grid.
    """
    if grid is None:
        return t
    if ctl.isdtime(sys, strict=True):
        Ts = 1.0 if sys.dt is True else float(sys.dt)
        return Ts * np.arange(max(2, int(np.floor(grid[-1] / Ts + 1e-9)) + 1))
    return grid


def _at_times(compute, sys, t):
    """``compute`` at the times ``t`` as given, or at even ones without."""
    if np.ndim(t):
        return compute(sys, t=t)
    return _time.even_response(compute, sys, t)


def _one_channel(name: str, systems, plot: bool) -> None:
    """One axes holds one input and one output."""
    if plot and any(g.ninputs * g.noutputs != 1 for g in systems):
        raise _matlab_error(f"{name}: pick one input and output of the model "
                            f"to draw, such as {name}(G[0, 0]).")


def step(*systems, t=None, plot: bool = True, amplitude: float = 1.0,
         offset: float = 0.0, grid=None):
    """Step response: ``step(G)``, ``step(G, t)`` or ``step(G, Tfinal)``."""
    systems, t = _split_trailing(systems, t, "t")
    spec = FigureSpec("time", "Step Response", "Time (s)", "Amplitude")
    out = []
    _one_channel("step", systems, plot)
    for i, sys in enumerate(systems):
        shift = offset_response(sys, offset)[0][0] if offset else 0.0
        if plot:
            response = _time.step_response(sys, t=_grid_of(sys, t, grid))
            spec.add(response.t, np.asarray(response.y).ravel() * amplitude
                     + shift, _name(sys, i))
        response = _at_times(_time.step_response, sys, _grid_of(sys, t, grid))
        out.append((response.t,
                    np.asarray(response.y).ravel() * amplitude + shift))
    if plot:
        emit(spec)
    return _TimeResult(out[0]) if len(out) == 1 else out


def impulse(*systems, t=None, plot: bool = True, grid=None):
    """Impulse response: ``impulse(G)``, ``impulse(G, t)`` or ``impulse(G, Tfinal)``."""
    systems, t = _split_trailing(systems, t, "t")
    spec = FigureSpec("time", "Impulse Response", "Time (s)", "Amplitude")
    out = []
    _one_channel("impulse", systems, plot)
    for i, sys in enumerate(systems):
        if plot:
            response = _time.impulse_response(sys, t=_grid_of(sys, t, grid))
            spec.add(response.t, np.asarray(response.y).ravel(),
                     _name(sys, i))
        response = _at_times(_time.impulse_response, sys,
                             _grid_of(sys, t, grid))
        out.append((response.t, np.asarray(response.y).ravel()))
    if plot:
        emit(spec)
    return _TimeResult(out[0]) if len(out) == 1 else out


def lsim(sys, u, t, x0=None, plot: bool = True, method: str = "auto"):
    """
    Response to an arbitrary input. ``u`` is ``N`` rows, one column per
    input, and ``t`` the ``N`` sample times, evenly spaced; both may be a
    row or a column for a single input. ``method`` is how the input is
    taken between samples: ``'zoh'`` holds it, ``'foh'`` joins the samples
    with straight lines, and ``'auto'`` holds an input that jumps and joins
    any other. Returns ``(t, y)``, ``y`` with one column per output.
    """
    t, u, x0 = (_real(v, "lsim") for v in (t, u, x0))
    t = np.asarray(t, dtype=float).reshape(-1)
    u = np.asarray(u, dtype=float)
    n = t.size
    if n < 2:
        raise ValueError("The time vector T must have at least two samples.")
    steps = np.diff(t)
    if np.any(steps <= 0) or not np.allclose(steps, steps[0], rtol=1e-6,
                                             atol=0.0):
        raise ValueError("The time vector T must be evenly spaced and "
                         "increasing.")
    if ctl.isdtime(sys, strict=True) and sys.dt is not True \
            and abs(steps[0] - sys.dt) > 1e-6 * sys.dt:
        raise ValueError(f"The time step of T must be the sample time of the "
                         f"model, {sys.dt:g} s, and it is {steps[0]:g} s.")
    nu = sys.ninputs
    rows = u.reshape(-1, 1) if u.ndim <= 1 or 1 in u.shape and nu == 1         else u
    if rows.ndim == 2 and rows.shape[0] != n and rows.shape[1] == n             and nu > 1 and rows.shape[0] == nu:
        raise ValueError("The input U must have one row per sample and one "
                         "column per input of the model.")
    if rows.shape[0] != n or rows.shape[1] != nu:
        raise ValueError("The input U must have one row per sample of T "
                         "and one column per input of the model.")
    if method == "auto":
        method = "zoh" if _jumps(rows) else "foh"
    state = None if x0 is None or np.size(x0) == 0 else np.asarray(
        x0, dtype=float).reshape(-1)
    if method == "zoh" and not ctl.isdtime(sys, strict=True):
        y = _lsim_zoh(sys, t, rows, state)
        t_out = t
    else:
        # python-control rejects X0=None; MATLAB's default is a system at rest.
        t_out, y = ctl.forced_response(
            sys if state is not None else _to_ss(sys), T=t, U=(rows[:, 0] if nu == 1 else rows.T),
            X0=0 if state is None else state, squeeze=False)[:2]
        y = np.asarray(y).reshape(sys.noutputs, -1).T
    if plot:
        spec = FigureSpec("time", "Response to input", "Time (s)", "Amplitude")
        for k in range(y.shape[1]):
            spec.add(t_out, y[:, k], "y" if y.shape[1] == 1 else f"y{k + 1}")
        for k in range(rows.shape[1]):
            spec.add(t_out, rows[:, k], "u" if nu == 1 else f"u{k + 1}",
                     style="dashed")
        emit(spec)
    return _TimeResult((t_out, y[:, 0] if y.shape[1] == 1 else y))


def _jumps(u) -> bool:
    """Whether an input reads as a step, a pulse or a square wave: between
    two samples it crosses more than three quarters of its whole range."""
    span = np.ptp(u, axis=0)
    return bool(np.any(np.abs(np.diff(u, axis=0)) > 0.75 * span))


def _lsim_zoh(sys, t, u, x0):
    """The response with the input held between samples: the model is
    discretised exactly at the sample step and run as a sequence."""
    S = _to_ss(sys)
    d = ctl.c2d(S, float(t[1] - t[0]), "zoh")
    A, B, C, D = (np.asarray(m, dtype=float) for m in (d.A, d.B, d.C, d.D))
    x = np.zeros(A.shape[0]) if x0 is None else x0
    if x.size != A.shape[0]:
        raise ValueError(f"The initial state X0 must have {A.shape[0]} "
                         f"entries, one per state.")
    y = np.empty((len(t), C.shape[0]))
    for k in range(len(t)):
        y[k] = C @ x + D @ u[k]
        x = A @ x + B @ u[k]
    return y


def _free_response(sys, x0, whole) -> np.ndarray:
    """The outputs at the times of :func:`~evans.core.timeresp.from_zero`
    of a model let go at ``x0`` at 0; there is no state before that."""
    grid, asked, before = whole
    model = _to_ss(sys)
    x = np.broadcast_to(np.ravel(x0), (model.nstates,)).astype(float)
    if ctl.isdtime(sys, strict=True):
        y = np.atleast_2d(ctl.initial_response(sys, T=grid, X0=x)[1])
    else:
        from scipy.linalg import expm
        y = np.array([model.C @ expm(model.A * at) @ x for at in grid]).T
    return np.where(before, np.nan, np.atleast_2d(y)[:, asked])


def initial(sys, x0, t=None, plot: bool = True):
    """Free response from an initial state."""
    x0 = _real(x0, "initial")
    if t is None:
        t = np.linspace(0, 10, 500)
    whole = _time.from_zero(sys, t) if np.ndim(t) else None
    if whole is None:
        t_out, y = ctl.initial_response(sys, T=t, X0=x0)[:2]
    else:
        t_out, y = np.asarray(t, float).reshape(-1), _free_response(
            sys, x0, whole)
    y = np.atleast_2d(np.asarray(y))
    if plot:
        spec = FigureSpec("time", "Initial-condition response",
                          "Time (s)", "Amplitude")
        for i, row in enumerate(y):
            spec.add(t_out, row, f"y{i}" if y.shape[0] > 1 else "y")
        emit(spec)
    return _TimeResult((t_out, y[0] if y.shape[0] == 1 else y))


def ramp(sys, t=None, slope: float = 1.0, plot: bool = True):
    """Ramp response — not in MATLAB, but control exercises ask for it often."""
    _need_siso(sys, "ramp")
    response = _at_times(
        lambda g, t: _time.ramp_response(g, slope=slope, t=t), sys, t)
    y = np.asarray(response.y).ravel()
    if plot:
        spec = FigureSpec("time", "Ramp Response", "Time (s)", "Amplitude")
        spec.add(response.t, y, "y")
        spec.add(response.t, slope * response.t, "input", style="dashed")
        emit(spec)
    return _TimeResult((response.t, y))


# ──────────────────────────────────────────────────────────────
#  Frequency response (plotting)
# ──────────────────────────────────────────────────────────────

def bode(*systems, w=None, plot: bool = True):
    """Bode magnitude and phase. Returns ``(mag, phase_deg, omega)``."""
    systems, w = _split_trailing(systems, w, "w")
    spec = FigureSpec("bode", "Bode Diagram", "ω (rad/s)", "")
    out = []
    for i, sys in enumerate(systems):
        data = _freq.bode(sys, omega=w)
        spec.add(data.omega, data.plot_dB, _name(sys, i))
        spec.extra.setdefault("phase", []).append(
            (data.omega, data.phase_deg, _name(sys, i)))
        spec.extra.setdefault("margins", []).append(
            {"wc": data.wc, "w180": data.w180,
             "gm_dB": data.gm_dB, "pm_deg": data.pm_deg})
        out.append((10 ** (data.mag_dB / 20), data.phase_deg, data.omega))
    if plot:
        emit(spec)
    return _FreqResult(out[0]) if len(out) == 1 else out


def nyquist(*systems, w=None, plot: bool = True):
    """
    Nyquist diagram, with the −1 point and the encirclement count.

    ``grid on`` afterwards draws the M-circles, as MATLAB's does.
    """
    systems, w = _split_trailing(systems, w, "w")
    spec = FigureSpec("nyquist", "Nyquist Diagram", "Re", "Im")
    out = []
    for i, sys in enumerate(systems):
        data = _freq.nyquist(sys, omega=w)
        spec.add(data.H_pos.real, data.H_pos.imag, _name(sys, i))
        spec.add(data.H_neg.real, data.H_neg.imag, "", style="dashed")
        spec.extra.setdefault("counts", []).append(
            {"N": data.encirclements, "P": data.P, "Z": data.Z,
             "on_axis": data.on_axis})
        out.append(data)
    if plot:
        emit(spec)
    return out[0] if len(out) == 1 else out


def nichols(*systems, w=None, plot: bool = True):
    """Nichols chart. ``grid on`` or ``ngrid`` adds the M- and N-contours."""
    systems, w = _split_trailing(systems, w, "w")
    spec = FigureSpec("xy", "Nichols Chart", "Phase (°)", "|L| (dB)")
    # So that ``grid on`` draws the Nichols chart's grid, as in MATLAB.
    spec.extra["nichols"] = True
    out = []
    for i, sys in enumerate(systems):
        data = _freq.nichols(sys, omega=w)
        spec.add(data.phase_deg, _freq.plottable_dB(data.mag_dB),
                 _name(sys, i))
        out.append(data)
    if plot:
        emit(spec)
    return out[0] if len(out) == 1 else out


def pzmap(*systems, plot: bool = True):
    """Pole-zero map."""
    spec = FigureSpec("pzmap", "Pole-Zero Map", "Re", "Im")
    for i, sys in enumerate(systems):
        poles = np.atleast_1d(ctl.poles(sys))
        zeros = _ss.zeros_of(sys)
        spec.add(poles.real, poles.imag, f"poles {_name(sys, i)}",
                 style="scatter")
        if len(zeros):
            spec.add(zeros.real, zeros.imag, f"zeros {_name(sys, i)}",
                     style="scatter")
    spec.extra["discrete"] = bool(getattr(systems[0], "dt", 0))
    if plot:
        emit(spec)
    return spec


def rlocus(sys, kvect=None, plot: bool = True):
    """Root locus as gain varies; ``kvect`` gives the gains themselves."""
    _need_siso(sys, "rlocus")
    data = _stab.root_locus(sys, K_values=kvect)
    spec = FigureSpec("rlocus", "Root Locus", "Re", "Im")
    for branch in range(data.roots.shape[1]):
        column = data.roots[:, branch]
        spec.add(column.real, column.imag, f"branch {branch + 1}")
    spec.extra["open_loop"] = (np.atleast_1d(ctl.poles(sys)),
                               np.atleast_1d(ctl.zeros(sys)))
    spec.extra["discrete"] = bool(getattr(sys, "dt", 0))
    spec.extra["K_marginal"] = data.K_marginal
    spec.extra["omega_marginal"] = data.omega_marginal
    if plot:
        emit(spec)
    return _PlotPair((data.roots, data.K_values), "root locus")


def figure_spec_for(sys, kind: str = "time"):
    """Build a figure without emitting it — for tests and custom renderers."""
    return {"time": step, "bode": bode, "nyquist": nyquist,
            "pzmap": pzmap}[kind](sys, plot=False)


# ──────────────────────────────────────────────────────────────
#  Modern control
# ──────────────────────────────────────────────────────────────

def ctrb(A, B=None):
    """Controllability matrix, from ``(A, B)`` or a state-space model."""
    if B is None:
        A, B = np.asarray(A.A), np.asarray(A.B)
    return _struct.controllability_matrix(A, B)


def obsv(A, C=None):
    """Observability matrix, from ``(A, C)`` or a state-space model."""
    if C is None:
        A, C = np.asarray(A.A), np.asarray(A.C)
    return _struct.observability_matrix(A, C)


def gram(sys, which: str = "c"):
    """Gramian — via scipy's Lyapunov solver, so no slycot is needed."""
    return _struct.gramian(sys, which)


def _column(values):
    """Values that MATLAB returns as a column, one on each row, and real
    when they all are."""
    values = np.asarray(values)
    if np.iscomplexobj(values) and not np.any(values.imag):
        values = values.real
    return np.reshape(values, (-1, 1))


def hsvd(sys):
    """Hankel singular values; ``Inf`` for each unstable mode."""
    if isinstance(sys, ctl.TransferFunction):
        sys = _ss.minimal(_to_ss_response(minreal(sys)))
    elif isinstance(sys, ctl.StateSpace):
        sys = _to_ss_response(sys)
    return _column(_struct.hankel_values_any(sys))


def balred(sys, order: int):
    """Balanced truncation to ``order`` states. A transfer function gives a
    transfer function; states that do not show in the response go first."""
    if isinstance(sys, ctl.TransferFunction):
        return ctl.tf(balred(_to_ss_response(minreal(sys)), order))
    if isinstance(sys, ctl.StateSpace):
        sys = _to_ss_response(sys)
    if isinstance(sys, ctl.StateSpace) and isinstance(order, (int, float)) \
            and 1 <= order <= sys.nstates:
        smallest = _ss.minimal(sys)
        if smallest.nstates < sys.nstates:
            if order >= smallest.nstates:
                return smallest
            sys = smallest
    return _struct.balanced_reduction(sys, order)[0]


def place(sys_or_A, B=None, poles=None):
    """Pole placement, returning ``K``. Accepts a system or ``(A, B, poles)``."""
    if B is None and poles is not None:
        return _fbk.place(sys_or_A, poles).K
    if poles is None:
        raise _matlab_error("place needs the matrices and the poles: "
                            "place(A, B, p). For a model, take them from "
                            "sys = ss(G): place(sys.A, sys.B, p).")
    return _fbk.place(_ss.state_space(sys_or_A, B, np.eye(
        np.atleast_2d(sys_or_A).shape[0])), poles).K


def acker(A, B, poles):
    """State-feedback gain ``K`` placing the poles of ``A − BK``, by Ackermann's formula."""
    return _fbk.acker(_ss.state_space(
        A, B, np.eye(np.atleast_2d(A).shape[0])), poles).K


def lqr(sys, Q=None, R=None, *more):
    """
    ``(K, P, eigenvalues)`` — MATLAB's ``[K, S, e]``. ``lqr(A, B, Q, R)``
    is the continuous-time model ``x' = Ax + Bu`` given as matrices.
    """
    N = None
    if not isinstance(sys, ctl.LTI):
        if len(more) not in (1, 2):
            raise ValueError("lqr takes a model, lqr(sys, Q, R), or "
                             "matrices, lqr(A, B, Q, R).")
        A = np.atleast_2d(np.asarray(sys, dtype=float))
        sys = ctl.ss(A, Q, np.eye(A.shape[0]), 0)
        Q, R = R, more[0]
        N = more[1] if len(more) > 1 else None
    elif len(more) > 1:
        raise ValueError("lqr takes a model, lqr(sys, Q, R), or "
                         "matrices, lqr(A, B, Q, R).")
    elif more:
        N = more[0]
    design = _fbk.lqr(sys, Q, R, N)
    return design.K, design.riccati, _column(design.eigenvalues)


def lqi(sys, Q=None, R=None):
    """
    LQR with integral action on the tracking error: ``(K, P, eigenvalues)``.

    ``K`` has one extra column, the gain on the integral state.
    """
    design = _fbk.lqi(sys, Q, R)
    return design.K, design.riccati, _column(design.eigenvalues)


def lqe(sys, W=None, V=None, *more):
    """
    Kalman filter gain: ``(L, P, eigenvalues)``. ``lqe(sys, W, V)``, or
    MATLAB's ``lqe(A, G, C, Q, R)`` for ``x' = Ax + Gw``, ``y = Cx + v``.
    """
    if not isinstance(sys, ctl.LTI):
        if len(more) != 2:
            raise _matlab_error(
                "lqe takes a model, lqe(sys, W, V), or matrices, "
                "lqe(A, G, C, Q, R); the cross-covariance N is not "
                "supported.")
        A = np.atleast_2d(np.asarray(sys, dtype=float))
        G = np.atleast_2d(np.asarray(W, dtype=float))
        C = np.atleast_2d(np.asarray(V, dtype=float))
        Q, R = (np.atleast_2d(np.asarray(M, dtype=float)) for M in more)
        n = A.shape[0]
        if G.shape[0] != n or C.shape[1] != n \
                or Q.shape != (G.shape[1], G.shape[1]):
            raise _matlab_error(
                "lqe: G must have one row for each state, Q one row and "
                "column for each column of G, and C one column for each "
                "state.")
        sys = ctl.ss(A, np.zeros((n, 1)), C, np.zeros((C.shape[0], 1)))
        W, V = G @ Q @ G.T, R
    elif more:
        raise _matlab_error("lqe takes a model, lqe(sys, W, V), or matrices, "
                            "lqe(A, G, C, Q, R).")
    design = _obs.kalman(sys, W, V)
    return design.L, design.riccati, _column(design.eigenvalues)


def _real(value, what: str):
    """``value`` without a zero imaginary part; a real one is refused, not
    cut off: Evans models and signals are real."""
    if value is None or isinstance(value, str) or not np.iscomplexobj(value):
        return value
    if np.any(np.imag(value)):
        raise _matlab_error(f"{what}: a complex value is not supported; "
                            f"Evans models and signals are real.")
    return np.real(value)


def _real_gain(sys, what: str):
    """An operand of an interconnection: a model, or a real gain."""
    return sys if isinstance(sys, ctl.LTI) else _real(sys, what)


def _matlab_error(message: str):
    """A MATLAB-style error (no Python class name in front of the text)."""
    from .matlab_runtime import MatlabError
    return MatlabError(message)


def kalman(sys, Qn=None, Rn=None, Nn=None, *more):
    """
    MATLAB's ``[kest, L, P] = kalman(sys, Qn, Rn)``: the steady-state Kalman
    estimator as a state-space model, its gain ``L`` and the error covariance
    ``P``. The last ``size(Qn, 1)`` inputs of ``sys`` are the process noise
    ``w``, with covariance ``Qn``; those before them are the known inputs
    ``u``. ``Rn`` (outputs by outputs) is the covariance of the measurement
    noise. ``kest`` takes ``[u; y]`` and returns ``[yhat; xhat]``.
    """
    if more:
        raise _matlab_error("kalman(sys, Qn, Rn, Nn) is as far as Evans "
                            "goes: choosing sensors and known inputs by "
                            "index is not supported.")
    if not isinstance(sys, ctl.StateSpace):
        raise _matlab_error("kalman: the first argument must be a state-space "
                         "model, ss(A,B,C,D).")
    if ctl.isdtime(sys, strict=True):
        raise _matlab_error("kalman: discrete-time models are not supported "
                         "yet; use lqe.")
    A, B, C, D = (np.atleast_2d(np.asarray(M, dtype=float))
                  for M in (sys.A, sys.B, sys.C, sys.D))
    n, m, p = A.shape[0], B.shape[1], C.shape[0]
    q = np.eye(m) if Qn is None else np.atleast_2d(np.asarray(Qn, dtype=float))
    nw = q.shape[0]
    if q.shape[1] != nw or nw > m:
        raise _matlab_error(
            "kalman: Qn must be square, with one row for each noise input of "
            "sys (the last inputs); sys has "
            f"{m} input{'s' if m != 1 else ''}.")
    nu = m - nw
    Bu, G = B[:, :nu], B[:, nu:]
    Du, H = D[:, :nu], D[:, nu:]
    r = np.eye(p) if Rn is None else np.asarray(Rn, dtype=float)
    if r.size == 1:
        r = np.eye(p) * float(r.reshape(-1)[0])
    elif r.shape != (p, p):
        raise _matlab_error(
            f"kalman: Rn must be {p}-by-{p}, one row for each output.")
    # Nn = E{wv'}: one row for each noise input, one column for each output.
    cross = np.zeros((nw, p))
    if Nn is not None and np.size(Nn):
        given = np.asarray(Nn, dtype=float)
        if given.size == 1 and not given.reshape(-1)[0]:
            pass
        elif given.size == nw * p:
            cross = given.reshape(nw, p)
        else:
            raise _matlab_error(f"kalman: Nn must be {nw}-by-{p}, noise "
                                f"inputs by outputs.")
    Hn = H @ cross
    design = _obs.kalman(sys, G @ q @ G.T, r + Hn + Hn.T + H @ q @ H.T,
                         G @ (q @ H.T + cross))
    L, P = design.L, design.riccati
    kest = ctl.StateSpace(
        A - L @ C, np.hstack([Bu - L @ Du, L]),
        np.vstack([C, np.eye(n)]),
        np.block([[Du, np.zeros((p, p))],
                  [np.zeros((n, nu)), np.zeros((n, p))]]))
    return kest, L, P


def estim(sys, poles, *more):
    """Luenberger observer gain ``L``."""
    if more:
        raise _matlab_error(
            "estim(sys, L, sensors, known), which builds the estimator from "
            "a gain, is not supported: Evans's estim(sys, p) designs the gain "
            "from the pole locations p. See help estim.")
    return _obs.observer(sys, poles).L


def isctrb(sys) -> bool:
    """Whether a state-space model is controllable."""
    return _struct.analyse_structure(sys).controllable


def isobsv(sys) -> bool:
    """Whether a state-space model is observable."""
    return _struct.analyse_structure(sys).observable


def canon(sys, form: str = "modal"):
    """Canonical form: ``modal``, ``companion``/``controllable``, ``observable``."""
    builder = {
        "modal": _ss.modal_form,
        "companion": _ss.controllable_form,
        "controllable": _ss.controllable_form,
        "reachable": _ss.controllable_form,
        "observable": _ss.observable_form,
    }
    if form not in builder:
        raise ValueError(
            f"unknown canonical form {form!r}; "
            f"use one of {', '.join(sorted(builder))}")
    return builder[form](sys)


# ──────────────────────────────────────────────────────────────
#  Discrete time
# ──────────────────────────────────────────────────────────────

def c2d(sys, dt: float, method: str = "zoh", prewarp=None, *more):
    """
    Discretise a continuous model with sample time ``dt``.

    ``method`` is ``zoh`` (the default, what a D/A converter does), ``tustin``
    or ``bilinear``, ``euler``, ``backward_diff`` or ``matched``. ``prewarp``
    makes ``tustin`` exact at one chosen frequency.
    """
    if not isinstance(dt, (int, float, np.integer, np.floating)) \
            or isinstance(dt, bool):
        from .matlab_runtime import MatlabError
        raise MatlabError("c2d: the sample time must be a positive "
                          "number.")
    if isinstance(prewarp, str):     # c2d(G, Ts, 'tustin', 'PrewarpFrequency', w)
        if prewarp.lower() != "prewarpfrequency" or len(more) != 1 \
                or str(method).lower() not in ("tustin", "bilinear"):
            raise _matlab_error("c2d: the option after the method is "
                                "'PrewarpFrequency', w, with 'tustin'.")
        prewarp = _frequency(more[0])
    elif more:
        raise _matlab_error("c2d: too many input arguments.")
    elif str(method).lower() == "prewarp":     # c2d(G, Ts, 'prewarp', w)
        if prewarp is None:
            raise _matlab_error("c2d: 'prewarp' needs the frequency after it.")
        method, prewarp = "tustin", _frequency(prewarp)
    if isinstance(prewarp, dict):              # c2d(G, Ts, 'tustin', opts)
        method = {**prewarp, "Method": (prewarp.get("Method")
                  if str(prewarp.get("Method", "zoh")).lower() != "zoh"
                  else method)}
        prewarp = None
    if isinstance(method, dict):               # c2dOptions(...)
        wp = method.get("PrewarpFrequency", 0.0)
        prewarp = float(np.asarray(wp, float).reshape(-1)[0]) or prewarp
        method = str(method.get("Method", "zoh"))
        if prewarp and method.lower() not in ("tustin", "bilinear"):
            from .matlab_runtime import MatlabError
            raise MatlabError("c2d: PrewarpFrequency needs the 'tustin' "
                              "method.")
    if _ic.is_transfer_matrix(sys):
        return _ic.each_entry(lambda g: _discrete.c2d(g, dt, method, prewarp), sys)
    out = _discrete.c2d(sys, dt, method, prewarp)
    lost = _discrete.digits_lost(sys, out, method, prewarp)
    if lost:
        print(f"Warning: c2d: {lost} c2d(ss(G), Ts) keeps them.")
    if hasattr(sys, "Kp") and prewarp is None:
        _discretised_gains(out, sys, float(dt), str(method).lower())
    return out


def _discretised_gains(out, C, Ts: float, method: str) -> None:
    """
    ``c2d`` of a PID is a PID, as in MATLAB: ``'zoh'`` gives the forward
    Euler form with new filter gains, ``'tustin'`` the trapezoidal form
    with the same ones. Other methods give a plain model.
    """
    Kp, Ki, Kd, Tf = C.Kp, C.Ki, C.Kd, C.Tf
    if method == "zoh":
        if Tf:
            sampled = Ts / -math.expm1(-Ts / Tf)
            Kd, Tf = Kd * sampled / Tf, sampled
    elif method not in ("tustin", "bilinear"):
        return
    else:
        out._evans_pid_method = "tustin"
    for name, value in zip(("Kp", "Ki", "Kd", "Tf"), (Kp, Ki, Kd, Tf),
                           strict=True):
        setattr(out, name, float(value))


def _frequency(value) -> float:
    """A prewarp frequency: one positive number."""
    w = np.asarray(value, dtype=float).reshape(-1)
    if w.size != 1 or not (np.isfinite(w[0]) and w[0] > 0):
        raise _matlab_error("c2d: the prewarp frequency must be one positive "
                            "number.")
    return float(w[0])


def d2c(sys, method: str = "zoh"):
    """
    Continuous equivalent. python-control has no ``d2c``; this one does.

    Returns the same kind of model it was given — a transfer function back for
    a transfer function — so ``d2c(c2d(G, Ts))`` round-trips to something you
    can compare with ``G`` directly.
    """
    if _ic.is_transfer_matrix(sys):
        return _ic.each_entry(lambda g: d2c(g, method), sys)
    recovered = _discrete.d2c(sys, method)
    if isinstance(sys, ctl.TransferFunction):
        G = _tfu.ss_to_tf(recovered)
        if sys.ninputs * sys.noutputs != 1:
            return G
        # A pole at z = 1 is one at s = 0, not at the logarithm's round-off.
        den = np.array(G.den[0][0], dtype=float)
        _, integrators = _tfu.strip_root(
            [Fraction(float(c)) for c in sys.den[0][0][::-1]], 1)
        if integrators and len(den) > integrators:
            den[len(den) - integrators:] = 0.0
            return ctl.tf(G.num[0][0], den)
        return G
    return recovered


def deadbeat(sys):
    """
    State feedback placing every closed-loop eigenvalue of a discrete model
    at ``z = 0``, so the state reaches zero in ``n`` samples.
    """
    _need_siso(sys, "deadbeat")
    return _discrete.deadbeat(sys)


# ──────────────────────────────────────────────────────────────
#  Controller design
# ──────────────────────────────────────────────────────────────

def pid(*args):
    """
    ``pid(Kp, Ki, Kd, Tf)``, or sampled with ``pid(Kp, Ki, Kd, Tf, Ts)``
    and ``pid(..., 'Ts', Ts)``.
    """
    from ..core.tuning import PIDParams, discrete_pid_tf, pid_tf
    values, Ts = list(args), 0.0
    for i, a in enumerate(values):
        if isinstance(a, str):
            rest = values[i:]
            if len(rest) != 2 or str(a).lower() != "ts":
                raise _matlab_error(
                    f"pid: the only option is 'Ts', the sample time; "
                    f"'{a}' is not supported.")
            values, Ts = values[:i], rest[1]
            break
    else:
        if len(values) == 5:
            Ts = values.pop()
    if len(values) > 4:
        raise _matlab_error("pid: too many input arguments.")
    Kp, Ki, Kd, Tf = (_real(v, "pid") for v in
                      values + [1.0, 0.0, 0.0, 0.0][len(values):])
    Ts = np.asarray(Ts, dtype=float).reshape(-1)
    if Ts.size != 1 or not np.isfinite(Ts[0]) or Ts[0] < 0:
        raise _matlab_error("pid: the sample time must be a positive number, "
                            "or 0 for continuous time.")
    params = PIDParams(Kp=Kp, Ki=Ki, Kd=Kd, Tf=Tf)
    C = discrete_pid_tf(params, float(Ts[0])) if Ts[0] else pid_tf(params)
    return _with_gains(C, params)


def _with_gains(C, params):
    """``C.Kp`` and the other gains, as MATLAB's ``pid`` objects have them.
    Arithmetic gives a plain model again, as it does there."""
    for name in ("Kp", "Ki", "Kd", "Tf"):
        setattr(C, name, float(np.asarray(getattr(params, name)).reshape(-1)[0]))
    return C


def _check_corners(name: str, alpha, tau) -> None:
    for label, value in (("alpha", alpha), ("tau", tau)):
        if not np.isscalar(value) and np.size(value) != 1 or not np.real(value) > 0:
            raise _matlab_error(f"{name}: {label} must be a positive number.")


def lead(K=1.0, alpha=0.1, tau=1.0):
    """
    Lead compensator ``K·(τs + 1)/(ατs + 1)`` with ``alpha < 1``.

    Adds phase around ``ω = 1/(τ√α)``, as a PD does.
    """
    from ..core.tuning import LeadLagParams, lead_tf
    _check_corners("lead", alpha, tau)
    if alpha >= 1:
        raise _matlab_error(f"lead: alpha must be below 1 (it is {alpha:g}). "
                            f"For alpha > 1 use lag(K, alpha, tau).")
    return lead_tf(LeadLagParams(K=K, alpha=alpha, tau=tau, is_lead=True))


def lag(K=1.0, alpha=10.0, tau=1.0):
    """
    Lag compensator ``K·(τs + 1)/(ατs + 1)`` with ``alpha > 1``.

    Raises the low-frequency gain while leaving the phase near crossover
    almost untouched, as a PI does.
    """
    from ..core.tuning import LeadLagParams, lag_tf
    _check_corners("lag", alpha, tau)
    if alpha <= 1:
        raise _matlab_error(f"lag: alpha must be above 1 (it is {alpha:g}). "
                            f"For alpha < 1 use lead(K, alpha, tau).")
    return lag_tf(LeadLagParams(K=K, alpha=alpha, tau=tau, is_lead=False))


def pade(T: float, order: int = 2):
    """Padé approximation of a delay."""
    return _tfu.pure_delay_pade(T, order)


def zn(sys, method: str = "ultimate", controller: str = "PID"):
    """Ziegler–Nichols tuning: ``'ultimate'`` or ``'step'``."""
    _need_siso(sys, "zn")
    from ..core.tuning import zn_gains, zn_step, zn_ultimate
    result = (zn_ultimate(sys) if method == "ultimate" else zn_step(sys))
    return zn_gains(result, controller, sys)


def errconst(sys) -> dict[str, float]:
    """
    Static error constants and steady-state errors of the loop ``sys``.

    A discrete loop counts its poles at ``z = 1`` and takes the discrete
    limits ``Kp = G(1)``, ``Kv = lim (z−1)G/Ts``, ``Ka = lim (z−1)²G/Ts²``.
    Writing ``z = w + 1`` turns those into the continuous limits at ``w = 0``,
    so the same analysis answers both once the scale ``Ts`` is put back.
    """
    _need_siso(sys, "errconst")
    if not isinstance(sys, ctl.LTI):
        # Checked here: what python-control raises for a string, a cell or
        # a matrix differs between its versions.
        from .matlab_runtime import MatlabError
        raise MatlabError("The input must be a dynamic system model (tf, ss "
                          "or zpk).")
    ts = None
    if ctl.isdtime(sys, strict=True) or not isinstance(
            sys, ctl.TransferFunction):
        # From the model itself: a transfer function made of a state-space
        # one, or shifted to w, may have lost the digits this is about.
        n, K = _tfu.lowest_term(sys)
        if ctl.isdtime(sys, strict=True):
            ts = 1.0 if sys.dt is True else float(sys.dt)
        sys = ctl.tf([K], [1.0] + [0.0] * n)
    report = _perf.analyse_performance(sys)
    out = {"Type": report.system_type, "Kp": report.Kp, "Kv": report.Kv,
           "Ka": report.Ka, "ess_step": report.ess_step,
           "ess_ramp": report.ess_ramp, "ess_parabola": report.ess_parabola}
    if ts is not None:
        out["Kv"], out["Ka"] = report.Kv / ts, report.Ka / ts ** 2
        out["ess_ramp"] = report.ess_ramp * ts
        out["ess_parabola"] = report.ess_parabola * ts ** 2
    return out


# ──────────────────────────────────────────────────────────────
#  Simulation
# ──────────────────────────────────────────────────────────────

def sim(model, t_end: float = 10.0, **kwargs):
    """Run a Simulink model. ``sim(model, 20)``."""
    from ..sim import simulate
    return simulate(model, t_end=t_end, **kwargs)


def linearize(model, input_port: str, output_port: str, **kwargs):
    """Linearise a Simulink model about an operating point."""
    from ..sim.linearize import linearize as _lin
    return _lin(model, input_port, output_port, **kwargs).transfer_function()


# ──────────────────────────────────────────────────────────────
#  The apps
# ──────────────────────────────────────────────────────────────

def pidtune(sys, kind: str = "PI", wc: float | None = None,
            pm: float = 60.0, Tf: float = 0.0):
    """
    Tune a PID by loop shaping: ``C = pidtune(G, 'pi')``.

    Returns the controller, so it composes the way MATLAB's does —
    ``T = feedback(pidtune(G, 'pid') * G, 1)``. The full report (achieved
    crossover, margin, overshoot, and *why* if the target was impossible) is
    attached as ``C.tuning``; print it with ``C.tuning.describe()``.
    """
    _need_siso(sys, "pidtune")
    from ..core.pidtune import PIDKind, tune
    if isinstance(kind, ctl.LTI):              # a controller names the type
        kind, Tf = _controller_type(kind, Tf)
    names = [k.value for k in PIDKind]
    kind = str(kind).upper()
    filtered = kind in ("PIDF", "PDF")     # the filter is chosen here too
    if filtered:
        kind = kind[:-1]
    if kind not in names:
        raise _matlab_error(
            f"pidtune: '{kind}' is not a controller type Evans tunes. Use one "
            f"of {', '.join(repr(n) for n in names)}, with Tf for a filtered "
            f"derivative.")
    result = tune(sys, kind, wc=wc, pm_deg=pm, Tf=Tf)
    if filtered and not Tf and result.feasible and result.target_wc:
        # A pole 50 times beyond the crossover: about 1° of margin. On a
        # sampled plant the filter's pole is 1 − Ts/Tf, which a Tf under Ts
        # puts below 0 and one under Ts/2 outside the unit circle.
        Tf = 0.02 / result.target_wc
        if ctl.isdtime(sys, strict=True):
            Tf = max(Tf, 1.0 if sys.dt is True else float(sys.dt))
        result = tune(sys, kind, wc=wc, pm_deg=pm, Tf=Tf)
    if not result.feasible:
        raise _matlab_error(f"pidtune: {result.note}")
    if not result.stable:
        print(f"Warning: pidtune: the closed loop with this {result.kind.value}"
              f" controller is not stable. Try another type or crossover.")
    controller = _with_gains(result.C, result.params)
    controller.tuning = result
    return controller


def _controller_type(C, Tf: float):
    """``pidtune(G, pid(1, 1))``: the type, and filter, ``C`` has."""
    tf = _tfu.as_tf(C)
    num = np.trim_zeros(np.asarray(tf.num[0][0], dtype=float), "f")
    den = np.trim_zeros(np.asarray(tf.den[0][0], dtype=float), "f")
    sampled = ctl.isdtime(C, strict=True)
    origin = 1.0 if sampled else 0.0
    integrator = bool(den.size > 1 and abs(np.polyval(den, origin))
                      < 1e-9 * np.abs(den).max())
    filtered = den.size - 1 - integrator
    order = max(num.size - 1, 0)
    if filtered > 1 or order > integrator + 1:
        raise _matlab_error("pidtune: the second argument must be a type "
                            "such as 'PI', or a PID controller.")
    derivative = order - integrator == 1 or filtered == 1
    if integrator:
        kind = "PID" if derivative else ("PI" if order else "I")
    else:
        kind = "PD" if derivative else "P"
    if filtered == 1 and not Tf:
        pole = np.roots(np.polydiv(den, [1.0, -origin])[0]
                        if integrator else den)[0].real
        Tf = (-1.0 / pole) if not sampled else float(tf.dt) / (1.0 - pole)
    return kind, float(Tf)


def mtune(sys, M: float, unit: str = "dB"):
    """
    P gain that makes the Nichols curve tangent to the closed-loop M-contour:
    ``K = mtune(G, 2.3)`` (M in dB, as the contours are labelled), or
    ``mtune(G, 1.3, 'abs')`` for a linear |T| peak.
    """
    _need_siso(sys, "mtune")
    from ..core.pidtune import tune_p_for_peak
    lin = float(M) if unit.lower() in ("abs", "lin", "linear")         else 10 ** (float(M) / 20)
    result = tune_p_for_peak(sys, lin)
    controller = ctl.tf([result.K], [1])
    controller.tuning = result
    return controller


def ltiview(*systems, **named):
    """
    Compare systems in a plot pane: ``ltiview(G, T)`` or
    ``ltiview(plant=G, loop=L)``.

    Positional systems are named after their position; keyword arguments keep
    the name you give them, which is what makes a four-curve comparison
    readable.
    """
    from .apps import AppRequest
    from .apps import emit as _emit
    entries = {f"sys{i + 1}": sys for i, sys in enumerate(systems)}
    entries.update(named)
    return _emit(AppRequest("ltiview", entries))


def sisotool(plant=None, compensator=None):
    """
    Design on the root locus in the Design tab: ``sisotool(G)``, or
    ``sisotool(G, C)`` to start from the compensator ``C``.

    With no argument it opens on the app's current plant.
    """
    from ..core.designer import Compensator
    from .apps import AppRequest
    from .apps import emit as _emit
    _continuous_design("sisotool", plant, compensator)
    systems = {}
    if plant is not None:
        systems["plant"] = plant
    if compensator is not None:
        if Compensator.from_tf(compensator).gain < 0:
            # The designer's gain runs over K ≥ 0; opening on −K would show
            # the locus of a different loop with no word said.
            raise ValueError("sisotool: the designer tunes a gain K ≥ 0, "
                             "and this compensator's K is negative. Put the "
                             "sign in the plant instead: sisotool(-G, -C).")
        systems["compensator"] = compensator
    return _emit(AppRequest("sisotool", systems))


def _continuous_design(name: str, *systems) -> None:
    """The Design tab writes into the loop, which is continuous only."""
    from ..core.architecture import check_continuous
    for system in systems:
        try:
            check_continuous(system)
        except ValueError as exc:
            raise _matlab_error(f"{name}: {exc}") from None


def pidtuner(plant=None, kind: str | None = None):
    """
    Tune a PID in the Design tab: ``pidtuner(G, 'pid')``. Without a type
    the tab keeps the one chosen in it (PI the first time).
    """
    from .apps import AppRequest
    from .apps import emit as _emit
    _continuous_design("pidtuner", plant)
    systems = {"plant": plant} if plant is not None else {}
    options = {"kind": kind.upper()} if kind else {}
    return _emit(AppRequest("pidtuner", systems, options))


# ──────────────────────────────────────────────────────────────
#  Namespace assembly
# ──────────────────────────────────────────────────────────────

#: Grouped for the help listing, and so the workspace browser can tell a
#: command from a user variable.
_GROUPS: dict[str, tuple[str, ...]] = {
    "Build": ("tf", "ss", "zpk", "tf2ss", "ss2tf", "pade", "pid", "lead",
              "lag"),
    "Connect": ("series", "parallel", "feedback", "minreal"),
    "Inspect": ("pole", "zero", "damp", "dcgain", "stepinfo", "margin",
                "allmargin", "bandwidth", "routh", "jury", "errconst",
                "mpsplit"),
    "Time": ("step", "impulse", "lsim", "initial", "ramp"),
    "Frequency": ("bode", "nyquist", "nichols", "pzmap", "rlocus"),
    "State space": ("ctrb", "obsv", "gram", "hsvd", "balred", "canon",
                    "isctrb", "isobsv"),
    "Design": ("place", "acker", "lqr", "lqi", "lqe", "kalman", "estim",
               "zn", "mtune"),
    "Discrete": ("c2d", "d2c", "deadbeat"),
    "Simulink": ("sim", "linearize"),
    "Apps": ("pidtune", "ltiview", "sisotool", "pidtuner"),
}


def build_namespace(extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    The dictionary a console session starts with.

    numpy is available as ``np`` and python-control as ``ctl``, so anything
    the aliases do not cover is still one import away rather than a dead end.
    """
    namespace: dict[str, Any] = {
        "__name__": "__console__",
        "np": np, "numpy": np, "ctl": ctl, "control": ctl,
        "pi": math.pi, "inf": math.inf, "j": 1j, "i": 1j,
        "linspace": np.linspace, "logspace": np.logspace,
        "arange": np.arange, "zeros": np.zeros, "ones": np.ones,
        "eye": np.eye, "diag": np.diag, "sqrt": np.sqrt, "exp": np.exp,
        "abs": np.abs, "real": np.real, "imag": np.imag,
        "roots": np.roots, "poly": np.poly, "conv": np.convolve,
        "help": help_cmd, "help_fm": help_cmd,   # help_fm: the old name
    }
    for names in _GROUPS.values():
        for name in names:
            namespace[name] = globals()[name]
    namespace["s"] = ctl.tf([1, 0], [1])
    if extra:
        namespace.update(extra)
    return namespace


def command_names() -> set[str]:
    """Every name the API installs — so the workspace can hide them."""
    return set(build_namespace())


#: Set by the MATLAB runtime: finds ``name.m`` in the folder and on the path.
function_file_finder = None


def _file_help(name: str) -> str | None:
    """
    ``help fname`` of a user's function file: its leading comment block (the
    first one, after any ``function`` line), without the ``%`` signs.
    """
    if function_file_finder is None or not name.isidentifier():
        return None
    path = function_file_finder(name)
    if path is None:
        return None
    try:
        lines = read_m(path).splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    block: list[str] = []
    for line in lines:
        text = line.strip()
        if text.startswith("%"):
            block.append(text.lstrip("%").removeprefix(" ")
                         if not text.startswith("%%") else text[1:])
        elif block:
            break
        elif text and not text.startswith("function"):
            break
    return "\n".join(f" {b}" if b else "" for b in block) if block else \
        f"No help found for {name}."


def help_cmd(topic: str | None = None) -> None:
    """
    ``help`` lists the console's commands, grouped; ``help name`` prints the
    name's summary and syntax. (``help_fm`` is kept as a hidden alias.)
    """
    if topic is None:
        print(describe_api())
        return
    from .. import help as pages
    name = getattr(topic, "__name__", str(topic))
    comment = _file_help(name)
    if comment is not None:
        print(comment)
        return
    page = pages.load(name)
    if page is None:
        print(f"No help page for '{name}'. help lists the commands.")
        return
    print(f"{page.title}\n  {page.summary}")
    for _kind, text in page.section("Syntax"):
        print(text)


help_fm = help_cmd


def describe_api() -> str:
    """The help text ``help`` prints."""
    lines = ["Evans console — MATLAB, with these commands.", ""]
    for group, names in _GROUPS.items():
        lines.append(f"  {group:12s} {'  '.join(names)}")
    lines += [
        "",
        "  's' is the Laplace variable:  G = 1/(s^2 + 2*s + 1)",
        "  numpy is 'np', python-control is 'ctl' — anything not aliased is",
        "  still reachable rather than out of bounds.",
        "",
        "  Python works at the prompt too: a line with import, def or ** runs",
        "  as Python, and so does one only Python can read, like x[0].",
    ]
    return "\n".join(lines)


# ──────────────────────────────────────────────────────────────
#  Helpers
# ──────────────────────────────────────────────────────────────

def _name(sys, index: int) -> str:
    label = getattr(sys, "name", None)
    if isinstance(label, str) and label and not label.startswith("sys["):
        return label
    return f"sys{index + 1}"


def _fmt_complex(z: complex) -> str:
    if abs(z.imag) < 1e-12:
        return f"{z.real:.4g}"
    sign = "+" if z.imag >= 0 else "-"
    return f"{z.real:.4g} {sign} {abs(z.imag):.4g}i"
