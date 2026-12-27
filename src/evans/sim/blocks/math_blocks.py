"""Arithmetic, routing and sink blocks."""

from __future__ import annotations

import numpy as np

from ..block import (
    Block,
    BlockError,
    ModeLatch,
    ParamSpec,
    as_array,
    check_same_width,
    register,
)

_MATH = "Math"
_ROUTE = "Routing"
_SINK = "Sinks"


# ──────────────────────────────────────────────────────────────
#  Math
# ──────────────────────────────────────────────────────────────

@register
class Gain(Block):
    type_name = "Gain"
    category = _MATH
    description = "Multiply by a constant."
    params_spec = (ParamSpec("gain", "Gain", 1.0),)
    labels_expressions = True

    def output(self, t, x, xd, u):
        return [self.params["gain"] * np.atleast_1d(u[0])]

    def label(self):
        return self.shown("gain")


@register
class Sum(Block):
    type_name = "Sum"
    category = _MATH
    description = "Signed sum of its inputs; the signs string sets the ports."
    new_params = {"signs": "++"}
    params_spec = (
        ParamSpec("signs", "Signs", "+-", kind="str",
                  help="One character per input, '+' or '-'. '+-' is the "
                       "classic error junction."),
    )

    def configure(self) -> None:
        # Simulink's '|' is a spacer on the icon, not an input.
        signs = str(self.params["signs"]).replace("|", "").strip()
        if signs.isdigit():                 # Simulink's number of inputs
            signs = "+" * min(int(signs), 100)
        if not signs or any(c not in "+-" for c in signs):
            raise BlockError(
                f"Sum signs must be a string of '+' and '-' "
                f"(got {self.params['signs']!r})"
            )
        self._signs = np.array([1.0 if c == "+" else -1.0 for c in signs])
        self.inputs = [f"in{i + 1}" for i in range(len(signs))]

    def validate_widths(self, input_widths):
        check_same_width(self, input_widths)

    def output(self, t, x, xd, u):
        width = max((len(np.atleast_1d(v)) for v in u), default=1)
        total = np.zeros(width)
        for sign, value in zip(self._signs, u, strict=True):
            total = total + sign * as_array(value, width)
        return [total]

    def label(self):
        return str(self.params["signs"])


@register
class Product(Block):
    type_name = "Product"
    category = _MATH
    description = "Elementwise product or quotient of its inputs."
    default_inputs = ("in1", "in2")
    params_spec = (
        ParamSpec("operation", "Operation", "*", kind="choice",
                  choices=("*", "/")),
        ParamSpec("signs", "Inputs", "", kind="str",
                  help="Empty for the two inputs above. Otherwise one '*' or "
                       "'/' per input, such as '**/', or their number. With "
                       "one input, the product of its elements ('/': one "
                       "over it)."),
    )
    later_params = {"signs": ""}

    def configure(self) -> None:
        signs = str(self.params["signs"]).replace("|", "").strip()
        if signs.isdigit():
            signs = "*" * min(int(signs), 100)
        if str(self.params["signs"]).strip() and (
                not signs or any(c not in "*/" for c in signs)):
            raise BlockError(
                f"Product inputs are a number from 1 or a string of '*' and "
                f"'/' (got {self.params['signs']!r})")
        self._signs = signs or "*" + str(self.params["operation"])
        self.inputs = [f"in{i + 1}" for i in range(len(self._signs))]

    def validate_widths(self, input_widths):
        check_same_width(self, input_widths)

    def output(self, t, x, xd, u):
        out = np.ones(1)
        # One input: its elements are multiplied together.
        single = len(self._signs) == 1
        # As in Simulink: x/0 is Inf and 0/0 NaN. The run says so.
        with np.errstate(divide="ignore", invalid="ignore"):
            for sign, value in zip(self._signs, u, strict=True):
                v = np.atleast_1d(value)
                if single:
                    v = np.atleast_1d(np.prod(v))
                out = out * v if sign == "*" else np.true_divide(out, v)
        return [out]

    def label(self):
        return self._signs[1 if len(self._signs) == 2 else 0:].replace(
            "*", "×").replace("/", "÷")


