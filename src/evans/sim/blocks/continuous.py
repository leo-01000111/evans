"""Continuous-time blocks: transfer functions, state space, integrators, PID."""

from __future__ import annotations

import bisect
import re

import control as ctl
import numpy as np

from ...numerics import to_ss
from ..block import (
    Block,
    BlockError,
    ModeLatch,
    ParamSpec,
    PerChannel,
    as_array,
    register,
)

_CAT = "Continuous"


def _parse_vector(value) -> np.ndarray:
    """Accept a list, tuple, array or a string of numbers separated by
    spaces, commas or semicolons."""
    if isinstance(value, str):
        value = [float(p) for p in re.split(r"[\s,;]+", value) if p]
    arr = np.atleast_1d(np.asarray(value, dtype=float)).ravel()
    if arr.size == 0:
        raise BlockError("empty coefficient list")
    return arr


def _state_sizes(A: np.ndarray, B: np.ndarray) -> np.ndarray:
    """
    How large each state gets for a sinusoidal input of size 1, at most 1.

    In the canonical form of a fast transfer function the states are tiny
    while the output is not, so an absolute tolerance meant for the output
    would accept any error in them. An estimate is enough: the frequencies
    are a coarse grid around the poles, and a state never reached counts 1.
    """
    n = A.shape[0]
    if not (np.isfinite(A).all() and np.isfinite(B).all()):
        return np.ones(n)
    speeds = np.abs(np.linalg.eigvals(A))
    speeds = speeds[speeds > 0]
    if not speeds.size:
        return np.ones(n)
    w = np.geomspace(speeds.min() / 100, speeds.max() * 10, 101)
    try:
        states = np.linalg.solve(
            1j * w[:, None, None] * np.eye(n) - A,
            np.broadcast_to(B.astype(complex), (w.size, *B.shape)))
    except np.linalg.LinAlgError:
        return np.ones(n)
    sizes = np.abs(states).sum(axis=2).max(axis=0)
    return np.where((sizes > 0) & (sizes < 1), sizes, 1.0)


class _StateSpaceBlock(Block):
    """
    Shared machinery for blocks defined by ``(A, B, C, D)``.

    Subclasses set ``self._A/_B/_C/_D`` in :meth:`configure`. Keeping the
    realisation here means the transfer-function, zero-pole and state-space
    blocks share one tested integration path.
    """

    _A: np.ndarray
    _B: np.ndarray
    _C: np.ndarray
    _D: np.ndarray

    @property
    def n_states(self) -> int:
        return int(self._A.shape[0])

    @property
    def direct_feedthrough(self) -> bool:
        return bool(np.any(np.abs(self._D) > 1e-15))

    def validate_widths(self, input_widths):
        if input_widths and input_widths[0] != self._B.shape[1]:
            raise BlockError(
                f"{self.type_name} {self.block_id!r} takes a width-"
                f"{self._B.shape[1]} input, got {input_widths[0]}"
            )

    def output_widths(self, input_widths):
        return [int(self._C.shape[0])]

    def initial_continuous_state(self) -> np.ndarray:
        x0 = self.params.get("x0", 0.0)
        return as_array(x0, self.n_states) if self.n_states else np.zeros(0)

    def state_tolerance(self) -> np.ndarray:
        return _state_sizes(self._A, self._B) if self.n_states \
            else np.ones(0)

    def output(self, t, x, xd, u):
        uu = u[0] if u else np.zeros(self._B.shape[1])
        y = self._C @ x + self._D @ uu
        return [np.atleast_1d(y)]

    def derivative(self, t, x, xd, u):
        uu = u[0] if u else np.zeros(self._B.shape[1])
        return self._A @ x + self._B @ uu


