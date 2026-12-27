"""Commands of a first control course: partial fractions, test signals,
singular values, and block diagrams wired by name."""

import numpy as np
import pytest

from evans.console.apps import set_app_sink
from evans.console.figures import recording_sink, set_figure_sink
from evans.console.interpreter import Interpreter

SETUP = """
near = @(a, b) isequal(size(a), size(b)) && all(abs(double(a(:)) - double(b(:))) < 1e-6);
A = [0 1; -2 -3]; B = [0; 1]; C = [1 0]; P = ss(A, B, C, 0); G = tf(1, [1 1]);
"""

CASES = """
# partial fractions: distinct, complex and repeated poles, and back
[r, p, k] = residue([3 1], [1 8 15]); near(r, [7; -4]) && near(p, [-5; -3]) && isempty(k)
[r, p, k] = residue([1 0 0 3 0], [1 0 4]); near(r, [1.5-4i; 1.5+4i]) && near(p, [2i; -2i]) && near(k, [1 0 -4])
[r, p] = residue(5e-4, [1 5e-4 0]); near(r, [-1; 1]) && near(p*1e4, [-5; 0])
[r, p] = residue(1, [1 3e-4 2e-8]); near(p*1e4, [-2; -1]) && near(r/1e4, [-1; 1])
[b, a] = residue([-1; 1], [-5e-4; 0], []); near(b, [0 5e-4]) && near(a, [1 5e-4 0])
[r, p] = residue(1, poly([-100 -100 -100])); near(p, [-100; -100; -100]) && near(r, [0; 0; 1])
[r, p] = residue([1 2], conv([1 2 5], [1 2 5])); near(p, [-1+2i; -1+2i; -1-2i; -1-2i]) && near(polyval([1 2], 1i)/(4+2i)^2, sum(r./(1i-p).^[1;2;1;2]))
[r, p] = residue([1 1i], [1 2i 3]); near(r, [0.5; 0.5]) && near(p, [-3i; 1i])
[b, a] = residue([1; 1; 1; 1], [-1500; -3000; -4500; -6000], []); a(1) == 1 && b(1) == 4 && near(roots(a)/1000, [-6; -4.5; -3; -1.5])
[b, a] = residue([1; 1], [-1e-8; -2e-8], []); near(a.*[1 1e8 1e16], [1 3 2]) && near(b.*[1 1e8], [2 3])
[b, a] = residue([1-1i; 1+1i], [-1e6+2e6i; -1e6-2e6i], []); isreal(a) && isreal(b) && near(a./[1 1e6 1e12], [1 2 5])
[r, p] = residue(1, poly([-1 -1.0005])); near(p, [-1.0005; -1]) && near(r/2000, [-1; 1])
[r, p, k] = residue([1 2 3], [1 6 11 6]); near(r, [3; -3; 1]) && near(p, [-3; -2; -1])
[r, p, k] = residue([1 2], [1 3 3 1]); near(r, [0; 1; 1]) && near(p, [-1; -1; -1])
[r, p, k] = residue([1 0], [1 4 5 2]); [b, a] = residue(r, p, k); near(a, [1 4 5 2]) && near(b(b ~= 0), 1)
[b, a] = residue([1; 2; 3], [-1; -1; -2], 4); near(polyval(b, 1)/polyval(a, 1), 4 + 1/2 + 2/4 + 3/3)
[r, p, k] = residue([2 4], 2); isempty(r) && isempty(p) && near(k, [1 2])
# signals
[u, t] = gensig('square', 2); isequal(size(u), [321 1]) && t(2) == 1/32 && isequal(u([1 32 33 64 65])', [0 0 1 1 0])
[u, t] = gensig("pulse", 1.5, 8, 0.02); isequal(size(t), [401 1]) && isequal(find(u)', 1:75:376)
[u, t] = gensig('sin', 4, 4, 1); near(u, [0; 1; 0; -1; 0])
t = (0:0.001:10)'; S = lsiminfo(1 - exp(-t), t, 1); near(S.SettlingTime, log(50)) && near(S.TransientTime, log(50)) && S.Min == 0
S = lsiminfo([0; 1; 0.5; 0.1], 0:3, 0); isnan(S.SettlingTime) && S.Peak == 1 && S.PeakTime == 1 && S.MaxTime == 1
S = lsiminfo([0 0; 1 2; 1 2], 0:2); isequal(size(S), [2 1]) && S(2).Max == 2
S = lsiminfo([0; 0.8; 1], 0:2, 1, 0, 'SettlingTimeThreshold', 0.2); near(S.SettlingTime, 1)
# models
[n, d] = ord2(3, 0.25); n == 1 && near(d, [1 1.5 9])
[a, b, c, d] = ord2(2, 0.5); near(tfdata(tf(ss(a, b, c, d)), 'v'), [0 0 1]) && near(a, [0 1; -4 -2])
H = filt([1 0.2], [1 -0.5 0.1], 0.1); [n, d] = tfdata(H, 'v'); near(n, [1 0.2 0]) && near(d, [1 -0.5 0.1]) && H.Ts == 0.1
H = filt(1, [1 0.3]); H.Ts == -1
[Kp, Ki, Kd, Tf, Ts] = piddata(pid(1, 2, 3, 0.1)); near([Kp Ki Kd Tf Ts], [1 2 3 0.1 0])
[Kp, Ki, Kd, Tf] = piddata(tf([3.1 1.2 2], [0.1 1 0])); near([Kp Ki Kd Tf], [1 2 3 0.1])
near(piddata(tf(4, 1)), 4)
[z, n] = tzero(A, B, [1 1], 0); near(z, -1) && n == 1
z = tzero(ss([-1 0; 0 -2], eye(2), [1 1; 2 1], eye(2))); near(prod(z), det([-1 0; 0 -2] - [1 1; 2 1]))
near(db2pow(10), 10) && near(pow2db([1 100]), [0 20]) && pow2db(0) == -Inf
near(dcgain(d2d(c2d(G, 0.1), 0.2) - c2d(G, 0.2)), 0) && near(pole(d2d(c2d(G, 0.1), 0.2)), exp(-0.2))
[k, p] = rlocfind(tf([1 2], [1 0 0]), -2); k == Inf && isequal(p, [-2; Inf])
[k, p] = rlocfind(tf(1, [1 2 0]), -1+2i); near(k, 5) && near(p, [-1+2i; -1-2i])
# singular values: a rotation times diag(3, 1)
near(sigma(ss([3 0; 0 1]*[0.6 0.8; -0.8 0.6]), 1), [3; 1])
[sv, w] = sigma(G, [1 10]); near(sv, [1/sqrt(2) 1/sqrt(101)]) && near(w, [1; 10])
near(sigma(G, 1, 1), sqrt(2)) && near(sigma(G, 1, 2), abs(1 + 1/(1+1i))) && near(sigma(G, 1, 3), abs(2 + 1i))
[sv, w] = sigma(ss(A, eye(2), eye(2), 0)); size(sv, 1) == 2 && size(sv, 2) == numel(w) && all(sv(1,:) >= sv(2,:))
# models beside each other
M = [G 2; 0 tf(1, [1 4])]; isequal(size(M), [2 2]) && near(dcgain(M), [1 2; 0 0.25])
M = [G; 2]; isequal(size(M), [2 1]) && near(dcgain(M), [1; 2]) && strcmp(class(M), 'tf')
M = [P G]; strcmp(class(M), 'ss') && near(dcgain(M), [0.5 1]) && near(sort(pole(M)), [-2; -1; -1])
M = append(P, 5, G); isequal(size(M), [3 3]) && near(dcgain(M), diag([0.5 5 1]))
# wiring
S = sumblk('v = u + d - n'); near(S.D, [1 1 -1]) && isequal(S.InputName, {'u'; 'd'; 'n'}) && isequal(S.OutputName, {'v'})
K = pid(2, 1); K.u = 'e'; K.y = 'u'; G.u = 'u'; G.y = 'y'; T = connect(G, K, sumblk('e = r - y'), 'r', {'y', 'u'}); near(freqresp(T, 2), freqresp([feedback(G*K, 1); feedback(K, G)], 2)) && isequal(T.OutputName, {'y'; 'u'})
T = connect(append(G, tf(5, [1 5])), [1 -2; 2 1], 1, 1); near(freqresp(T, 3), freqresp(feedback(G, tf(5, [1 5])), 3))
# one signal into two blocks, and into a sum twice
G.u = 'r'; G.y = 'a'; H = tf(1, [1 2]); H.u = 'r'; H.y = 'b'; T = connect(G, H, sumblk('y = a + b + b'), 'r', 'y'); near(freqresp(T, 2), freqresp(G + 2*H, 2))
G.u = 'u'; G.y = 'y'; M = [G; 2*G; G]; near(dcgain(M), [1; 2; 1]) && numel(M.OutputName) == 3 && strcmp(M.OutputName{1}, 'y')
G.u = 'u'; M = append(G, G); numel(M.InputName) == 2 && near(dcgain(M), eye(2))
near(dcgain([G []]), 1) && isequal(sigma(tf(1, [1 0]), [0 1]), [Inf 1]) && sigma(tf(1, [1 0]), 0, 1) == 0
K = place(A, B, [-3 -4]); L = place(A', C', [-5 -6])'; near(sort(pole(feedback(P, reg(P, K, L), 1))), [-6; -5; -4; -3])
near(dcgain(augstate(P)), [0.5; 0.5; 0])
# text
isequal(splitlines("a" + newline + "bc"), ["a"; "bc"]) && isequal(splitlines(sprintf('x\\r\\n\\ny')), {'x'; ''; 'y'}) && isequal(splitlines("one"), "one")
"""


