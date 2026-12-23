"""
Bug loop, round 8: what the round-7 hunt found (tickets 701-734) and 735.
"""

from __future__ import annotations

import json

import numpy as np
import pytest

from evans.console import Interpreter, set_figure_sink
from evans.console.figures import recording_sink
from evans.sim import SimModel


@pytest.fixture
def it(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)              # where save_system writes
    previous = set_figure_sink(recording_sink())
    yield Interpreter()
    set_figure_sink(previous)


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def run(it, source: str):
    results = it.run_script(source, "matlab")
    failed = [r for r in results if r.error]
    assert not failed, f"{failed[0].source!r} -> {failed[0].error}"
    return results


def error_of(it, source: str) -> str:
    results = it.run_script(source, "matlab")
    failed = [r for r in results if r.error]
    assert failed, f"{source!r} ran without an error"
    return str(failed[0].error)


def printed(results) -> str:
    return "\n".join(str(r.output) for r in results if r.output)


def val(it, name):
    return it.namespace[name]


def flat(it, name):
    return np.ravel(np.asarray(val(it, name), dtype=float))


def build(it, name: str, blocks: list, wires: str):
    """``blocks``: ``(library block, name, 'param', value, …)`` as MATLAB."""
    lines = [f"new_system('{name}');"]
    for block, label, *params in blocks:
        extra = "".join(f",'{p}'" for p in params)
        lines.append(f"add_block('{block}','{name}/{label}'{extra});")
    for wire in wires.split():
        src, dst = wire.split(">")
        lines.append(f"add_line('{name}','{src}','{dst}');")
    run(it, "\n".join(lines))


# ── 715: wires stay on port numbers ─────────────────────────────────

_CHAIN = [("Constant", "c", "Value", "2"), ("MATLAB Function", "f"),
          ("Out1", "y")]


def test_715_renamed_ports_keep_their_wires(it):
    build(it, "m", _CHAIN, "c/1>f/1 f/1>y/1")
    run(it, r"""set_param('m/f','code',sprintf('function out = fcn(x)\n out = 5*x;\nend'))
o = sim('m',1); v = o.yout(end);
save_system('m'); close_system('m'); load_system('m'); o = sim('m',1); w = o.yout(end);""")
    assert val(it, "v") == 10 and val(it, "w") == 10


def test_715_a_removed_port_drops_its_wire(it):
    build(it, "m", [("Constant", "a"), ("Constant", "b"), ("Sum", "s"),
                    ("Out1", "y")], "a/1>s/1 b/1>s/2 s/1>y/1")
    run(it, "set_param('m/s','Inputs','+'); f = save_system('m');")
    wires = [str(c) for c in SimModel.load(it.namespace["f"]).connections]
    assert wires == ["a.out → s.in1", "s.out → y.in"]


def test_715_a_saved_dangling_wire_opens_with_a_warning(tmp_path, it):
    build(it, "m", _CHAIN, "c/1>f/1 f/1>y/1")
    run(it, "f = save_system('m'); close_system('m');")
    data = SimModel.load(val(it, "f")).to_dict()
    for wire in data["connections"]:
        if wire["dst"] == "f.u":
            wire["dst"] = "f.old"
        if wire["src"] == "f.y":
            wire["src"] = "f.gone"
    data["connections"].append({"src": "c.out", "dst": "f.third"})
    path = tmp_path / "old.evx"
    assert str(tmp_path) in str(val(it, "f")), (val(it, "f"), tmp_path)
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = SimModel.load(path)
    assert sorted(str(c) for c in loaded.connections) == [
        "c.out → f.u", "f.y → y.in"]
    assert len(loaded.load_warnings) == 3
    assert "Warning" in printed(run(it, "load_system('old')"))


# ── 719, 720: parameters are checked together ───────────────────────

