"""
The bridge: a simulation model → a state-space model → the analysis tabs.
=========================================================================
This is what makes Evans one tool rather than two. Draw a loop on the
canvas, linearise it about an operating point, and the result lands in the
System / Frequency / Stability tabs as an ordinary transfer function — Bode,
Nyquist, Routh, root locus, margins, all of it.

Method
------
Central differences on the compiled model's own right-hand side::

    A = ∂f/∂x      B = ∂f/∂u
    C = ∂g/∂x      D = ∂g/∂u

evaluated at ``(x₀, u₀)``. Central rather than forward differences because the
error is then ``O(h²)`` instead of ``O(h)`` for the same number of evaluations
— and because a one-sided difference across a saturation corner silently
returns the slope of whichever side it happened to step into.

Nonlinearity is the whole reason this exists: a saturation block linearises to
a gain of 1 inside its limits and 0 outside, and the operating point decides
which. That is a feature — it is how you find out that your loop has no gain
left once the actuator is on its stop.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import control as ctl
import numpy as np

from ..core.tf_utils import ss_to_tf
from .compile import CompiledModel, compile_model
from .model import ModelError, PortRef, SimModel
from .solver import _Evaluator, first_hit


class LinearizationError(RuntimeError):
    """The model could not be linearised as asked."""


@dataclass
class OperatingPoint:
    """Where the linearisation is taken."""
    t:  float = 0.0
    x:  np.ndarray = field(default_factory=lambda: np.zeros(0))
    xd: np.ndarray = field(default_factory=lambda: np.zeros(0))
    #: Which states are whose, when the point comes from a run.
    layout: dict = field(default_factory=dict, repr=False, compare=False)

    def describe(self) -> str:
        return (f"t = {self.t:g}, "
                f"x = {np.array2string(self.x, precision=4)}")


@dataclass
class LinearModel:
    """The result: a state-space model plus what it was taken around."""
    ss: ctl.StateSpace
    operating_point: OperatingPoint
    input_port: str
    output_port: str
    state_names: list[str]
    notes: list[str] = field(default_factory=list)

    def transfer_function(self) -> ctl.TransferFunction:
        """The same model as a transfer function, for the classical tabs."""
        return ss_to_tf(self.ss)

    def summary(self) -> str:
        poles = np.atleast_1d(ctl.poles(self.ss))
        lines = [
            f"Linearised {self.input_port} → {self.output_port} "
            f"about {self.operating_point.describe()}",
            f"  {self.ss.nstates} states, "
            f"poles: {np.array2string(poles, precision=4)}",
        ]
        lines.extend(f"  ⚠ {n}" for n in self.notes)
        return "\n".join(lines)


# ──────────────────────────────────────────────────────────────
#  Operating point
# ──────────────────────────────────────────────────────────────

def steady_state(model: SimModel | CompiledModel, t_settle: float = 50.0,
                 tol: float = 1e-6) -> OperatingPoint:
    """
    Find an operating point by running the model until it stops moving.

    Simpler and more robust than solving ``f(x) = 0`` directly: a trim solve
    needs a good initial guess and can converge onto an unstable equilibrium
    the system would never actually sit at. Simulating finds the one the model
    really settles into — and reports honestly when there isn't one.

    A tank or a room takes hours, so a model that still moves after
    ``t_settle`` is run ten times as long, and again, for a few seconds of
    computing.
    """
    from .solver import SimulationError, simulate

    compiled = model if isinstance(model, CompiledModel) else compile_model(model)
    if compiled.n_states == 0 and compiled.n_dstates == 0:
        return OperatingPoint(0.0, np.zeros(0), np.zeros(0))

    until = time.monotonic() + _SETTLING_SECONDS

    def watch(_fraction: float) -> None:
        if time.monotonic() > until:
            raise _OutOfTime

    result = simulate(compiled, t_end=t_settle, n_points=400)
    if compiled.n_states and len(result.states) < 2:
        raise LinearizationError("the model produced no state trajectory")
    ran, drift = t_settle, _drift(result, tol)
    for _ in range(_LONGER_RUNS):
        if not drift:
            break
        try:
            result = simulate(compiled, t_end=10 * ran, n_points=400,
                              solver="LSODA", progress=watch)
        except (_OutOfTime, SimulationError):
            break
        ran, drift = 10 * ran, _drift(result, tol)
    if drift:
        raise LinearizationError(
            f"the model has not settled after {ran:g} s "
            f"(states still moving by {drift:.3g}). Linearisation needs an "
            f"equilibrium — extend the settling time, or pick an operating "
            f"point explicitly."
        )
    return OperatingPoint(
        t=float(result.t[-1]),
        x=result.states[-1].copy() if compiled.n_states else np.zeros(0),
        xd=result.final_xd, layout=_layout(compiled))


#: How often a model that has not settled is run ten times as long, and for
#: how many seconds of computing in all.
_LONGER_RUNS = 5
_SETTLING_SECONDS = 3.0


class _OutOfTime(Exception):
    """The settling run has taken long enough."""


def _drift(result, tol: float) -> float:
    """
    How far a state still moves in the second half of a run, or 0 when all
    have settled. It is judged against how far that state came in the whole
    run: a slow tank that has only begun to fill moves as much in the second
    half as in the first, however little that is.
    """
    states = np.asarray(result.states)
    if not states.size:
        return 0.0
    late = states[np.asarray(result.t) >= 0.5 * result.t[-1]]
    moved, moves = np.ptp(states, axis=0), np.ptp(late, axis=0)
    # Below this it is the solver's own error.
    noise = 10 * tol * np.max(np.abs(states), axis=0) + 1e-8
    moving = moves > np.maximum(1e3 * tol * moved, noise)
    # Error does not go one way, at an even pace, for the whole run.
    steps = np.diff(late, axis=0)
    moving |= ((steps >= 0).all(axis=0) | (steps <= 0).all(axis=0)) \
        & (moves > 0.2 * moved) & (moves > noise / 1e4)
    return float(np.max(moves[moving], initial=0.0))


def _layout(compiled) -> dict[str, tuple[slice, slice]]:
    """Where each block's states are, for :func:`_moved_to`."""
    return {bid: (plan.x_slice, plan.xd_slice)
            for bid, plan in compiled.plans.items()}