@pytest.mark.parametrize("line", [c for c in CASES.strip().splitlines()
                                  if not c.startswith("#")])
def test_the_answer_follows_from_the_definition(line):
    it = Interpreter()
    results = list(it.run_matlab(SETUP + "\n" + line))
    assert all(r.ok for r in results), [r.error for r in results if not r.ok]
    assert np.all(it.variables()["ans"]), line


@pytest.mark.parametrize(("line", "words"), [
    ("residue([1 2], 0)", "denominator"),
    ("gensig('noise', 1)", "'sine', 'square' or 'pulse'"),
    ("piddata(tf(1, [1 1 1]))", "not a PID"),
    ("rlocfind(tf(1, [1 1]))", "Give the point"),
    ("sumblk('e r')", "not a sum"),
    ("connect(tf(1, [1 1]), 'r', 'y')", "needs names"),
    ("G = tf(1, [1 1], 'u', 'u', 'y', 'y'); connect(G, 'u', 'q')", "output called 'q'"),
    ("[tf(1, [1 1]) tf(1, [1 1], 0.1)]", "same sample time"),
    ("[tf(1, [1 1]); [1 2]]", "same number of inputs"),
    ("pow2db(-1)", "negative"),
    ("append(tf(1, [1 1]), [1 2; 3 4]*1i)", "must be real"),
    ("[tf(1, [1 1]) 1i]", "must be real"),
    ("G = ss(-1, [1 1], 1, 0); G.InputName = {'a', 'a'}", "every name must be different"),
])
def test_what_cannot_be_done_is_said_plainly(line, words):
    results = list(Interpreter().run_matlab(line))
    assert words in results[-1].error


