"""
Discrete time: sampling, the Jury criterion, deadbeat control.
==============================================================
Sampling maps the left half-plane onto the unit disc through ``z = e^{sT}``.
Everything from the continuous half carries over with that substitution — the
imaginary axis becomes the unit circle, and "stable" becomes ``|z| < 1``.

What does not carry over is that the map is many-to-one: frequencies above
``π/T`` alias down, so a controller sampled too slowly sees a different plant
from the one you designed against. The sample-rate sweep here exists to make
that visible rather than surprising.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import control as ctl
import numpy as np
from scipy.linalg import logm

from ..numerics import own_units, to_ss
from .stability import inside_stable_region
from .tf_utils import as_tf, ss_to_tf, steady_gain

#: Discretisation methods ``c2d`` accepts.
METHODS = ("zoh", "foh", "tustin", "bilinear", "euler", "backward_diff",
           "matched")


class DiscreteError(ValueError):
    """A discrete-time operation could not be carried out."""


# ──────────────────────────────────────────────────────────────
#  Sampling
# ──────────────────────────────────────────────────────────────

def c2d(sys, dt: float, method: str = "zoh", prewarp: float | None = None):
    """
    Discretise a continuous model.

    ``zoh`` is what a real D/A converter does and is exact for a
    piecewise-constant input. ``tustin`` maps the whole left half-plane into
    the unit disc — so it never turns a stable system unstable — but warps the
    frequency axis; give ``prewarp`` to make it exact at one chosen frequency.
    """
    if not isinstance(sys, ctl.LTI):
        raise DiscreteError("c2d needs a model (tf, zpk or ss) as its first "
                            "input.")
    if getattr(sys, "dt", 0):
        raise DiscreteError("c2d needs a continuous-time model; this one is "
                            "already discrete-time.")
    if not np.isscalar(dt) or not np.isfinite(dt) or dt <= 0:
        raise DiscreteError(f"the sample time must be a positive number, "
                            f"got {dt}")
    if method not in METHODS:
        raise DiscreteError(
            f"unknown method {method!r}; use one of {', '.join(METHODS)}")
    try:
        if prewarp is not None and method in ("tustin", "bilinear"):
            return ctl.sample_system(sys, dt, method="bilinear",
                                     prewarp_frequency=prewarp)
        if method == "matched" and sys.ninputs == sys.noutputs == 1:
            held = _matched_at_origin(sys, dt)
            if held is not None:
                return held
        if method != "matched" and isinstance(sys, ctl.TransferFunction) \
                and sys.ninputs == sys.noutputs == 1:
            # In its own units, and back to coefficients without the digits
            # lost to a very large or small gain.
            small, pace, gain, _ = own_units(to_ss(sys))
            H = ss_to_tf(ctl.sample_system(small, dt * pace, method=method))
            return ctl.tf(H.num[0][0] * gain, H.den[0][0], dt,
                          inputs=sys.input_labels, outputs=sys.output_labels)
        if method != "matched" and isinstance(sys, ctl.StateSpace) \
                and sys.nstates:
            small, pace, gain, size = own_units(sys)
            H = ctl.sample_system(small, dt * pace, method=method)
            return ctl.ss(H.A * size[:, None] / size, H.B * size[:, None],
                          H.C / size * gain, H.D * gain, dt,
                          inputs=sys.input_labels, outputs=sys.output_labels,
                          states=sys.state_labels)
        return ctl.sample_system(sys, dt, method=method)
    except Exception as exc:
        raise DiscreteError(f"discretisation failed: {exc}") from exc


def digits_lost(sys, sampled, method: str, prewarp: float | None) -> str:
    """
    What to say when the coefficients in ``z`` no longer hold the model.

    At a fast rate the poles crowd at ``z = 1`` and the coefficients agree
    but for their last digits: five lags near 1 s at 0.2 ms have a DC gain
    of 0. The state-space model keeps them, and is what this compares with.
    """
    if not isinstance(sys, ctl.TransferFunction) or method == "matched" \
            or not sys.ninputs == sys.noutputs == 1 or len(sys.den[0][0]) < 3:
        return ""
    try:
        exact = c2d(to_ss(sys), sampled.dt, method, prewarp)
        corners = np.abs(ctl.poles(sys))
        corners = np.append(corners[corners > 0], 1.0 / sampled.dt)
        # Beside the corners: on an undamped pole there is nothing to compare.
        w = np.unique(1.03 * np.minimum(corners, 1.0 / sampled.dt))
        a, b = (np.ravel(g(np.exp(1j * w * sampled.dt))) for g in (sampled, exact))
        size = np.maximum(np.abs(b), 1e-9 * np.max(np.abs(b)))
        off = float(np.max(np.abs(a - b) / size))
        rest, true = (float(steady_gain(g)[0, 0]) for g in (sampled, exact))
    except Exception:                                       # noqa: BLE001
        return ""                       # no comparison, so nothing to say
    if abs(true) <= 1e-9 * np.max(np.abs(b)):
        rest = true = 0.0               # a zero at s = 0, but for rounding
    if np.isfinite(true) and true and abs(rest / true - 1) > 1e-3:
        return ("at this sample time a transfer function in z has too few "
                f"digits for this model. Its DC gain comes out as {rest:.4g} "
                f"instead of {true:.4g}.")
    if off > 1e-3 or np.isinf(true) and rest != true:
        return ("at this sample time a transfer function in z has too few "
                "digits for this model, and its frequency response is off by "
                f"{min(100 * off, 100):.2g} % or more.")
    return ""


def _matched_at_origin(sys, dt: float):
    """
    Zero-pole matching for a model with a pole or a zero at ``s = 0``, or
    None without one. There is no DC gain to match then, so the gain is
    matched on what is left once ``s`` (here ``(z − 1)/T``) is taken out.
    """
    G = as_tf(sys)
    num = np.trim_zeros(np.asarray(G.num[0][0], dtype=float), "f")
    den = np.trim_zeros(np.asarray(G.den[0][0], dtype=float), "f")
    if not num.size:
        return None
    zeros, poles = np.roots(num), np.roots(den)
    # A trailing zero coefficient is a root at the origin, exactly.
    nz = len(num) - len(np.trim_zeros(num, "b"))
    np_ = len(den) - len(np.trim_zeros(den, "b"))
    if not nz and not np_:
        return None
    zc, pc = zeros[zeros != 0], poles[poles != 0]
    zd, pd = np.exp(zeros * dt), np.exp(poles * dt)
    gain = (num[0] / den[0]) * np.prod(-zc) / np.prod(-pc)
    gain *= np.prod(1 - np.exp(pc * dt)) / np.prod(1 - np.exp(zc * dt))
    gain /= dt ** (nz - np_)
    H = ctl.tf(np.real(gain * np.atleast_1d(np.poly(zd))),
               np.real(np.atleast_1d(np.poly(pd))), dt)
    return H if isinstance(sys, ctl.TransferFunction) else to_ss(H)


def d2c(sys, method: str = "zoh"):
    """
    Recover a continuous model from a discrete one.

    python-control 0.10 has no ``d2c``, so it is implemented here. For ``zoh``
    the inverse is a matrix logarithm, of the states and the held input
    together::

        [A  B; 0  0] = log([A_d  B_d; 0  I])/T

    which is exact when a continuous model exists, an integrator (``z = 1``)
    included. It may not: a discrete
    system with a negative real eigenvalue has no real logarithm, because no
    continuous system sampled at that rate produces it. That case is reported
    rather than approximated.
    """
    if not isinstance(sys, ctl.LTI):
        raise DiscreteError("d2c needs a model (tf, zpk or ss) as its first "
                            "input.")
    dt = getattr(sys, "dt", None)
    if not dt:
        raise DiscreteError("this system is already continuous-time")

    if method in ("tustin", "bilinear"):
        return _d2c_tustin(sys, dt)
    if method != "zoh":
        raise DiscreteError(
            f"d2c supports 'zoh' and 'tustin'; got {method!r}")

    ss = to_ss(sys) if isinstance(sys, ctl.TransferFunction) else sys
    # With states of about one size: the logarithm loses the small ones.
    own, _, _, size = own_units(ss)
    Ad = np.atleast_2d(np.asarray(own.A, dtype=float))
    Bd = np.atleast_2d(np.asarray(own.B, dtype=float))

    eigenvalues = np.linalg.eigvals(Ad)
    if np.any((np.abs(eigenvalues.imag) < 1e-12) & (eigenvalues.real <= 0)):
        raise DiscreteError(
            "this discrete system has a real non-positive eigenvalue, so it "
            "has no real continuous equivalent — no continuous system sampled "
            "at this rate could produce it. Try the 'tustin' inverse, which "
            "always returns something, at the cost of being approximate."
        )

    n, m = Bd.shape
    held = np.real(logm(np.block([[Ad, Bd],
                                  [np.zeros((m, n)), np.eye(m)]]))) / dt
    A = held[:n, :n] * size[:, None] / size
    B = held[:n, n:] * size[:, None]
    return ctl.ss(A, B, np.asarray(ss.C), np.asarray(ss.D))


def _d2c_tustin(sys, dt: float):
    """Invert the bilinear map ``s = (2/T)(z−1)/(z+1)``."""
    ss = to_ss(sys) if isinstance(sys, ctl.TransferFunction) else sys
    Ad = np.atleast_2d(np.asarray(ss.A, dtype=float))
    Bd = np.atleast_2d(np.asarray(ss.B, dtype=float))
    Cd = np.atleast_2d(np.asarray(ss.C, dtype=float))
    Dd = np.atleast_2d(np.asarray(ss.D, dtype=float))
    n = Ad.shape[0]
    eye = np.eye(n)

    try:
        inv = np.linalg.inv(Ad + eye)
    except np.linalg.LinAlgError as exc:
        raise DiscreteError(
            "A_d + I is singular (an eigenvalue sits at z = −1), so the "
            "bilinear map cannot be inverted") from exc

    A = (2.0 / dt) * inv @ (Ad - eye)
    B = (2.0 / np.sqrt(dt)) * inv @ Bd
    C = (2.0 / np.sqrt(dt)) * Cd @ inv
    D = Dd - Cd @ inv @ Bd
    return ctl.ss(A, B, C, D)


def compare_methods(sys, dt: float,
                    methods=("zoh", "tustin", "euler")) -> dict:
    """
    Discretise the same system several ways, for side-by-side comparison.

    Returns ``{method: discrete system}``, skipping any the library refuses.
    The differences are largest near the Nyquist frequency, which is the point
    worth seeing.
    """
    out = {}
    for method in methods:
        try:
            out[method] = c2d(sys, dt, method)
        except DiscreteError:
            continue
    return out


# ──────────────────────────────────────────────────────────────
#  Jury stability criterion
# ──────────────────────────────────────────────────────────────

@dataclass
class JuryResult:
    """The discrete analogue of a Routh table."""
    table:       list[list[float]]
    coefficients: list[float]
    stable:      bool
    conditions:  list[tuple[str, bool, float]]   # (description, passed, value)
    n_outside:   int                             # roots with |z| ≥ 1
    notes:       list[str] = field(default_factory=list)

    def summary(self) -> str:
        lines = ["stable (all roots inside the unit circle)" if self.stable
                 else f"UNSTABLE — {self.n_outside} root(s) on or outside the "
                      f"unit circle"]
        for text, passed, value in self.conditions:
            lines.append(f"  {'✓' if passed else '✗'} {text}   ({value:.6g})")
        lines.extend(f"⚠ {n}" for n in self.notes)
        return "\n".join(lines)


def jury(coefficients) -> JuryResult:
    """
    Jury's criterion: are all roots of ``a(z)`` inside the unit circle?

    The discrete counterpart of Routh–Hurwitz, and the same trick — decide
    stability from the coefficients without computing the roots. Coefficients
    are given highest power first.

    The three necessary conditions are checked first (``a(1) > 0``,
    ``(−1)ⁿa(−1) > 0``, ``|a₀| < aₙ``); the table then supplies the rest.
    """
    a = [float(c) for c in np.atleast_1d(np.asarray(coefficients,
                                                    dtype=float)).ravel()]
    if len(a) < 2:
        raise DiscreteError("give at least a first-order polynomial")
    if abs(a[0]) < 1e-300:
        raise DiscreteError("the leading coefficient must be non-zero")

    # Normalise so the leading coefficient is positive; this flips every sign
    # together and leaves the roots unchanged.
    if a[0] < 0:
        a = [-c for c in a]
    n = len(a) - 1

    a1 = float(np.polyval(a, 1.0))
    am1 = float(np.polyval(a, -1.0)) * ((-1) ** n)
    conditions = [
        ("a(1) > 0", a1 > 0, a1),
        (f"(−1)^{n}·a(−1) > 0", am1 > 0, am1),
        ("|a₀| < aₙ", abs(a[-1]) < a[0], abs(a[-1]) - a[0]),
    ]

    # Jury's array. Each new row is formed from the determinants of the
    # outer pairs of the previous row against its own reverse.
    row = list(a)
    table: list[list[float]] = [list(row), list(reversed(row))]
    for _ in range(n - 1):
        if len(row) < 2:
            break
        first, last = row[0], row[-1]
        nxt = [first * row[i] - last * row[len(row) - 1 - i]
               for i in range(len(row) - 1)]
        table.append(list(nxt))
        table.append(list(reversed(nxt)))
        conditions.append((f"|first| > |last| in row of length {len(nxt)}",
                           abs(nxt[0]) > abs(nxt[-1]),
                           abs(nxt[0]) - abs(nxt[-1])))
        row = nxt

    stable = all(passed for _text, passed, _v in conditions)
    roots = np.roots(a)
    n_outside = int(np.sum(np.abs(roots) >= 1.0 - 1e-12))

    notes = []
    if stable != (n_outside == 0):
        notes.append(
            f"the Jury conditions and the computed roots disagree "
            f"({n_outside} root(s) outside); a root very close to the unit "
            f"circle makes both tests delicate")

    return JuryResult(table=table, coefficients=a, stable=stable,
                      conditions=conditions, n_outside=n_outside, notes=notes)


def jury_from_system(sys) -> JuryResult:
    """Run :func:`jury` on a discrete system's characteristic polynomial."""
    if not getattr(sys, "dt", None):
        raise DiscreteError(
            "Jury's criterion applies to discrete-time systems; use the "
            "Routh criterion for a continuous one")
    tf = ss_to_tf(sys) if isinstance(sys, ctl.StateSpace) else sys
    return jury(np.atleast_1d(tf.den[0][0]))


