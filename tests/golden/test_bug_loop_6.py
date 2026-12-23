"""
Bug loop, round 6: what the round-5 hunt found (tickets 501-522) and a few of
its gaps (651 on). Each test types MATLAB at the console and checks a value
worked out by hand or taken from MathWorks' documentation.
"""

from __future__ import annotations

import numpy as np
import pytest

from evans.console import Interpreter, set_figure_sink
from evans.console.figures import recording_sink


@pytest.fixture
def it():
    previous = set_figure_sink(recording_sink())
    yield Interpreter()
    set_figure_sink(previous)


def run(it, source: str, folder=None):
    results = it.run_script(source, "matlab",
                            folder=None if folder is None else str(folder))
    failed = [r for r in results if r.error]
    assert not failed, f"{failed[0].source!r} -> {failed[0].error}"
    return results


def error_of(it, source: str, folder=None) -> str:
    results = it.run_script(source, "matlab",
                            folder=None if folder is None else str(folder))
    failed = [r for r in results if r.error]
    assert failed, f"{source!r} ran without an error"
    return str(failed[0].error)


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


# ── 511: what reads a Transport Delay ───────────────────────────────

@pytest.mark.parametrize("solver", ["ode45", "ode23", "ode15s", "ode4"])
def test_511_integral_of_a_delayed_sine(it, solver):
    build(it, "a", [("Sine Wave", "s"), ("Transport Delay", "d", "DelayTime", "0.5"),
                    ("Integrator", "I"), ("Out1", "y")], "s/1>d/1 d/1>I/1 I/1>y/1")
    fixed = ",'FixedStep','0.001'" if solver == "ode4" else ""
    run(it, f"o = sim('a',3,'Solver','{solver}'{fixed}); y = o.yout(end);")
    assert val(it, "y") == pytest.approx(1 - np.cos(2.5), abs=1e-4)


@pytest.mark.parametrize("solver", ["ode45", "ode23", "ode15s"])
def test_511_delay_in_a_feedback_loop(it, solver):
    # y' = 1 - y(t - 0.5): y = t, then t - (t - 0.5)^2/2 up to t = 1.
    build(it, "a", [("Step", "s", "Time", "0"), ("Sum", "p", "Inputs", "+-"),
                    ("Integrator", "I"), ("Transport Delay", "d", "DelayTime", "0.5"),
                    ("Out1", "y")],
          "s/1>p/1 p/1>I/1 I/1>y/1 I/1>d/1 d/1>p/2")
    run(it, f"o = sim('a',1,'Solver','{solver}'); y = o.yout(end);")
    assert val(it, "y") == pytest.approx(0.875, abs=1e-4)


def test_511_delayed_first_order_loop_agrees_with_a_small_fixed_step(it):
    build(it, "a", [("Step", "s", "Time", "0"), ("Sum", "p", "Inputs", "+-"),
                    ("Gain", "g", "Gain", "2"),
                    ("Transport Delay", "d", "DelayTime", "0.5"),
                    ("Transfer Fcn", "G", "Numerator", "1", "Denominator", "[1 1]"),
                    ("Out1", "y")],
          "s/1>p/1 p/1>g/1 g/1>d/1 d/1>G/1 G/1>y/1 G/1>p/2")
    run(it, "o = sim('a',3); y = o.yout(end);\n"
            "o = sim('a',3,'Solver','ode4','FixedStep','0.001'); r = o.yout(end);")
    assert val(it, "y") == pytest.approx(0.6908, abs=1e-4)
    assert val(it, "y") == pytest.approx(val(it, "r"), abs=1e-4)


def test_511_a_delayed_step_jumps_on_time(it):
    # A step at 0.3 through two delays of 0.2: the integral is t - 0.7.
    build(it, "a", [("Step", "s", "Time", "0.3"),
                    ("Transport Delay", "d", "DelayTime", "0.2"),
                    ("Transport Delay", "e", "DelayTime", "0.2"),
                    ("Integrator", "I"), ("Out1", "y")],
          "s/1>d/1 d/1>e/1 e/1>I/1 I/1>y/1")
    run(it, "o = sim('a',2); y = o.yout(end);")
    assert val(it, "y") == pytest.approx(1.3, abs=1e-6)