@pytest.mark.parametrize("block,params", [
    ("Saturation", "'LowerLimit','2','UpperLimit','3'"),
    ("State-Space", "'A',[0 1;-2 -3],'B',[0;1],'C',[1 0],'D',0"),
    ("Transfer Fcn", "'Numerator',[1 2 3],'Denominator',[1 2 3 4]"),
    ("Relay", "'OnSwitchValue','-2','OffSwitchValue','-3'"),
    ("1-D Lookup Table",
     "'BreakpointsData',[1 2 3 4],'TableData',[1 4 9 16]"),
])
def test_719_pairs_are_applied_together(it, block, params):
    run(it, f"new_system('g'); add_block('{block}','g/b',{params});")
    run(it, f"add_block('{block}','g/c'); set_param('g/c',{params});")


def test_720_a_refused_set_param_changes_nothing(it):
    run(it, "new_system('m'); add_block('State-Space','m/s','A',-1);")
    error_of(it, "set_param('m/s','A',[0 1;-2 -3])")
    run(it, "a = get_param('m/s','A'); save_system('m'); close_system('m');"
            " load_system('m');")
    assert val(it, "a") == "-1"


# ── 728: an imaginary part is never cut off ─────────────────────────

def _through(it, block: str, *params):
    build(it, "z", [("Step", "s", "Time", "0"), (block, "g", *params),
                    ("Out1", "y")], "s/1>g/1 g/1>y/1")


@pytest.mark.parametrize("poles", [
    "'[-1+2i -1-2i]'", "[-1+2i -1-2i]"])
def test_728_zero_pole_takes_complex_poles(it, poles):
    run(it, "new_system('z'); add_block('Step','z/s','Time','0');"
            "add_block('Zero-Pole','z/g','Zeros','[]','Gain','5');"
            f"set_param('z/g','Poles',{poles});"
            "add_block('Out1','z/y'); add_line('z','s/1','g/1');"
            "add_line('z','g/1','y/1'); o = sim('z',10); v = o.yout(end);"
            "save_system('z'); close_system('z'); load_system('z');"
            "T = linearize('z','z/g','z/y'); d = dcgain(T); p = sort(pole(T));")
    assert val(it, "v") == pytest.approx(1.0, abs=1e-3)
    assert val(it, "d") == pytest.approx(1.0)
    assert np.ravel(val(it, "p")) == pytest.approx([-1 - 2j, -1 + 2j])


@pytest.mark.parametrize("block,params", [
    ("Gain", ("Gain", "roots([1 0 4])")),
    ("Gain", ("Gain", "[1+2i 3]")),
    ("Transfer Fcn", ("Denominator", "[1 2i 5]")),
])
def test_728_other_blocks_refuse_a_complex_value(it, block, params):
    _through(it, block, *params)
    assert "complex" in error_of(it, "o = sim('z',1);")


# ── 718, 717: vectors in the properties panel ───────────────────────

@pytest.mark.parametrize("block,param,value,shown", [
    ("Constant", "value", "[1 2]", "1, 2"),
    ("Gain", "gain", "[3 4]", "3, 4"),
    ("TransferFcn", "num", "[1 0]", "1, 0"),
])
def test_717_718_apply_without_an_edit_changes_nothing(
        qapp, block, param, value, shown):
    from evans.sim.block import create
    from evans.ui.sim.params import ParamForm
    numbers = np.array([float(v) for v in value.strip("[]").split()])
    subject = create(block, "b", **{param: numbers})
    if block == "TransferFcn":
        subject.set_param("den", [1.0, 1.0])
    form = ParamForm(subject)
    assert form.commit() == {}
    # A list typed by hand is that vector, not an expression to evaluate.
    again = create(block, "c", **{param: shown,
                                  **({"den": "1, 1"}
                                     if block == "TransferFcn" else {})})
    assert not again.expressions


# ── 724: a pole on the boundary but for round-off is not stable ─────