def test_the_plots():
    sink = recording_sink()
    previous = set_figure_sink(sink)
    try:
        it = Interpreter()
        for line in ("G = tf(1, [1 1]); H = tf(5, [1 1 5]); bodemag(G, H)",
                     "sigma(ss(eye(2)*3), {1, 100})", "sigma(G, H)"):
            assert all(r.ok for r in it.run_matlab(line)), line
            spec = sink.last
            assert spec.extra["logx"] and "dB" in spec.ylabel
            if "bodemag" in line:
                assert [t.label for t in spec.traces] == ["G", "H"]
                peak = spec.traces[1].y.max()
                assert peak == pytest.approx(20*np.log10(5/np.sqrt(4.75)), abs=0.01)
            if "eye" in line:
                assert np.allclose(spec.traces[0].y, 20*np.log10(3))
    finally:
        set_figure_sink(previous)


@pytest.mark.parametrize(("call", "app"), [
    ("linearSystemAnalyzer(tf(1, [1 1]))", "ltiview"),
    ("controlSystemDesigner(tf(1, [1 1]))", "sisotool"),
    ("pidTuner(tf(1, [1 1]), 'pi')", "pidtuner")])
def test_the_newer_names_open_the_same_apps(call, app):
    asked = []
    previous = set_app_sink(asked.append)
    try:
        assert all(r.ok for r in Interpreter().run_matlab(call))
    finally:
        set_app_sink(previous)
    assert asked[-1].app == app
