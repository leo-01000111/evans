"""Source blocks — signals that drive a model."""

from __future__ import annotations

import numpy as np

from ..block import Block, BlockError, ParamSpec, PerChannel, register

_CAT = "Sources"


class _Edged:
    """
    A source whose jumps and bends are known in advance: the solver stops on
    each (:meth:`edges`). Between two of them the output is read strictly
    inside the stretch, so rounding in a time cannot put a stage, or the step
    that ends on the edge, on the wrong side of it. Put it before
    :class:`Block` in the bases.
    """

    _span: tuple[float, float] | None = None

    def hold(self, start: float, end: float) -> None:
        margin = 1024 * np.spacing(max(abs(start), 1e-300))
        if np.isfinite(end):
            margin = min(max(1e-9 * (end - start),
                             1024 * np.spacing(abs(end))), (end - start) / 4)
        self._span = (start + margin, end - margin)

    def release(self) -> None:
        self._span = None

    def reset(self) -> None:
        super().reset()
        self._span = None

    def _side(self, t: float) -> float:
        """``t``, moved off the edges of the stretch being integrated."""
        if self._span is None:
            return t
        return min(max(t, self._span[0]), self._span[1])


def _within(times, t_end: float) -> np.ndarray:
    """The distinct times in ``(0, t_end]``, in order."""
    times = np.unique(np.asarray(times, dtype=float))
    return times[(times > 0) & (times <= t_end)]


