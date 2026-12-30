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


def test_an_integrator_is_infinite_on_any_machine():
    """A singular to rounding gave −2.7e18 on a Mac and Inf on Windows."""
    import control as ctl

    from evans.console.api import dcgain

    rng = np.random.default_rng(5)
    for _ in range(300):
        T = rng.normal(size=(3, 3)) + 3 * np.eye(3)
        inv = np.linalg.inv(T)
        A = inv @ np.diag([0.0, -2.0, -5.0]) @ T
        B, C = inv @ np.array([[1.0], [1], [1]]), np.array([[1.0, 1, 1]]) @ T
        assert dcgain(ctl.ss(A, B, C, 0)) == np.inf
        assert dcgain(ctl.ss(A, B, -C, 0)) == -np.inf
        # It does not reach the output: 1/2 + 1/5 is left.
        hidden = np.array([[0.0, 1, 1]]) @ T
        assert dcgain(ctl.ss(A, B, hidden, 0)) == pytest.approx(0.7)
        both = dcgain(ctl.ss(A, np.hstack([B, -B]), np.vstack([C, hidden]),
                             np.zeros((2, 2))))
        np.testing.assert_allclose(both, [[np.inf, -np.inf], [0.7, -0.7]])
        sampled = ctl.c2d(ctl.ss(A, B, C, 0), 0.01)
        assert dcgain(sampled) == np.inf


@pytest.mark.parametrize("Ts", [None, 1e-2, 1e-3, 1e-4, 1e-5])
def test_any_number_of_integrators_at_any_rate(Ts):
    """Two of them sampled at 0.1 ms, through a transfer function, gave 0."""
    import control as ctl

    from evans.console.api import dcgain

    def model(gain, poles):
        G = ctl.ss(ctl.tf([gain], np.poly(poles)))
        return ctl.c2d(G, Ts) if Ts else G

    for lags in ((), (-1,), (-1, -2, -3), (-4, -9, -20)):
        for n in (1, 2, 3):
            for gain in (1, -30, 0.02):
                assert dcgain(model(gain, [0] * n + list(lags))) \
                    == np.copysign(np.inf, gain), (gain, n, lags)
    for a, b in (((1, (-1, 0)), (2, (-3, 0))), ((1, (0, 0)), (1, (-1, 0)))):
        both = dcgain(ctl.append(model(*a), model(*b)))
        assert both.tolist() == [[np.inf, 0], [0, np.inf]]


def test_the_gain_of_a_motor_with_position_and_speed(console):
    """More outputs than inputs stopped with an error from python-control."""
    assert console("x = dcgain(ss([0 1;0 -2],[0;1],eye(2),0));").real.tolist() \
        == [np.inf, 0.5]


def test_a_slow_state_beside_a_fast_one_is_no_integrator():
    import control as ctl

    from evans.console.api import dcgain

    G = ctl.ss(np.diag([-1e-8, -1e9]), [[1], [1]], [[1e-8, 0]], 0)
    assert dcgain(G) == pytest.approx(1)
    lags = ctl.ss(ctl.tf([24], np.poly([-1, -2, -3, -4])))
    for Ts in (1e-3, 1e-5):
        assert dcgain(ctl.c2d(lags, Ts)) == pytest.approx(1, rel=1e-6)


# ──────────────────────────────────────────────────────────────
#  A part of the time grid
# ──────────────────────────────────────────────────────────────

MODELS = {
    "lag": "G = tf(1,[1 1]);",
    "resonant": "G = tf([1 4],[1 0.4 4]);",
    "ss": "G = ss([0 1;-2 -3],[0;1],[1 0],0.5);",
    "very fast": "G = tf(1e14,[1 1e7 1e14]);",
    "sampled": "G = c2d(tf(4,[1 0.8 4]), 0.5);",
    "sampled ss": "G = c2d(ss([0 1;-2 -3],[0;1],[1 0],0), 0.5);",
}