@register
class Abs(ModeLatch, Block):
    type_name = "Abs"
    category = _MATH
    description = "|u|."

    @staticmethod
    def _fresh_mode(v):
        return np.where(v >= 0, 1.0, -1.0)

    def output(self, t, x, xd, u):
        v = np.atleast_1d(u[0])
        return [self._mode_or(self._fresh_mode(v)) * v]

    def zero_crossings(self, t, x, xd, u):
        return np.atleast_1d(u[0]).copy()

    def n_zero_crossings(self, input_widths):
        return input_widths[0]

    def update_modes(self, t, x, xd, u):
        return self._latch(self._fresh_mode(np.atleast_1d(u[0])))

    def label(self):
        return "|u|"


@register
class Sign(ModeLatch, Block):
    type_name = "Sign"
    category = _MATH
    description = "sign(u)."

    @staticmethod
    def _fresh_mode(v):
        # sign(0) = 0 is a mode of its own, left in either direction — hence
        # the two zero-crossing values per element (see CoulombFriction).
        return np.where(-v < 0, 1.0, np.where(v < 0, -1.0, 0.0))

    def output(self, t, x, xd, u):
        return [self._mode_or(self._fresh_mode(np.atleast_1d(u[0]))).copy()]

    def zero_crossings(self, t, x, xd, u):
        v = np.atleast_1d(u[0])
        return np.concatenate([v, -v])

    def n_zero_crossings(self, input_widths):
        return 2 * input_widths[0]

    def update_modes(self, t, x, xd, u):
        return self._latch(self._fresh_mode(np.atleast_1d(u[0])))


@register
class Trig(Block):
    type_name = "Trig"
    category = _MATH
    description = "Trigonometric function of the input."
    params_spec = (
        ParamSpec("function", "Function", "sin", kind="choice",
                  choices=("sin", "cos", "tan", "asin", "acos", "atan")),
    )

    def output(self, t, x, xd, u):
        fn = getattr(np, self.params["function"])
        return [fn(np.atleast_1d(u[0]))]

    def label(self):
        return self.params["function"]


@register
class MathFunction(Block):
    type_name = "MathFunction"
    category = _MATH
    description = "square, sqrt, exp, log, reciprocal."
    params_spec = (
        ParamSpec("function", "Function", "square", kind="choice",
                  choices=("square", "sqrt", "exp", "log", "reciprocal")),
    )

    def output(self, t, x, xd, u):
        v = np.atleast_1d(u[0])
        fn = self.params["function"]
        # As in Simulink, a value outside the domain is NaN or Inf.
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            if fn == "square":
                return [v ** 2]
            if fn == "exp":
                return [np.exp(v)]
            if fn == "reciprocal":
                return [np.true_divide(1.0, v)]
            # Round-off below zero is zero, not a value out of the domain.
            v = np.where((v < 0) & (v > -1e-9), 0.0, v)
            return [np.sqrt(v) if fn == "sqrt" else np.log(v)]

    def label(self):
        return self.params["function"]


