"""
Answers that were wrong without a word, each against a value known another
way: the exact integral of a pulse, the pole of a tank, the partial fractions
of a loop.
"""

from __future__ import annotations

import control as ctl
import numpy as np
import pytest

from evans.console import Interpreter
from evans.sim import simulate
from evans.sim.linearize import LinearizationError, linearize, steady_state
from evans.sim.model import SimModel


@pytest.fixture
def console():
    it = Interpreter()

    def run(code: str):
        results = it.run_matlab(code)
        errors = [str(r.error) for r in results if not r.ok]
        said = "".join(str(r.output or "") for r in results)
        return errors, said, it.namespace.get("x")
    return run


# ── sampled models ──────────────────────────────────────────────

def test_lsim_of_a_sampled_model_wants_its_sample_time(console):
    console("G = c2d(tf(10,[1 2 10]), 0.1); x = 0;")
    errors, _, _ = console("x = lsim(G, ones(6,1), 0:0.2:1);")
    assert "sample time of the model, 0.1 s" in errors[0]
    errors, _, x = console("x = lsim(G, ones(11,1), 0:0.1:1) - step(G, 0:0.1:1);")
    assert not errors and np.abs(x).max() < 1e-12


@pytest.mark.parametrize("Ts", [None, 0.1, 1e-3, 1e-4])
@pytest.mark.parametrize("den,want", [
    ("[1 3 2]", [0, 2.5, 0, 0]), ("[1 3 2 0]", [1, np.inf, 2.5, 0]),
    ("[1 3 2 0 0]", [2, np.inf, np.inf, 2.5])])
def test_error_constants_at_any_sample_time(console, Ts, den, want):
    """Two integrators at 1 ms were type 0 with Kp near -1124."""
    G = f"ss(tf(5,{den}))"
    G = f"c2d({G}, {Ts})" if Ts else G
    _, _, x = console(f"e = errconst({G}); x = [e.Type e.Kp e.Kv e.Ka];")
    assert np.ravel(x) == pytest.approx(want, rel=1e-6)


def test_the_sign_of_an_infinite_gain_counts_the_denominator(console):
    """-1/(s(s - 1)) goes as +1/s; so does the position of a cart."""
    for model in ("tf(-1,[1 -1 0])", "ss(tf(-1,[1 -1 0]))"):
        assert console(f"x = dcgain({model});")[2] == np.inf
    console("P = ss([0 1 0 0;0 -0.18 2.67 0;0 0 0 1;0 -0.45 31.18 0],"
            "[0;1.82;0;4.55],[1 0 0 0;0 0 1 0],0); x = 0;")
    for model in ("P", "tf(P)"):
        gain = np.ravel(console(f"x = dcgain({model});")[2])
        assert gain[0] == np.inf and gain[1] == pytest.approx(0, abs=1e-9)


def test_c2d_says_when_a_transfer_function_cannot_hold_the_model(console):
    console("G = tf(1,1); for k = [1 .5 .2 .1 .05], G = G*tf(1,[k 1]); end; x = 0;")
    _, said, _ = console("H = c2d(G, 2e-4);")
    assert "Warning: c2d" in said and "c2d(ss(G), Ts)" in said
    for code in ("H = c2d(G, 0.01);", "H = c2d(ss(G), 2e-4);",
                 "H = c2d(tf(4,[1 3 2 0]), 1e-3);", "H = c2d(tf(1,[1 1]), 1e-6);",
                 "H = c2d(tf([1 0 4],[1 2 5]), 0.01, 'tustin');"):
        errors, said, _ = console(code)
        assert not errors and "Warning" not in said, code


@pytest.mark.parametrize("model,Ts,method", [
    ("tf([1 0],[1 3 2])", 0.01, "zoh"), ("tf([1 0],[1 0.4 4])", 0.05, "zoh"),
    ("tf([1 0 0],[1 2 1])", 0.1, "zoh"), ("tf([2 0],[1 5 6])", 0.1, "tustin"),
    ("tf(1,[1 0 1])", 0.01, "zoh"), ("tf(1,[1 0 1])", 0.1, "zoh"),
    ("tf(1,[1 0 100])", 0.001, "zoh"), ("tf(4,[1 0 4 0])", 0.01, "zoh")])