@pytest.mark.parametrize("command", ["step", "impulse"])
@pytest.mark.parametrize("name", MODELS)
@pytest.mark.parametrize("part", ["5:end", "1:2:end", "3:3:end", "4"])
def test_a_part_of_the_times_gives_that_part_of_the_response(
        console, name, command, part):
    unit = "1e-7" if name == "very fast" else "1"
    full = console(f"{MODELS[name]} t = (0:0.5:8)*{unit}; "
                   f"x = {command}(G, t); x = x({part});")
    if part == "4":
        code = f"[~, x] = {command}(G, t(3:4)); x = {command}(G, t(3:4)); x = x(2);"
    else:
        code = f"x = {command}(G, t({part}));"
    np.testing.assert_allclose(console(code), full, rtol=1e-6,
                               atol=1e-9 * np.abs(full).max())


def test_a_late_window_has_the_known_values(console):
    t = np.arange(2, 4.1, 0.5)
    assert console("[x, t] = step(tf(1,[1 1]), 2:0.5:4);").real == \
        pytest.approx(1 - np.exp(-t))
    assert console("x = t;").real == pytest.approx(t)
    assert console("x = impulse(tf(1,[1 1]), 1:0.5:3);").real == \
        pytest.approx(np.exp(-np.arange(1, 3.1, 0.5)))
    # 0.7 is no multiple of the spacing, and before 0 nothing has happened.
    assert console("x = step(tf(1,[1 1]), 0.7:0.5:2);").real == \
        pytest.approx(1 - np.exp(-np.array([0.7, 1.2, 1.7])))
    assert console("x = step(tf(1,[1 1]), -1:0.5:1);").real == \
        pytest.approx([0, 0, 0, 1 - np.exp(-0.5), 1 - np.exp(-1)])
    assert console("x = initial(ss(-1,1,1,0), 3, 1:0.5:2);").real == \
        pytest.approx(3 * np.exp(-np.array([1, 1.5, 2])))


@pytest.mark.parametrize("command", ["step", "impulse"])
def test_several_channels_and_the_states_start_late_too(console, command):
    console("H = ss([0 1;-2 -3],[0 1;1 0],[1 0;0 1],[0 0;0 1]); "
            "S = ss([0 1;-2 -3],[0;1],[1 0],0); x = 0;")
    for of, rest in (("y", "y"), ("[y, t]", "y"), ("[y, t, q]", "q")):
        for model in ("H", "S"):
            full = console(f"{of} = {command}({model}, 0:0.5:6); "
                           f"x = {rest}(5:end, :, :);")
            late = console(f"{of} = {command}({model}, 2:0.5:6); x = {rest};")
            np.testing.assert_allclose(late, full, atol=1e-8)


# ──────────────────────────────────────────────────────────────
#  Sampled loops at any rate
# ──────────────────────────────────────────────────────────────

def _sampled_margins_known(poles, gain, Ts, dps=60):
    """``(gain margin, phase margin)`` of ``gain/∏(s + p)`` behind a hold,
    from its partial fractions in 60 digits."""
    import mpmath as mp

    with mp.workdps(dps):
        poles, T = [mp.mpf(p) for p in poles], mp.mpf(Ts)
        terms = []
        for i, p in enumerate(poles):
            rest = mp.fprod(q - p for j, q in enumerate(poles) if j != i)
            decay = mp.exp(-p * T)
            terms.append((mp.mpf(gain) / rest * (1 - decay) / p, decay))

        def L(w):
            z = mp.expj(w * T)
            return mp.fsum(r / (z - d) for r, d in terms)

        # The first crossings: |L| and the phase both fall from DC.
        grid = [mp.mpf(10) ** (mp.mpf(k) / 100) for k in range(-200, 400)]
        grid = [w for w in grid if w * T < mp.pi]
        gm = pm = None
        for a, b in zip(grid, grid[1:], strict=False):
            u, v = L(a), L(b)
            if pm is None and abs(u) > 1 >= abs(v):
                w = mp.findroot(lambda x: abs(L(x)) - 1, (a, b), solver="anderson")
                pm = mp.degrees(mp.arg(-L(w)))
            if gm is None and u.imag < 0 <= v.imag and v.real < 0:
                w = mp.findroot(lambda x: L(x).imag, (a, b), solver="anderson")
                gm = -1 / L(w).real
        return float(gm), float(pm)


