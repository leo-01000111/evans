"""Matrices of transfer functions: state space, loops, zeros, inverses,
sampling, and the grids of Bode, Nyquist and Nichols plots. Every claim
compares the frequency response with the definition."""

import numpy as np
import pytest

from evans.console.figures import recording_sink, set_figure_sink
from evans.console.interpreter import Interpreter

SETUP = """
near = @(a, b) norm(a(:) - b(:)) < 1e-6 * (1 + norm(b(:)));
G = [tf(1, [1 1]) tf(2, [1 2]); tf(1, [1 3]) tf(1, [1 1])];
Z = [tf(1, [1 1]) tf(2, [1 2]); 0 tf(1, [1 1 1])];
s0 = 0.3 + 1i; F = evalfr(G, s0); I = eye(2);
"""


@pytest.mark.parametrize("claim", [
    "P = ss(G); near(evalfr(P, s0), F) && order(P) == 4",
    "P = ss(Z); near(evalfr(P, s0), evalfr(Z, s0)) && order(P) == 4",
    # (s+1)^-2 - 2/((s+2)(s+3)) is zero where s^2 - s - 4 is.
    "near(sort(zero(G)), sort(roots([1 -1 -4]))) && iscolumn(zero(G))",
    "T = feedback(G, I); near(evalfr(T, s0), (I + F)\\F) && strcmp(class(T), 'tf')",
    "T = feedback(G, I, 1); near(evalfr(T, s0), (I - F)\\F)",
    "T = feedback(G, ss(Z)); near(evalfr(T, s0), (I + F*evalfr(Z, s0))\\F)",
    "S = feedback(1, G(1, 1)); near(evalfr(S, s0), 1/(1 + F(1, 1)))",
    "P = G*ss(Z); near(evalfr(P, s0), F*evalfr(Z, s0))",
    "S = feedback(I, G); near(evalfr(S, s0), inv(I + F))",
    "K = tf({5 0; 0 5}, {[1 0] 1; 1 [1 0]}); near(dcgain(feedback(G*K, I)), I)",
    "near(evalfr(inv(G), s0), inv(F))",
    "D = c2d(G, 0.1); near(evalfr(D, 0.9i), evalfr(c2d(ss(G), 0.1), 0.9i)) && D.Ts == 0.1",
    "near(evalfr(d2c(c2d(G, 0.1)), s0), F)",
    "M = minreal(G*tf([1 2], [1 2])); near(evalfr(M, s0), F) && numel(M.den{1,1}) == 2",
    "near(norm(G), norm(ss(G))) && near(norm(tf({1 0; 0 1}, {[1 1] 1; 1 [1 2]})), "
    "sqrt(1/2 + 1/4))",
    "[y, t] = lsim(G, [ones(11, 1) zeros(11, 1)], 0:10); "
    "near(y(:, 2), step(G(2, 1), 0:10))",
    "s = tf('s'); H = [1e-6/((s+1)*(s+3)); 1e3/((s+1)*(s+2))]; near(dcgain(ss(H))./dcgain(H), [1; 1])"
    " && near(dcgain(feedback(H, [0 0.001]))*1e6, [1/3/1.5; 5e8/1.5]) && order(ss(H)) == 3",
    "H = [tf(1, [1 1]) 0; 0 tf(1e-8, [1 2])]; near(1e8*dcgain(ss(H)), [1e8 0; 0 0.5])",
    "H = [tf(1, [1 1]) tf(1e-9, [1 2]); tf(1e-9, [1 3]) tf(1, [1 4])]; "
    "near(dcgain(ss(H))./dcgain(H), ones(2))",
    "[z, k] = zero(tf([2 4], [1 1 1])); near(z, -2) && near(k, 2)"])
def test_a_transfer_matrix(claim):
    it = Interpreter()
    results = list(it.run_matlab(SETUP + claim))
    assert all(r.ok for r in results), [r.error for r in results if not r.ok]
    assert np.all(it.variables()["ans"])


@pytest.mark.parametrize(("source", "words"), [
    ("feedback(G, 1)", "feedback(G, eye(2))"),
    ("feedback(G, ones(3, 2))", "must be 2 by 2 here"),
    ("inv(tf({1 1; 1 1}, {[1 1] [1 1]; [1 1] [1 1]}))", "determinant"),
    ("ss(tf({[1 0 0] 1}, {[1 1] [1 1]}))", "more zeros than poles"),
    ("[z, k] = zero(G)", "one input and one output")])
def test_what_has_no_answer(source, words):
    assert words in list(Interpreter().run_matlab(SETUP + source))[-1].error


@pytest.mark.parametrize(("call", "kind"), [
    ("bode(G)", "bode"), ("nyquist(G)", "nyquist"), ("nichols(G)", "xy"),
    ("bodemag(G)", "xy"), ("bode(ss(G), 2*G)", "bode"), ("bode(Z, {0.1, 10})", "bode"),
    ("bode(ss(Z))", "bode"), ("nyquist(Z)", "nyquist")])
def test_the_frequency_grids(call, kind):
    sink = recording_sink()
    previous = set_figure_sink(sink)
    try:
        results = list(Interpreter().run_matlab(SETUP + call))
        assert all(r.ok for r in results), [r.error for r in results if not r.ok]
        panes = [p["spec"] for p in sink.last.extra["panes"]]
        assert [s.kind for s in panes] == [kind]*4
        assert panes[1].title == "u2 → y1"
        if call == "bode(G)":
            w, gain = panes[2].traces[0].x, panes[2].traces[0].y
            assert np.allclose(gain, -10*np.log10(w**2 + 9))
        if "Z" in call:                    # nothing goes from u1 to y2
            assert not panes[2].traces and panes[3].traces
    finally:
        set_figure_sink(previous)
