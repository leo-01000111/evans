"""
Discrete-time blocks.

These are why the engine is hand-written rather than built on
``control.interconnect``: a discrete controller driving a continuous plant is
the ordinary case, and ``interconnect`` refuses it outright
with ``ValueError: Systems have incompatible timebases``.

Every block here declares a positive :attr:`~evans.sim.block.Block.sample_time`.
The solver collects those, schedules the union of their sample hits, and forces
the continuous integrator to land exactly on each one — so the hold is updated
at the right instant regardless of what step size the ODE solver chose.
"""

from __future__ import annotations

import control as ctl
import numpy as np

from ...numerics import to_ss
from ..block import Block, BlockError, ParamSpec, PerChannel, as_array, register
from .continuous import _parse_vector

_CAT = "Discrete"


class _DiscreteBase(Block):
    """
    Shared sample-time handling.

    **Discrete blocks sample their inputs and hold their outputs.** A block
    here never has direct feedthrough, even when its ``D`` matrix is non-zero:
    it reads the input at a sample hit, computes, and holds that value until
    the next hit.

    This is what a sampled controller actually does, and getting it wrong is
    easy to miss. An earlier version let the proportional term of
    ``DiscretePID`` pass the *live* continuous error straight through, so a
    50 Hz controller produced a control signal that changed at every solver
    step — 1498 changes over 3 s instead of 150. It looked plausible on a
    plot and was not a sampled controller at all.

    A pleasant consequence: because nothing here feeds through, every discrete
    block breaks an algebraic loop, which is why ``UnitDelay`` is the standard
    remedy for one.
    """

    def _check_sample_time(self) -> None:
        ts = self.params.get("sample_time", 0.0)
        if np.size(ts) != 1:
            raise BlockError(
                f"{self.type_name} {self.block_id!r} takes one sample time: "
                f"offsets ([Ts offset]) are not supported")
        if ts <= 0 and ts != -1:           # -1 is inherited, at compile time
            raise BlockError(
                f"{self.type_name} {self.block_id!r} needs a positive sample "
                f"time; use the continuous equivalent for sample_time = 0"
            )

    @property
    def sample_time(self) -> float:
        return float(self.params["sample_time"])

    @property
    def direct_feedthrough(self) -> bool:
        return False


@register
class UnitDelay(PerChannel, _DiscreteBase):
    type_name = "UnitDelay"
    category = _CAT
    description = "z⁻¹ — one sample of delay. The standard way to break an algebraic loop."
    params_spec = (
        ParamSpec("sample_time", "Sample time (s)", 0.1),
        ParamSpec("x0", "Initial output", 0.0),
    )
    channel_params = ("x0",)

    def configure(self) -> None:
        self._check_sample_time()

    @property
    def n_dstates(self) -> int:
        return 2 * self._width              # [last input, held output]

    @property
    def direct_feedthrough(self) -> bool:
        # The whole point: the output is last sample's input, so it never
        # reads the present one.
        return False

    @property
    def held_reads_input(self) -> bool:
        return False

    def initial_discrete_state(self):
        return np.tile(self._value("x0"), 2)

    def output(self, t, x, xd, u):
        return [xd[self._width:].copy()]

    def update(self, t, x, xd, u):
        # Over [k, k+1) the output is u(k−1), sampled at the hit before: the
        # held value is the input kept last time, not the one read now. A
        # single slot holding u(k) would make this a zero-order hold.
        kept = xd[:self._width]
        uu = self._signal(u) if u else kept
        return np.concatenate([uu, kept])

    def label(self):
        return "1/z"


@register
class ZeroOrderHold(PerChannel, _DiscreteBase):
    type_name = "ZeroOrderHold"
    category = _CAT
    description = "Sample and hold — the D/A converter at a controller's output."
    params_spec = (ParamSpec("sample_time", "Sample time (s)", 0.1),)

    def configure(self) -> None:
        self._check_sample_time()

    @property
    def n_dstates(self) -> int:
        return self._width

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def output(self, t, x, xd, u):
        return [xd.copy()]

    def update(self, t, x, xd, u):
        return self._signal(u).astype(float) if u else xd

    def label(self):
        return "ZOH"