@pytest.mark.parametrize("model", [
    "c2d(tf(10,[1 6 5 0]),0.1)",
    "c2d(ss(tf(10,[1 6 5 0])),0.1)",
    "c2d(tf(1,[1 3 4 12 0]),0.3)",
    "tf(1,[1 1 4 4])",                      # poles at ±2j
    "tf([1],[1 0])",
])
def test_724_marginal_is_not_stable(it, model):
    run(it, f"v = isstable({model});")
    assert not val(it, "v")


@pytest.mark.parametrize("model", [
    "tf(1,[1 1e-12])",                      # slow, and stable
    "tf(1,[1 -(1-1e-11)],1)",
    "tf(1e9,[1 2e4 1e8])",
    # Five poles beside z = 1. As a tf its coefficients are too coarse to say:
    # rounding alone moves such poles by 1e-3.
    "c2d(ss(tf(1,[1 5 10 10 5 1])),0.001)",
    "ss(diag([-1e-12 -1e6]),[1;1],[1 1],0)",
])
def test_724_slow_and_stiff_models_stay_stable(it, model):
    run(it, f"v = isstable({model});")
    assert val(it, "v")


# ── 725: tf of a state-space model is free of round-off ─────────────

@pytest.mark.parametrize("make", ["tf(S)", "zpk(S)", "minreal(tf(S))"])
def test_725_no_zero_from_round_off(it, make):
    run(it, f"S = ss([0 1;-2 -3],[0;1],[1 0],0); G = {make}; z = zero(G);"
            "[~,~,k] = zpkdata(S,'v'); [n,d] = tfdata(G,'v');")
    assert np.size(val(it, "z")) == 0
    assert val(it, "k") == pytest.approx(1.0)
    assert np.ravel(val(it, "n")).tolist() == pytest.approx([0, 0, 1])


@pytest.mark.parametrize("gain", [1e-9, 1e12])
def test_725_badly_scaled_gains_survive(it, gain):
    run(it, f"G = tf(ss(tf({gain},[1 3 2]))); d = dcgain(G); z = zero(G);")
    assert val(it, "d") == pytest.approx(gain / 2)
    assert np.size(val(it, "z")) == 0


# ── 716: the default MaxStep is a tenth of the interval ─────────────

@pytest.mark.parametrize("solver", ["ode45", "ode23"])
def test_716_a_pulse_is_not_stepped_over(it, solver):
    run(it, f"[t,y] = {solver}(@(t,y) -y + (t>5 && t<6), [0 20], 0);"
            "v = max(y); g = max(diff(t));")
    assert val(it, "v") == pytest.approx(1 - np.exp(-1), abs=0.03)
    assert val(it, "g") <= 2 + 1e-9


# ── 711, 712: z and s as variables ──────────────────────────────────

def test_711_tf_z_has_no_sample_time_of_its_own(it):
    run(it, "z = tf('z'); a = z.Ts; Gd = c2d(tf(1,[1 1]),0.1);"
            "C = (z-0.5)/(z-1); L = C*Gd; b = L.Ts;"
            "T = feedback(0.5/(z-1), Gd); c = T.Ts;"
            "[y,t] = step(1/(z-0.5)); n = t(2); bode(1/(z-0.5));")
    assert val(it, "a") == -1
    assert val(it, "b") == val(it, "c") == 0.1
    assert val(it, "n") == 1


@pytest.mark.parametrize("call,Ts", [
    ("zpk('z')", -1), ("zpk('s')", 0), ("zpk('z',0.2)", 0.2),
    ("tf('z',-1)", -1),
])
def test_712_the_variable(it, call, Ts):
    run(it, f"v = {call}; T = v.Ts; G = 1/(v+1); p = pole(G);")
    assert val(it, "T") == Ts
    assert np.ravel(val(it, "p")) == pytest.approx([-1])


# ── 733: indexed assignment keeps the array's class ─────────────────