# ── 512: two sample rates that meet ─────────────────────────────────

@pytest.mark.parametrize("zoh, unit", [
    (0.3, 0.2), (0.3, 0.1), (0.15, 0.05), (0.5, 1 / 3), (0.7, 0.1)])
def test_512_unit_delay_stays_one_sample_behind(it, zoh, unit):
    build(it, "d", [("Clock", "t"),
                    ("Zero-Order Hold", "z", "SampleTime", repr(zoh)),
                    ("Unit Delay", "u", "SampleTime", repr(unit)),
                    ("Out1", "a"), ("Out1", "b")],
          "t/1>z/1 t/1>u/1 z/1>a/1 u/1>b/1")
    run(it, "o = sim('d',3.0); t = o.tout; y = o.yout;")
    t = flat(it, "t")
    y = np.asarray(val(it, "y"))
    for k in range(1, int(3.0 / unit) - 1):
        at = np.argmin(np.abs(t - (k + 0.5) * unit))
        assert y[at, 1] == pytest.approx((k - 1) * unit), (k, t[at])


# ── 516: yout's columns ─────────────────────────────────────────────

def test_516_outports_number_in_the_order_added(it):
    build(it, "bl", [("Constant", "a", "Value", "1"), ("Constant", "b", "Value", "2"),
                     ("Constant", "c", "Value", "3"), ("Out1", "z"), ("Out1", "y"),
                     ("Out1", "q")], "a/1>z/1 b/1>y/1 c/1>q/1")
    run(it, "o = sim('bl',1); y = o.yout(end,:); p = get_param('bl/y','Port');")
    np.testing.assert_array_equal(flat(it, "y"), [1, 2, 3])
    assert val(it, "p") == "2"
    run(it, "set_param('bl/q','Port','1'); o = sim('bl',1); y = o.yout(end,:);")
    np.testing.assert_array_equal(flat(it, "y"), [3, 1, 2])


# ── 508: impulses in ilaplace ───────────────────────────────────────

@pytest.mark.parametrize("transform, answer", [
    ("1", "dirac(t)"), ("s", "dirac(1, t)"), ("s/(s+1)", "dirac(t) - exp(-t)"),
    ("(s^2+1)/(s^2+3*s+2)", "dirac(t) + 2*exp(-t) - 5*exp(-2*t)"),
    ("1 + exp(-s)/s", "dirac(t) + heaviside(t - 1)")])
def test_508_ilaplace_keeps_dirac(it, transform, answer):
    run(it, f"syms s t\nd = simplify(ilaplace({transform}) - ({answer}));\n"
            "same = isAlways(d == 0);")
    assert val(it, "same")


# ── 509: roots with no formula ──────────────────────────────────────

def test_509_solve_returns_every_root(it):
    run(it, "syms s\nx = double(solve(s^5-s-1==0, s));\n"
            "y = double(solve((s^5-s-1)*(s-2)==0, s));")
    for name, poly, count in (("x", [1, 0, 0, 0, -1, -1], 5),
                              ("y", np.convolve([1, 0, 0, 0, -1, -1], [1, -2]), 6)):
        found = np.ravel(val(it, name))
        assert len(found) == count
        assert np.abs(np.polyval(poly, found)).max() < 1e-9
        assert len(set(np.round(found, 6))) == count


def test_509_a_quintic_with_a_letter_says_so(it):
    assert "cannot solve" in error_of(it, "syms s a\nx = solve(s^5-a*s-1==0, s)")


def test_509_ilaplace_of_a_cubic_is_readable(it):
    run(it, "syms s t\nf = ilaplace(1/(s^3+2*s^2+3*s+1));\n"
            "c = char(f); v = double(subs(f, t, 1.5));")
    assert "gamma" not in val(it, "c")
    assert val(it, "v") == pytest.approx(0.3076, abs=1e-4)


# ── 504: kalman's noise inputs ──────────────────────────────────────