def test_c2d_does_not_warn_about_a_right_answer(console, model, Ts, method):
    """A zero at s = 0 and a pole on the axis are not lost digits."""
    errors, said, _ = console(f"H = c2d({model}, {Ts}, '{method}');")
    assert not errors and "Warning" not in said


@pytest.mark.parametrize("ss", [False, True])
@pytest.mark.parametrize("Ts", [0.2, 0.05, 1e-3])
@pytest.mark.parametrize("num,den", [
    ([1], [1, 1]), ([4], [1, 3, 2, 0]), ([1], [1, 3, 3, 1]), ([4], [1, 0.8, 4]),
    ([24], [1, 10, 35, 50, 24])])
def test_a_filtered_pid_of_a_sampled_plant_is_stable(num, den, Ts, ss, capsys):
    from evans.console.api import pidtune
    from evans.numerics import to_ss

    G = ctl.tf(num, den)
    G = ctl.c2d(ctl.ss(G) if ss else G, Ts)
    C = pidtune(G, "PIDF")
    assert C.tuning.params.Tf >= Ts * (1 - 1e-12)
    loop = ctl.feedback(ctl.ss(G) * to_ss(C), 1)
    assert np.abs(ctl.poles(loop)).max() < 1
    assert "Warning" not in capsys.readouterr().out


@pytest.mark.parametrize("num,den,Ts", [
    ([4], [1, 3, 2, 0], 0.2), ([24], [1, 10, 35, 50, 24], 1e-3)])
def test_pidtune_does_not_hang_on_the_last_digit(num, den, Ts, capsys):
    """Another machine rounds c2d another way. The sign of an integrator's
    gain, and whether the loop is stable, turned with it."""
    from evans.console.api import pidtune
    from evans.numerics import to_ss

    G = ctl.c2d(ctl.tf(num, den), Ts)
    rng = np.random.default_rng(1)
    for _ in range(12):
        top, bottom = (c[0][0] * (1 + rng.integers(-1, 2, c[0][0].shape)
                                  * 1.1e-16) for c in (G.num, G.den))
        C = pidtune(ctl.tf(top, bottom, Ts), "PIDF")
        assert C.tuning.params.Kp > 0
        loop = ctl.feedback(ctl.ss(G) * to_ss(C), 1)
        assert np.abs(ctl.poles(loop)).max() < 1
    assert "Warning" not in capsys.readouterr().out


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("ss", [False, True])
@pytest.mark.parametrize("Ts", [0.05, 0.01, 1e-3])
@pytest.mark.parametrize("num,den", [
    ([5, 0], [1, 6, 5]), ([1.6, 0], [1, 10.06, 15.1885]),
    ([1, 0, 0], [1, 6, 11, 6]), ([1, 0], [1, 0.11, 0.001])])
def test_the_gain_of_a_sampled_washout_has_the_sign_of_the_plant(
        num, den, Ts, ss, sign):
    """Its gain at rest is 0 but for rounding, which gave the sign."""
    from evans.core.pidtune import _negative_gain

    if len(num) == 3 and not ss and Ts < 0.01:
        pytest.skip("the coefficients in z do not hold a double zero there")
    G = ctl.tf([sign * c for c in num], den)
    assert _negative_gain(ctl.c2d(ctl.ss(G) if ss else G, Ts)) is (sign < 0)


def test_a_filter_faster_than_the_samples_is_refused(console):
    errors, _, _ = console("C = pidtune(c2d(tf(1,[1 1]),0.1), 'PID', 1, 60, 0.02);")
    assert "the filter itself is unstable" in errors[0]


# ── code that reads the clock ───────────────────────────────────

def _integral(t_end: float, *blocks, **options):
    model = SimModel("pulses")
    model.add("Clock", "t")
    last = "t"
    for i, (kind, params) in enumerate((*blocks, ("Integrator", {}))):
        model.add(kind, f"b{i}", **params)
        model.connect(last, f"b{i}")
        last = f"b{i}"
    result = simulate(model, t_end=t_end, **options)
    return float(result.states[-1][0]), result


