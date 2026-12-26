"""
Runs whose answer is known in closed form, with the default step.

A pulse or a comparator that switches faster than the step used to be
integrated as if the edges in between were not there: a 10 Hz square wave of
mean 0.5 gave 0.65 after 10 s instead of 5.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from evans.sim.model import SimModel
from evans.sim.solver import SimulationError, simulate


def _integral(source: str, t_end: float, initial: float = 0.0, **params):
    m = SimModel("m")
    m.add(source, "S", **params)
    m.add("Integrator", "I", x0=initial)
    m.connect("S", "I")
    return simulate(m, t_end=t_end)


@pytest.mark.parametrize("params, t_end, area", [
    # amplitude · duty · periods
    (dict(period=0.1, duty=0.5), 10, 5.0),
    (dict(period=0.02, duty=0.3), 10, 3.0),
    (dict(period=10.0, duty=1e-4), 100, 0.01),
    (dict(period=0.1, duty=0.5, amplitude=-2.0), 3, -3.0),
    # on for [0.25, 0.3), then 7 whole periods and half of 0.05 more
    (dict(period=0.1, duty=0.5, delay=0.25), 1.0, 8 * 0.05),
    # always on after the delay, and never on
    (dict(period=0.1, duty=1.0, delay=0.5), 2, 1.5),
    (dict(period=0.1, duty=0.0), 2, 0.0),
])
def test_a_fast_pulse_has_its_area(params, t_end, area):
    out = _integral("Pulse", t_end, **params).trace("I")
    assert out[-1] == pytest.approx(area, abs=1e-9)


@pytest.mark.parametrize("solver", ["ode45", "ode23", "ode15s", "ode113"])
def test_every_solver_hits_the_edges(solver):
    m = SimModel("m")
    m.add("Pulse", "S", period=0.1, duty=0.5)
    m.add("Integrator", "I")
    m.connect("S", "I")
    out = simulate(m, t_end=10, solver=solver).trace("I")
    assert out[-1] == pytest.approx(5.0, abs=1e-6)


def test_a_vector_pulse_hits_the_edges_of_each_channel():
    r = _integral("Pulse", 10, period=[0.1, 0.03], duty=[0.5, 0.25])
    out = r.signal("I")[-1]
    # 333 periods of 0.03 are 9.99; the pulse is on for 0.0075 of the rest.
    assert out == pytest.approx([5.0, 333 * 0.0075 + 0.0075], abs=1e-9)


def test_a_pulse_through_a_lag_follows_the_exact_response():
    """1/(s+1), pulse of period 0.1 and duty 0.5: over each half period
    x moves towards u by exp(-0.05)."""
    m = SimModel("m")
    m.add("Pulse", "S", period=0.1, duty=0.5)
    m.add("TransferFcn", "G", num="1", den="1, 1")
    m.connect("S", "G")
    out = simulate(m, t_end=10).trace("G")
    x, a = 0.0, math.exp(-0.05)
    for _ in range(100):
        x = 1 + (x - 1) * a
        x = x * a
    assert out[-1] == pytest.approx(x, abs=1e-6)


def test_both_sides_of_an_edge_are_logged():
    r = _integral("Pulse", 0.12, period=0.1, duty=0.5)
    s = r.trace("S")
    for t, before, after in ((0.05, 1, 0), (0.1, 0, 1)):
        at = np.flatnonzero(np.abs(r.t - t) < 1e-12)
        assert [s[at[0]], s[at[-1]]] == [before, after]


def test_a_repeating_sequence_has_its_area():
    # A sawtooth 0 → 1 of period 0.02: mean 1/2. A triangle: mean 1.
    saw = _integral("RepeatingSequence", 5, times="0, 0.02", values="0, 1")
    assert saw.trace("I")[-1] == pytest.approx(2.5, abs=1e-9)
    tri = _integral("RepeatingSequence", 5, times="0, 0.01, 0.02",
                    values="0, 2, 0")
    assert tri.trace("I")[-1] == pytest.approx(5.0, abs=1e-9)
    # With a jump inside the period: 1 for the first quarter, then 3.
    jump = _integral("RepeatingSequence", 5, times="0, 0.01, 0.01, 0.04",
                     values="1, 1, 3, 3")
    assert jump.trace("I")[-1] == pytest.approx(5 * 2.5, abs=1e-9)


def test_a_narrow_signal_builder_spike_is_not_missed():
    # A triangle 1 ms wide and 2 high: area 1e-3.
    r = _integral("SignalBuilder", 100, times="0, 50, 50.0005, 50.001, 60",
                  values="0, 0, 2, 0, 0")
    assert r.trace("I")[-1] == pytest.approx(1e-3, abs=1e-9)


@pytest.mark.parametrize("interpolate, area", [(True, 1e-3), (False, 1e-3)])
def test_a_narrow_spike_in_workspace_data_is_not_missed(interpolate, area):
    # Interpolated: a triangle 1 ms wide, 2 high. Held: 2 for 0.5 ms.
    data = np.array([[0, 0], [50, 0], [50.0005, 2], [50.001, 0], [100, 0]])
    r = _integral("FromWorkspace", 100, data=data, interpolate=interpolate)
    assert r.trace("I")[-1] == pytest.approx(area, abs=1e-9)


@pytest.mark.parametrize("source, params", [
    ("PRBS", dict(amplitude=2.0, sample_time=0.1, seed=3)),
    ("Noise", dict(sample_time=0.05, seed=3))])
def test_held_random_sources_are_summed_exactly(source, params):
    r = _integral(source, 10, **params)
    ts = params["sample_time"]
    middles = (np.arange(round(10 / ts)) + 0.5) * ts
    held = np.interp(middles, r.t, r.trace("S"))
    assert r.trace("I")[-1] == pytest.approx(held.sum() * ts, abs=1e-9)


def _compared(source, params, op="<", level=0.3):
    m = SimModel("pwm")
    m.add(source, "S", **params)
    m.add("CompareToConstant", "R", operator=op, constant=level)
    m.add("Integrator", "I")
    m.connect("S", "R")
    m.connect("R", "I")
    return m


@pytest.mark.parametrize("times, values", [
    ("0, 0.02", "0, 1"), ("0, 0.01, 0.02", "0, 1, 0")])
def test_comparator_pwm_has_its_duty(times, values):
    m = _compared("RepeatingSequence", dict(times=times, values=values))
    out = simulate(m, t_end=5).trace("I")
    assert out[-1] == pytest.approx(0.3 * 5, abs=1e-8)


def test_the_sign_of_a_fast_sine():
    """∫ sign(sin 20t) over 20 s: whole half periods cancel in pairs."""
    m = SimModel("m")
    m.add("Sine", "S", frequency=20.0)
    m.add("Sign", "R")
    m.add("Integrator", "I")
    m.connect("S", "R")
    m.connect("R", "I")
    half = math.pi / 20
    n = int(20 // half)
    rest = 20 - n * half
    exact = rest if n % 2 == 0 else half - rest
    assert simulate(m, t_end=20).trace("I")[-1] == pytest.approx(
        exact, abs=1e-7)


def test_a_sampled_pulse_is_read_after_its_edge():
    """A hold at 0.1 s on a pulse that switches at the same instants: at
    every even hit the pulse has just come on, at every odd one just gone."""
    m = SimModel("m")
    m.add("Pulse", "S", period=0.2, duty=0.5)
    m.add("ZeroOrderHold", "Z", sample_time=0.1)
    m.add("Integrator", "I")
    m.connect("S", "Z")
    m.connect("Z", "I")
    r = simulate(m, t_end=10)
    middles = (np.arange(100) + 0.5) * 0.1
    held = np.interp(middles, r.t, r.trace("Z"))
    assert held.tolist() == [1.0, 0.0] * 50
    assert r.trace("I")[-1] == pytest.approx(5.0, abs=1e-9)


def test_a_model_with_no_states_logs_the_narrow_pulse():
    m = SimModel("m")
    m.add("Pulse", "S", period=10.0, duty=1e-4)
    m.add("Gain", "K", gain=2.0)
    m.connect("S", "K")
    r = simulate(m, t_end=100)
    assert np.trapezoid(r.trace("K"), r.t) == pytest.approx(0.02, abs=1e-9)


def test_an_ordinary_model_takes_few_steps():
    """A step into a second-order plant: the edge is the only stop."""
    m = SimModel("m")
    m.add("Step", "S", step_time=1.0)
    m.add("TransferFcn", "G", num="1", den="1, 1, 1")
    m.connect("S", "G")
    r = simulate(m, t_end=10)
    assert r.n_steps < 500                 # right-hand sides; it was 800
    t = r.t - 1
    w = math.sqrt(3) / 2
    exact = np.where(t < 0, 0, 1 - np.exp(-t / 2) * (
        np.cos(w * t) + np.sin(w * t) / (2 * w)))
    assert np.max(np.abs(r.trace("G") - exact)) < 1e-5


def test_too_many_edges_are_refused_in_words():
    with pytest.raises(SimulationError, match="fixed-step"):
        _integral("Pulse", 10, period=1e-6)


# ── a limited PID with negative gains ───────────────────────────

def _loop(kp, ki, kd, plant, upper, lower, sampled=False, vector=False):
    m = SimModel("loop")
    m.add("Constant", "r", value=5.0)
    m.add("Sum", "e", signs="+-")
    gains = dict(Kp=kp, Ki=ki, Kd=kd, limit=True, upper=upper, lower=lower)
    if sampled:
        m.add("DiscretePID", "C", sample_time=0.05, **gains)
    else:
        m.add("PID", "C", Tf=0.1, **gains)
    m.add("TransferFcn", "G", num=str(plant), den="5, 1")
    m.connect("r", "e.in1")
    m.connect("G", "e.in2")
    m.connect("e", "C")
    m.connect("C", "G")
    return simulate(m, t_end=60)


@pytest.mark.parametrize("sampled", [False, True])
@pytest.mark.parametrize("kd", [0.0, 0.5])
@pytest.mark.parametrize("upper, lower", [(3.0, -3.0), (4.0, 1.0)])
def test_negating_the_gains_and_the_plant_changes_nothing(
        sampled, kd, upper, lower):
    a = _loop(2.0, 3.0, kd, 2.0, upper, lower, sampled)
    b = _loop(-2.0, -3.0, -kd, -2.0, -lower, -upper, sampled)
    assert a.trace("G")[-1] == pytest.approx(5.0, abs=1e-3)
    grid = np.linspace(0, 60, 601)
    ya = np.interp(grid, a.t, a.trace("G"))
    yb = np.interp(grid, b.t, b.trace("G"))
    assert np.max(np.abs(ya - yb)) < 1e-4


def test_the_clamped_loop_matches_an_independent_integration():
    """Small explicit steps of the clamped law, written out here."""
    h, x, i, peak = 1e-4, 0.0, 0.0, 0.0
    for _ in range(int(60 / h)):
        e = 5 - x
        v = -2 * e - 3 * i
        u = min(max(v, -3.0), 3.0)
        if not (v != u and (-3 * e) * v > 0):
            i += h * e
        x += h * (-2 * u - x) / 5
        peak = max(peak, x)
    r = _loop(-2.0, -3.0, 0.0, -2.0, 3.0, -3.0)
    assert np.max(r.trace("G")) == pytest.approx(peak, abs=2e-3)
    assert r.trace("G")[-1] == pytest.approx(x, abs=1e-3)


# ── linearising with discrete blocks ────────────────────────────

def _held_product(hold: bool):
    """x' = 8 - u·x with u = 4, held or not: at rest x = 2, pole -4."""
    m = SimModel("m")
    m.add("Constant", "u", value=4.0)
    m.add("Constant", "b", value=8.0)
    m.add("Product", "P")
    m.add("Sum", "S", signs="+-")
    m.add("Integrator", "X")
    if hold:
        m.add("ZeroOrderHold", "Z", sample_time=0.1)
        m.connect("u", "Z")
        m.connect("Z", "P.in1")
    else:
        m.connect("u", "P.in1")
    m.connect("X", "P.in2")
    m.connect("b", "S.in1")
    m.connect("P", "S.in2")
    m.connect("S", "X")
    return m