@register
class MinMax(ModeLatch, Block):
    type_name = "MinMax"
    category = _MATH
    description = ("Elementwise min or max of the inputs; with one input, of "
                   "its elements.")
    default_inputs = ("in1", "in2")
    params_spec = (
        ParamSpec("operation", "Operation", "max", kind="choice",
                  choices=("min", "max")),
        ParamSpec("n_inputs", "Number of inputs", 2, kind="int"),
    )
    new_params = {"operation": "min", "n_inputs": 1}
    later_params = {"n_inputs": 2}

    def configure(self) -> None:
        n = int(self.params["n_inputs"])
        if n < 1:
            raise BlockError("MinMax needs at least one input")
        self.inputs = [f"in{i + 1}" for i in range(n)]

    def output_widths(self, input_widths):
        if len(input_widths) == 1:
            return [1]
        return super().output_widths(input_widths)

    def validate_widths(self, input_widths):
        check_same_width(self, input_widths)

    @staticmethod
    def _values(u) -> np.ndarray:
        """One row per candidate: an input, or an element of the only one."""
        if len(u) == 1:
            return np.atleast_1d(u[0]).reshape(-1, 1)
        return np.array(np.broadcast_arrays(*[np.atleast_1d(v) for v in u]))

    def _fresh_mode(self, v):
        # Which row wins, the first of equals.
        pick = np.argmax if self.params["operation"] == "max" else np.argmin
        return pick(v, axis=0).astype(float)

    def output(self, t, x, xd, u):
        v = self._values(u)
        winner = self._mode_or(self._fresh_mode(v)).astype(int)
        return [v[winner, np.arange(v.shape[1])]]

    def zero_crossings(self, t, x, xd, u):
        if len(u) == 2:
            return np.atleast_1d(u[0]) - np.atleast_1d(u[1])
        v = self._values(u)
        winner = self._mode_or(self._fresh_mode(v)).astype(int)
        lead = v[winner, np.arange(v.shape[1])] - v
        if self.params["operation"] == "min":
            lead = -lead
        return lead.ravel()

    def n_zero_crossings(self, input_widths):
        if len(input_widths) == 2:
            return max(input_widths)
        if len(input_widths) == 1:
            return input_widths[0]
        return len(input_widths) * max(input_widths)

    def update_modes(self, t, x, xd, u):
        return self._latch(self._fresh_mode(self._values(u)))

    def label(self):
        return self.params["operation"]


# ──────────────────────────────────────────────────────────────
#  Routing
# ──────────────────────────────────────────────────────────────

@register
class Mux(Block):
    type_name = "Mux"
    category = _ROUTE
    description = "Combine several signals into one vector."
    params_spec = (ParamSpec("n_inputs", "Number of inputs", 2, kind="int"),)

    def configure(self) -> None:
        n = int(self.params["n_inputs"])
        if n < 1:
            raise BlockError("Mux needs at least one input")
        self.inputs = [f"in{i + 1}" for i in range(n)]

    def output_widths(self, input_widths):
        return [int(sum(input_widths))] if input_widths else [1]

    def output(self, t, x, xd, u):
        return [np.concatenate([np.atleast_1d(v) for v in u])] if u \
            else [np.zeros(1)]

    def label(self):
        return "Mux"