def _fcn(expr):
    return "Fcn", {"expr": expr}


def _function(test):
    return "MATLABFunction", {
        "code": f"function y = f(t)\nif {test}\n y = 1;\nelse\n y = 0;\nend\nend"}


@pytest.mark.parametrize("block,t_end,area", [
    (_fcn("10*(u>5)*(u<5.1)"), 20, 1),
    (_fcn("10*(u>5)*(u<5.0001)"), 20, 1e-3),
    (_function("t>5 && t<5.1"), 20, 0.1),
    (_function("mod(t,0.02) < 0.006"), 1, 0.3),
    (_function("mod(t,0.02) < 0.0005"), 1, 0.025),
    (_fcn("floor(u)"), 5, 10),
])
def test_no_pulse_of_a_code_block_is_missed(block, t_end, area):
    got, result = _integral(t_end, block)
    assert got == pytest.approx(area, rel=1e-5, abs=1e-6)
    assert not result.warnings


def test_a_jump_at_a_sample_time_or_the_end_keeps_its_place():
    """Both the solver's own times and the values at them stay what the code
    says, and a discrete block acts once at each of its samples."""
    model = SimModel("t")
    model.add("Clock", "t")
    model.add("Fcn", "saw", expr="floor(u)")
    model.add("Fcn", "late", expr="u>2")
    model.add("UnitDelay", "z", sample_time=0.5)
    model.add("Integrator", "i")
    for a, b in (("t", "saw"), ("t", "late"), ("saw", "z"), ("late", "i")):
        model.connect(a, b)
    asked = np.arange(0, 4.01, 0.5)
    result = simulate(model, t_end=4, output_times=asked)
    signals = {result.label(ref): np.ravel(v)
               for ref, v in result.signals.items()}
    for want in asked:
        at = np.flatnonzero(result.t == want)
        assert len(at), want
        value = {k.split(".")[0]: v[at[-1]] for k, v in signals.items()}
        assert value["saw"] == np.floor(want)
        assert value["late"] == (want > 2)
        assert value["z"] == (np.floor(want - 0.5) if want else 0)
    assert result.states[-1][0] == pytest.approx(2, abs=1e-6)


@pytest.mark.parametrize("then,rule", [
    (("Sign", {}), np.sign), (("Saturation", {"lower": 0.9, "upper": 2.0}),
                              lambda v: np.maximum(v, 0.9))])
def test_a_block_after_the_code_switches_on_time(then, rule):
    got, _ = _integral(5, _fcn("sin(20*u)"), then)
    fine = rule(np.sin(20 * np.linspace(0, 5, 2_000_001))).mean() * 5
    assert got == pytest.approx(fine, abs=2e-4)


def _mixed(code: str, t_end: float, **options):
    """Code that reads the time and a lag of 0.1 s with input 0.3."""
    model = SimModel("mixed")
    model.add("Clock", "t")
    model.add("Constant", "c", value=0.3)
    model.add("TransferFcn", "lag", num="1", den="0.1, 1")
    model.add("MATLABFunction", "f", code=code)
    model.add("Integrator", "i")
    for a, b in (("t", "f.t"), ("c", "lag"), ("lag", "f.d"), ("f", "i")):
        model.connect(a, b)
    return simulate(model, t_end=t_end, **options)


@pytest.mark.parametrize("body,options", [
    ("y = 1*(mod(t,0.02) < 0.02*d);", {}),
    ("T = 0.02;\ny = 1*(mod(t,T) < T*d);", {}),
    ("y = 1*(mod(t,1/50) < d/50);", {}),
    ("y = 1*(mod(50*t,1) < d);", {}),
    ("y = 1*(50*t-floor(50*t) < d);", {}),
    ("y = 1*(mod(t^1,0.02) < 0.02*d);", {"max_step": 1e-3})])