def _moved_to(compiled, point: OperatingPoint) -> OperatingPoint:
    """``point`` with its states in the order of ``compiled``, in which a
    Transport Delay may have become a gain and changed that order."""
    here = _layout(compiled)
    if not point.layout or point.layout == here:
        return point
    x, xd = compiled.initial_state()
    for bid, (at, at_d) in here.items():
        if bid in point.layout:
            was, was_d = point.layout[bid]
            if at.stop - at.start == was.stop - was.start:
                x[at] = point.x[was]
            if at_d.stop - at_d.start == was_d.stop - was_d.start:
                xd[at_d] = point.xd[was_d]
    return OperatingPoint(point.t, x, xd, here)


# ──────────────────────────────────────────────────────────────
#  Linearise
# ──────────────────────────────────────────────────────────────

def linearize(model: SimModel | CompiledModel,
              input_port: str,
              output_port: str,
              operating_point: OperatingPoint | None = None,
              step: float = 1e-6, evaluate=None) -> LinearModel:
    """
    Linearise ``input_port → output_port`` about an operating point.

    Ports are named ``"block.port"``. The input port is an *input* of some
    block whose incoming wire is replaced by the perturbation; the output port
    is any block output.
    """
    delayed: list[str] = []
    named: dict[str, str] = {}
    if isinstance(model, CompiledModel):
        compiled = model
    else:
        model, delayed = _as_unit_gains(model)
        model, input_port, output_port, named = _probe_subsystems(
            model, input_port, output_port)
        compiled = compile_model(model, evaluate)
    if compiled.has_algebraic_loop:
        paths = "; ".join(" → ".join(c) for c in compiled.algebraic_loops)
        raise LinearizationError(
            "cannot linearise through an algebraic loop "
            f"({paths}); break it first"
        )

    in_ref = _resolve_input(compiled, input_port)
    out_ref = _resolve_output(compiled, output_port)
    try:
        _need_one_signal(compiled, in_ref, out_ref)
    except LinearizationError as exc:
        message = str(exc)
        for probe, port in named.items():
            message = message.replace(probe, port)
        raise LinearizationError(message) from None

    if operating_point is None:
        # As a run starts: the discrete blocks have acted once, at t = 0.
        x0, xd0 = compiled.initial_state()
        operating_point = OperatingPoint(
            0.0, x0, first_hit(compiled, _Evaluator(compiled), x0, xd0))

    operating_point = _moved_to(compiled, operating_point)
    t0 = operating_point.t
    x0 = np.asarray(operating_point.x, dtype=float)
    xd0 = np.asarray(operating_point.xd, dtype=float)

    ev = _Evaluator(compiled)
    # Latch every block's mode at the operating point, so the perturbed
    # sweeps below all see the same branch of each discontinuity: a
    # saturation inside its limits is a unit gain, one on its stop a zero
    # gain, even when ±h nudges its input across the corner. Modes left over
    # from an earlier run (steady_state() simulates first) would describe
    # wherever that run ended, not this point.
    ev.init_modes(t0, x0, xd0)
    try:
        result = _linearize_latched(compiled, ev, in_ref, out_ref,
                                    operating_point, t0, x0, xd0, step)
        result.input_port = named.get(result.input_port, result.input_port)
        result.output_port = named.get(result.output_port, result.output_port)
        if delayed:
            result.notes.append(
                f"{', '.join(delayed)}: a Transport Delay is linearised as "
                f"a gain of 1, so its delay is not in the result")
        return result
    finally:
        ev.release_modes()