@pytest.mark.parametrize("make,cls,out", [
    ("y=[1 2 3]; y(2)=int8(7); y(1)=2.6;", "double", [2.6, 7, 3]),
    ("y=true(1,3); y(2)=5; y(3)=0;", "logical", [1, 1, 0]),
    ("y=[1 2]; y(2)=single(3);", "double", [1, 3]),
    ("y=single([1 2]); y(2)=4;", "single", [1, 4]),
    ("y=int8([1 2]); y(2)=300;", "int8", [1, 127]),
    ("y=[]; y(2)=int8(7);", "int8", [0, 7]),
    ('y="x"; y(2)=5; y=double(y);', "double", [np.nan, 5]),
])
def test_733_assignment_keeps_the_class(it, make, cls, out):
    run(it, make + " c = class(y); v = double(y);")
    assert val(it, "c") == cls
    assert flat(it, "v") == pytest.approx(out, nan_ok=True)


# ── 730: complex data is refused, not cut to its real part ──────────

@pytest.mark.parametrize("source", [
    "A = ss([1i 0;0 -1],[1;1],[1 1],0);", "y = lsim(G,1i*(0:2),0:2);",
    "y = lsim(ss(G),[1 1 1],0:2,[1i;0]);", "y = initial(ss(G),[1i;0]);",
    "a = G*1i;", "a = 1i*G;", "a = G+1i;", "a = G-1i;", "a = G/1i;",
    "a = ss(G)*1i;", "a = feedback(G,1i);", "a = series(G,1i);",
    "a = parallel(1i,G);", "S = ss(G); S.A(1,1) = 1i;",
    "a = set(ss(G),'B',[1i;0]);", "a = pid(1i);",
])
def test_730_complex_is_refused(it, source):
    run(it, "G = tf([1 2],[1 2 3]);")
    message = error_of(it, source)
    assert "complex" in message or "real" in message


def test_730_a_zero_imaginary_part_is_fine(it):
    run(it, "G = tf([1 2],[1 2 3]); a = G*complex(2,0); v = dcgain(a);")
    assert val(it, "v") == pytest.approx(4 / 3)


# ── 705, 706: linearize ─────────────────────────────────────────────

def _path(it, block: str, *params):
    build(it, "g", [("In1", "u"), (block, "b", *params), ("Out1", "y")],
          "u/1>b/1 b/1>y/1")


def test_705_a_vector_output_is_refused(it):
    _path(it, "Gain", "Gain", "[2;3]")
    assert "vector" in error_of(it, "T = linearize('g','g/u','g/y');")


@pytest.mark.parametrize("block,params", [
    ("Transport Delay", ("DelayTime", "0.5")), ("Quantizer", ())])
def test_706_delay_and_quantizer_are_unit_gains(it, block, params):
    _path(it, block, *params)
    run(it, "T = linearize('g','g/u','g/y'); d = dcgain(T);")
    assert val(it, "d") == pytest.approx(1)


def test_706_inside_a_subsystem_too(it):
    build(it, "g", [("In1", "u"), ("Gain", "k"), ("Subsystem", "s"),
                    ("Gain", "h"), ("Out1", "y")], "")
    run(it, "add_block('In1','g/s/i'); add_block('Quantizer','g/s/q');"
            "add_block('Out1','g/s/o'); add_line('g/s','i/1','q/1');"
            "add_line('g/s','q/1','o/1'); add_line('g','u/1','k/1');"
            "add_line('g','k/1','s/1'); add_line('g','s/1','h/1');"
            "add_line('g','h/1','y/1');"
            "T = linearize('g','g/k','g/h'); d = dcgain(T);")
    assert val(it, "d") == pytest.approx(1)


# ── 708: the start time and the output times of sim ─────────────────

def test_708_start_and_output_times(it):
    build(it, "m", [("Clock", "c"), ("Out1", "y")], "c/1>y/1")
    assert "t = 0" in error_of(it, "o = sim('m',[2 5]);")
    run(it, "o = sim('m',[0 5]); a = o.tout(end);"
            "[t,x,y] = sim('m',0:0.5:2);"
            "o = sim('m',[0 0.3 1],'Solver','ode4','FixedStep',0.25);"
            "u = o.tout; v = o.yout;")
    assert val(it, "a") == 5
    for name in ("t", "y"):
        assert flat(it, name) == pytest.approx([0, 0.5, 1, 1.5, 2])
    for name in ("u", "v"):
        assert flat(it, name) == pytest.approx([0, 0.3, 1])