@register
class DiscreteTransferFcn(PerChannel, _DiscreteBase):
    type_name = "DiscreteTF"
    category = _CAT
    description = "num(z)/den(z), updated at each sample."
    params_spec = (
        ParamSpec("num", "Numerator (z)", "1", kind="vector"),
        ParamSpec("den", "Denominator (z)", "1, -0.5", kind="vector"),
        ParamSpec("sample_time", "Sample time (s)", 0.1),
    )

    def configure(self) -> None:
        self._check_sample_time()
        num = _parse_vector(self.params["num"])
        den = _parse_vector(self.params["den"])
        if len(num) > len(den):
            raise BlockError(
                f"DiscreteTF {self.block_id!r} is non-causal "
                f"(numerator order exceeds denominator order)"
            )
        ts = float(self.params["sample_time"])
        # -1 is filled in at compile time; the realisation does not use it.
        self.tf = ctl.TransferFunction(num, den, ts if ts > 0 else True)
        ss = to_ss(self.tf)
        self._A = np.atleast_2d(np.asarray(ss.A, dtype=float))
        self._B = np.atleast_2d(np.asarray(ss.B, dtype=float)).reshape(-1, 1)
        self._C = np.atleast_2d(np.asarray(ss.C, dtype=float)).reshape(1, -1)
        self._D = np.atleast_2d(np.asarray(ss.D, dtype=float)).reshape(1, 1)
        if self._A.size == 0:
            self._A = np.zeros((0, 0))
            self._B = np.zeros((0, 1))
            self._C = np.zeros((1, 0))

    @property
    def n_dstates(self) -> int:
        # The realisation's own states, plus one slot holding the output
        # between sample hits.
        return (int(self._A.shape[0]) + 1) * self._width

    @property
    def held_reads_input(self) -> bool:
        return bool(np.any(self._D))

    def output(self, t, x, xd, u):
        return [xd[-self._width:].copy()]

    def update(self, t, x, xd, u):
        uu = self._signal(u).reshape(1, -1)
        n = int(self._A.shape[0])
        state = xd[:n * self._width].reshape(n, self._width)
        y = self._C @ state + self._D @ uu
        return np.concatenate([(self._A @ state + self._B @ uu).ravel(),
                               y.ravel()])

    def label(self):
        return f"H(z)\nTs={self.params['sample_time']:g}"


@register
class DiscretePID(PerChannel, _DiscreteBase):
    type_name = "DiscretePID"
    category = _CAT
    description = "PID in a sampled loop, with forward-Euler integration."
    new_params = {"Ki": 1.0, "upper": float("inf"), "lower": float("-inf")}
    params_spec = (
        ParamSpec("Kp", "Kp", 1.0),
        ParamSpec("Ki", "Ki", 0.0),
        ParamSpec("Kd", "Kd", 0.0),
        ParamSpec("sample_time", "Sample time (s)", 0.1),
        ParamSpec("limit", "Limit output", False, kind="bool"),
        ParamSpec("upper", "Upper limit", 1.0),
        ParamSpec("lower", "Lower limit", -1.0),
    )
    channel_params = ("Kp", "Ki", "Kd", "upper", "lower")

    def configure(self) -> None:
        self._check_sample_time()

    @property
    def n_dstates(self) -> int:
        # [integral accumulator, previous error, held output]
        return 3 * self._width

    @property
    def held_reads_input(self) -> bool:
        return bool(np.any(self.params["Kp"]) or np.any(self.params["Kd"]))

    def output(self, t, x, xd, u):
        return [xd[2 * self._width:].copy()]

    def update(self, t, x, xd, u):
        p = self.params
        ts = self.sample_time
        e = self._signal(u)
        summed, last = xd[:self._width], xd[self._width:2 * self._width]

        v = (self._value("Kp") * e + self._value("Ki") * summed
             + self._value("Kd") * (e - last) / ts)
        high = low = False
        if p["limit"]:
            upper, lower = self._value("upper"), self._value("lower")
            saturated = ~((lower <= v) & (v <= upper))
            v = np.minimum(np.maximum(v, lower), upper)
            rate = self._value("Ki") * e
            high = saturated & (v >= upper) & (rate > 0)
            low = saturated & (v <= lower) & (rate < 0)

        # Conditional integration: stop accumulating while the output is held
        # at a limit and Ki*e would push it further out, so the integrator
        # has no charge to unwind when the error reverses.
        integral = np.where(high | low, summed, summed + e * ts)
        return np.concatenate([integral, e, v])

    def label(self):
        return f"PID(z)\nTs={self.params['sample_time']:g}"