def _count(t_end: float, period: float, per_period: int = 1) -> int:
    """
    How many periods to list edges for. No more than the solver takes, plus
    one: it refuses the run then, and needs no longer list to do so.
    """
    from ..solver import MAX_EDGES
    return int(min(max(t_end, 0.0) / period, MAX_EDGES // per_period + 1)) + 1


def _line(times, values, k: int, t: float) -> float:
    """The straight piece from point ``k`` to the next, at ``t``."""
    span = times[k + 1] - times[k]
    return values[k] + (t - times[k]) / span * (values[k + 1] - values[k])


@register
class Constant(Block):
    type_name = "Constant"
    category = _CAT
    description = "A fixed value."
    default_inputs = ()
    params_spec = (
        ParamSpec("value", "Value", 1.0, help="Constant output."),
    )

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def output_widths(self, input_widths):
        return [np.atleast_1d(np.asarray(self.params["value"])).size]

    labels_expressions = True

    def output(self, t, x, xd, u):
        return [np.atleast_1d(np.asarray(self.params["value"], dtype=float))]

    def label(self):
        return self.shown("value")


@register
class Step(_Edged, PerChannel, Block):
    type_name = "Step"
    category = _CAT
    description = "Step from an initial to a final value at a given time."
    default_inputs = ()
    params_spec = (
        ParamSpec("step_time", "Step time", 1.0),
        ParamSpec("initial", "Initial value", 0.0),
        ParamSpec("final", "Final value", 1.0),
    )

    @property
    def direct_feedthrough(self) -> bool:
        return False

    channel_params = ("step_time", "initial", "final")

    def output(self, t, x, xd, u):
        p = self.params
        value = np.where(np.greater_equal(self._side(t), p["step_time"]),
                         p["final"], p["initial"])
        return [self._spread(value)]

    def edges(self, t_end):
        # Let the solver land exactly on the step instead of straddling it,
        # which would otherwise smear the discontinuity over one step and
        # make the response depend on the step size.
        return _within(self.params["step_time"], t_end)

    def label(self):
        return "Step"


@register
class Ramp(PerChannel, Block):
    type_name = "Ramp"
    category = _CAT
    description = "Constant slope after a start time."
    default_inputs = ()
    params_spec = (
        ParamSpec("slope", "Slope", 1.0),
        ParamSpec("start_time", "Start time", 0.0),
        ParamSpec("initial", "Initial output", 0.0),
    )

    @property
    def direct_feedthrough(self) -> bool:
        return False

    channel_params = ("slope", "start_time", "initial")

    def output(self, t, x, xd, u):
        p = self.params
        dt = np.maximum(t - np.asarray(p["start_time"]), 0.0)
        return [self._spread(p["initial"] + p["slope"] * dt)]

    def edges(self, t_end):
        return _within(self.params["start_time"], t_end)


@register
class Sine(PerChannel, Block):
    type_name = "Sine"
    category = _CAT
    description = "A · sin(ω t + φ) + bias."
    default_inputs = ()
    params_spec = (
        ParamSpec("amplitude", "Amplitude", 1.0),
        ParamSpec("frequency", "Frequency (rad/s)", 1.0),
        ParamSpec("phase", "Phase (rad)", 0.0),
        ParamSpec("bias", "Bias", 0.0),
    )

    @property
    def direct_feedthrough(self) -> bool:
        return False

    channel_params = ("amplitude", "frequency", "phase", "bias")

    def output(self, t, x, xd, u):
        p = self.params
        wave = np.sin(np.asarray(p["frequency"]) * t + p["phase"])
        return [self._spread(p["bias"] + p["amplitude"] * wave)]

    def shortest_period(self, t_end):
        fastest = float(np.max(np.abs(self.params["frequency"])))
        return 2 * np.pi / fastest if fastest else np.inf


@register
class Chirp(Block):
    type_name = "Chirp"
    category = _CAT
    description = "Sine sweeping linearly in frequency — one run gives a Bode plot."
    default_inputs = ()
    params_spec = (
        ParamSpec("amplitude", "Amplitude", 1.0),
        ParamSpec("f_start", "Start freq (rad/s)", 0.1),
        ParamSpec("f_end", "End freq (rad/s)", 10.0),
        ParamSpec("sweep_time", "Sweep time (s)", 10.0),
    )

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def output(self, t, x, xd, u):
        p = self.params
        rate = (p["f_end"] - p["f_start"]) / max(p["sweep_time"], 1e-12)
        # Phase is the integral of the instantaneous frequency.
        phase = p["f_start"] * t + 0.5 * rate * t * t
        return [np.array([p["amplitude"] * np.sin(phase)])]

    def shortest_period(self, t_end):
        p = self.params
        rate = (p["f_end"] - p["f_start"]) / max(p["sweep_time"], 1e-12)
        fastest = max(abs(p["f_start"]), abs(p["f_start"] + rate * t_end))
        return 2 * np.pi / fastest if fastest else np.inf


@register
class Pulse(_Edged, PerChannel, Block):
    type_name = "Pulse"
    category = _CAT
    description = "Periodic rectangular pulse."
    default_inputs = ()
    params_spec = (
        ParamSpec("amplitude", "Amplitude", 1.0),
        ParamSpec("period", "Period (s)", 2.0),
        ParamSpec("duty", "Duty cycle (0–1)", 0.5),
        ParamSpec("delay", "Start delay (s)", 0.0),
    )

    @property
    def direct_feedthrough(self) -> bool:
        return False

    channel_params = ("amplitude", "period", "duty", "delay")

    def _phase(self, t: float):
        p = self.params
        return (t - np.asarray(p["delay"])) % np.maximum(p["period"], 1e-12)

    def output(self, t, x, xd, u):
        p = self.params
        t = self._side(t)
        on = (np.greater_equal(t, p["delay"])
              & (self._phase(t) < np.multiply(p["duty"], p["period"])))
        return [self._spread(np.where(on, p["amplitude"], 0.0))]

    def edges(self, t_end):
        found = [np.zeros(0)]
        for _amplitude, period, duty, delay in np.broadcast(
                *(self._value(n) for n in self.channel_params)):
            period = max(period, 1e-12)
            if duty <= 0:
                continue                             # never on
            if duty >= 1:
                found.append(np.array([delay]))      # on from then
                continue
            # From the period t = 0 is in, or the first.
            first = max(np.floor(-delay / period), 0.0)
            k = first + np.arange(_count(t_end - max(delay, 0.0), period, 2)
                                  + 1)
            found += [delay + k * period, delay + (k + duty) * period]
        return _within(np.concatenate(found), t_end)


@register
class FromWorkspace(_Edged, Block):
    """
    A signal read from the workspace: a matrix ``[t, u1, u2, …]``, a
    structure with ``time`` and ``signals.values``, or a timeseries.

    Between the samples the value is interpolated linearly, or held when
    interpolation is off; before the first sample it is the first value.
    """

    type_name = "FromWorkspace"
    category = _CAT
    description = "A signal from the workspace: [t, u] or a struct with time."
    default_inputs = ()
    params_spec = (
        ParamSpec("data", "Data", "simin", kind="data",
                  help="A variable or expression: [t, u1, u2, …] with t "
                       "increasing, or a struct with time and "
                       "signals.values."),
        ParamSpec("interpolate", "Interpolate data", True, kind="bool"),
        ParamSpec("after", "After the final value", "Extrapolation",
                  kind="choice",
                  choices=("Extrapolation", "Setting to zero",
                           "Holding final value")),
    )

    def configure(self) -> None:
        data = self.params["data"]
        if data is None or isinstance(data, str):
            # Not evaluated yet: one zero channel, until the model compiles.
            self._t, self._u = np.zeros(1), np.zeros((1, 1))
            return
        self._t, self._u = _time_and_values(data)

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def output_widths(self, input_widths):
        return [int(self._u.shape[1])]

    def output(self, t, x, xd, u):
        times, values = self._t, self._u
        side = self._side(t)
        if side > times[-1]:
            after = self.params["after"]
            if after == "Setting to zero":
                return [np.zeros(values.shape[1])]
            if after == "Extrapolation" and len(times) > 1 \
                    and self.params["interpolate"]:
                slope = (values[-1] - values[-2]) / (times[-1] - times[-2])
                return [values[-1] + slope * (t - times[-1])]
            return [values[-1].copy()]
        if not self.params["interpolate"]:
            k = max(int(np.searchsorted(times, side, side="right")) - 1, 0)
            return [values[k].copy()]
        k = int(np.searchsorted(times, side, side="right")) - 1
        if k < 0 or k + 1 >= len(times):
            return [values[max(k, 0)].copy()]
        return [_line(times, values, k, t)]

    def edges(self, t_end):
        times, values = self._t, self._u
        if len(times) < 2:
            return _within(times, t_end)
        if self.params["interpolate"]:
            # The jumps, the end, and the sharp bends: those off the line
            # through their neighbours by 1 % of the signal's range. The
            # small ones of a sampled smooth signal need no stop, and data
            # full of sharp ones keeps the solver's steps short by itself.
            steps = np.diff(times)
            jumps = times[1:][steps == 0]
            with np.errstate(divide="ignore", invalid="ignore"):
                slopes = np.diff(values, axis=0) / steps[:, None]
                bend = (np.abs(np.diff(slopes, axis=0))
                        * np.minimum(steps[1:], steps[:-1])[:, None])
            sharp = times[1:-1][np.any(
                bend > 0.01 * np.ptp(values, axis=0), axis=1)]
            if len(sharp) > 2000:
                sharp = sharp[:0]
            return _within(np.concatenate([jumps, sharp, times[-1:]]), t_end)
        # Held: where the value changes, and the end of the data.
        change = np.any(np.diff(values, axis=0) != 0, axis=1)
        return _within(np.append(times[1:][change], times[-1]), t_end)

    def label(self):
        data = self.params["data"]
        return self.expressions.get("data") or (
            data if isinstance(data, str) else "From\nWorkspace")


def _time_and_values(data) -> tuple[np.ndarray, np.ndarray]:
    """``(t, u)`` from a From Workspace block's data, or a BlockError."""
    if isinstance(data, dict):
        lowered = {str(k).lower(): v for k, v in data.items()}
        if "time" in lowered and "data" in lowered:          # a timeseries
            times, values = lowered["time"], lowered["data"]
        elif "time" in lowered and "signals" in lowered:
            signals = lowered["signals"]
            if isinstance(signals, list) and signals:
                signals = signals[0]
            try:
                values = signals["values"]
            except (KeyError, TypeError):
                raise BlockError(
                    "the struct's signals field has no values") from None
            times = lowered["time"]
        else:
            raise BlockError(
                "a struct needs fields time and signals.values (or Time and "
                "Data, as a timeseries has)")
        times = _real(times).reshape(-1)
        values = _real(values)
        if values.ndim == 1 or (values.ndim == 2 and values.shape[0] == 1
                                and len(times) != 1):
            values = values.reshape(-1, 1)
    else:
        try:
            matrix = np.atleast_2d(_real(data))
        except (TypeError, ValueError):
            raise BlockError(
                "needs a matrix [t, u1, u2, …] or a struct with time and "
                "signals.values") from None
        if matrix.shape[1] < 2:
            raise BlockError(
                f"needs at least two columns, time and one signal; got a "
                f"{matrix.shape[0]}×{matrix.shape[1]} matrix")
        times, values = matrix[:, 0], matrix[:, 1:]
    if values.shape[0] != len(times):
        raise BlockError(
            f"has {len(times)} times but {values.shape[0]} rows of values")
    if len(times) == 0:
        raise BlockError("is empty")
    if np.any(np.diff(times) < 0):
        raise BlockError("its times must not decrease")
    return times, values


def _real(data) -> np.ndarray:
    """``data`` as numbers, refusing an imaginary part rather than cutting it."""
    array = np.asarray(data)
    if array.dtype.kind == "c" and np.any(array.imag):
        raise BlockError("is complex, and signals are real")
    return np.asarray(array.real, dtype=float)


@register
class Clock(Block):
    type_name = "Clock"
    category = _CAT
    description = "Simulation time."
    default_inputs = ()

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def output(self, t, x, xd, u):
        return [np.array([float(t)])]


@register
class BandLimitedNoise(_Edged, Block):
    type_name = "Noise"
    category = _CAT
    description = "Band-limited white noise, held over a sample period."
    default_inputs = ()
    params_spec = (
        ParamSpec("power", "Noise power", 0.01),
        ParamSpec("sample_time", "Sample time (s)", 0.05),
        ParamSpec("seed", "Seed", 0, kind="int"),
        ParamSpec("mean", "Mean", 0.0),
        ParamSpec("variance", "Variance", -1.0,
                  help="-1: the variance is Noise power / Sample time. "
                       "add_block('Random Number', ...) sets it to 1."),
    )
    later_params = {"mean": 0.0, "variance": -1.0}

    def configure(self) -> None:
        variance = self.params["variance"]
        if variance < 0 and variance != -1:
            raise BlockError("Noise: the variance must not be negative")
        self.reset()

    def reset(self) -> None:
        super().reset()
        self._rng = np.random.default_rng(int(self.params["seed"]))
        self._cache: dict[int, float] = {}

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def output(self, t, x, xd, u):
        ts = max(self.params["sample_time"], 1e-12)
        # Key on the sample index, not on t: the ODE solver evaluates the same
        # instant repeatedly within a step, and a fresh draw each time would
        # make the "signal" depend on the solver's internal stages.
        k = int(np.floor(self._side(t) / ts))
        if k not in self._cache:
            variance = self.params["variance"]
            if variance == -1:
                variance = max(self.params["power"], 0.0) / ts
            self._cache[k] = float(self._rng.normal(self.params["mean"],
                                                    np.sqrt(variance)))
        return [np.array([self._cache[k]])]

    def edges(self, t_end):
        ts = max(self.params["sample_time"], 1e-12)
        return _within(np.arange(1, _count(t_end, ts) + 1) * ts, t_end)


@register
class PRBS(_Edged, Block):
    type_name = "PRBS"
    category = _CAT
    description = "Pseudo-random binary sequence — the standard identification input."
    default_inputs = ()
    params_spec = (
        ParamSpec("amplitude", "Amplitude", 1.0),
        ParamSpec("sample_time", "Bit period (s)", 0.1),
        ParamSpec("seed", "Seed", 1, kind="int"),
    )

    def configure(self) -> None:
        if self.params["sample_time"] <= 0:
            raise BlockError("PRBS needs a positive bit period")
        self.reset()

    def reset(self) -> None:
        super().reset()
        self._rng = np.random.default_rng(int(self.params["seed"]))
        self._cache: dict[int, float] = {}

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def output(self, t, x, xd, u):
        ts = self.params["sample_time"]
        # Keyed on the bit index so every solver stage within one bit sees the
        # same value — a fresh draw per evaluation is noise, not a signal.
        k = int(np.floor(max(self._side(t), 0.0) / ts))
        if k not in self._cache:
            self._cache[k] = float(self._rng.choice([-1.0, 1.0]))
        return [np.array([self.params["amplitude"] * self._cache[k]])]

    def edges(self, t_end):
        ts = self.params["sample_time"]
        return _within(np.arange(1, _count(t_end, ts) + 1) * ts, t_end)

    def label(self):
        return "PRBS"


def _table(times_text, values_text, who: str) -> tuple[np.ndarray, np.ndarray]:
    from .continuous import _parse_vector
    times = _parse_vector(times_text)
    values = _parse_vector(values_text)
    if len(times) != len(values):
        raise BlockError(f"{who}: {len(times)} times but {len(values)} values")
    if np.any(np.diff(times) < 0):
        raise BlockError(f"{who}: the times must not decrease")
    return times, values


@register
class RepeatingSequence(_Edged, Block):
    """
    A piecewise-linear wave through (time, value) points, repeated with a
    period equal to the last time: ``[0 2]``, ``[0 2]`` is a sawtooth.
    """

    type_name = "RepeatingSequence"
    category = _CAT
    description = "A piecewise-linear table of values, repeated forever."
    default_inputs = ()
    params_spec = (
        ParamSpec("times", "Time values", "0, 2", kind="vector"),
        ParamSpec("values", "Output values", "0, 2", kind="vector"),
    )

    def configure(self) -> None:
        self._t, self._v = _table(self.params["times"], self.params["values"],
                                  f"RepeatingSequence {self.block_id!r}")
        self._period = float(self._t[-1] - self._t[0])
        if self._period <= 0:
            raise BlockError(
                f"RepeatingSequence {self.block_id!r}: the last time must "
                f"be after the first; it sets the period")

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def output(self, t, x, xd, u):
        side = self._side(t)
        phase = self._t[0] + (side - self._t[0]) % self._period
        k = int(np.searchsorted(self._t, phase, side="right")) - 1
        k = min(max(k, 0), len(self._t) - 2)
        while self._t[k + 1] <= self._t[k]:          # not a jump's own point
            k -= 1
        # The piece is chosen just inside the stretch, the value read at t.
        return [np.array([_line(self._t, self._v, k, phase + (t - side))])]

    def edges(self, t_end):
        # Every point of the table is a bend or a jump, the wrap included.
        offsets = np.unique(self._t[:-1] - self._t[0])
        start = self._t[0] % self._period - self._period
        k = np.arange(_count(t_end, self._period, len(offsets)) + 2)
        return _within((start + k[:, None] * self._period + offsets).ravel(),
                       t_end)

    def label(self):
        return "repeat"


@register
class SignalBuilder(_Edged, Block):
    """
    A signal drawn as (time, value) points and joined by straight lines;
    the last value is held. Repeat a time to make a step: ``0 1 1 3`` with
    ``0 0 2 2`` is a step of 2 at t = 1. (Simulink's Signal Builder is
    edited on a graph; here the points are typed.)
    """

    type_name = "SignalBuilder"
    category = _CAT
    description = "A piecewise-linear signal through typed (time, value) points."
    default_inputs = ()
    params_spec = (
        ParamSpec("times", "Times", "0, 1, 1, 3, 4, 5", kind="vector"),
        ParamSpec("values", "Values", "0, 0, 1, 1, 0, 0", kind="vector"),
    )

    def configure(self) -> None:
        self._t, self._v = _table(self.params["times"], self.params["values"],
                                  f"SignalBuilder {self.block_id!r}")

    @property
    def direct_feedthrough(self) -> bool:
        return False

    def output(self, t, x, xd, u):
        side = self._side(t)
        if side >= self._t[-1]:
            return [np.array([self._v[-1]])]
        if side < self._t[0]:
            return [np.array([self._v[0]])]
        # On a repeated time, take the value after the jump.
        k = int(np.searchsorted(self._t, side, side="right")) - 1
        return [np.array([_line(self._t, self._v, k, t)])]

    def edges(self, t_end):
        return _within(self._t, t_end)

    def label(self):
        return "signal\nbuilder"