# ── 731: code after a local function in a live script ───────────────

_F = "function r = f(v)\n  r = v + 1;\nend"


@pytest.mark.parametrize("cells", [
    [_F, "a = f(1)"],
    [_F + "\na = f(1)"],
    ["b = f(0);", _F, "a = f(b)"],
])
def test_731_code_after_a_function_runs(it, cells):
    from evans.console.live.document import Cell, LiveDocument
    from evans.console.live.runner import LiveRunner
    document = LiveDocument([Cell("code", c) for c in cells])
    assert LiveRunner(it).run_all(document)
    assert val(it, "a") == 2


# ── 703: add_block('Random Number') has Simulink's defaults ─────────

def test_703_random_number(it):
    build(it, "r", [("Random Number", "b"), ("Out1", "y")], "b/1>y/1")
    run(it, "o = sim('r',200); v = var(o.yout); m = mean(o.yout);"
            "Ts = get_param('r/b','SampleTime');"
            "set_param('r/b','Mean',5,'Variance',4); o = sim('r',200);"
            "v2 = var(o.yout); m2 = mean(o.yout);")
    assert val(it, "Ts") == "0.1"
    assert val(it, "v") == pytest.approx(1, rel=0.15)
    assert val(it, "m") == pytest.approx(0, abs=0.1)
    assert val(it, "v2") == pytest.approx(4, rel=0.15)
    assert val(it, "m2") == pytest.approx(5, abs=0.2)


# ── 713, 714: pidtune picks a crossover that works ──────────────────

@pytest.mark.parametrize("plant,kind", [
    ("tf(1,[1 0 -1])", "PD"),
    ("tf(1,[0.1 1 0 0])", "PID"),
])
def test_713_714_a_stabilising_controller(it, plant, kind):
    out = printed(run(it, f"G = {plant}; C = pidtune(G,'{kind}');"
                          "p = pole(feedback(C*G,1));"))
    assert "Warning" not in out
    assert np.all(np.real(val(it, "p")) < -1e-6)


def test_713_a_pole_at_the_origin_is_not_stable():
    import control as ctl

    from evans.core.pidtune import tune
    result = tune(ctl.tf(1, [1, 0, -1]), "PD", wc=1.0)
    assert not result.stable and result.note


# ── 709, 710: routh ─────────────────────────────────────────────────

@pytest.mark.parametrize("poly,verdict", [
    ([1, 0, 0], "unstable"), ([1, 1, 0, 0], "unstable"),
    ([1, 0, 2, 0, 1], "unstable"), ([1, 0, 4], "marginally"),
    ([1, 1, 0], "marginally"), ([1, 0, 5, 0, 4], "marginally"),
    ([1, 2, 1], "stable"),
])
def test_709_repeated_axis_poles_are_unstable(poly, verdict):
    from evans.core.stability import routh_table
    result = routh_table(poly)
    assert result.K_stable_range.startswith(verdict)
    assert result.stable == (verdict == "stable")


def test_710_a_symbolic_coefficient(it):
    run(it, "syms K; r = routh([1 3 2 K]);")
    text = val(it, "r").K_stable_range
    assert "0 < K" in text.replace(" & ", " ") and "6" in text
    assert "one free symbol" in error_of(it, "syms a b; routh([1 a b])")


# ── 726: maths outside a block's domain is NaN or Inf, and said ─────