@register
class DiscreteStateSpace(_DiscreteBase):
    type_name = "DiscreteSS"
    category = _CAT
    description = "x[k+1] = Ax[k] + Bu[k],  y[k] = Cx[k] + Du[k]."
    params_spec = (
        ParamSpec("A", "A", "0.5", kind="matrix"),
        ParamSpec("B", "B", "1", kind="matrix"),
        ParamSpec("C", "C", "1", kind="matrix"),
        ParamSpec("D", "D", "0", kind="matrix"),
        ParamSpec("sample_time", "Sample time (s)", 0.1),
        ParamSpec("x0", "Initial state", 0.0),
    )

    def configure(self) -> None:
        self._check_sample_time()
        from .continuous import _as_matrix
        self._A = _as_matrix(self.params["A"])
        n = self._A.shape[0]
        self._B = _as_matrix(self.params["B"]).reshape(n, -1)
        self._C = _as_matrix(self.params["C"]).reshape(-1, n)
        self._D = _as_matrix(self.params["D"]).reshape(
            self._C.shape[0], self._B.shape[1])

    @property
    def n_dstates(self) -> int:
        return int(self._A.shape[0]) + int(self._C.shape[0])

    def initial_discrete_state(self):
        n = int(self._A.shape[0])
        state = as_array(self.params["x0"], n) if n else np.zeros(0)
        return np.concatenate([state, np.zeros(int(self._C.shape[0]))])

    def output_widths(self, input_widths):
        return [int(self._C.shape[0])]

    def validate_widths(self, input_widths):
        if input_widths and input_widths[0] != self._B.shape[1]:
            raise BlockError(
                f"DiscreteSS {self.block_id!r} takes a width-"
                f"{self._B.shape[1]} input, got {input_widths[0]}")

    @property
    def held_reads_input(self) -> bool:
        return bool(np.any(self._D))

    def output(self, t, x, xd, u):
        n = int(self._A.shape[0])
        return [xd[n:].copy()]

    def update(self, t, x, xd, u):
        n = int(self._A.shape[0])
        state = xd[:n]
        uu = u[0] if u else np.zeros(self._B.shape[1])
        y = self._C @ state + self._D @ uu
        return np.concatenate([self._A @ state + self._B @ uu,
                               np.atleast_1d(y)])


@register
class RateTransition(PerChannel, _DiscreteBase):
    type_name = "RateTransition"
    category = _CAT
    description = "Resample between two rates without an algebraic loop."
    params_spec = (
        ParamSpec("sample_time", "Output sample time (s)", 0.1),
        ParamSpec("x0", "Initial output", 0.0),
    )
    channel_params = ("x0",)

    def configure(self) -> None:
        self._check_sample_time()

    @property
    def n_dstates(self) -> int:
        return self._width

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def initial_discrete_state(self):
        return self._value("x0").astype(float)

    def output(self, t, x, xd, u):
        return [xd.copy()]

    def update(self, t, x, xd, u):
        return self._signal(u).astype(float) if u else xd

    def label(self):
        return f"rate\n{self.params['sample_time']:g}s"