def test_a_pwm_whose_duty_is_a_signal_keeps_its_pulses(body, options):
    result = _mixed(f"function y = f(t, d)\n{body}\nend", 2, **options)
    # Each pulse but the first, which is empty, ends when t - k*0.02 = 0.02*d(t).
    from scipy.optimize import brentq
    want = sum(brentq(lambda s, a=0.02 * k: s - 0.006 * (
        1 - np.exp(-(a + s) / 0.1)), 0, 0.02) for k in range(1, 100))
    assert result.states[-1][-1] == pytest.approx(want, rel=1e-2)
    assert not result.warnings


def _duty(t):
    return 0.3 * (1 - np.exp(-t / 0.1))


@pytest.mark.parametrize("body,pulse", [
    ("y = 1*(sin(2*pi*50*t) > 1-d);",
     lambda t: np.sin(2 * np.pi * 50 * t) > 1 - _duty(t)),
    ("w = 2*pi*50;\ny = 1*(cos(w*t + 0.4) > 1-d);",
     lambda t: np.cos(2 * np.pi * 50 * t + 0.4) > 1 - _duty(t)),
    ("s = 50*t;\ny = 1*(s - floor(s) < d);", lambda t: (50 * t) % 1 < _duty(t)),
    ("y = 1*(abs(50*t - round(50*t)) < d/2);",
     lambda t: np.abs(50 * t - np.floor(50 * t + 0.5)) < _duty(t) / 2),
    ("y = 1*(mod(50*(t - 0.003), 1) < d);",
     lambda t: (50 * (t - 0.003)) % 1 < _duty(t))])
def test_other_ways_to_write_a_pwm(body, pulse):
    result = _mixed(f"function y = f(t, d)\n{body}\nend", 0.6)
    t = np.linspace(0, 0.6, 1_200_001)
    assert result.states[-1][-1] == pytest.approx(pulse(t).mean() * 0.6, rel=1e-2)
    assert not result.warnings


def test_a_period_that_cannot_be_read_is_said():
    for body in ("y = 1*(mod(t^2,0.05) < 0.05*d);", "y = 1*(mod(t+d,0.02) < 0.006);"):
        result = _mixed(f"function y = f(t, d)\n{body}\nend", 0.1)
        assert any("period of f" in w for w in result.warnings), body


@pytest.mark.parametrize("body", [
    "y = floor(d*10)*t;", "n = 3;\ny = (t > 1)*mod(n, 2) + d;",
    "y = d*sin(2*pi*t);"])
def test_code_without_a_hidden_period_gives_no_warning(body):
    assert not _mixed(f"function y = f(t, d)\n{body}\nend", 0.5).warnings


def test_a_step_as_long_as_a_period_is_said():
    body = "function y = f(t, d)\ny = 1*(mod(t,0.02) < 0.02*d);\nend"
    assert any("Step of 0.05 s" in w
               for w in _mixed(body, 0.5, max_step=0.05).warnings)
    assert not _mixed(body, 0.5, max_step=0.002).warnings


def test_a_fast_pwm_does_not_run_its_code_too_often(monkeypatch):
    """1000 pulses took 134000 runs of the code, 60 for each jump."""
    from evans.sim.blocks import user

    runs = [0]
    run = user._MatlabCode.run

    def counted(*args, **kwargs):
        runs[0] += 1
        return run(*args, **kwargs)

    monkeypatch.setattr(user._MatlabCode, "run", counted)
    got, _ = _integral(4, _fcn("mod(u,0.01) < 0.003"))
    assert got == pytest.approx(1.2, rel=1e-5)
    assert runs[0] < 35_000


@pytest.mark.parametrize("expr", [
    "u + rand()", "u + rand", "normrnd(u, 1)", "unifrnd(0, 1) + u", "exprnd(1) + u",
    "feval('rand') + u", "drawn(u)", "drawn2(u)", "held(u)", "counted(u)"])