@pytest.mark.parametrize("op,u,want", [
    ("sqrt", "-4", np.nan), ("log", "0", -np.inf), ("log", "-1", np.nan),
    ("reciprocal", "0", np.inf),
])
def test_726_out_of_domain_is_not_clamped(it, op, u, want):
    build(it, "v", [("Constant", "c", "Value", u),
                    ("Math Function", "g", "Operator", op), ("Out1", "y")],
          "c/1>g/1 g/1>y/1")
    out = printed(run(it, "o = sim('v',1); v = o.yout(1);"))
    assert val(it, "v") == pytest.approx(want, nan_ok=True)
    assert "Inf or NaN" in out


def test_726_zero_over_zero(it):
    build(it, "v", [("Constant", "a", "Value", "0"),
                    ("Divide", "d"), ("Out1", "y")],
          "a/1>d/1 a/1>d/2 d/1>y/1")
    run(it, "o = sim('v',1); v = o.yout(1);")
    assert np.isnan(val(it, "v"))


@pytest.mark.parametrize("solver", ["ode45", "ode15s", "ode23t", "LSODA",
                                    "ode4"])
def test_726_a_nan_derivative_stops_the_run(it, solver):
    build(it, "v", [("Ramp", "r", "Slope", "-1"),
                    ("Math Function", "g", "Operator", "sqrt"),
                    ("Integrator", "i"), ("Out1", "y")],
          "r/1>g/1 g/1>i/1 i/1>y/1")
    assert "Inf or NaN" in error_of(
        it, f"o = sim('v',5,'Solver','{solver}');")


@pytest.mark.parametrize("solver", ["ode45", "ode15s", "ode4"])
def test_726_a_draining_tank_still_runs(it, solver):
    build(it, "t", [("Integrator", "h", "InitialCondition", "1"),
                    ("Math Function", "q", "Operator", "sqrt"),
                    ("Gain", "k", "Gain", "-1"), ("Out1", "y")],
          "h/1>q/1 q/1>k/1 k/1>h/1 h/1>y/1")
    run(it, f"o = sim('t',1.9,'Solver','{solver}'); v = o.yout(end);")
    assert val(it, "v") == pytest.approx((1 - 0.95) ** 2, abs=1e-3)


# ── 734: c2d of a PID is a PID ──────────────────────────────────────

@pytest.mark.parametrize("method", ["zoh", "tustin"])
def test_734_c2d_keeps_the_gains(it, method):
    run(it, f"C = c2d(pid(2,3),0.1,'{method}'); a = C.Kp; b = C.Ki;"
            "C.Kp = 5; G = dcgain(C - tf(3,1));"
            f"D = c2d(pid(5,3),0.1,'{method}'); [n,d] = tfdata(C,'v');"
            "[m,e] = tfdata(D,'v');")
    assert val(it, "a") == 2 and val(it, "b") == 3
    assert flat(it, "n") == pytest.approx(flat(it, "m"))


def test_734_zoh_gives_new_filter_gains(it):
    """MathWorks' pid page: Kd = 3 and Tf = 4 become 3.04 and 4.05."""
    run(it, "C = c2d(pid(1,2,3,4),0.1,'zoh'); Kd = C.Kd; Tf = C.Tf;"
            "D = pid(C.Kp, C.Ki, C.Kd, C.Tf, 0.1);"
            "[n,d] = tfdata(C,'v'); [m,e] = tfdata(D,'v');")
    assert val(it, "Kd") == pytest.approx(3.04, abs=0.005)
    assert val(it, "Tf") == pytest.approx(4.05, abs=0.005)
    assert flat(it, "n") == pytest.approx(flat(it, "m"))
    assert flat(it, "d") == pytest.approx(flat(it, "e"))


# ── 732: Analyse takes one input and one output ─────────────────────

@pytest.mark.parametrize("make", [
    "x = tf({1;5},{[1 1];[1 2]});",
    "x = ss(-eye(2),eye(2),eye(2),zeros(2));",
])
@pytest.mark.parametrize("command", ["sisotool(x)", "pidtuner(x)"])
def test_732_mimo_is_refused(it, make, command):
    run(it, make)
    assert "single-input, single-output" in error_of(it, command)
    from evans.core.architecture import check_continuous
    with pytest.raises(ValueError, match="single-input"):
        check_continuous(val(it, "x"))


