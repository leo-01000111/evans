"""
The block contract.
===================
Every block in the library implements this interface, and the compiler and
solver know nothing else about them. Adding a block means subclassing
:class:`Block` and registering it — no changes anywhere else.

The state model
---------------
A block may own **continuous** states (integrated by the ODE solver) and
**discrete** states (updated at its own sample times). Both are flat 1-D
arrays; the compiler concatenates every block's states into one global vector
and hands each block back its own slice.

Direct feedthrough
------------------
:attr:`Block.direct_feedthrough` says whether ``output()`` reads ``u``. This is
the single most important property for the compiler: it is what determines
execution order, and a cycle among feedthrough blocks is an algebraic loop.
Declaring it wrongly produces either a spurious algebraic loop (too eager) or
a block evaluated with stale inputs (too lazy), so the default is the safe
one — ``True``.

Signals
-------
Every signal is a 1-D ``numpy`` array. Most blocks are width-preserving and
elementwise; those that are not (``Mux``, ``Demux``, ``TransferFcn``) declare
their widths through :meth:`Block.output_widths`, which the compiler drives to
a fixed point.

Parameters from the workspace
-----------------------------
A numeric parameter may be written as a MATLAB expression — ``Kp``,
``2*pi*f``, ``[1 2 3]`` — instead of a number, as in Simulink. The block
keeps the text in :attr:`Block.expressions` and runs on a stand-in value
until :mod:`evans.sim.workspace` evaluates the text in the console workspace
at compile time and hands the result to :meth:`Block.resolve`. The saved
model keeps the text, so the same file runs against different workspaces.

Zero crossings and modes
------------------------
A discontinuous block declares how many zero-crossing values it has
(:meth:`Block.n_zero_crossings`) and returns them from
:meth:`Block.zero_crossings`. If it also has modes (:meth:`Block.init_modes`,
:meth:`Block.update_modes`), the solver latches them between crossings, so the
right-hand side is smooth on every interval it integrates.
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar

import numpy as np


class BlockError(Exception):
    """A block was configured or connected in a way it cannot support."""


#: Parameter kinds whose value may be a workspace expression. ``int`` is not
#: one: the integer parameters set port counts and indices, which the canvas
#: needs before anything is evaluated.
EXPRESSION_KINDS = frozenset({"float", "vector", "matrix", "data"})

#: A vector or matrix written out in numbers, which the blocks parse
#: themselves: ``1, 2`` or ``0 1; -2 -3``. Anything else (brackets, names,
#: operators) is an expression.
_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_NUMBERS = re.compile(rf"^[\s,;]*(?:{_NUMBER}(?:[\s,;]+{_NUMBER})*)?[\s,;]*$")


def is_expression(kind: str, value) -> bool:
    """Whether ``value``, given for a parameter of ``kind``, needs evaluating."""
    if kind not in EXPRESSION_KINDS or not isinstance(value, str):
        return False
    text = value.strip()
    if kind == "data":
        return bool(text)
    if kind == "float":
        try:
            float(text)
        except ValueError:
            # A list typed out, "1, 2" or "1 2", is a vector of numbers.
            return not (_NUMBERS.match(text) and re.search(r"\d", text))
        return False
    return not _NUMBERS.match(text)


def _numbers(text: str):
    """A ``float`` parameter's text: one number, or a list of them."""
    parts = [float(p) for p in re.split(r"[\s,;]+", text.strip()) if p]
    return parts[0] if len(parts) == 1 else np.array(parts)


@dataclass
class ParamSpec:
    """One editable parameter, for the canvas's parameter dialog."""
    name:    str
    label:   str
    default: Any
    kind:    str = "float"      # float | int | bool | str | vector | choice
    choices: tuple = ()
    help:    str = ""
    #: Whether the value may be complex (the zeros and poles of Zero-Pole).
    complex: bool = False