def test_code_that_gives_another_answer_each_time_is_run_each_time(
        expr, tmp_path, monkeypatch):
    """``normrnd`` and the user's own function files kept their first answer."""
    from evans.sim.blocks.user import Fcn

    monkeypatch.chdir(tmp_path)
    (tmp_path / "drawn.m").write_text("function y = drawn(x)\ny = x + rand();\nend\n")
    (tmp_path / "drawn2.m").write_text("function y = drawn2(x)\ny = drawn(x);\nend\n")
    (tmp_path / "counted.m").write_text(
        "function y = counted(x)\npersistent n\nif isempty(n), n = 0; end\n"
        "n = n + 1;\ny = x + n;\nend\n")
    block = Fcn("f", expr=expr)
    block.bind({"held": lambda x: x + np.random.rand()})
    given = {float(block.output(0.0, None, None, [np.zeros(1)])[0][0]) for _ in range(5)}
    assert len(given) == 5


def test_a_percent_sign_in_a_text_does_not_hide_a_random_number():
    from evans.sim.blocks.user import MATLABFunction

    for line, again in (("x = '50%'; y = u + rand;", True), ("y = 2*u; % disp", False)):
        block = MATLABFunction("f", code=f"function y = f(u)\n{line}\nend")
        block.bind({})
        assert block._code.changes is again


@pytest.mark.parametrize("expr,again", [
    ("mod(u, 0.01) < k", False), ("k*sin(2*pi*u)", False), ("mine(u)", True), ("sin(u)", False)])
def test_only_code_known_to_repeat_its_answer_is_kept(expr, again, tmp_path, monkeypatch):
    from evans.sim.blocks.user import Fcn

    monkeypatch.chdir(tmp_path)
    (tmp_path / "mine.m").write_text("function y = mine(x)\ny = 2*x;\nend\n")
    block = Fcn("f", expr=expr)
    block.bind({"k": 0.003})
    assert block._code.changes is again


@pytest.mark.parametrize("code", [
    "mod(t,0.02) < 0.02*d", "mod(t,0.02) > 0.02*(1-d)", "50*t-floor(50*t) > 1-d",
    "abs(50*t-round(50*t)) < d/2", "sawtooth(2*pi*50*t) > 1-2*d"])
def test_pulses_of_a_hundredth_of_the_period_are_seen(code):
    """They ended or began at the period, or lay half way, and were stepped over."""
    result = _mixed(f"function y = f(t, d)\nd = d/30;\ny = 1*({code});\nend", 1)
    assert result.states[-1][-1] == pytest.approx(0.009, rel=0.05)


def test_code_with_a_period_leaves_the_other_blocks_alone():
    """Its own limit on the step replaced the one for a fast Sine."""
    model = SimModel("beside")
    model.add("Clock", "t")
    model.add("TransferFcn", "lag", num="1", den="0.1, 1")
    model.add("Constant", "c", value=1.0)
    model.add("MATLABFunction", "f", code="function y = f(t, d)\n"
              "y = 1*(mod(t,1) < 0.5)*d;\nend")
    model.add("Integrator", "i")
    model.add("Sine", "s", frequency=2 * np.pi * 20)
    model.add("Saturation", "half", lower=0.0, upper=1.0)
    model.add("Integrator", "j")
    for a, b in (("t", "f.t"), ("c", "lag"), ("lag", "f.d"), ("f", "i"),
                 ("s", "half"), ("half", "j")):
        model.connect(a, b)
    states = simulate(model, t_end=4).states[-1]
    assert np.abs(states - 4 / np.pi).min() < 5e-3


def test_a_pulse_in_code_that_also_reads_a_signal_is_seen():
    result = _mixed("function y = f(t, d)\n"
                    "y = 10*(t>3.33 && t<3.43) + 0*d;\nend", 20)
    assert result.states[-1][-1] == pytest.approx(1, abs=1e-5)


def test_pulses_too_fast_to_follow_are_said():
    _, result = _integral(20, _fcn("mod(u,0.0005) < 0.0001"))
    assert any("b0" in w and "Step" in w for w in result.warnings)


def test_a_run_can_be_stopped_while_its_code_is_searched():
    class Stop(Exception):
        pass

    def stop(_fraction):
        raise Stop

    with pytest.raises(Stop):
        _integral(20, _function("mod(t,0.002) < 0.001"), progress=stop)