@register
class Memory(PerChannel, _DiscreteBase):
    """
    The input one sample ago.

    At hit k it shows u(k−1), as a Unit Delay does. Simulink's Memory
    inherits its rate; Evans needs the sample time stated.
    """

    type_name = "Memory"
    category = _CAT
    description = "The input from the previous sample: y(k) = u(k−1)."
    params_spec = (
        ParamSpec("sample_time", "Sample time (s)", 0.1),
        ParamSpec("x0", "Initial output", 0.0),
    )
    channel_params = ("x0",)

    def configure(self) -> None:
        self._check_sample_time()

    @property
    def n_dstates(self) -> int:
        return 2 * self._width              # [previous input, held output]

    @property
    def held_reads_input(self) -> bool:
        return False

    def initial_discrete_state(self):
        return np.tile(self._value("x0"), 2)

    def output(self, t, x, xd, u):
        return [xd[self._width:].copy()]

    def update(self, t, x, xd, u):
        return np.concatenate([self._signal(u), xd[:self._width]])

    def label(self):
        return "Memory"


@register
class DiscreteIntegrator(PerChannel, _DiscreteBase):
    """
    K·T·Σu, by Simulink's three methods, with ``x(0)`` the initial condition:

    * Forward Euler:  ``y(k) = x(k)``,          ``x(k+1) = y(k) + K·T·u(k)``
    * Backward Euler: ``y(k) = x(k) + K·T·u(k)``, ``x(k+1) = y(k)``
    * Trapezoidal:    ``y(k) = x(k) + K·T/2·u(k)``, ``x(k+1) = y(k) + K·T/2·u(k)``

    With limits, the output and the state are both clamped, so the
    integrator does not wind up past them.
    """

    type_name = "DiscreteIntegrator"
    category = _CAT
    description = "K·T/(z−1) and its kin: forward, backward or trapezoidal."
    new_params = {"upper": float("inf"), "lower": float("-inf")}
    params_spec = (
        ParamSpec("gain", "Gain K", 1.0),
        ParamSpec("method", "Method", "Forward Euler", kind="choice",
                  choices=("Forward Euler", "Backward Euler", "Trapezoidal")),
        ParamSpec("sample_time", "Sample time (s)", 0.1),
        ParamSpec("x0", "Initial condition", 0.0),
        ParamSpec("limit", "Limit output", False, kind="bool"),
        ParamSpec("upper", "Upper limit", 1.0),
        ParamSpec("lower", "Lower limit", -1.0),
    )

    channel_params = ("gain", "x0", "upper", "lower")

    def configure(self) -> None:
        self._check_sample_time()
        if self.params["limit"] and np.any(np.less_equal(self.params["upper"],
                                                         self.params["lower"])):
            raise BlockError(
                f"DiscreteIntegrator {self.block_id!r}: the upper limit must "
                f"exceed the lower")

    @property
    def n_dstates(self) -> int:
        return 2 * self._width              # [x, held output]

    @property
    def held_reads_input(self) -> bool:
        return self.params["method"] != "Forward Euler"

    def initial_discrete_state(self):
        return np.tile(self._value("x0"), 2)

    def _clamp(self, v):
        if not self.params["limit"]:
            return v
        return np.minimum(np.maximum(v, self._value("lower")),
                          self._value("upper"))

    def output(self, t, x, xd, u):
        return [xd[self._width:].copy()]

    def update(self, t, x, xd, u):
        uu = self._signal(u)
        kt = self._value("gain") * self.sample_time
        a, b = {"Forward Euler": (0.0, 1.0), "Backward Euler": (1.0, 0.0),
                "Trapezoidal": (0.5, 0.5)}[self.params["method"]]
        y = self._clamp(xd[:self._width] + a * kt * uu)
        return np.concatenate([self._clamp(y + b * kt * uu), y])

    def label(self):
        return f"KTs/(z−1)\nTs={self.params['sample_time']:g}"