@pytest.mark.parametrize("poles,gain", [
    ((1, 2, 3, 4), 96), ((1, 2, 5, 10, 20), 8000), ((1, 3, 7), 60)])
@pytest.mark.parametrize("Ts", [0.05, 1e-2, 1e-3, 2e-4, 5e-5])
def test_margins_of_a_sampled_state_space_loop(console, poles, gain, Ts):
    """At 0.2 ms both margins used to be Inf."""
    roots = " ".join(str(-p) for p in poles)
    got = console(f"G = c2d(ss(tf({gain}, poly([{roots}]))), {Ts}); "
                  f"[g, p, wg, wp] = margin(G); x = [g p wg wp];").real
    gm, pm = _sampled_margins_known(poles, gain, Ts)
    assert got[:2] == pytest.approx([gm, pm], rel=1e-3)
    # Where they are, the response says the same.
    mag = console(f"x = abs(squeeze(freqresp(G, [{got[2]!r} {got[3]!r}])));").real
    assert mag == pytest.approx([1 / got[0], 1], rel=1e-4)


def test_margins_of_a_sampled_loop_with_an_integrator_and_a_resonance(console):
    for plant, Ts in (("tf(4,[1 3 2 0])", 1e-4),
                      ("tf(400*6,[1 0.4 400 0])", 2e-4)):
        slow = console(f"[g, p] = margin(tf({plant[3:]}); x = [g p];").real
        fast = console(f"[g, p] = margin(c2d(ss({plant}), {Ts})); x = [g p];").real
        # A hold at that rate is a delay of Ts/2 and no more.
        assert fast == pytest.approx(slow, rel=0.02, abs=0.3)


@pytest.mark.parametrize("plant,Ts,pm,wc", [
    ("tf(4,[1 0])", 1e-4, 90 - 2e-4 * 180 / np.pi, 4),
    ("tf(0.5,[1 0])", 1e-3, 90 - 2.5e-4 * 180 / np.pi, 0.5),
    ("tf(1,[1 0 0])", 1e-4, -0.5e-4 * 180 / np.pi, 1),
    ("tf(0.05,[1 100 0])", 1e-3, 90, 5e-4),
    ("tf(1e-4,[1 0])", 1e-4, 90, 1e-4),
])
def test_an_integrator_may_cross_below_every_other_pole(
        console, plant, Ts, pm, wc):
    got = console(f"[g, p, wg, wp] = margin(c2d(ss({plant}), {Ts})); "
                  f"x = [p wp];").real
    assert got[0] == pytest.approx(pm, abs=2e-3)
    assert got[1] == pytest.approx(wc, rel=1e-3)


def test_random_sampled_loops_agree_with_their_response():
    """Every 0 dB crossing of a dense direct sweep is found, and no other."""
    import control as ctl

    from evans.core.margins import loop_margins

    rng = np.random.default_rng(11)
    for _ in range(150):
        n = int(rng.integers(0, 4))
        poles = -(10 ** rng.uniform(-1, 1.5, n))
        rest = [0.0] * int(rng.integers(0, 3))
        if not n + len(rest):
            continue
        poles = np.concatenate([poles, rest])
        gain = 10 ** rng.uniform(-3, 3)
        Ts = 10 ** rng.uniform(-5, -1.5)
        G = ctl.c2d(ctl.ss(ctl.tf([gain], np.poly(poles))), Ts)
        w = np.geomspace(1e-9, np.pi / Ts, 6000)[:-1]
        z = 2j * np.sin(w * Ts / 2) * np.exp(0.5j * w * Ts)
        one = np.eye(G.nstates)
        L = np.array([(G.C @ np.linalg.solve(s * one - (G.A - one), G.B)
                       + G.D)[0, 0] for s in z])
        at = np.flatnonzero(np.diff(np.sign(np.log(np.abs(L)))))
        found = sorted(where for _, where in loop_margins(G).phase)
        assert len(found) == len(at), (poles, gain, Ts)
        for i, where in zip(at, found, strict=True):
            assert w[i] * 0.999 <= where <= w[i + 1] * 1.001