@pytest.mark.parametrize("settled", [True, False])
def test_the_linear_model_uses_the_held_value(settled):
    from evans.sim.linearize import linearize, steady_state
    m = _held_product(True)
    point = steady_state(m) if settled else None
    if settled:
        assert point.x == pytest.approx([2.0], abs=1e-5)
    lin = linearize(m, "S.in1", "X.out", operating_point=point)
    assert np.asarray(lin.ss.A) == pytest.approx(np.array([[-4.0]]), abs=1e-6)


def test_a_discrete_block_on_the_path_is_named_as_the_reason():
    from evans.sim.linearize import linearize
    m = SimModel("m")
    m.add("Step", "r")
    m.add("DiscreteTF", "C", num="1", den="1, -0.5", sample_time=0.1)
    m.add("TransferFcn", "G", num="1", den="1, 1")
    m.connect("r", "C")
    m.connect("C", "G")
    first = linearize(m, "C.in", "G.out").notes[0]
    assert "DiscreteTF 'C'" in first
    assert "saturated" not in first


# ── the plant a PID is tuned against ────────────────────────────

def test_a_second_loop_in_the_model_is_not_part_of_the_plant():
    """The showcase example: 1/(s+1)², whatever the other loop holds."""
    from evans.examples import FOLDER
    from evans.sim.linearize import plant_seen_by
    path = next(p for p in FOLDER.glob("*.evx")
                if "saturat" in p.name.lower())
    plant = plant_seen_by(SimModel.load(path), "C_w")
    num, den = plant.tf.num[0][0], plant.tf.den[0][0]
    assert np.asarray(num) / den[0] == pytest.approx([1.0], abs=1e-6)
    assert np.asarray(den) / den[0] == pytest.approx([1, 2, 1], abs=1e-6)
    assert not any("integrator" in n or "unstable" in n for n in plant.notes)