# ──────────────────────────────────────────────────────────────
#  Deadbeat
# ──────────────────────────────────────────────────────────────

def deadbeat(sys) -> np.ndarray:
    """
    State feedback placing every closed-loop eigenvalue at ``z = 0``.

    ``A − BK`` becomes nilpotent, so the state reaches zero **exactly** after
    ``n`` samples rather than asymptotically — a response with no continuous
    analogue at all.

    It is fast precisely because it asks for large control signals, and it is
    fragile: with every pole at the origin there is no margin anywhere, so a
    small model error shows up immediately. Worth demonstrating, rarely worth
    shipping.
    """
    if not getattr(sys, "dt", None):
        raise DiscreteError(
            "deadbeat control is a discrete-time idea: it places the poles at "
            "z = 0, which has no continuous equivalent. Sample the system "
            "first with c2d().")

    n = sys.nstates

    # Ackermann's formula, not the robust placement routine. Deadbeat needs
    # *n identical* poles at the origin, which the robust algorithm cannot
    # express: it refuses repeated poles beyond the number of inputs, and
    # spreading them by a small ε leaves A − BK merely near-nilpotent, with
    # eigenvectors so ill-conditioned that ‖(A−BK)ⁿ‖ stays far above zero —
    # the response then takes n+1 samples instead of n. Ackermann is a
    # closed-form expression in the coefficients and gives an exactly
    # nilpotent result.
    B = np.atleast_2d(np.asarray(sys.B, dtype=float))
    if B.shape[1] != 1:
        raise DiscreteError(
            f"deadbeat design here is single-input; this system has "
            f"{B.shape[1]} inputs")
    from .statefbk import ackermann_gain
    return ackermann_gain(sys, [0.0] * n)


