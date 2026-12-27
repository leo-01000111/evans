"""
Rules a planted mistake once got past every test: each is checked against
the answer worked out by hand.
"""

import control as ctl
import numpy as np
import pytest

from evans.sim.blocks import by_category  # noqa: F401  (registers the blocks)
from evans.sim.model import SimModel
from evans.sim.solver import simulate


def through(block: str, params: dict, times, values, t_end: float, **run):
    """``(t, y)`` of one block fed the straight lines between the points."""
    model = SimModel("one block")
    model.add("FromWorkspace", "u", data=np.column_stack([times, values]))
    model.add(block, "b", **params)
    model.connect("u.out", "b.in")
    result = simulate(model, t_end=t_end, n_points=2001, **run)
    return result.t, np.ravel(result.signals["b.out"])


def at(t, y, when: float) -> float:
    return float(np.interp(when, t, y))


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("block, extra", [
    ("PID", {}), ("DiscretePID", {"sample_time": 0.01})])
def test_a_limited_pid_leaves_either_limit_at_once(block, extra, sign):
    """An error of 2 keeps u at the limit 1 for 5 s. The integrator must hold
    there, so when the error turns to -0.5 the output is -0.5 straight away
    and falls by Ki*0.5 a second."""
    t, y = through(block, dict(Kp=1.0, Ki=1.0, limit=True, upper=1.0,
                               lower=-1.0, **extra),
                   [0, 5, 5.001, 10], sign * np.array([2, 2, -0.5, -0.5]), 7.0)
    assert at(t, y, 4.0) == pytest.approx(sign * 1.0)
    assert at(t, y, 5.05) == pytest.approx(sign * -0.525, abs=0.02)
    assert at(t, y, 5.5) == pytest.approx(sign * -0.75, abs=0.02)
    assert at(t, y, 6.5) == pytest.approx(sign * -1.0)


def test_backlash_has_the_same_play_on_both_sides():
    """Width 1: the output trails by 0.5 and waits through the whole gap."""
    t, y = through("Backlash", dict(width=1.0),
                   [0, 2, 6, 10], [0, 2, -2, 2], 10.0)
    assert at(t, y, 2.0) == pytest.approx(1.5, abs=0.01)
    assert at(t, y, 2.9) == pytest.approx(1.5, abs=0.01)     # still in the gap
    assert at(t, y, 4.0) == pytest.approx(0.5, abs=0.01)     # u = 0
    assert at(t, y, 6.0) == pytest.approx(-1.5, abs=0.01)
    assert at(t, y, 6.9) == pytest.approx(-1.5, abs=0.01)
    assert at(t, y, 8.0) == pytest.approx(-0.5, abs=0.01)


@pytest.mark.parametrize("after, value", [
    ("Extrapolation", 7.0), ("Setting to zero", 0.0),
    ("Holding final value", 4.0)])
def test_data_that_ends_goes_on_as_chosen(after, value):
    """The last piece rises 3 per second, the one before it 1."""
    model = SimModel("data")
    model.add("FromWorkspace", "u", after=after,
              data=np.array([[0.0, 0.0], [1.0, 1.0], [2.0, 4.0]]))
    result = simulate(model, t_end=3.0, n_points=301)
    assert np.ravel(result.signals["u.out"])[-1] == pytest.approx(value)


def test_sampling_adds_half_a_sample_of_lag():
    """1/s crosses over at 1 rad/s, so 0.2 s costs 0.1 rad."""
    from evans.core.discrete import sample_rate_sweep

    sweep = sample_rate_sweep(ctl.tf([1], [1, 0]), [0.2, 0.4])
    assert sweep[0.2]["phase_lag_at_wc_deg"] == pytest.approx(
        np.degrees(0.1), rel=1e-3)
    assert sweep[0.4]["phase_lag_at_wc_deg"] == pytest.approx(
        np.degrees(0.2), rel=1e-3)