# ──────────────────────────────────────────────────────────────
#  Block
# ──────────────────────────────────────────────────────────────

class Block(ABC):
    """Base class for every simulation block."""

    #: Library name, unique. Used in the palette and in saved models.
    type_name: ClassVar[str] = ""
    #: Palette grouping.
    category: ClassVar[str] = "Other"
    #: One-line description shown in the palette tooltip.
    description: ClassVar[str] = ""
    #: Editable parameters.
    params_spec: ClassVar[tuple[ParamSpec, ...]] = ()
    #: Parameters a block added by ``add_block`` starts with where Simulink's
    #: default differs from the one above. A model file that leaves one out
    #: still gets the one above, as it always has.
    new_params: ClassVar[dict[str, Any]] = {}
    #: Parameters added after model files existed, with the value that means
    #: what files without them meant: saving leaves them out at that value.
    later_params: ClassVar[dict[str, Any]] = {}
    #: Default port names.
    default_inputs:  ClassVar[tuple[str, ...]] = ("in",)
    default_outputs: ClassVar[tuple[str, ...]] = ("out",)

    #: Whether :meth:`label` shows workspace expressions itself (through
    #: :meth:`shown`); otherwise :meth:`display_label` lists them.
    labels_expressions: ClassVar[bool] = False
    #: Whether the block reads workspace variables itself when the model
    #: compiles (MATLAB code blocks), through :meth:`bind`.
    binds_workspace: ClassVar[bool] = False
    #: Blocks the compiler adds (a conditional subsystem's gate); not in
    #: the palette.
    hidden: ClassVar[bool] = False

    def __init__(self, block_id: str, **params: Any) -> None:
        self.block_id = block_id
        self.params: dict[str, Any] = {
            spec.name: spec.default for spec in self.params_spec
        }
        #: Parameters written as workspace expressions: name → the text.
        self.expressions: dict[str, str] = {}
        #: Keys of its model-file entry that a later version wrote, kept so
        #: that saving writes them back.
        self.file_extra: dict[str, Any] = {}
        unknown = set(params) - set(self.params)
        if unknown:
            raise BlockError(
                f"{self.type_name} has no parameter(s) "
                f"{', '.join(sorted(unknown))}; "
                f"valid: {', '.join(sorted(self.params)) or '(none)'}"
            )
        for name, value in params.items():
            self._store(name, value)
        self.inputs = list(self.default_inputs)
        self.outputs = list(self.default_outputs)
        self._configure()

    # ── configuration ───────────────────────────────────────────

    def configure(self) -> None:
        """
        Recompute anything derived from :attr:`params`.

        Called on construction and again whenever a parameter changes, so a
        block can validate and pre-compute (state-space matrices, for
        instance) in one place.
        """

    def set_param(self, name: str, value: Any) -> None:
        self.set_params({name: value})

    def set_params(self, values: dict[str, Any]) -> None:
        """
        Set several parameters, checked together once, as Simulink does.
        When they are refused the block stays as it was.
        """
        for name in values:
            if name not in self.params:
                raise BlockError(
                    f"{self.type_name} has no parameter {name!r}")
        before = (dict(self.params), dict(self.expressions),
                  list(self.inputs), list(self.outputs))
        try:
            for name, value in values.items():
                self._store(name, value)
            self._configure()
        except Exception:
            self.params, self.expressions = before[0], before[1]
            self.inputs, self.outputs = before[2], before[3]
            self._configure()
            raise

    # ── workspace expressions ───────────────────────────────────

    def spec(self, name: str) -> ParamSpec:
        for spec in self.params_spec:
            if spec.name == name:
                return spec
        raise BlockError(f"{self.type_name} has no parameter {name!r}")

    def _store(self, name: str, value: Any) -> None:
        spec = self.spec(name)
        if is_expression(spec.kind, value):
            self.expressions[name] = value.strip()
            self.params[name] = _stand_in(spec, value)
            return
        self.expressions.pop(name, None)
        if spec.kind == "float" and isinstance(value, str):
            value = _numbers(value)
        self.params[name] = value

    def _configure(self) -> None:
        """
        :meth:`configure`, forgiving a stand-in value.

        Until its expressions are evaluated a block runs on stand-ins, and
        those may not suit each other (a Saturation whose upper limit is
        ``umax`` and lower limit is 2). The real values are checked when
        :meth:`resolve` sets them.
        """
        try:
            self.configure()
        except (BlockError, ValueError, TypeError):
            if not self.expressions:
                raise

    def resolve(self, values: dict[str, Any]) -> None:
        """Replace expressions with their evaluated values, and check them."""
        for name, value in values.items():
            self.expressions.pop(name, None)
            self.params[name] = value
        self.configure()

    def bind(self, variables: dict[str, Any]) -> None:
        """Take what the block needs from the workspace, before a run."""

    def raw_params(self) -> dict[str, Any]:
        """The parameters as written: expressions as their text."""
        return {**self.params, **self.expressions}

    def shown(self, name: str, fmt: str = "g") -> str:
        """A parameter as the canvas shows it: the expression, or the number."""
        if name in self.expressions:
            return self.expressions[name]
        value = self.params[name]
        try:
            return format(value, fmt)
        except (TypeError, ValueError):
            return str(value)

    # ── structure ───────────────────────────────────────────────

    @property
    def n_states(self) -> int:
        """Number of continuous states."""
        return 0

    @property
    def n_dstates(self) -> int:
        """Number of discrete states."""
        return 0

    @property
    def sample_time(self) -> float:
        """``0`` for a continuous block, ``> 0`` for a discrete one."""
        return 0.0

    @property
    def direct_feedthrough(self) -> bool:
        """
        Whether :meth:`output` reads ``u``.

        Defaults to ``True``: over-declaring costs a possible false algebraic
        loop, which is reported and fixable, while under-declaring silently
        evaluates the block with stale inputs.
        """
        return True

    @property
    def held_reads_input(self) -> bool:
        """
        Whether the output a discrete block holds after a sample hit depends
        on the input at that hit — Simulink's "direct feedthrough" for a
        discrete block, which :attr:`direct_feedthrough` cannot say, since
        every discrete block here holds its output between hits.

        The solver updates the blocks due at one hit upstream first, so each
        sees the new values of the blocks feeding it (see
        ``_Evaluator.update_discrete``). A block that answers ``False`` — a
        Unit Delay, a strictly proper filter — can act first even inside a
        discrete loop, which is how such a loop is resolved. Defaults to
        ``True``, the safe answer.
        """
        return True

    def output_widths(self, input_widths: list[int]) -> list[int]:
        """
        Width of each output port given the input widths.

        The default is elementwise: one output, as wide as the widest input
        or vector parameter (1 with neither).
        """
        sizes = [np.size(self.params[s.name]) for s in self.params_spec
                 if s.kind == "float"]
        width = max([1, *input_widths, *sizes])
        return [width] * len(self.outputs)

    def validate_widths(self, input_widths: list[int]) -> None:
        """Raise :class:`BlockError` if these input widths are unusable."""

    # ── behaviour ───────────────────────────────────────────────

    def initial_continuous_state(self) -> np.ndarray:
        return np.zeros(self.n_states)

    #: How long the run under way is, in seconds.
    run_length = 1.0

    @property
    def chase(self) -> float:
        """
        The rate (1/s) at which a state that tracks a signal follows it: 1 ms
        behind, but never more than a ten-thousandth of the run, nor so
        little of a long one that the solver crawls.
        """
        return max(1e4 / self.run_length, min(1e3, 1e5 / self.run_length))

    def state_tolerance(self) -> np.ndarray:
        """What the absolute tolerance is multiplied by, for each state: below
        1 for a state that stays small although the output does not."""
        return np.ones(self.n_states)

    def initial_discrete_state(self) -> np.ndarray:
        return np.zeros(self.n_dstates)

    @abstractmethod
    def output(self, t: float, x: np.ndarray, xd: np.ndarray,
               u: list[np.ndarray]) -> list[np.ndarray]:
        """Outputs at time ``t``, one array per output port."""

    def derivative(self, t: float, x: np.ndarray, xd: np.ndarray,
                   u: list[np.ndarray]) -> np.ndarray:
        """``dx/dt`` for the continuous states."""
        return np.zeros(self.n_states)

    def update(self, t: float, x: np.ndarray, xd: np.ndarray,
               u: list[np.ndarray]) -> np.ndarray:
        """Next discrete state, evaluated at a sample hit."""
        return xd

    def zero_crossings(self, t: float, x: np.ndarray, xd: np.ndarray,
                       u: list[np.ndarray]) -> np.ndarray:
        """
        Values whose sign changes mark a discontinuity.

        The solver watches these and stops exactly on each crossing, so a
        saturation limit or a relay switch is hit precisely instead of being
        smeared across a step. Return an empty array for smooth blocks.

        **Sign convention.** A value of exactly zero counts as *positive*. A
        block with modes should write its tests the same way (``z >= 0``), so
        that a signal sitting exactly on a threshold — a friction block at
        rest, a switch whose control is exactly at its threshold — is on a
        definite side, and the solver knows which departure is a crossing.
        """
        return np.zeros(0)

    # ── a source's edges ────────────────────────────────────────

    def edges(self, t_end: float) -> np.ndarray:
        """
        The times in ``(0, t_end]`` at which a source's output jumps or
        bends, for one that knows them in advance. A variable-step solver
        ends a step on each, as on a sample hit, so none is missed however
        short; they need no zero crossing. See :meth:`hold`.
        """
        return np.zeros(0)

    def hold(self, start: float, end: float) -> None:
        """
        A stretch with no edge inside begins: until told otherwise the
        output at ``start`` is the value after that edge, and at ``end`` the
        value before the next one.
        """

    def release(self) -> None:
        """The run is over: read the time as given again."""

    def shortest_period(self, t_end: float) -> float:
        """The period of the fastest oscillation a smooth source gives, for
        the largest step that still sees each crossing it causes."""
        return np.inf

    def n_zero_crossings(self, input_widths: list[int]) -> int | None:
        """
        How many values :meth:`zero_crossings` returns, for these input widths.

        The solver needs the count before the run starts, to build one event
        per value. Probing the model for it instead — evaluating it once at
        some made-up state — gets it wrong for a block whose count depends on
        what it is fed, and loses every event when the probe happens to raise.

        ``None`` (the default for a block that overrides
        :meth:`zero_crossings` without declaring a count) makes the solver
        ask the block itself at the start of each span, at the real state.
        """
        if type(self).zero_crossings is Block.zero_crossings:
            return 0
        return None

    # ── modes ───────────────────────────────────────────────────
    #
    # A discontinuous block has a discrete *mode*: which region a Saturation
    # is in, whether a Relay is on. Simulink's trick, and this engine's, is to
    # **latch** the mode between zero-crossing events. Inside one interval the
    # block then behaves as one smooth function (Saturation in its "upper"
    # mode outputs the limit even if a trial step dips its input just below
    # it), which is what an adaptive solver's error estimate assumes. The
    # zero-crossing value still sees the real input, so the solver stops when
    # the mode should change, and the mode is recomputed there.
    #
    # Blocks without modes ignore all three methods.

    def init_modes(self, t: float, x: np.ndarray, xd: np.ndarray,
                   u: list[np.ndarray]) -> None:
        """
        Compute the mode(s) from scratch at the start of a run, and latch them.

        Differs from :meth:`update_modes` only for a block with memory (a
        relay's hysteresis): here the memory comes from the initial
        condition, not from the previous mode.
        """
        self.update_modes(t, x, xd, u)

    def update_modes(self, t: float, x: np.ndarray, xd: np.ndarray,
                     u: list[np.ndarray]) -> bool:
        """
        Recompute the mode(s) from the present inputs, and latch them.

        Called by the solver at every zero-crossing event, at the start of
        every continuous span, and at every step when it has given up on
        latching. Returns whether any mode changed.
        """
        return False

    def release_modes(self) -> None:
        """
        Stop latching: evaluate the discontinuity from the input on the spot.

        Used where nobody will call :meth:`update_modes` while time advances
        (a linearisation sweep before its modes are set, a solver that does
        not report its steps). :meth:`init_modes` or :meth:`update_modes`
        latches again.
        """

    def reset(self) -> None:
        """
        Clear any per-run internal caching before a simulation starts.

        Modes are per-run state too; a block with modes clears them here.
        """

    # ── presentation ────────────────────────────────────────────

    def label(self) -> str:
        """Text drawn inside the block on the canvas."""
        return self.type_name

    def display_label(self) -> str:
        """
        :meth:`label`, unless it would show stand-ins for expressions.

        A block whose label does not read :meth:`shown` is labelled with its
        type and the expressions instead, never with a stand-in number that
        looks like the value it will run with.
        """
        if self.expressions and not self.labels_expressions:
            return self.type_name + "\n" + "  ".join(self.expressions.values())
        try:
            return self.label()
        except Exception:                                  # noqa: BLE001
            return self.type_name

    def __repr__(self) -> str:
        return f"<{self.type_name} {self.block_id!r} {self.params}>"