@register
class TransferFcn(_StateSpaceBlock):
    type_name = "TransferFcn"
    category = _CAT
    description = "num(s)/den(s), realised in controllable canonical form."
    params_spec = (
        ParamSpec("num", "Numerator", "1", kind="vector",
                  help="Coefficients, highest power first."),
        ParamSpec("den", "Denominator", "1, 1", kind="vector"),
        ParamSpec("x0", "Initial state", 0.0),
    )

    def configure(self) -> None:
        num = _parse_vector(self.params["num"])
        den = _parse_vector(self.params["den"])
        if len(num) > len(den):
            raise BlockError(
                f"TransferFcn {self.block_id!r} is improper "
                f"(numerator degree {len(num) - 1} > denominator degree "
                f"{len(den) - 1}). A block that differentiates its input "
                f"cannot be simulated; add poles or use a Derivative block."
            )
        self.tf = ctl.TransferFunction(num, den)
        ss = to_ss(self.tf)
        self._A = np.atleast_2d(np.asarray(ss.A, dtype=float))
        self._B = np.atleast_2d(np.asarray(ss.B, dtype=float)).reshape(-1, 1)
        self._C = np.atleast_2d(np.asarray(ss.C, dtype=float)).reshape(1, -1)
        self._D = np.atleast_2d(np.asarray(ss.D, dtype=float)).reshape(1, 1)
        if self._A.size == 0:                      # pure gain
            self._A = np.zeros((0, 0))
            self._B = np.zeros((0, 1))
            self._C = np.zeros((1, 0))

    def label(self):
        from ...core.tf_utils import factored_str
        return factored_str(self.tf)


@register
class StateSpace(_StateSpaceBlock):
    type_name = "StateSpace"
    category = _CAT
    description = "ẋ = Ax + Bu,  y = Cx + Du."
    params_spec = (
        ParamSpec("A", "A", "0", kind="matrix"),
        ParamSpec("B", "B", "1", kind="matrix"),
        ParamSpec("C", "C", "1", kind="matrix"),
        ParamSpec("D", "D", "0", kind="matrix"),
        ParamSpec("x0", "Initial state", 0.0),
    )

    def configure(self) -> None:
        self._A = _as_matrix(self.params["A"])
        n = self._A.shape[0]
        self._B = _as_matrix(self.params["B"]).reshape(n, -1) if n else np.zeros((0, 1))
        self._C = _as_matrix(self.params["C"]).reshape(-1, n) if n else np.zeros((1, 0))
        self._D = _as_matrix(self.params["D"]).reshape(
            self._C.shape[0], self._B.shape[1])


def _as_matrix(value) -> np.ndarray:
    if isinstance(value, str):
        rows = [r for r in value.replace("\n", ";").split(";") if r.strip()]
        value = [[float(v) for v in r.replace(",", " ").split()] for r in rows]
    return np.atleast_2d(np.asarray(value, dtype=float))