def test_504_only_the_last_inputs_are_noise(it):
    run(it, "A=[0 1;-2 -3]; B=[0;1]; C=[1 0];\n"
            "[kest,L,P] = kalman(ss(A,[B B],C,[0 0]), 1, 0.1);\n"
            "K = kest.B; D = kest.D;")
    from scipy.linalg import solve_continuous_are
    A, B, C = np.array([[0, 1], [-2, -3.0]]), np.array([[0], [1.0]]), np.array([[1, 0.0]])
    P = solve_continuous_are(A.T, C.T, B @ B.T, [[0.1]])
    L = P @ C.T / 0.1
    np.testing.assert_allclose(val(it, "L"), L, rtol=1e-9)
    np.testing.assert_allclose(val(it, "K"), np.hstack([B, L]), rtol=1e-9)
    assert np.asarray(val(it, "D")).shape == (3, 2)


def test_504_feedthrough_of_the_noise(it):
    # y = x + w + v with x' = -x + w: R = 0.1 + 1, N = 1.
    run(it, "[kest,L,P] = kalman(ss(-1,1,1,1), 1, 0.1);")
    from scipy.linalg import solve_continuous_are
    P = solve_continuous_are([[-1.0]], [[1.0]], [[1.0]], [[1.1]], s=[[1.0]])
    np.testing.assert_allclose(val(it, "P"), P)
    np.testing.assert_allclose(val(it, "L"), (P + 1) / 1.1)


# ── 514, 515: add_block's defaults ──────────────────────────────────

def test_514_an_unset_limit_is_no_limit(it):
    build(it, "b", [("Constant", "c", "Value", "-1"),
                    ("Integrator", "x", "x0", "10", "limit", "on", "lower", "0"),
                    ("Out1", "y")], "c/1>x/1 x/1>y/1")
    run(it, "o = sim('b',1); y = o.yout(end);")
    assert val(it, "y") == pytest.approx(9.0)


@pytest.mark.parametrize("block, param, value", [
    ("Sum", "signs", "++"), ("Add", "signs", "++"), ("Subtract", "signs", "+-"),
    ("Divide", "operation", "/"), ("Saturation", "upper", "0.5"),
    ("Saturation", "lower", "-0.5"), ("Dead Zone", "start", "-0.5"),
    ("Dead Zone", "end", "0.5"), ("PID Controller", "I", "1"),
    ("PID Controller", "upper", "inf"), ("Transport Delay", "delay", "1"),
    ("Integrator", "upper", "inf"), ("MinMax", "Function", "min"),
    ("MinMax", "Inputs", "1"), ("1-D Lookup Table", "ExtrapMethod", "Linear")])
def test_515_simulink_defaults(it, block, param, value):
    run(it, f"new_system('m'); add_block('{block}','m/b'); "
            f"v = get_param('m/b','{param}');")
    assert val(it, "v") == value


def test_515_a_file_without_the_parameter_keeps_the_old_default():
    from evans.sim.model import FORMAT, SimModel
    types = {"Sum": ("signs", "+-"), "Saturation": ("upper", 1.0),
             "TransportDelay": ("delay", 0.1), "MinMax": ("n_inputs", 2),
             "Lookup1D": ("extrapolation", "Clip"), "Integrator": ("upper", 1.0)}
    model = SimModel.from_dict({"format": FORMAT, "version": 1, "blocks": [
        {"id": name, "type": name, "params": {}} for name in types]})
    for name, (param, value) in types.items():
        assert model.block(name).params[param] == value
    saved = {b["id"]: b["params"] for b in model.to_dict()["blocks"]}
    assert "n_inputs" not in saved["MinMax"]
    assert "extrapolation" not in saved["Lookup1D"]


def test_515_minmax_of_one_vector(it):
    build(it, "m", [("Constant", "c", "Value", "[1 -5 3]"),
                    ("MinMax", "p", "Function", "max"), ("Out1", "y"),
                    ("MinMax", "q"), ("Out1", "z")],
          "c/1>p/1 p/1>y/1 c/1>q/1 q/1>z/1")
    run(it, "o = sim('m',1); y = o.yout(end,:);")
    np.testing.assert_array_equal(flat(it, "y"), [3, -5])


