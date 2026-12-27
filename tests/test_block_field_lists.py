"""Lists typed into a block's field without their brackets."""

import numpy as np
import pytest

from evans.sim import SimModel, simulate
from evans.sim.workspace import is_plain, plain_evaluate


def final(poles, **options):
    m = SimModel("m")
    m.add("Constant", "s", value=1.0)
    m.add("ZeroPole", "b", poles=poles)
    m.add("Outport", "y")
    m.connect("s", "b")
    m.connect("b", "y")
    r = simulate(m, t_end=2.0, **options)
    return r.signals[r.outputs[0]][-1, 0]


@pytest.mark.parametrize("poles", [
    "-1+2i, -1-2i", "-1+2i -1-2i", "-1+2i; -1-2i", "[-1+2i, -1-2i]"])
def test_complex_poles(poles):
    # 1/(s^2 + 2s + 5): with a space alone the two were added up to -2.
    t = 2.0
    want = 0.2 * (1 - np.exp(-t) * (np.cos(2 * t) + 0.5 * np.sin(2 * t)))
    assert final(poles) == pytest.approx(want, abs=1e-5)
    assert final(poles, evaluate=plain_evaluate) == pytest.approx(want, abs=1e-5)


def test_names_and_arithmetic_in_a_list():
    want = final("-1, -6")
    assert final("-1, -2*3") == pytest.approx(want)
    assert final("a, 6*a", evaluate=lambda text: eval(
        text, {"a": -1.0})) == pytest.approx(want)


def test_one_expression_stays_one():
    assert final("1 -3") == final("1, -3")          # numbers alone are a list
    assert final("2*1 - 3") == pytest.approx(final("-1"))


def test_an_imaginary_number_is_plain():
    assert is_plain("-1+2i, 3j")
    assert not is_plain("i2 + 1") and not is_plain("2*istream")


def test_the_quantizer_rounds_halves_away_from_zero():
    for value, want in ((0.25, 0.5), (-0.25, -0.5), (0.75, 1.0), (0.2, 0.0)):
        m = SimModel("m")
        m.add("Constant", "s", value=value)
        m.add("Quantizer", "b", interval=0.5)
        m.add("Outport", "y")
        m.connect("s", "b")
        m.connect("b", "y")
        r = simulate(m, t_end=1.0)
        assert r.signals[r.outputs[0]][-1, 0] == want


def test_round_at_its_edges():
    from evans.numerics import round_half_away
    big = 2.0**52 + 1
    assert round_half_away([big, -big, 0.49999999999999994, 2.5, -2.5]).tolist() \
        == [big, -big, 0.0, 3.0, -3.0]
    odd = round_half_away([np.inf, -np.inf, np.nan])
    assert odd[0] == np.inf and odd[1] == -np.inf and np.isnan(odd[2])