@register
class Integrator(PerChannel, ModeLatch, Block):
    """
    1/s, with an optional limit and an optional reset port.

    With "Limit output" the integrator has a latched mode, as Simulink's
    does: +1 held at the upper limit, -1 held at the lower, 0 free. It is
    held while the state is at a limit and the input pushes it further out.
    Each limit has one zero-crossing value: while free it watches the state
    reach the limit, while held it watches the input change sign, the only
    thing that releases it. Decided live from the state instead, a release
    left the state sitting on the limit (it leaves quadratically, since the
    input is zero there), and the limit's crossing re-fired on every
    rounding error until the solver gave up latching.
    """

    type_name = "Integrator"
    category = _CAT
    description = "1/s, optionally saturating — the windup demonstration."
    new_params = {"upper": float("inf"), "lower": float("-inf")}
    params_spec = (
        ParamSpec("x0", "Initial condition", 0.0),
        ParamSpec("limit", "Limit output", False, kind="bool"),
        ParamSpec("upper", "Upper limit", 1.0),
        ParamSpec("lower", "Lower limit", -1.0),
        ParamSpec("reset", "External reset", "none", kind="choice",
                  choices=("none", "rising", "falling", "either", "level"),
                  help="Adds a reset input. On its edge the state goes back "
                       "to the initial condition; 'level' holds it there "
                       "while the reset is non-zero."),
    )
    channel_params = ("x0", "upper", "lower")

    def configure(self) -> None:
        self.inputs = ["in"] if self.params["reset"] == "none" \
            else ["in", "reset"]
        self.reset()

    def _channels(self, input_widths) -> int:
        return super()._channels(input_widths[:1])

    def validate_widths(self, input_widths):
        super().validate_widths(input_widths[:1])
        if self.params["reset"] != "none" and input_widths[1:] not in ([], [1]):
            raise BlockError(
                f"Integrator {self.block_id!r}: the reset signal must be a "
                f"scalar")

    def reset(self) -> None:
        ModeLatch.reset(self)
        self._side: float | None = None
        self._acted: float | None = None

    @property
    def n_states(self) -> int:
        return self._width

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def initial_continuous_state(self):
        return self._value("x0").astype(float)

    def output(self, t, x, xd, u):
        # No direct feedthrough: the output reads the latched mode, never the
        # input. Held, the state stopped within the event tolerance of the
        # limit; the output is the limit itself.
        held = self._latched_held() if self.params["limit"] else None
        y = self._clamp(x.copy())
        if held is not None:
            y = np.where(held > 0, self._value("upper"),
                         np.where(held < 0, self._value("lower"), y))
        return [y]

    def _latched_held(self):
        return self._mode if self._latched and self._mode is not None \
            else None

    # ── the limits ──
    # The upper limit's value is (x - upper) below the limit and the rate at
    # or above it, so it turns >= 0 exactly when the state would go past the
    # limit; while held there only the rate's sign is watched. The lower
    # limit mirrors it (held below zero, as Saturation's lower limit is).

    def _limit_values(self, x, rate) -> np.ndarray:
        lo, hi = self._value("lower"), self._value("upper")
        held = self._latched_held()
        if held is None:
            held = 0.0
        up = np.where((held > 0) | (x >= hi), rate, x - hi)
        dn = np.where((held < 0) | (x <= lo), rate, x - lo)
        return np.concatenate([up, dn])

    def _fresh_held(self, x, rate):
        lo, hi = self._value("lower"), self._value("upper")
        return np.where((x >= hi) & (rate > 0), 1.0,
                        np.where((x <= lo) & (rate < 0), -1.0, 0.0))

    def _held(self, x, u):
        return self._mode_or(self._fresh_held(x, self._signal(u)))

    def _clamp(self, x):
        if not self.params["limit"]:
            return x
        return np.minimum(np.maximum(x, self._value("lower")),
                          self._value("upper"))

    # ── the reset port ──
    # Its signal r is watched as −r (and r, for 'level'), so that "high"
    # means r > 0: a 0 → 1 pulse is a rising edge, as in Simulink.

    def _reset_values(self, u) -> np.ndarray:
        kind = self.params["reset"]
        if kind == "none":
            return np.zeros(0)
        r = float(np.atleast_1d(u[1])[0]) if len(u) > 1 else 0.0
        return np.array([-r, r]) if kind == "level" else np.array([-r])

    def _fresh_side(self, u) -> float:
        z = self._reset_values(u)
        return 1.0 if np.any(z < 0) else 0.0

    def update_modes(self, t, x, xd, u):
        changed = False
        if self.params["limit"]:
            changed = self._latch(self._fresh_held(x, self._signal(u)))
        if self.params["reset"] != "none":
            side = self._fresh_side(u)
            changed = changed or side != self._side
            self._side = side
        return changed

    def init_modes(self, t, x, xd, u):
        if self.params["limit"]:
            self._latch(self._fresh_held(x, self._signal(u)))
        if self.params["reset"] != "none":
            self._side = self._acted = self._fresh_side(u)

    def fire(self, ev, t, x, xd) -> bool:
        """
        Keep a limited state within its limits, and put the state back to
        the initial condition on a reset edge.

        A fixed-step solver only sees a limit at the end of a step, by when
        the state has overshot it; as in Simulink, the state is put back on
        the limit, or it would stay held beyond it and leave late.
        """
        sl = ev.c.plans[self.block_id].x_slice
        clamped = False
        if self.params["limit"]:
            inside = self._clamp(x[sl])
            if np.any(inside != x[sl]):
                x[sl] = inside
                clamped = True
        return self._fire_reset(ev, x) or clamped

    def _fire_reset(self, ev, x) -> bool:
        kind = self.params["reset"]
        if kind == "none" or self._side is None:
            return False
        before, self._acted = self._acted, self._side
        if before is None or before == self._side:
            return False
        rising = self._side > before
        if (kind == "rising" and not rising) or (kind == "falling" and rising) \
                or (kind == "level" and not rising):
            return False
        x[ev.c.plans[self.block_id].x_slice] = self.initial_continuous_state()
        return True

    def derivative(self, t, x, xd, u):
        rate = self._signal(u)
        if self.params["reset"] == "level" and self._side:
            return np.zeros(self._width)    # held at x0 while reset is high
        if not self.params["limit"]:
            return rate
        # Anti-windup: hold the state at the limit while the input pushes
        # further out, so the integrator does not accumulate a charge it must
        # later discharge. Without this, a saturating loop overshoots wildly
        # long after the error has changed sign.
        return np.where(self._held(x, u) != 0, 0.0, rate)

    def zero_crossings(self, t, x, xd, u):
        limits = self._limit_values(x, self._signal(u)) \
            if self.params["limit"] else np.zeros(0)
        return np.concatenate([limits, self._reset_values(u)])

    def n_zero_crossings(self, input_widths):
        kind = self.params["reset"]
        return (2 * self._width if self.params["limit"] else 0) + \
            (0 if kind == "none" else 2 if kind == "level" else 1)

    def label(self):
        return "1/s"