def test_515_minmax_of_three(it):
    build(it, "m", [("Clock", "t"), ("Constant", "a", "Value", "1"),
                    ("Constant", "b", "Value", "2"),
                    ("MinMax", "p", "Function", "max", "Inputs", "3"),
                    ("Integrator", "I"), ("Out1", "y")],
          "t/1>p/1 a/1>p/2 b/1>p/3 p/1>I/1 I/1>y/1")
    run(it, "o = sim('m',4); y = o.yout(end);")
    assert val(it, "y") == pytest.approx(2 * 2 + (16 - 4) / 2)


# ── 513: unknown choices ────────────────────────────────────────────

@pytest.mark.parametrize("block, param, value", [
    ("MinMax", "operation", "Maximum"), ("Product", "operation", "bogus"),
    ("Math Function", "function", "sqr"), ("Logical Operator", "operator", "nandx")])
def test_513_unknown_choice_is_refused(it, block, param, value):
    run(it, "new_system('g');")
    message = error_of(it, f"add_block('{block}','g/p','{param}','{value}')")
    assert "It can be '" in message
    run(it, f"add_block('{block}','g/p');")
    assert "It can be '" in error_of(it, f"set_param('g/p','{param}','{value}')")


@pytest.mark.parametrize("block, param, given, stored", [
    ("Product", "Inputs", "'*/'", "/"), ("Product", "Inputs", "'**'", "*"),
    ("Product", "Inputs", "2", "*"), ("MinMax", "Function", "'MAX'", "max"),
    ("Logical Operator", "Operator", "'nand'", "NAND"),
    ("Switch", "Criteria", "'u2 > Threshold'", ">")])
def test_513_simulink_names_are_accepted(it, block, param, given, stored):
    if param == "Criteria":
        param = "condition"
    run(it, f"new_system('g'); add_block('{block}','g/p','{param}',{given}); "
            f"v = get_param('g/p','{param}');")
    assert val(it, "v") == stored


def test_513_a_file_with_a_bad_choice_still_opens():
    from evans.sim.model import FORMAT, SimModel
    model = SimModel.from_dict({"format": FORMAT, "version": 1, "blocks": [
        {"id": "p", "type": "MinMax", "params": {"operation": "Maximum"}}]})
    assert model.block("p").params["operation"] == "Maximum"


# ── 518: beyond the lookup table ────────────────────────────────────

def test_518_lookup_extrapolates(it):
    build(it, "l", [("Clock", "t"),
                    ("1-D Lookup Table", "L", "x_table", "[0 1 2]", "y_table", "[0 10 0]"),
                    ("Out1", "y")], "t/1>L/1 L/1>y/1")
    run(it, "o = sim('l',3); y = o.yout(end);\n"
            "set_param('l/L','ExtrapMethod','Clip'); o = sim('l',3); c = o.yout(end);")
    assert val(it, "y") == pytest.approx(-10)
    assert val(it, "c") == pytest.approx(0)


def test_518_2d_lookup_extrapolates(it):
    build(it, "l", [("Constant", "a", "Value", "3"), ("Constant", "b", "Value", "-1"),
                    ("2-D Lookup Table", "L", "rows", "[0 1]", "cols", "[0 1]",
                     "table", "[0 1; 2 3]"), ("Out1", "y")],
          "a/1>L/1 b/1>L/2 L/1>y/1")
    run(it, "o = sim('l',1); y = o.yout(end);")
    assert val(it, "y") == pytest.approx(5)      # 2*3 + (-1)


# ── 522: dates from a file ──────────────────────────────────────────

def test_522_readtable_reads_dates_back(it, tmp_path):
    run(it, "T = table(datetime(2026,1,[1;2;3]), [1;2;3], 'VariableNames', {'d','v'});\n"
            "writetable(T,'t.csv'); U = readtable('t.csv');\n"
            "c = class(U.d); gap = days(U.d(3) - U.d(1));\n"
            "T = table(datetime(2026,1,1,10,30,[0;5]), 'VariableNames', {'d'});\n"
            "writetable(T,'u.csv'); U = readtable('u.csv');\n"
            "s = seconds(U.d(2) - U.d(1));", tmp_path)
    assert val(it, "c") == "datetime"
    assert val(it, "gap") == 2
    assert val(it, "s") == 5