# ── 735: the poles of a discrete estimator ──────────────────────────

def test_735_discrete_lqe_poles(it):
    run(it, "sys = ss([1.1 0.2;0 0.7],[0;1],[1 0],0,0.1);"
            "[M,P,e] = lqe(sys, eye(2), 1);")
    A = np.array([[1.1, 0.2], [0, 0.7]])
    C = np.array([[1.0, 0]])
    M = np.asarray(val(it, "M")).reshape(2, 1)
    want = np.sort_complex(np.linalg.eigvals(A - A @ M @ C))
    assert np.sort_complex(np.ravel(val(it, "e"))) == pytest.approx(want)
    assert np.all(np.abs(want) < 1)


# ── 701/702: Simulink's parameter names ─────────────────────────────

@pytest.mark.parametrize("kind,pairs,want", [
    ("Dead Zone", "'LowerValue','-1','UpperValue','2'",
     {"start": -1, "end": 2}),
    ("Backlash", "'BacklashWidth','3'", {"width": 3}),
    ("Compare To Constant", "'relop','>=','const','2'",
     {"operator": ">=", "constant": 2}),
    ("Repeating Sequence", "'rep_seq_t','[0 1]','rep_seq_y','[0 5]'",
     {"times": "[0 1]", "values": "[0 5]"}),
    ("Chirp Signal", "'f1','1','T','5','f2','2'",
     {"f1": 1, "T": 5, "f2": 2}),
    ("Sum", "'IconShape','round'", {}),
    ("XY Graph", "'xmin','-1'", {}),
    ("Constant", "'SampleTime','inf'", {}),
    ("Step", "'SampleTime','0'", {}),
    ("Sine Wave", "'SampleTime','0'", {}),
    ("Gain", "'SampleTime','-1'", {}),
])
def test_701_702_simulink_names(it, kind, pairs, want):
    run(it, f"new_system('m'); add_block('{kind}','m/b',{pairs});"
            f"set_param('m/b',{pairs});")
    for name, value in want.items():
        run(it, f"got = get_param('m/b','{name}');")
        got = val(it, "got")
        if isinstance(value, str):
            assert got.strip("[]") == value.strip("[]")
        else:
            assert float(got) == pytest.approx(value)


def test_702_get_param_in_hertz_and_a_sample_time(it):
    run(it, "new_system('m'); add_block('Chirp Signal','m/b','f1','0.1');"
            "f = get_param('m/b','f1'); add_block('Constant','m/c');")
    assert val(it, "f") == "0.1"
    assert "not sampled" in error_of(it, "set_param('m/c','SampleTime','0.2')")


# ── 704/727: port counts and widths ─────────────────────────────────

@pytest.mark.parametrize("outputs,first,second", [
    ("'[2 1]'", [1, 2], [3]), ("2", [1, 2], [3]), ("[1 2]", [1], [2, 3]),
])
def test_704_demux_widths(it, outputs, first, second):
    run(it, "new_system('m'); add_block('Constant','m/c','Value','[1 2 3]');"
            f"add_block('Demux','m/d','Outputs',{outputs});"
            "add_block('Out1','m/a'); add_block('Out1','m/b');"
            "add_line('m','c/1','d/1'); add_line('m','d/1','a/1');"
            "add_line('m','d/2','b/1'); o = sim('m',1);"
            "y = o.yout(end,:);")
    assert list(flat(it, "y")) == first + second


def test_704_mux_widths(it):
    run(it, "new_system('m'); add_block('Mux','m/x','Inputs','[1 2]');"
            "n = get_param('m/x','Inputs');")
    assert val(it, "n") == "2"