#: Blocks Simulink linearises as a gain of 1 by default: a Transport Delay
#: (Padé order 0) and a Quantizer ("treat as gain when linearizing"). Their
#: difference quotient would be 0.
_UNIT_GAIN = ("TransportDelay", "Quantizer")


def _as_unit_gains(model: SimModel) -> tuple[SimModel, list[str]]:
    """``model``, or a copy with the :data:`_UNIT_GAIN` blocks replaced,
    at any depth; and the Transport Delays among them."""
    delayed: list[str] = []
    changed = False
    copy = model.copy()
    for block in list(copy):
        name = block.block_id
        if block.type_name in _UNIT_GAIN:
            changed = True
            if block.type_name == "TransportDelay":
                delayed.append(name)
            copy.replace_block(name, "Gain")
        elif block.type_name == "Subsystem":
            inner = block.inner_model()
            gains, found = _as_unit_gains(inner)
            if gains is not inner:
                changed = True
                delayed += [f"{name}/{n}" for n in found]
                block.set_param("model", gains.to_dict())
    return (copy, delayed) if changed else (model, [])


def _probe_subsystems(model: SimModel, input_port: str, output_port: str
                      ) -> tuple[SimModel, str, str, dict[str, str]]:
    """
    A subsystem's port as a place to perturb or to read: flattening removes
    the subsystem, so a gain of 1 just outside the port stands for it.
    Returns the model, the two ports, and the names the gains stand for.
    """
    specs, named = [input_port, output_port], {}
    copy = model
    for i, kind in enumerate(("inputs", "outputs")):
        block_id, _, port = specs[i].partition(".")
        if block_id not in copy.blocks \
                or copy.block(block_id).type_name != "Subsystem":
            continue
        ports = getattr(copy.block(block_id), kind)
        if not port and len(ports) == 1:
            port = ports[0]
        if port not in ports:
            raise LinearizationError(
                f"{block_id} has no {kind[:-1]} port "
                f"{port!r}; name one of: {', '.join(ports) or '(none)'}")
        if copy is model:
            copy = model.copy()
        probe = f"__probe_{kind}"
        copy.add("Gain", probe, gain=1.0)
        if kind == "inputs":
            wire = copy.connection_into(PortRef(block_id, port))
            if wire is None:
                copy.add("Constant", f"{probe}_zero", value=0.0)
                copy.connect(f"{probe}_zero", probe)
            else:
                copy.disconnect(wire)
                copy.connect(str(wire.src), probe)
            copy.connect(f"{probe}.out", f"{block_id}.{port}")
            specs[i] = f"{probe}.in"
        else:
            copy.connect(f"{block_id}.{port}", probe)
            specs[i] = f"{probe}.out"
        named[specs[i]] = f"{block_id}.{port}"
    return copy, specs[0], specs[1], named