@register
class Demux(Block):
    type_name = "Demux"
    category = _ROUTE
    description = "Split a vector into scalar signals."
    params_spec = (
        ParamSpec("n_outputs", "Number of outputs", 2, kind="int"),
        ParamSpec("widths", "Output widths", "", kind="str",
                  help="Empty to split as evenly as possible, or one width "
                       "per output, such as [2 1]."),
    )
    later_params = {"widths": ""}

    def configure(self) -> None:
        n = int(self.params["n_outputs"])
        if n < 1:
            raise BlockError("Demux needs at least one output")
        parts = str(self.params["widths"]).strip().strip("[]") \
            .replace(",", " ").split()
        if parts and (len(parts) != n
                      or not all(p.isdigit() and int(p) for p in parts)):
            raise BlockError("Demux widths are one positive whole number for "
                             "each output")
        self._widths = [int(p) for p in parts]
        self.outputs = [f"out{i + 1}" for i in range(n)]

    def output_widths(self, input_widths):
        n = len(self.outputs)
        width = input_widths[0] if input_widths else \
            sum(self._widths) or n
        if self._widths:
            if sum(self._widths) != width:
                raise BlockError(
                    f"Demux {self.block_id!r} has outputs of widths "
                    f"{self._widths}, which do not add up to its input of "
                    f"width {width}")
            return list(self._widths)
        if width < n:
            raise BlockError(
                f"Demux {self.block_id!r} cannot split a width-{width} signal "
                f"into {n} outputs")
        return [width // n + (i < width % n) for i in range(n)]

    def output(self, t, x, xd, u):
        v = np.atleast_1d(u[0])
        widths = self.output_widths([len(v)])
        return list(np.split(v, np.cumsum(widths)[:-1]))

    def label(self):
        return "Demux"


@register
class Selector(Block):
    type_name = "Selector"
    category = _ROUTE
    description = "Pick one element out of a vector signal."
    params_spec = (ParamSpec("index", "Index (0-based)", 0, kind="int"),)

    def output_widths(self, input_widths):
        return [1]

    def output(self, t, x, xd, u):
        v = np.atleast_1d(u[0])
        i = int(self.params["index"])
        if not 0 <= i < len(v):
            raise BlockError(
                f"Selector {self.block_id!r}: index {i} is outside a "
                f"width-{len(v)} signal"
            )
        return [np.array([v[i]])]

    def label(self):
        return f"[{self.params['index']}]"


# ──────────────────────────────────────────────────────────────
#  Sinks
# ──────────────────────────────────────────────────────────────

@register
class Scope(Block):
    type_name = "Scope"
    category = _SINK
    description = "Record a signal for plotting."
    default_outputs = ()
    params_spec = (
        ParamSpec("n_inputs", "Number of channels", 1, kind="int"),
        ParamSpec("title", "Title", "Scope", kind="str"),
        ParamSpec("open_at_start", "Open at simulation start", False,
                  kind="bool",
                  help="Open this scope's window (or side-panel tab) when a "
                       "run starts, and bring it forward when it ends."),
    )

    def configure(self) -> None:
        n = int(self.params["n_inputs"])
        self.inputs = [f"in{i + 1}" for i in range(max(n, 1))]

    def output_widths(self, input_widths):
        return []

    def output(self, t, x, xd, u):
        return []

    def label(self):
        return str(self.params["title"])


@register
class ToWorkspace(Block):
    type_name = "ToWorkspace"
    category = _SINK
    description = "Record a signal under a name in the console's out."
    default_outputs = ()
    params_spec = (
        ParamSpec("name", "Variable name", "simout", kind="str"),
        ParamSpec("format", "Save format", "Timeseries", kind="choice",
                  choices=("Timeseries", "Structure With Time", "Array"),
                  help="Timeseries gives out.simout.Time and .Data; Array "
                       "gives the values alone, one row per time in "
                       "out.tout."),
    )

    def output_widths(self, input_widths):
        return []

    def output(self, t, x, xd, u):
        return []

    def label(self):
        return f"→ {self.params['name']}"


@register
class Display(Block):
    type_name = "Display"
    category = _SINK
    description = "Show the final value of a signal."
    default_outputs = ()

    def output_widths(self, input_widths):
        return []

    def output(self, t, x, xd, u):
        return []

    def label(self):
        return "Display"


@register
class Terminator(Block):
    type_name = "Terminator"
    category = _SINK
    description = "Discard a signal, so an unused output is not an error."
    default_outputs = ()

    def output_widths(self, input_widths):
        return []

    def output(self, t, x, xd, u):
        return []


@register
class StopSimulation(Block):
    type_name = "StopSimulation"
    category = _SINK
    description = "End the run when the input becomes non-zero."
    default_outputs = ()

    def output_widths(self, input_widths):
        return []

    def output(self, t, x, xd, u):
        return []

    def should_stop(self, u) -> bool:
        return bool(np.any(np.abs(np.atleast_1d(u[0])) > 1e-12)) if u else False

    def label(self):
        return "STOP"


@register
class XYGraph(Block):
    type_name = "XYGraph"
    category = _SINK
    description = "Plot one signal against another: y over x."
    default_inputs = ("x", "y")
    default_outputs = ()
    params_spec = (ParamSpec("title", "Title", "XY Graph", kind="str"),)

    def output_widths(self, input_widths):
        return []

    def output(self, t, x, xd, u):
        return []

    def label(self):
        return "XY"