def test_522_codes_stay_text(it, tmp_path):
    (tmp_path / "t.csv").write_text("code,n\n3-1,1\n4-2,2\n")
    run(it, "U = readtable('t.csv'); c = class(U.code);", tmp_path)
    assert val(it, "c") == "cell"


# ── 502: stepinfo's options and yfinal ──────────────────────────────

def test_502_stepinfo_options(it):
    run(it, "G = tf(10,[1 7 10 10]);\n"
            "a = stepinfo(G); b = stepinfo(G,'SettlingTimeThreshold',0.05);\n"
            "c = stepinfo(G,'RiseTimeLimits',[0 1]);\n"
            "[y,t] = step(G); d = stepinfo(y,t,2);\n"
            "sa = a.SettlingTime; bs = b.SettlingTime; ar = a.RiseTime; cr = c.RiseTime;\n"
            "ds = d.SteadyState; dt = d.SettlingTime;")
    assert val(it, "bs") < val(it, "sa") - 0.2
    assert val(it, "cr") > val(it, "ar") + 0.5
    assert val(it, "ds") == 2
    assert np.isnan(val(it, "dt"))


def test_502_yfinal_and_yinit(it):
    run(it, "t = 0:0.01:10; y = 1 + 2*(1 - exp(-t)); S = stepinfo(y, t, 3, 1);\n"
            "r = S.RiseTime; s = S.SettlingTime; o = S.Overshoot;")
    assert val(it, "r") == pytest.approx(np.log(9), abs=0.02)
    assert val(it, "s") == pytest.approx(np.log(50), abs=0.02)
    assert val(it, "o") == 0


# ── 517: a subsystem that passes its input through ──────────────────

@pytest.mark.parametrize("enable", [False, True])
def test_517_input_wired_to_output(it, enable):
    run(it, "new_system('s'); add_block('Constant','s/c','Value','3');\n"
            "add_block('Subsystem','s/sub'); add_block('In1','s/sub/In1');\n"
            "add_block('Out1','s/sub/Out1'); add_line('s/sub','In1/1','Out1/1');\n"
            "add_block('Out1','s/y'); add_line('s','c/1','sub/1'); add_line('s','sub/1','y/1');")
    if enable:
        run(it, "add_block('Enable','s/sub/en'); add_block('Constant','s/on','Value','1');\n"
                "add_line('s','on/1','sub/2');")
    run(it, "o = sim('s',1); v = o.yout(end);")
    assert val(it, "v") == 3


# ── 501: a variable named after the function on its right ───────────

def test_501_variable_named_like_its_function(it):
    run(it, "rank = rank(magic(3)); norm = norm([3 4]); length = length([1 2 3]);\n"
            "max = max(pole(tf(1,[1 1]))); abs = abs(-2);")
    for name, value in (("rank", 3), ("norm", 5), ("length", 3), ("max", -1),
                        ("abs", 2)):
        assert val(it, name) == value


def test_501_inside_a_function_the_workspace_variable_stays_out(it, tmp_path):
    (tmp_path / "f.m").write_text(
        "function r = f(x)\n length = length(x);\n r = length;\nend\n")
    run(it, "length = 7; r = f([1 2]);", tmp_path)
    assert val(it, "r") == 2


# ── 505: matched with an integrator ─────────────────────────────────

def test_505_c2d_matched_with_a_pole_at_the_origin(it):
    run(it, "H = c2d(tf(1,[1 1 0]),0.1,'matched'); [n,d] = tfdata(H,'v');")
    np.testing.assert_allclose(flat(it, "n")[-1], 0.1 * (1 - np.exp(-0.1)))
    np.testing.assert_allclose(flat(it, "d"), np.poly([1, np.exp(-0.1)]))