@register
class Derivative(PerChannel, Block):
    type_name = "Derivative"
    category = _CAT
    description = "Filtered derivative  s/(Tf·s + 1)."
    params_spec = (
        ParamSpec("Tf", "Filter time constant", 0.01,
                  help="An ideal derivative cannot be simulated; this is the "
                       "filtered form every real implementation uses."),
    )
    channel_params = ("Tf",)

    def configure(self) -> None:
        if np.any(np.less_equal(self.params["Tf"], 0)):
            raise BlockError(
                "Derivative needs Tf > 0. An ideal derivative has infinite "
                "high-frequency gain and no state-space realisation; pick a "
                "filter constant well below your fastest time constant."
            )

    @property
    def n_states(self) -> int:
        return self._width

    def output(self, t, x, xd, u):
        return [(self._signal(u) - x) / self.params["Tf"]]

    def derivative(self, t, x, xd, u):
        return (self._signal(u) - x) / self.params["Tf"]

    def label(self):
        return "du/dt"


@register
class PID(PerChannel, ModeLatch, Block):
    """
    Kp + Ki/s + Kd·s/(Tf·s+1). With "Limit output", the output is clipped
    and the integrator is clamped: it stops while the output sits on a limit
    and the integral term, ``Ki·e``, would push it further out. With a
    negative Ki that is the opposite sign of the error.

    Both decisions are latched modes, as Saturation's is: ``[clip, run]``,
    with ``clip`` +1 on the upper limit, −1 on the lower, 0 between, and
    ``run`` 1 while the integrator charges. Evaluated live instead, the
    integrator's rate jumps inside a solver step whenever the output rides a
    limit, and the step size collapsed until the run stalled.
    """

    type_name = "PID"
    category = _CAT
    description = "Kp + Ki/s + Kd·s/(Tf·s+1), with anti-windup clamping."
    new_params = {"Ki": 1.0, "upper": float("inf"), "lower": float("-inf")}
    params_spec = (
        ParamSpec("Kp", "Kp", 1.0),
        ParamSpec("Ki", "Ki", 0.0),
        ParamSpec("Kd", "Kd", 0.0),
        ParamSpec("Tf", "Derivative filter Tf", 0.01),
        ParamSpec("limit", "Limit output", False, kind="bool"),
        ParamSpec("upper", "Upper limit", 1.0),
        ParamSpec("lower", "Lower limit", -1.0),
    )

    channel_params = ("Kp", "Ki", "Kd", "Tf", "upper", "lower")

    @property
    def n_states(self) -> int:
        # An integrator state for each channel and, with a derivative, a
        # filter state. Without one the filter would only slow the run down:
        # its 0.01 s sets the step of a process that takes hours.
        return (2 if np.any(self.params["Kd"]) else 1) * self._width

    def _tf(self):
        return np.maximum(self.params["Tf"], 1e-12)

    def _unclamped(self, x, uu):
        p = self.params
        w = self._width
        v = p["Kp"] * uu + p["Ki"] * x[:w]
        if len(x) > w:
            v = v + p["Kd"] * (uu - x[w:]) / self._tf()
        return v

    def _fresh_mode(self, x, uu):
        """``[clip, run]``, one of each per channel."""
        p = self.params
        v = self._unclamped(x, uu)
        clip = np.where(v - p["upper"] >= 0, 1.0,
                        np.where(v - p["lower"] < 0, -1.0, 0.0))
        rate = p["Ki"] * uu
        run = np.where(((clip > 0) & (rate > 0)) | ((clip < 0) & (rate < 0)),
                       0.0, 1.0)
        return np.concatenate([clip, run])

    def _mode_at(self, x, uu):
        return self._mode_or(self._fresh_mode(x, uu))

    def output(self, t, x, xd, u):
        uu = self._signal(u)
        v = self._unclamped(x, uu)
        p = self.params
        if p["limit"]:
            clip = self._mode_at(x, uu)[:self._width]
            v = np.where(clip > 0, p["upper"],
                         np.where(clip < 0, p["lower"], v))
            # Where the modes are recomputed only between steps (a fixed-step
            # solver, a chattering span), a latched "between the limits" can
            # lag a step behind. The limit is a hard one all the same.
            v = np.minimum(np.maximum(v, p["lower"]), p["upper"])
        return [np.atleast_1d(v)]

    def derivative(self, t, x, xd, u):
        p = self.params
        uu = self._signal(u)
        di = uu
        if p["limit"]:
            run = self._mode_at(x, uu)[self._width:]
            di = np.where(run != 0, uu, 0.0)
        if len(x) == self._width:
            return np.array(di, dtype=float)
        return np.concatenate([di, (uu - x[self._width:]) / self._tf()])

    def zero_crossings(self, t, x, xd, u):
        if not self.params["limit"]:
            return np.zeros(0)
        uu = self._signal(u)
        v = self._unclamped(x, uu)
        # The integral term's rate decides by its sign whether a clipped integrator charges, and
        # matters only then. Watched between the limits too, it fires on
        # every rounding error once the loop settles with zero error, which
        # is exactly where an integral action leaves it.
        clipped = True if self._mode is None \
            else self._mode[:self._width] != 0
        return np.concatenate([v - self.params["upper"],
                               v - self.params["lower"],
                               np.where(clipped, self.params["Ki"] * uu,
                                        1.0)])

    def n_zero_crossings(self, input_widths):
        return 3 * self._width if self.params["limit"] else 0

    def update_modes(self, t, x, xd, u):
        if not self.params["limit"]:
            return False
        return self._latch(self._fresh_mode(x, self._signal(u)))

    labels_expressions = True

    def label(self):
        p = self.params
        parts = [f"Kp={self.shown('Kp')}"]
        for name in ("Ki", "Kd"):
            if np.any(p[name]) or name in self.expressions:
                parts.append(f"{name}={self.shown(name)}")
        return "PID\n" + " ".join(parts)