# ──────────────────────────────────────────────────────────────
#  Registry
# ──────────────────────────────────────────────────────────────

_REGISTRY: dict[str, type[Block]] = {}


def register(cls: type[Block]) -> type[Block]:
    """Class decorator adding a block to the library."""
    if not cls.type_name:
        raise BlockError(f"{cls.__name__} must define a type_name")
    if cls.type_name in _REGISTRY:
        raise BlockError(f"duplicate block type {cls.type_name!r}")
    _REGISTRY[cls.type_name] = cls
    return cls


def block_types() -> dict[str, type[Block]]:
    """Every registered block, keyed by type name."""
    return dict(_REGISTRY)


def create(type_name: str, block_id: str, **params: Any) -> Block:
    """Instantiate a block by library name."""
    try:
        cls = _REGISTRY[type_name]
    except KeyError:
        raise BlockError(
            f"unknown block type {type_name!r}. "
            f"Available: {', '.join(sorted(_REGISTRY))}"
        ) from None
    return cls(block_id, **params)


def by_category() -> dict[str, list[type[Block]]]:
    """The library grouped for the palette."""
    grouped: dict[str, list[type[Block]]] = {}
    for cls in _REGISTRY.values():
        if cls.hidden:
            continue
        grouped.setdefault(cls.category, []).append(cls)
    for blocks in grouped.values():
        blocks.sort(key=lambda c: c.type_name)
    return dict(sorted(grouped.items()))