# ── 521, 506, 520: pidtune ──────────────────────────────────────────

@pytest.mark.parametrize("kind", ["P", "I", "PI", "PID"])
def test_521_pidtune_discrete(it, kind):
    run(it, f"G = c2d(tf(1,[1 3 3 1]),0.1); C = pidtune(G,'{kind}');\n"
            "[gm,pm,w1,wc] = margin(C*G); Ts = C.Ts;\n"
            "stable = isstable(feedback(C*G,1));")
    assert val(it, "Ts") == 0.1
    assert val(it, "stable")
    if kind in ("PI", "PID"):
        assert val(it, "pm") == pytest.approx(60, abs=0.1)


def test_506_negative_gain_plant(it):
    run(it, "G = tf(-1,[1 1]); C = pidtune(G,'PI'); v = dcgain(feedback(C*G,1));\n"
            "s = isstable(feedback(C*G,1)); [n,d] = tfdata(C,'v');")
    assert val(it, "s") and val(it, "v") == pytest.approx(1)
    assert np.all(flat(it, "n") < 0)


def test_506_an_impossible_target_is_a_clean_error(it):
    message = error_of(it, "C = pidtune(tf(1,[1 3 3 1]),'PI',1)")
    assert message.count("pidtune:") == 1 and "ValueError" not in message


def test_520_types_and_a_controller_as_type(it):
    run(it, "G = tf(1,[1 3 3 1]); C = pidtune(G,'I'); [n,d] = tfdata(C,'v');\n"
            "A = pidtune(G,pid(1,1)); B = pidtune(G,'PI'); [a,~] = tfdata(A,'v');\n"
            "[b,~] = tfdata(B,'v');")
    assert flat(it, "d")[-1] == 0 and np.count_nonzero(flat(it, "n")) == 1
    np.testing.assert_allclose(flat(it, "a"), flat(it, "b"))
    assert "not a controller type" in error_of(it, "C = pidtune(G,'PI2')")


# ── 507: sampled pid ────────────────────────────────────────────────

def test_507_discrete_pid(it):
    run(it, "C = pid(1,2,0.5,0,0.1); [n,d] = tfdata(C,'v'); Ts = C.Ts;\n"
            "D = pid(2,1,0,0,'Ts',0.1); [m,e] = tfdata(D,'v');")
    # 1 + 0.2/(z-1) + 5(z-1)
    np.testing.assert_allclose(flat(it, "n"), [5, -9, 4.2])
    np.testing.assert_allclose(flat(it, "d"), [0, 1, -1][-len(flat(it, "d")):])
    np.testing.assert_allclose(flat(it, "m"), [2, -1.9])
    assert val(it, "Ts") == 0.1
    assert "IFormula" in error_of(it, "pid(1,1,'IFormula','Trapezoidal')")


# ── 503: MATLAB's matrix forms ──────────────────────────────────────

def test_503_lqe_with_matrices_and_estim_says_no(it):
    run(it, "A=[0 1;-2 -3]; C=[1 0]; L = lqe(A,[0;1],C,1,0.1);")
    np.testing.assert_allclose(flat(it, "L"), [0.5332, 0.1421], atol=1e-4)
    message = error_of(it, "estim(ss(A,[0;1],C,0), [1;1], 1, 1)")
    assert "not supported" in message and "positional" not in message


# ── 510: ranges of times ────────────────────────────────────────────

def test_510_datetime_colon(it):
    run(it, "a = datetime(2026,1,1):days(1):datetime(2026,1,3);\n"
            "b = datetime(2026,1,31):calmonths(1):datetime(2026,3,31);\n"
            "c = datetime(2026,1,3):-1:datetime(2026,1,1);\n"
            "d = hours(1):hours(1):hours(3);\n"
            "na = numel(a); db = day(b); dc = day(c); hd = hours(d);")
    assert val(it, "na") == 3
    np.testing.assert_array_equal(flat(it, "db"), [31, 28, 31])
    np.testing.assert_array_equal(flat(it, "dc"), [3, 2, 1])
    np.testing.assert_array_equal(flat(it, "hd"), [1, 2, 3])