def settling_samples(sys, K: np.ndarray, tol: float = 1e-9,
                     max_samples: int = 200) -> int:
    """How many samples ``(A − BK)ᵏ`` takes to become negligible."""
    A = np.atleast_2d(np.asarray(sys.A, dtype=float))
    B = np.atleast_2d(np.asarray(sys.B, dtype=float))
    M = A - B @ np.atleast_2d(np.asarray(K, dtype=float))
    power = np.eye(M.shape[0])
    for k in range(1, max_samples + 1):
        power = power @ M
        if np.max(np.abs(power)) < tol:
            return k
    return max_samples


# ──────────────────────────────────────────────────────────────
#  Sample-rate effects
# ──────────────────────────────────────────────────────────────

def sample_rate_sweep(sys, sample_times, method: str = "zoh",
                      close_loop: bool = False) -> dict:
    """
    Discretise at several rates and report what sampling costs.

    Returns ``{dt: {"sys", "poles", "stable", "nyquist", …}}``.

    Pass ``close_loop=True`` and a loop transfer function ``L`` to see the
    effect that matters: sampling adds roughly ``ωT/2`` of phase lag — half a
    sample period of delay — which eats phase margin and eventually
    destabilises a loop that was comfortable in continuous time. Sweeping the
    *closed* loop instead shows nothing, because a zero-order hold maps the
    left half-plane into the unit disc and cannot turn a stable system
    unstable.
    """
    # The lag a zero-order hold adds is ωT/2 radians, so it is only meaningful
    # at a stated frequency — the loop's gain crossover is the one that
    # decides stability.
    wc = float("nan")
    try:
        wc = float(ctl.stability_margins(sys)[4])
    except Exception:  # noqa: BLE001
        pass

    out = {}
    for dt in sample_times:
        dt = float(dt)
        try:
            discrete = c2d(sys, dt, method)
        except DiscreteError as exc:
            out[dt] = {"error": str(exc)}
            continue

        analysed = discrete
        if close_loop:
            try:
                analysed = ctl.feedback(discrete, 1)
            except Exception as exc:  # noqa: BLE001
                out[dt] = {"error": f"could not close the loop: {exc}"}
                continue

        poles = np.atleast_1d(ctl.poles(analysed))
        out[dt] = {
            "sys": discrete,
            "closed_loop": analysed if close_loop else None,
            "poles": poles,
            "max_magnitude": float(np.max(np.abs(poles))) if len(poles) else 0.0,
            "stable": bool(np.all(inside_stable_region(analysed, poles))),
            "nyquist": float(np.pi / dt),
            # Extra phase lag the hold contributes where it matters.
            "phase_lag_at_wc_deg": (float(np.degrees(wc * dt / 2.0))
                                    if np.isfinite(wc) else float("nan")),
            "wc": wc,
        }
    return out


def unit_circle(n: int = 400) -> tuple[np.ndarray, np.ndarray]:
    """Points on the unit circle, for the discrete pole map."""
    theta = np.linspace(0, 2 * np.pi, n)
    return np.cos(theta), np.sin(theta)


def damping_from_z(z: complex, dt: float) -> tuple[float, float]:
    """
    ``(ζ, ωn)`` of the continuous pole a discrete pole ``z`` corresponds to.

    Inverts ``z = e^{sT}``, which is how a discrete pole is read in
    continuous terms: ``|z|`` sets the decay and ``arg z`` the frequency.
    """
    if abs(z) < 1e-300:
        return 1.0, float("inf")            # deadbeat: infinitely fast
    s = np.log(complex(z)) / dt
    wn = float(abs(s))
    if wn < 1e-300:
        return float("nan"), 0.0
    return float(-s.real / wn), wn