@pytest.mark.parametrize("kind,inputs,want", [
    ("Sum", "'3'", 9), ("Sum", "3", 9), ("Product", "'3'", 24),
    ("Product", "'**/'", 1.5), ("Product", "3", 24),
])
def test_727_three_inputs(it, kind, inputs, want):
    run(it, f"new_system('m'); add_block('{kind}','m/s','Inputs',{inputs});"
            "add_block('Out1','m/y');"
            "add_block('Constant','m/a','Value','2');"
            "add_block('Constant','m/b','Value','3');"
            "add_block('Constant','m/c','Value','4');"
            "add_line('m','a/1','s/1'); add_line('m','b/1','s/2');"
            "add_line('m','c/1','s/3'); add_line('m','s/1','y/1');"
            "o = sim('m',1); v = o.yout(end);")
    assert val(it, "v") == want


# ── 729: vector sample times and settings ───────────────────────────

@pytest.mark.parametrize("kind,name,value", [
    ("Zero-Order Hold", "SampleTime", "[0.5 0.25]"),
    ("Transport Delay", "DelayTime", "[0.2 0.5]"),
    ("Switch", "Threshold", "[1 2]"),
    ("Quantizer", "QuantizationInterval", "[1 2]"),
])
def test_729_one_number_is_asked_for(it, kind, name, value):
    run(it, f"new_system('m'); add_block('{kind}','m/b');"
            "add_block('Constant','m/c'); add_block('Out1','m/y');"
            "add_line('m','c/1','b/1'); add_line('m','b/1','y/1');")
    if kind == "Switch":
        run(it, "add_line('m','c/1','b/2'); add_line('m','c/1','b/3');")
    text = error_of(it, f"set_param('m/b','{name}','{value}'); sim('m',1);")
    assert "takes one" in text
    assert "truth value" not in text


# ── 707: not a rational function ────────────────────────────────────

@pytest.mark.parametrize("expr", ["exp(-0.5*s)/(s+1)", "sqrt(s)", "s^0.5"])
def test_707_plain_message(expr):
    from evans.core.tf_utils import from_expression
    with pytest.raises(ValueError, match="ratio of polynomials"):
        from_expression(expr)


# ── 721: an infinite limit is automatic ─────────────────────────────

def test_721_inf_limits(it, qapp, tmp_path):
    run(it, "f = figure; plot(1:3); ylim([0 inf]); xlim([-inf 2]);"
            "saveas(gcf,'a.png'); axis([0 inf -inf 3]); print('-dpng','b.png')")
    assert (tmp_path / "a.png").stat().st_size > 0
    assert (tmp_path / "b.png").stat().st_size > 0


def test_721_inf_limits_in_the_figure_window(qapp):
    import pyqtgraph as pg

    from evans.ui.console.figure_view import _resolved
    plot = pg.PlotWidget()
    plot.plot([1, 2, 3], [1, 2, 3])
    low, high = _resolved(plot.getViewBox(), 1, (0, np.inf))
    assert low == 0 and 3 <= high < 4


# ── 722: the workspace panel speaks MATLAB ──────────────────────────

@pytest.mark.parametrize("source,kind,text", [
    ("x = @(x) x.^2;", "function_handle", "@(x)x.^2"),
    ("x = int8(5);", "int8", "5"),
    ("x = 1+2i;", "complex double", "1 + 2i"),
    ("x = true;", "logical", "1"),
])
def test_722_values(it, qapp, source, kind, text):
    from evans.ui.console.workspace_widget import _summary, _type_name
    run(it, source)
    value = it.namespace["x"]
    shown = _summary(value)
    assert text in shown and "np." not in shown and "True" not in shown
    assert kind in _type_name(value) or "array" in _type_name(value)


# ── 723: a script that is not UTF-8 ─────────────────────────────────

@pytest.mark.parametrize("name", ["a.py", "a.csv"])
def test_723_latin1_file_opens(qapp, tmp_path, name):
    from evans.ui.console.script_editor import ScriptEditor
    path = tmp_path / name
    path.write_bytes("# caf\xe9\n".encode("latin-1"))
    editor = ScriptEditor()
    assert "caf\xe9" in editor.load_file(path).code.toPlainText()
