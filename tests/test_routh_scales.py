"""The Routh table and the limiting gain, whatever the size of the numbers."""

import control as ctl
import numpy as np
import pytest
import sympy as sp

from evans.core.stability import marginal_gain, routh_from_closed_loop, routh_table

K = sp.Symbol("K")


@pytest.mark.parametrize("scale", [1e-9, 1e-4, 1.0, 1e6, 1e9])
@pytest.mark.parametrize("factor", [1e-14, 1.0, 1e9])
@pytest.mark.parametrize(("roots", "unstable", "axis"), [
    ([-1, -2, -7], 0, 0),
    ([-1, 2, -7, -0.1], 1, 0),
    ([0.3 + 2j, 0.3 - 2j, -4], 2, 0),
    ([3.2j, -3.2j, -0.47, -7.3, -0.046], 0, 2),
    ([0, -1, -30], 0, 1),
])
def test_the_count_does_not_depend_on_units(roots, unstable, axis, scale, factor):
    poly = np.poly(np.array(roots) * scale).real * factor
    result = routh_table(list(poly))
    assert (result.n_rhp_poles, result.n_jw_poles) == (unstable, axis)
    assert result.stable == (unstable == 0 and axis == 0)


def span(num, den):
    return routh_from_closed_loop(ctl.tf(num, den), K_sym=K).K_stable_range


def test_the_range_keeps_both_ends():
    assert span([1.0], np.poly([-1, -2, -3, -4, -5])) == "-120 < K < 466.163"
    # Stable, unstable, stable again as the gain grows.
    num, den = np.array([1.0, 0.5, 25.0]), np.poly([-1, -2, -3])
    assert span(num, den) == "-0.24 < K < 10 or K > 12"
    for k, stable in ((9.0, True), (11.0, False), (13.0, True)):
        assert (np.roots(np.polyadd(den, k * num)).real.max() < 0) == stable


def test_a_negative_leading_coefficient():
    assert span([1.0], [-1.0, -1.0]) == "K < 1"


@pytest.mark.parametrize("scale", [1e-6, 1e6, 1e9])
def test_the_limiting_gain_in_any_unit(scale):
    poles = -np.array([1.0, 2.0, 3.0]) * scale
    gain, omega = marginal_gain(ctl.tf([1.0], np.poly(poles)))
    assert gain == pytest.approx(60 * scale**3)
    assert omega == pytest.approx(np.sqrt(11) * scale)
