"""
The same question asked two ways must get one answer.

A plant as ``tf`` or as ``ss``, a time grid or a part of it: typed in the
console, where models of different kinds meet. Seeded, so a failure repeats.
"""

from __future__ import annotations

import numpy as np
import pytest

from evans.console import Interpreter


@pytest.fixture(scope="module")
def console():
    it = Interpreter()

    def ask(code: str, name: str = "x") -> np.ndarray:
        for result in it.run_matlab(code):
            assert result.ok, (code, result.error)
        return np.asarray(it.namespace[name], dtype=complex).ravel()
    return ask


#: What is asked of a loop L. Complex answers are sorted, NaN equals NaN.
QUESTIONS = {
    "margin": "[g,p,wg,wp] = margin(L); x = [g p wg wp];",
    "dcgain": "x = dcgain(L);",
    "closed dcgain": "x = dcgain(feedback(L,1));",
    "errconst": "e = errconst(L); x = [e.Kp e.Kv e.Ka];",
    "stepinfo": "i = stepinfo(feedback(L,1)); "
                "x = [i.RiseTime i.SettlingTime i.Overshoot i.Peak];",
    "poles": "x = pole(feedback(L,1));",
    "zeros": "x = zero(L);",
    "bandwidth": "x = bandwidth(feedback(L,1));",
    "freqresp": "x = squeeze(freqresp(L, [0.1 1 10]));",
}

CONTROLLERS = ("1", "pid(20,10,5)", "pid(3,2)", "pid(4,0,1)", "pid(20,10,5,0.01)")


def plants():
    """Textbook plants: companion form, whole numbers, stable."""
    rng = np.random.default_rng(17)
    out = [([2, 3], 1), ([8, 1], 1)]
    for _ in range(6):
        a, b = rng.integers(1, 9, 2)
        out.append(([int(a), int(b)], int(rng.integers(1, 9))))
    for _ in range(4):
        r = rng.integers(1, 7, 3)
        out.append(([int(v) for v in np.poly(-r)[:0:-1]], int(rng.integers(1, 20))))
    return out


@pytest.mark.parametrize("controller", CONTROLLERS)
@pytest.mark.parametrize("low,gain", plants(), ids=str)
def test_a_loop_answers_the_same_as_ss_and_as_tf(console, low, gain, controller):
    n = len(low)
    rows = ["0 " * (i + 1) + "1 " + "0 " * (n - i - 2) for i in range(n - 1)]
    rows.append(" ".join(str(-v) for v in low))
    console(f"Ps = ss([{'; '.join(rows)}], [{'0; ' * (n - 1)}1], "
            f"[{gain} {'0 ' * (n - 1)}], 0); "
            f"Pt = tf({gain}, [1 {' '.join(str(v) for v in low[::-1])}]); x = 0;")
    for name, question in QUESTIONS.items():
        answers = [np.sort_complex(np.round(console(
            f"L = {loop}; {question}"), 9)) for loop in (
                f"{controller}*Pt", f"{controller}*Ps", f"Ps*{controller}")]
        for other in answers[1:]:
            assert other.shape == answers[0].shape, name
            np.testing.assert_allclose(other, answers[0], rtol=2e-3,
                                       atol=1e-6, err_msg=name)


def test_the_integral_survives_a_state_space_plant(console):
    """Known values, so that both ways cannot be wrong together."""
    console("L = pid(20,10,5)*ss([0 1;-2 -3],[0;1],[1 0],0); x = 0;")
    assert console("x = dcgain(feedback(L,1));")[0] == pytest.approx(1)
    assert console("[~,x] = margin(L);")[0].real == pytest.approx(82.36, abs=0.01)
    assert console("e = errconst(L); x = [e.Kp e.Kv];").tolist() == pytest.approx([np.inf, 5])


@pytest.mark.parametrize("p,kept", [
    ([4.4e-15, 5, 20, 10], [4.4e-15, 5, 20, 10]),       # round-off on top
    ([1, 1000, 1e-13], [1, 1000, 0]),                   # and at the bottom
    ([1, 3, 2], [1, 3, 2]),
])
def test_round_off_on_top_does_not_cost_the_constant_term(p, kept):
    from evans.core.tf_utils import strip_origin

    assert strip_origin(np.array(p, float)).tolist() == kept