# ──────────────────────────────────────────────────────────────
#  Helpers for block authors
# ──────────────────────────────────────────────────────────────

class PerChannel:
    """
    Mixin for a block with state: one state per channel of a vector signal,
    and scalar parameters and inputs expanding to the block's width, as in
    Simulink. Put it *before* :class:`Block` in the bases.
    """

    #: Parameters that may hold one value per channel.
    channel_params: tuple[str, ...] = ()
    #: Set by :meth:`validate_widths`, before the states are laid out.
    _width: int = 1

    def _channels(self, input_widths) -> int:
        sizes = [np.size(self.params[n]) for n in self.channel_params]
        return max([1, *sizes, *input_widths])

    def output_widths(self, input_widths):
        return [self._channels(input_widths)] * len(self.outputs)

    def validate_widths(self, input_widths):
        width = self._channels(input_widths)
        sizes = [(n, np.size(self.params[n])) for n in self.channel_params]
        sizes += [("input", w) for w in input_widths]
        for name, size in sizes:
            if size not in (1, width):
                raise BlockError(
                    f"{self.type_name} {self.block_id!r}: {name} has {size} "
                    f"values where the block's signals have {width}")
        self._width = width

    def _spread(self, value) -> np.ndarray:
        """A scalar or per-channel result as the block's signal."""
        return as_array(value, self._width).astype(float)

    def _value(self, name: str) -> np.ndarray:
        """A parameter, one value per channel."""
        return as_array(self.params[name], self._width)

    def _signal(self, u, port: int = 0) -> np.ndarray:
        """An input, one value per channel; zero when unconnected."""
        if not u or port >= len(u):
            return np.zeros(self._width)
        value = np.atleast_1d(u[port])
        if value.size == self._width:
            return value
        return np.full(self._width, float(value[0]))