def _need_one_signal(compiled, in_ref: PortRef, out_ref: PortRef) -> None:
    """One signal to one signal: a vector would lose all but one element."""
    plan = compiled.plans[in_ref.block]
    widths = [(plan.input_widths[plan.block.inputs.index(in_ref.port)],
               "input", in_ref)]
    plan = compiled.plans[out_ref.block]
    widths.append(
        (plan.output_widths[plan.block.outputs.index(out_ref.port)],
         "output", out_ref))
    for width, what, ref in widths:
        if width > 1:
            raise LinearizationError(
                f"linearize: the {what} {ref} is a vector of {width} "
                f"signals, and Evans linearises one signal to one signal. "
                f"Pick one element with a Demux or Selector block.")


def _linearize_latched(compiled, ev, in_ref, out_ref, operating_point,
                       t0, x0, xd0, step) -> LinearModel:
    """The central differences, with the modes already latched."""
    n = compiled.n_states

    def f_and_g(x: np.ndarray, u: float) -> tuple[np.ndarray, float]:
        """
        Derivatives and output for a perturbed state and input.

        The derivatives must be computed from the **same** input values the
        sweep used. Reading them back off the wires instead drops the
        perturbation whenever the driven port belongs to a block with states —
        so perturbing a transfer function's own input produced ``B = 0`` and a
        linearisation of exactly zero.
        """
        values, inputs = _sweep_with_override(
            ev, compiled, t0, x, xd0, {in_ref: np.array([u])})
        dx = _derivatives_from(compiled, t0, x, xd0, inputs) if n \
            else np.zeros(0)
        y = float(np.atleast_1d(values[out_ref])[0])
        return dx, y

    u0 = _nominal_input(ev, compiled, t0, x0, xd0, in_ref)

    A = np.zeros((n, n))
    C = np.zeros((1, n))
    for j in range(n):
        h = step * max(abs(x0[j]), 1.0)
        xp, xm = x0.copy(), x0.copy()
        xp[j] += h
        xm[j] -= h
        dxp, yp = f_and_g(xp, u0)
        dxm, ym = f_and_g(xm, u0)
        A[:, j] = (dxp - dxm) / (2 * h)
        C[0, j] = (yp - ym) / (2 * h)

    h = step * max(abs(u0), 1.0)
    dxp, yp = f_and_g(x0, u0 + h)
    dxm, ym = f_and_g(x0, u0 - h)
    B = ((dxp - dxm) / (2 * h)).reshape(n, 1)
    D = np.array([[(yp - ym) / (2 * h)]])

    if not all(np.isfinite(m).all() for m in (A, B, C, D)):
        raise LinearizationError(
            "the model has no finite slope at this operating point: a block "
            "divides by zero, or takes the log or square root of a value "
            "that is not positive, here")
    notes = _notes(compiled, A, B, C, D, in_ref, out_ref)
    names = _state_names(compiled)
    return LinearModel(ss=ctl.ss(A, B, C, D),
                       operating_point=operating_point,
                       input_port=str(in_ref), output_port=str(out_ref),
                       state_names=names, notes=notes)


#: Blocks whose small-signal gain depends on where they are operating. A model
#: containing one still linearises — about its initial state — but the answer
#: describes that one point, which the caller should say out loud.
NONLINEAR_TYPES = frozenset({
    "Saturation", "DeadZone", "Relay", "RateLimiter", "Quantizer", "Switch",
    "CoulombFriction", "Lookup1D", "Backlash", "Product", "Abs", "Sign",
    "MathFunction", "Trig", "MinMax",
})