# ── 519: a function given by name ───────────────────────────────────

def test_519_solvers_take_a_function_name(it, tmp_path):
    (tmp_path / "res.m").write_text("function r = res(x)\n r = x - [1 2];\nend\n")
    (tmp_path / "obj.m").write_text(
        "function v = obj(x)\n v = sum((x - [1 2]).^2);\nend\n")
    run(it, "a = fsolve('sin',3); b = lsqnonlin('res',[0 0]);\n"
            "c = fminunc('obj',[0 0]); d = fminsearch('obj',[0 0]);\n"
            "e = fminbnd('cos',0,6); f = fmincon('obj',[0 0],[],[]);", tmp_path)
    assert val(it, "a") == pytest.approx(np.pi)
    assert val(it, "e") == pytest.approx(np.pi, abs=1e-3)
    for name in "bcdf":
        np.testing.assert_allclose(flat(it, name), [1, 2], atol=1e-3)


# ── 651-655: gaps the report noticed ────────────────────────────────

def test_651_linearize_by_block_paths(it):
    build(it, "mm", [("In1", "S"), ("Transfer Fcn", "G", "Numerator", "1",
                                    "Denominator", "[1 1]"), ("Out1", "I")],
          "S/1>G/1 G/1>I/1")
    run(it, "H = linearize('mm','mm/S','mm/I'); p = pole(H); k = dcgain(H);\n"
            "H2 = linearize('mm','S','I'); k2 = dcgain(H2);")
    assert val(it, "k") == pytest.approx(1) and val(it, "k2") == pytest.approx(1)
    np.testing.assert_allclose(np.ravel(val(it, "p")), [-1], atol=1e-6)


def test_652_initial_and_lsim_give_the_states(it):
    run(it, "G = ss([0 1;-2 -3],[0;1],[1 0],0); [y,t,x] = initial(G,[1;0]);\n"
            "[z,u,w] = lsim(G, ones(101,1), (0:0.1:10)');")
    x, y = np.asarray(val(it, "x")), flat(it, "y")
    assert x.shape == (len(y), 2)
    np.testing.assert_allclose(x[:, 0], y)
    t = flat(it, "t")
    np.testing.assert_allclose(y, 2 * np.exp(-t) - np.exp(-2 * t), atol=1e-6)
    w = np.asarray(val(it, "w"))
    assert w.shape == (101, 2)
    np.testing.assert_allclose(w[:, 0], flat(it, "z"))
    assert "state-space" in error_of(it, "[y,t,x] = initial(tf(1,[1 1]), 1)")


def test_652_initial_of_two_outputs_is_two_columns(it):
    run(it, "G = ss(-eye(2), [0;0], eye(2), 0); y = initial(G,[1;2]);")
    np.testing.assert_allclose(np.asarray(val(it, "y"))[0], [1, 2])


def test_653_tfdata_gives_the_sample_time(it):
    run(it, "[n,d,Ts] = tfdata(tf(1,[1 1]),'v'); [a,b,c] = tfdata(tf(1,[1 1],0.2));\n"
            "[z,p,k,T] = zpkdata(tf(1,[1 1],0.5));")
    assert val(it, "Ts") == 0 and val(it, "c") == 0.2 and val(it, "T") == 0.5


def test_654_pid_has_its_gains(it):
    run(it, "C = pid(1,2); a = C.Kp; b = C.Ki; c = C.Kd;\n"
            "D = pidtune(tf(1,[1 3 3 1]),'PI'); d = D.Kp - D.tuning.params.Kp;")
    assert (val(it, "a"), val(it, "b"), val(it, "c"), val(it, "d")) == (1, 2, 0, 0)


def test_655_one_channel_of_a_mimo_model(it):
    run(it, "G = ss(diag([-1 -2]), eye(2), [1 0; 0 4], 0); H = G(2,2);\n"
            "k = dcgain(H); A = G(:,1); n = size(dcgain(A));")
    assert val(it, "k") == pytest.approx(2)
    np.testing.assert_array_equal(flat(it, "n"), [2, 1])