def test_an_unstable_part_outside_the_loop_is_said():
    from evans.sim.linearize import plant_seen_by
    m = SimModel("m")
    m.add("Step", "r")
    m.add("Sum", "e", signs="+-")
    m.add("PID", "C")
    m.add("TransferFcn", "G", num="1", den="1, 1")
    m.add("TransferFcn", "other", num="1", den="1, -2")
    m.connect("r", "e.in1")
    m.connect("G", "e.in2")
    m.connect("e", "C")
    m.connect("C", "G")
    m.connect("r", "other")
    plant = plant_seen_by(m, "C")
    assert np.asarray(plant.tf.den[0][0]) == pytest.approx([1, 1], abs=1e-6)
    assert any("unstable" in n for n in plant.notes)


def test_the_tuner_offers_its_gains_for_the_showcase_example():
    from PySide6.QtWidgets import QApplication, QDialogButtonBox

    from evans.core.tf_utils import analyse
    from evans.examples import FOLDER
    from evans.ui.sim.sim_tab import SimTab
    app = QApplication.instance() or QApplication([])
    tab = SimTab()
    tab.load_model(FOLDER / "pid_saturation.evx", remember=False)
    dialog = tab._canvas.make_tune_dialog("C_w")
    assert dialog._buttons.button(QDialogButtonBox.Ok).isEnabled()
    assert analyse(dialog._plant).system_type == 0        # no integrator
    dialog.deleteLater()
    tab.deleteLater()
    app.processEvents()