@dataclass
class LoopPlant:
    """What a controller block sees when the loop is cut at its output."""
    tf: ctl.TransferFunction
    input_port: str          # the port the PID's output used to drive
    output_port: str         # the signal the PID reads
    notes: list[str] = field(default_factory=list)


def plant_seen_by(model: SimModel, block_id: str) -> LoopPlant:
    """
    The plant ``G`` a controller block is closing a loop around.

    The loop is opened *at the controller*: the block is swapped for a constant
    zero (so nothing it computes can leak back), a perturbation goes in where
    its output used to arrive, and the signal it reads is measured. That is
    the transfer ``u → e`` of the rest of the loop.

    **Sign.** The controller's input is ``e = r − G·H·u`` for the usual
    negative-feedback loop, so the linearised ``u → e`` is ``−G·H``. The tuner
    (:mod:`evans.core.pidtune`) wants ``G·H`` with the minus sign supplied
    by the loop, so the result is negated. Reading the sign off the model rather
    than assuming it means a Sum with unusual signs, or an inverting plant,
    still yields the plant the tuner's ``1 + C·G`` formula is talking about.

    Replacing the block, rather than linearising with it in place, matters
    twice over: an algebraic loop through the controller's own feedthrough
    would refuse to compile, and its two states would ride along as
    uncontrollable modes that ``ss2tf`` turns into near-cancelling pole/zero
    pairs.
    """
    try:
        block = model.block(block_id)
    except ModelError as exc:
        raise LinearizationError(str(exc)) from exc
    if not block.inputs or not block.outputs:
        raise LinearizationError(f"{block_id} has no input and output to cut at")

    feeds = model.connection_into(PortRef(block_id, block.inputs[0]))
    if feeds is None:
        raise LinearizationError(
            f"{block_id}'s input is not connected, so there is no loop to tune")
    drives = [w for w in model.connections_from(
        PortRef(block_id, block.outputs[0]))
        if model.block(w.dst.block).category != "Sinks"]
    if not drives:
        raise LinearizationError(
            f"{block_id}'s output does not drive anything, so there is no "
            f"plant to tune against")
    if len(drives) > 1:
        raise LinearizationError(
            f"{block_id} drives {len(drives)} blocks "
            f"({', '.join(str(w.dst) for w in drives)}); put a Sum or Gain "
            f"after it so there is a single place to cut the loop")
    drive = drives[0]

    opened = model.copy()
    place = opened.placement(block_id)
    opened.remove(block_id)
    opened.add("Constant", block_id, x=place.x, y=place.y, value=0.0)
    opened.connect(f"{block_id}.out", str(drive.dst))

    lin = linearize(opened, str(drive.dst), str(feeds.src))
    ss, dropped = _between(lin.ss)
    tf = -ss_to_tf(ss)

    num = np.atleast_1d(np.squeeze(np.asarray(tf.num[0][0], dtype=float)))
    den = np.atleast_1d(np.squeeze(np.asarray(tf.den[0][0], dtype=float)))
    # Central differences leave ~1e-10 dust on coefficients that are exactly
    # zero; left in, it becomes a spurious pole or zero a decade from anywhere.
    # Weighed for s in units of the fastest pole too: 1 beside 1e10 is no dust
    # when the poles are at 1e5.
    fastest = float(np.abs(np.roots(den)).max(initial=0.0)) or 1.0
    for coeffs in (num, den):
        size = np.abs(coeffs)
        with np.errstate(under="ignore", over="ignore"):
            weighed = size * fastest ** np.arange(len(size) - 1.0, -1.0, -1.0)
        coeffs[(size < 1e-8 * max(float(size.max()), 1.0))
               & (weighed < 1e-8 * float(weighed.max()))] = 0.0
    num = np.trim_zeros(num, "f")
    den = np.trim_zeros(den, "f")
    if not len(num):
        raise LinearizationError(
            f"nothing {block_id} drives comes back to its input, so the loop "
            f"is not closed (or the path is blocked at this operating point)")
    if not len(den):
        raise LinearizationError("the linearised plant is degenerate")

    notes = list(lin.notes)
    if any(pole.real > 1e-6 for pole in dropped):
        notes.append(
            "part of the model outside this loop is unstable, and no gains "
            "here can change that")
    odd = sorted({b.type_name for b in opened if b.type_name in NONLINEAR_TYPES})
    if odd:
        notes.append(
            f"the loop contains nonlinear blocks ({', '.join(odd)}); the plant "
            f"is linearised about the model's initial state, so the gains are "
            f"only as good as that operating point")
    return LoopPlant(tf=ctl.tf(num, den), input_port=str(drive.dst),
                     output_port=str(feeds.src), notes=notes)