@register
class TransportDelay(Block):
    type_name = "TransportDelay"
    category = _CAT
    description = "True delay y(t) = u(t − T), by interpolating the input history."
    new_params = {"delay": 1.0}
    params_spec = (
        ParamSpec("delay", "Delay (s)", 0.1),
        ParamSpec("initial", "Output before t = T", 0.0),
    )

    def configure(self) -> None:
        if np.size(self.params["delay"]) != 1:
            raise BlockError("TransportDelay takes one delay; use one block "
                             "per channel for different delays")
        if self.params["delay"] < 0:
            raise BlockError("TransportDelay needs a non-negative delay")
        self.reset()

    def reset(self) -> None:
        # The input's history: pieces (start, end, samples at even spacing),
        # each smooth inside; the input may jump where two pieces meet.
        self._starts: list[float] = []
        self._pieces: list[tuple[float, float, np.ndarray]] = []
        self._first: float | None = None
        self._last_t = 0.0
        self._last_v = np.zeros(1)
        #: Times at which the output jumps or starts, for the solver to stop on.
        self._breaks: list[float] = []
        #: History up to here is past: at a jump there, read the new value.
        self.horizon = np.inf

    @property
    def direct_feedthrough(self) -> bool:
        # With a positive delay the output depends only on the *past*, never
        # on the present input, so it breaks algebraic loops — which is the
        # usual reason to reach for this block.
        return self.params["delay"] <= 0.0

    def _tol(self, t: float) -> float:
        return 1e-9 * max(min(1.0, self.run_length), abs(t))

    @staticmethod
    def _jumped(a: np.ndarray, b: np.ndarray) -> bool:
        return bool(np.any(np.abs(a - b) > 1e-6 * (1.0 + np.abs(a))))

    def _break(self, t: float) -> None:
        bisect.insort(self._breaks, t + self.params["delay"])

    def next_break(self, t: float) -> float:
        i = bisect.bisect_right(self._breaks, t + self._tol(t))
        return self._breaks[i] if i < len(self._breaks) else np.inf

    def record(self, t: float, value: np.ndarray) -> None:
        """
        Append an accepted solver step to the history.

        Called by the solver only for accepted steps: recording every internal
        stage would fill the buffer with points the trajectory never visited.
        A second value at the same instant is a jump there.
        """
        t = float(t)
        value = np.array(value, dtype=float)
        if self._first is None:
            self._first = self._last_t = t
            self._last_v = value
            initial = as_array(self.params["initial"], value.size)
            if self._jumped(initial, value):
                self._break(t)
        elif t > self._last_t + self._tol(t):
            self._append(self._last_t, t, np.array([self._last_v, value]))
        elif t >= self._last_t - self._tol(t) and self._jumped(self._last_v, value):
            self._last_v = value
            self._break(self._last_t)

    def record_piece(self, a: float, b: float, samples: np.ndarray) -> None:
        """A smooth stretch of the input: samples evenly spaced over [a, b]."""
        if b <= self._last_t:
            return
        if self._jumped(self._last_v, samples[0]):
            self._break(a)
        self._append(a, b, samples)

    def _append(self, a: float, b: float, samples: np.ndarray) -> None:
        self._starts.append(a)
        self._pieces.append((a, b, samples))
        self._last_t, self._last_v = b, samples[-1]

    def _past(self, target: float, width: int) -> np.ndarray:
        initial = as_array(self.params["initial"], width)
        tol = self._tol(target)
        if self._first is None or target < self._first - tol:
            return initial
        if target >= self._last_t - tol:
            if self.horizon >= self._last_t - tol or not self._pieces:
                if not self._pieces and self.horizon < self._first - tol:
                    return initial
                return self._last_v
            return self._pieces[-1][2][-1]
        i = bisect.bisect_right(self._starts, target + tol) - 1
        if abs(target - self._starts[i]) <= tol and self.horizon < self._starts[i] - tol:
            return self._pieces[i - 1][2][-1] if i else initial
        a, b, samples = self._pieces[i]
        n = len(samples) - 1
        s = min(max((target - a) / (b - a), 0.0), 1.0) * n
        if n == 1:
            return samples[0] + s * (samples[1] - samples[0])
        out = np.zeros(samples.shape[1])
        for k in range(n + 1):
            weight = 1.0
            for m in range(n + 1):
                if m != k:
                    weight *= (s - m) / (k - m)
            out += weight * samples[k]
        return out

    def output(self, t, x, xd, u):
        delay = self.params["delay"]
        if delay <= 0:
            return [np.atleast_1d(u[0]) if u else np.zeros(1)]
        width = len(np.atleast_1d(u[0])) if u else 1
        return [np.array(self._past(t - delay, width))]

    def label(self):
        return f"e^(−{self.params['delay']:g}s)"


