"""Symbolic calculus of abs, sign and heaviside, against numerical answers."""

import numpy as np
import pytest
from scipy.integrate import quad

from evans.console import Interpreter

CASES = {
    "x*abs(x-1)": lambda x: x * abs(x - 1),
    "x*heaviside(x-2)": lambda x: x * (x > 2),
    "abs(2*x-1)+x": lambda x: abs(2 * x - 1) + x,
    "3*heaviside(1-2*x)": lambda x: 3 * (x < 0.5),
    "exp(-x)*sign(x-1)": lambda x: np.exp(-x) * np.sign(x - 1),
    "abs(x)*abs(x-1)": lambda x: abs(x) * abs(x - 1),
}


def answer(source):
    it = Interpreter()
    results = list(it.run_matlab("syms x a b;" + source))
    assert all(r.ok for r in results), results[-1].error
    return it.variables()["q"]


@pytest.mark.parametrize("text", CASES)
def test_integrals_over_a_bend(text):
    for a, b in ((-3, 4), (4, -3), (1.2, 5)):
        want = quad(CASES[text], a, b, points=[0, 0.5, 1, 2], limit=300)[0]
        assert float(answer(f"q = double(int({text}, x, {a}, {b}));")) == \
            pytest.approx(want, abs=1e-7)
        assert float(answer(f"F = int({text}, x); q = double(subs(F, x, {b})"
                            f" - subs(F, x, {a}));")) == \
            pytest.approx(want, abs=1e-7)


@pytest.mark.parametrize("source, want", [
    ("diff(abs(x-1), x)", "sign(x - 1)"),
    ("diff(abs(x*a), x)", "a*sign(a*x)"),
    ("int(abs(x), x, a, b)", "-a*abs(a)/2 + b*abs(b)/2"),
    ("int(abs(x)*exp(-x^2), x, -inf, inf)", "1"),
    ("int(heaviside(x)*exp(-2*x), x, -inf, inf)", "1/2"),
])
def test_closed_forms(source, want):
    assert str(answer(f"q = char({source});")) == want