def _joined(A, B, C) -> np.ndarray:
    """
    The states that lie between the input and the output: those the input
    reaches, directly or through others, and that reach the output. Judged
    by which entries are exactly zero, as the difference of two equal
    evaluations is, so nothing depends on how close two numbers are.
    """
    links = np.asarray(A) != 0

    def spread(seen: np.ndarray, into) -> np.ndarray:
        for _ in range(len(A)):
            seen = seen | (into[:, seen].any(axis=1))
        return seen
    driven = spread((np.asarray(B) != 0).any(axis=1), links)
    seen = spread((np.asarray(C) != 0).any(axis=0), links.T)
    return np.flatnonzero(driven & seen)


def _between(sys: ctl.StateSpace) -> tuple[ctl.StateSpace, np.ndarray]:
    """
    ``sys`` with only the states between its input and output, and the poles
    of the others. A second loop in the same model shares neither: left in,
    its poles sit on top of its zeros in the transfer function and, being
    cancelled only to rounding, read as poles of this one.
    """
    keep = _joined(sys.A, sys.B, sys.C)
    rest = np.setdiff1d(np.arange(sys.nstates), keep)
    if not len(rest):
        return sys, np.zeros(0)
    poles = np.linalg.eigvals(np.asarray(sys.A)[np.ix_(rest, rest)])
    return ctl.ss(np.asarray(sys.A)[np.ix_(keep, keep)],
                  np.asarray(sys.B)[keep], np.asarray(sys.C)[:, keep],
                  sys.D), poles


def _sweep_with_override(ev, compiled, t, x, xd, override):
    """
    Evaluate every block with one input port pinned to a given value.

    Returns ``(port values, {block_id: input list})``. The second item is the
    important one: it is what each block *actually received*, which is what
    the derivatives must be computed from.
    """
    values: dict[PortRef, np.ndarray] = dict(override)

    def gather(bid: str) -> list[np.ndarray]:
        plan = compiled.plans[bid]
        inputs = []
        for port, conn, width in zip(plan.block.inputs, plan.input_conns,
                                     plan.input_widths, strict=True):
            ref = PortRef(bid, port)
            if ref in override:
                inputs.append(override[ref])
            elif conn is None:
                inputs.append(np.zeros(width))
            else:
                inputs.append(values.get(conn.src, np.zeros(width)))
        return inputs

    for bid in compiled.order:
        plan = compiled.plans[bid]
        outs = plan.block.output(t, x[plan.x_slice], xd[plan.xd_slice],
                                 gather(bid))
        for port, value in zip(plan.block.outputs, outs, strict=True):
            values[PortRef(bid, port)] = np.atleast_1d(
                np.asarray(value, dtype=float))

    # Gather the inputs again, now that every output is known.
    #
    # A block without direct feedthrough is ordered *early* — its output needs
    # only its state — so when the sweep reached it, its upstream blocks had
    # not run yet and its inputs read as zero. Those inputs do not affect its
    # output, but they are exactly what ``derivative()`` needs, so capturing
    # them during the sweep produced B = 0 for every state block fed from
    # upstream.
    inputs_by_block = {bid: gather(bid) for bid in compiled.plans}
    return values, inputs_by_block


def _derivatives_from(compiled, t, x, xd, inputs_by_block) -> np.ndarray:
    """``dx/dt`` using the input values each block was actually given."""
    dx = np.zeros(compiled.n_states)
    for bid, plan in compiled.plans.items():
        if not plan.block.n_states:
            continue
        dx[plan.x_slice] = plan.block.derivative(
            t, x[plan.x_slice], xd[plan.xd_slice], inputs_by_block[bid])
    return dx


