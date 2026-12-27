"""The same model in other units gives the same answers, only rescaled."""

import control as ctl
import numpy as np
import pytest

from evans.console import Interpreter
from evans.core import freqresp, minphase, performance, pidtune, timeresp
from evans.core.tf_utils import origin_poles
from evans.numerics import to_ss
from evans.sim import SimModel, simulate
from evans.sim.linearize import plant_seen_by

POLES = np.array([-0.7, -1.2 + 2j, -1.2 - 2j, -9.0])
ZEROS = np.array([-3.0])


def model(pace=1.0, gain=1.0):
    """The model with its roots at ``pace`` times the usual place."""
    return ctl.tf(gain * 40 * pace**3 * np.poly(ZEROS * pace),
                  np.poly(POLES * pace).real)


@pytest.mark.parametrize("pace", [1e-7, 1e-3, 1e3, 1e7])
def test_another_unit_of_time(pace):
    usual, other = (timeresp.compute_step_metrics(timeresp.step_response(g))
                    for g in (model(), model(pace)))
    assert other.y_inf == pytest.approx(usual.y_inf)
    assert other.Mp_pct == pytest.approx(usual.Mp_pct, abs=0.05)
    assert other.ts_2pct * pace == pytest.approx(usual.ts_2pct, rel=5e-3)
    assert other.tr_1090 * pace == pytest.approx(usual.tr_1090, rel=5e-3)

    usual, other = (performance.analyse_performance(model(p, 0.05))
                    for p in (1.0, pace))
    assert (other.system_type, other.ess_step) == (0, pytest.approx(usual.ess_step))
    assert other.S_dc == pytest.approx(usual.S_dc)

    omega = freqresp.bode(model(pace)).omega
    assert omega[0] < 0.3 * pace and omega[-1] > 20 * pace

    result = pidtune.tune(model(pace), "PI")
    assert result.feasible and result.stable
    assert result.achieved_pm_deg == pytest.approx(60, abs=1)


@pytest.mark.parametrize("gain", [1e-15, 1e12])
def test_another_unit_of_the_output(gain):
    usual, other = (timeresp.compute_step_metrics(timeresp.step_response(g))
                    for g in (model(), model(gain=gain)))
    assert other.y_inf / gain == pytest.approx(usual.y_inf)
    for name in ("Mp_pct", "tr_1090", "ts_2pct", "ts_5pct"):
        assert getattr(other, name) == pytest.approx(getattr(usual, name), rel=1e-6)


@pytest.mark.parametrize("kind", ["impulse", "ramp"])
def test_impulse_and_ramp_in_microseconds(kind):
    respond = getattr(timeresp, f"{kind}_response")
    t = np.linspace(0, 5, 400)
    usual = respond(model(), t=t).y
    other = respond(model(1e6), t=t / 1e6).y
    np.testing.assert_allclose(
        other * {"impulse": 1e-6, "ramp": 1e6}[kind], usual,
        atol=1e-6 * np.abs(usual).max())


def test_a_slow_pole_is_not_an_integrator():
    assert origin_poles(ctl.tf([1], [1, 1e-8])) == 0
    assert origin_poles(ctl.tf([1], [1, 3, 0, 0])) == 2
    split = minphase.minimum_phase_split(ctl.tf([1, -2e-6], [1, 3e-6, 2e-12]))
    assert not split.is_minimum_phase and split.rhp_zeros == [pytest.approx(2e-6)]


def test_small_numerators_keep_every_term():
    small = ctl.tf([4e-15, 5e-15], [1, 3, 2])
    assert to_ss(small)(1j) == pytest.approx(small(1j))
    it = Interpreter()
    out = list(it.run_matlab(
        "[a, b, c, d] = ssdata(ss(tf([4e-15 5e-15], [1 3 2]))); q = c * 1e15;"))
    assert all(r.ok for r in out), out[-1].error
    np.testing.assert_allclose(np.ravel(it.variables()["q"]), [4, 5])


def loop(num, den):
    m = SimModel("m")
    m.add("Step", "r", step_time=0.0)
    m.add("Sum", "e")
    m.add("PID", "c")
    m.add("TransferFcn", "g", num=num, den=den)
    m.add("Outport", "y")
    for wire in (("r", "e.in1"), ("g", "e.in2"), ("e", "c"), ("c", "g"), ("g", "y")):
        m.connect(*wire)
    return m


def test_the_tuner_sees_a_fast_plant_whole():
    seen = plant_seen_by(loop("1e10", "1, 2e5, 1e10"), "c").tf
    assert len(seen.den[0][0]) == 3
    assert seen(1e5j) == pytest.approx(1e10 / (2e5 * 1e5j), rel=1e-6)


def test_a_transfer_function_block_with_a_tiny_gain():
    m = SimModel("m")
    m.add("Step", "r", step_time=0.0)
    m.add("TransferFcn", "g", num="4e-15, 5e-15", den="1, 3, 2")
    m.add("Outport", "y")
    m.connect("r", "g")
    m.connect("g", "y")
    r = simulate(m, t_end=1.0, atol=1e-22)
    want = 2.5 - np.exp(-1.0) - 1.5 * np.exp(-2.0)
    assert r.signals[r.outputs[0]][-1, 0] * 1e15 == pytest.approx(want, rel=1e-3)