@register
class ZeroPole(_StateSpaceBlock):
    type_name = "ZeroPole"
    category = _CAT
    description = "K·Π(s−zᵢ) / Π(s−pⱼ) — poles, zeros and a gain."
    params_spec = (
        ParamSpec("zeros", "Zeros", "", kind="vector", complex=True,
                  help="Comma-separated; leave empty for none."),
        ParamSpec("poles", "Poles", "-1", kind="vector", complex=True),
        ParamSpec("gain", "Gain K", 1.0),
        ParamSpec("x0", "Initial state", 0.0),
    )

    def configure(self) -> None:
        zeros = _parse_optional_vector(self.params["zeros"])
        poles = _parse_optional_vector(self.params["poles"])
        if len(zeros) > len(poles):
            raise BlockError(
                f"ZeroPole {self.block_id!r} has more zeros ({len(zeros)}) "
                f"than poles ({len(poles)}), which is improper and cannot be "
                f"simulated."
            )
        num = np.atleast_1d(self.params["gain"] * np.poly(zeros)) if len(zeros) \
            else np.array([float(self.params["gain"])])
        den = np.poly(poles) if len(poles) else np.array([1.0])
        for poly, what in ((num, "zeros"), (den, "poles")):
            if np.iscomplexobj(poly) and np.any(
                    np.abs(poly.imag) > 1e-10 * max(1.0, np.abs(poly).max())):
                raise BlockError(
                    f"ZeroPole {self.block_id!r}: complex {what} must come "
                    f"in conjugate pairs.")
        self.tf = ctl.TransferFunction(np.real(num), np.real(den))
        ss = to_ss(self.tf)
        self._A = np.atleast_2d(np.asarray(ss.A, dtype=float))
        self._B = np.atleast_2d(np.asarray(ss.B, dtype=float)).reshape(-1, 1)
        self._C = np.atleast_2d(np.asarray(ss.C, dtype=float)).reshape(1, -1)
        self._D = np.atleast_2d(np.asarray(ss.D, dtype=float)).reshape(1, 1)
        if self._A.size == 0:
            self._A = np.zeros((0, 0))
            self._B = np.zeros((0, 1))
            self._C = np.zeros((1, 0))

    def label(self):
        from ...core.tf_utils import factored_str
        return factored_str(self.tf)


def _parse_optional_vector(value) -> np.ndarray:
    """Like :func:`_parse_vector` but an empty string means "none"."""
    if value is None:
        return np.zeros(0)
    if isinstance(value, str) and not value.strip():
        return np.zeros(0)
    if isinstance(value, (list, tuple, np.ndarray)) and len(value) == 0:
        return np.zeros(0)
    if np.iscomplexobj(value):
        return np.atleast_1d(np.asarray(value)).ravel()
    return _parse_vector(value)