class ModeLatch:
    """
    Mixin holding a block's latched mode array.

    Put it *before* :class:`Block` in the bases. The block computes a fresh
    mode from its inputs in one place and evaluates through
    :meth:`_mode_or`, so output and derivative use the latched mode while the
    solver is latching and the fresh one otherwise — the same code path
    either way, which is what keeps the two from drifting apart.
    """

    _mode: np.ndarray | None = None
    _latched: bool = False

    def _latch(self, mode) -> bool:
        """Latch ``mode``; return whether it differs from the previous one."""
        mode = np.array(mode, dtype=float, ndmin=1)
        old = self._mode
        changed = (old is None or old.shape != mode.shape
                   or bool(np.any(old != mode)))
        self._mode = mode
        self._latched = True
        return changed

    def _mode_or(self, fresh: np.ndarray) -> np.ndarray:
        """The latched mode, or ``fresh`` when nothing (compatible) is latched."""
        fresh = np.array(fresh, dtype=float, ndmin=1)
        if self._latched and self._mode is not None \
                and self._mode.shape == fresh.shape:
            return self._mode
        return fresh

    def release_modes(self) -> None:
        self._latched = False

    def reset(self) -> None:
        self._mode = None
        self._latched = False


def _stand_in(spec: ParamSpec, text: str):
    """
    What a block runs on until an expression is evaluated.

    A constant expression (``2*pi``, ``[1 2 3]``) is worth evaluating now,
    so the canvas sizes ports and draws labels from the real value; one
    that names a variable falls back to the parameter's default. So does
    anything past plain arithmetic: blocks are made while a file is read,
    and reading a file must not run what is in it.
    """
    from .workspace import (
        WorkspaceError,
        coerce,
        constant_value,
        evaluate_field,
        is_plain,
    )
    if not is_plain(text):
        return spec.default
    try:
        return coerce(spec, evaluate_field(text, constant_value))
    except (WorkspaceError, BlockError):
        return spec.default


def check_same_width(block: Block, widths) -> None:
    """Refuse inputs of different widths; a scalar goes with any."""
    wide = [w for w in widths if w != 1]
    if len(set(wide)) > 1:
        shown = ", ".join(f"{port} has {w} value{'s' if w != 1 else ''}"
                          for port, w in zip(block.inputs, widths, strict=True))
        raise BlockError(f"{block.type_name} {block.block_id!r}: the inputs "
                         f"have different sizes: {shown}.")


def as_array(value, width: int = 1) -> np.ndarray:
    """Coerce a scalar or sequence to a 1-D array of the given width."""
    arr = np.atleast_1d(np.asarray(value, dtype=float)).ravel()
    if arr.size == width:
        return arr
    if arr.size == 1:
        return np.full(width, float(arr[0]))
    raise BlockError(f"cannot broadcast {arr.size} values to width {width}")