def test_a_sampled_loop_has_the_same_margins_as_tf_and_ss(console):
    for plant in ("tf(5,[1 3 2])", "tf([1 2],[1 0.5 4])", "tf(1,[1 1 0])",
                  "tf(-2,[1 1])", "tf([1 1],[1 -1 3])"):
        console(f"H = c2d({plant}, 0.2); x = 0;")
        a, b = (console(f"[g, p, wg, wp] = margin({G}); x = [g p wg wp];")
                for G in ("H", "ss(H)"))
        np.testing.assert_allclose(b.real, a.real, rtol=1e-6, atol=1e-6,
                                   err_msg=plant)


# ──────────────────────────────────────────────────────────────
#  One verdict on the edge of stability
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("scale", [1, 10, 1000])
def test_every_verdict_on_a_loop_at_its_critical_gain(scale):
    """``K/(s(s + a)(s + b))`` with ``K = ab(a + b)``: rounding used to
    decide between stable and unstable, and not twice the same way."""
    import control as ctl

    from evans.console import api
    from evans.core.freqresp import bode
    from evans.core.performance import closed_loop_stable
    from evans.core.tf_utils import stability
    from evans.core.timeresp import step_response

    for a in range(1, 13):
        for b in range(a, 13):
            p, q = a * scale, b * scale
            for K, word in ((p * q * (p + q), "marginally stable"),
                            (0.99 * p * q * (p + q), "stable"),
                            (1.01 * p * q * (p + q), "unstable")):
                L = ctl.tf([float(K)], [1, p + q, p * q, 0])
                T = ctl.feedback(L, 1)
                settles = word == "stable"
                assert stability(T) == word, (p, q)
                assert bode(L).verdict == bode(L, closed_loop_tf=T).verdict == word
                assert bode(L).stable is settles
                assert closed_loop_stable(T) is settles
                assert api._settles(T) is settles
                assert ("no_final_value" not in step_response(
                    T, t=np.linspace(0, 1, 5)).metadata) is settles


def test_the_frequency_tab_says_marginally_stable():
    pytest.importorskip("PySide6")
    import control as ctl

    from evans.core.freqresp import bode
    from evans.ui.tabs.frequency_tab import FrequencyTab

    def text(L):
        return FrequencyTab._margin_text(bode(L))
    assert "Closed loop: marginally stable" in text(ctl.tf([12], [1, 4, 3, 0]))
    assert "Closed loop: stable" in text(ctl.tf([6], [1, 4, 3, 0]))
    assert "Closed loop: UNSTABLE" in text(ctl.tf([20], [1, 4, 3, 0]))


def test_a_sampled_closed_loop_is_judged_by_the_circle():
    """Its poles were asked to have a negative real part."""
    import control as ctl

    from evans.core.freqresp import bode

    assert bode(ctl.tf([0.1], [1, -0.9], 0.1)).verdict == "stable"
    assert bode(ctl.tf([3.0], [1, -0.9], 0.1)).verdict == "unstable"


def test_a_tuned_controller_closes_a_stable_loop(console):
    for plant in ("tf(4,[1 3 2 0])", "ss([0 1;-2 -3],[0;1],[1 0],0)",
                  "tf(1,[1 6 11 6])", "c2d(ss(tf(1,[1 6 11 6])), 0.01)"):
        for kind in ("P", "PI", "PID"):
            p = console(f"P = {plant}; C = pidtune(P, '{kind}'); "
                        f"x = pole(feedback(C*P, 1));")
            edge = np.abs(p) - 1 if "c2d" in plant else p.real
            assert np.all(edge < 0), (plant, kind)


@pytest.mark.parametrize("method", ["zoh", "foh", "tustin", "matched"])
@pytest.mark.parametrize("Ts", [0.5, 0.01, 1e-4])
def test_c2d_keeps_the_dc_gain(console, method, Ts):
    for plant in ("tf(6,[1 6 11 6])", "ss(tf(6,[1 6 11 6]))", "tf([2 5],[1 2 5])"):
        if method == "matched" and plant.startswith("ss"):
            continue                            # an error: it is for tf only
        # At 0.1 ms a transfer function's coefficients hold no more than this.
        got = console(f"x = dcgain(c2d({plant}, {Ts}, '{method}'));").real
        assert got == pytest.approx([1], rel=1e-4), plant