# ── linearising ─────────────────────────────────────────────────

def _tank(area: float, level: float = 0.01) -> SimModel:
    """dh/dt = (1 - sqrt(h))/A: it settles at h = 1, with a pole at -0.5/A."""
    model = SimModel("tank")
    model.add("Constant", "q", value=1.0)
    model.add("Sum", "s", signs="+-")
    model.add("Gain", "g", gain=1 / area)
    model.add("Integrator", "h", x0=level)
    model.add("Fcn", "r", expr="sqrt(abs(u))")
    for a, b in (("q", "s.in1"), ("s", "g"), ("g", "h"), ("h", "r"),
                 ("r", "s.in2")):
        model.connect(a, b)
    return model


@pytest.mark.parametrize("area", [0.1, 10, 1000, 3000, 10000])
def test_a_slow_tank_is_linearised_where_it_settles(area):
    model = _tank(area)
    linear = linearize(model, "s.in1", "h", operating_point=steady_state(model))
    assert ctl.poles(linear.ss)[0].real * area == pytest.approx(-0.5, rel=1e-3)


@pytest.mark.parametrize("area,level", [(1e8, 0.01), (1e6, 4.0)])
def test_a_tank_too_slow_to_settle_is_refused(area, level):
    with pytest.raises(LinearizationError, match="not settled"):
        steady_state(_tank(area, level))


def _delayed(closed: bool) -> SimModel:
    model = SimModel("delayed")
    model.add("Constant", "r", value=1.0)
    model.add("Sum", "e", signs="+-")
    model.add("TransportDelay", "d", delay=0.5)
    model.add("TransferFcn", "G", num="1", den="1, 1")
    model.connect("r", "e.in1")
    model.connect("e", "d")
    model.connect("d", "G")
    if closed:
        model.connect("G", "e.in2")
    return model


@pytest.fixture
def tab():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication

    from evans.ui.sim.sim_tab import SimTab

    app = QApplication.instance() or QApplication([])
    made = SimTab()
    yield made
    made.deleteLater()
    app.processEvents()


@pytest.mark.parametrize("closed,pole", [(False, -1), (True, -2)])
def test_the_button_takes_a_delay_as_a_gain(tab, closed, pole):
    """It gave 0, and blamed a saturation."""
    got = []
    tab.linearised.connect(lambda tf, said: got.append((tf, said)))
    tab._canvas.set_model(_delayed(closed))
    tab.linearise()
    assert not tab._error_banner.has_error, tab._error_banner.message
    (tf, said), = got
    assert ctl.poles(tf).real == pytest.approx([pole], abs=1e-4)
    assert ctl.dcgain(tf) == pytest.approx(1 / -pole, abs=1e-4)
    assert "its delay is not in the result" in said


def test_the_button_says_when_the_model_does_not_settle(tab):
    model = SimModel("ramp")
    model.add("Constant", "r", value=1.0)
    model.add("Integrator", "i")
    model.connect("r", "i")
    said = []
    tab.linearised.connect(lambda _tf, text: said.append(text))
    tab._canvas.set_model(model)
    tab.linearise()
    assert "did not settle" in said[0]


def test_two_selected_blocks_keep_the_order_they_were_selected_in(tab):
    model = _delayed(closed=True)
    tab._canvas.set_model(model)
    items = tab._canvas._blocks
    for first, second in (("d", "G"), ("G", "d")) * 4:
        tab._canvas.scene().clearSelection()
        items[first].setSelected(True)
        items[second].setSelected(True)
        assert tab._linearisation_ports(model) \
            == (f"{first}.in", f"{second}.out")


def test_two_blocks_selected_at_once_follow_the_signal(tab):
    model = _delayed(closed=True)
    tab._canvas.set_model(model)
    for _ in range(4):
        tab._canvas.scene().clearSelection()
        tab._canvas.scene().blockSignals(True)
        for name in ("G", "d"):
            tab._canvas._blocks[name].setSelected(True)
        tab._canvas.scene().blockSignals(False)
        assert tab._linearisation_ports(model) == ("d.in", "G.out")