def _nominal_input(ev, compiled, t, x, xd, in_ref) -> float:
    """The value already arriving at the perturbed input port."""
    values, _ = _sweep_with_override(ev, compiled, t, x, xd, {})
    plan = compiled.plans[in_ref.block]
    idx = plan.block.inputs.index(in_ref.port)
    conn = plan.input_conns[idx]
    if conn is None:
        return 0.0
    return float(np.atleast_1d(values.get(conn.src, np.zeros(1)))[0])


def _resolve_input(compiled, spec: str) -> PortRef:
    block_id, _, port = spec.partition(".")
    plan = compiled.plans.get(block_id)
    if plan is None:
        raise LinearizationError(
            f"no block {block_id!r}; have "
            f"{', '.join(sorted(compiled.plans))}")
    ports = plan.block.inputs
    if not port:
        if len(ports) != 1:
            raise LinearizationError(
                f"{block_id} has {len(ports)} input ports; name one, "
                f"e.g. '{block_id}.{ports[0] if ports else 'in'}'")
        port = ports[0]
    if port not in ports:
        raise LinearizationError(
            f"{block_id} has no input port {port!r}; "
            f"valid: {', '.join(ports)}")
    return PortRef(block_id, port)


def _resolve_output(compiled, spec: str) -> PortRef:
    block_id, _, port = spec.partition(".")
    plan = compiled.plans.get(block_id)
    if plan is None:
        raise LinearizationError(
            f"no block {block_id!r}; have "
            f"{', '.join(sorted(compiled.plans))}")
    ports = plan.block.outputs
    if not port:
        if len(ports) != 1:
            raise LinearizationError(
                f"{block_id} has {len(ports)} output ports; name one")
        port = ports[0]
    if port not in ports:
        raise LinearizationError(
            f"{block_id} has no output port {port!r}; "
            f"valid: {', '.join(ports)}")
    return PortRef(block_id, port)


def _state_names(compiled) -> list[str]:
    names: list[str] = []
    for bid, plan in compiled.plans.items():
        for i in range(plan.block.n_states):
            names.append(f"{bid}[{i}]")
    return names


def _discrete_between(compiled, start: str, end: str) -> list[str]:
    """The discrete blocks on a path from block ``start`` to ``end``."""
    into = {bid: {c.src.block for c in p.input_conns if c is not None}
            for bid, p in compiled.plans.items()}
    out_of: dict[str, set[str]] = {bid: set() for bid in into}
    for bid, sources in into.items():
        for source in sources:
            out_of[source].add(bid)

    def reach(first: str, links) -> set[str]:
        seen, todo = {first}, [first]
        while todo:
            new = links[todo.pop()] - seen
            seen |= new
            todo += new
        return seen
    between = reach(start, out_of) & reach(end, into)
    return [bid for bid, p in compiled.plans.items()
            if bid in between and p.sample_time > 0]


def _notes(compiled, A, B, C, D, in_ref, out_ref) -> list[str]:
    notes: list[str] = []
    discrete = _discrete_between(compiled, in_ref.block, out_ref.block)
    if discrete and np.allclose(D, 0.0) and not len(_joined(A, B, C)):
        names = ", ".join(f"{compiled.plans[bid].block.type_name} {bid!r}"
                          for bid in discrete)
        notes.append(
            f"{names} on the way from the input to the output is discrete, "
            f"and discrete blocks are held fixed, so the input has no effect "
            f"through it")
    elif np.allclose(B, 0.0) and np.allclose(D, 0.0):
        notes.append(
            "the input has no effect at this operating point — it may be "
            "blocked by a saturated block or a dead zone")
    if np.allclose(C, 0.0) and np.allclose(D, 0.0):
        notes.append("the output does not respond to any state here")
    if compiled.sample_times:
        notes.append(
            f"discrete blocks (sample times "
            f"{', '.join(f'{t:g}s' for t in compiled.sample_times)}) are "
            f"held fixed; this is the continuous part of the model only")
    return notes