@register
class DiscreteFIR(PerChannel, _DiscreteBase):
    type_name = "DiscreteFIR"
    category = _CAT
    description = "y(k) = Σ b_i·u(k−i): a finite impulse response filter."
    params_spec = (
        ParamSpec("coefficients", "Coefficients", "0.5, 0.5", kind="vector",
                  help="b0, b1, …: b0 multiplies the newest sample."),
        ParamSpec("sample_time", "Sample time (s)", 0.1),
    )

    def configure(self) -> None:
        self._check_sample_time()
        self._b = _parse_vector(self.params["coefficients"])

    @property
    def n_dstates(self) -> int:
        # The last len(b) − 1 inputs, newest first, then the held output.
        return len(self._b) * self._width

    @property
    def held_reads_input(self) -> bool:
        return bool(self._b[0])

    def output(self, t, x, xd, u):
        return [xd[-self._width:].copy()]

    def update(self, t, x, xd, u):
        # Newest first, one row per sample and one column per channel.
        history = np.concatenate(
            [self._signal(u), xd[:-self._width]]).reshape(-1, self._width)
        y = self._b @ history
        return np.concatenate([history[:-1].ravel(), y])

    def label(self):
        return f"FIR\n{len(self._b)} taps"


@register
class DiscreteFilter(DiscreteTransferFcn):
    """
    num(z⁻¹)/den(z⁻¹): coefficients in ascending powers of z⁻¹, as signal
    processing writes them (``[1 -0.5]`` is ``1 − 0.5 z⁻¹``). Padding both
    to one length makes them the same numbers in descending powers of z.
    """

    type_name = "DiscreteFilter"
    category = _CAT
    description = "num(z⁻¹)/den(z⁻¹), coefficients in powers of z⁻¹."
    params_spec = (
        ParamSpec("num", "Numerator (z⁻¹)", "1", kind="vector"),
        ParamSpec("den", "Denominator (z⁻¹)", "1, -0.5", kind="vector"),
        ParamSpec("sample_time", "Sample time (s)", 0.1),
    )

    def configure(self) -> None:
        num = _parse_vector(self.params["num"])
        den = _parse_vector(self.params["den"])
        if den[0] == 0:
            raise BlockError(
                f"DiscreteFilter {self.block_id!r}: the denominator's first "
                f"coefficient must not be zero")
        n = max(len(num), len(den))
        padded = dict(self.params)
        self.params = {**padded,
                       "num": np.pad(num, (0, n - len(num))),
                       "den": np.pad(den, (0, n - len(den)))}
        try:
            super().configure()
        finally:
            self.params = padded

    def label(self):
        return f"H(z⁻¹)\nTs={self.params['sample_time']:g}"


@register
class Counter(_DiscreteBase):
    """Counts samples: 0, 1, …, upper, 0, 1, … (Counter Limited)."""

    type_name = "Counter"
    category = _CAT
    description = "Counts up once a sample and wraps after the upper limit."
    default_inputs = ()
    params_spec = (
        ParamSpec("upper", "Upper limit", 7, kind="int"),
        ParamSpec("sample_time", "Sample time (s)", 0.1),
    )

    def configure(self) -> None:
        self._check_sample_time()
        if int(self.params["upper"]) < 0:
            raise BlockError("Counter's upper limit cannot be negative")

    @property
    def n_dstates(self) -> int:
        return 2                            # [next count, held output]

    @property
    def held_reads_input(self) -> bool:
        return False

    def initial_discrete_state(self):
        return np.zeros(2)

    def output(self, t, x, xd, u):
        return [xd[1:2].copy()]

    def update(self, t, x, xd, u):
        count = xd[0]
        following = 0.0 if count >= int(self.params["upper"]) else count + 1
        return np.array([following, count])

    def label(self):
        return f"count\n0…{self.params['upper']}"
