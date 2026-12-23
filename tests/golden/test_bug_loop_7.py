"""
Bug loop, round 7: what the round-6 hunt found (tickets 601-631) and 632.
Each test types MATLAB at the console and checks a value worked out by hand
or taken from MathWorks' documentation.
"""

from __future__ import annotations

import numpy as np
import pytest

from evans.console import Interpreter, set_figure_sink
from evans.console.figures import recording_sink
from evans.sim import SimModel, simulate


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


# ── 607, 609: a rebuilt model keeps its sample time ─────────────────

@pytest.mark.parametrize("source", [
    "m = minreal(tf(1,[1 -1],0.5));",
    "m = minreal(feedback(tf(1,[1 -1],0.5),1));",
    "m = minreal(ss(diag([.5 .2]),[1;0],[1 1],0,0.5));",
    "m = minreal(ss(.5,0,1,0,0.5));",
    "m = minreal(zpk([],0.5,1,0.5));",
    "m = canon(ss(tf(1,[1 -0.5],0.5)),'modal');",
    "m = canon(ss([0 1;-.5 .3],[0;1],[1 0],0,0.5),'companion');",
    "m = canon(ss([0 1;-.5 .3],[0;1],[1 0],0,0.5),'observable');",
    "m = balred(ss(diag([.5 .2]),[1;1],[1 1],0,0.5),1);",
])
def test_607_609_the_sample_time_is_kept(it, source):
    run(it, source + " Ts = m.Ts;")
    assert val(it, "Ts") == 0.5


def test_607_lqi_of_a_discrete_model_is_a_discrete_design(it):
    import scipy.linalg as la
    run(it, "K = lqi(ss(0.5,1,1,0,0.1), eye(2), 1);")
    # MATLAB's augmentation: xi[k+1] = xi[k] + Ts*(r[k] - y[k]).
    A = np.array([[0.5, 0.0], [-0.1, 1.0]])
    B = np.array([[1.0], [0.0]])
    P = la.solve_discrete_are(A, B, np.eye(2), np.eye(1))
    K = np.linalg.solve(np.eye(1) + B.T @ P @ B, B.T @ P @ A)
    assert flat(it, "K") == pytest.approx(K.ravel())


# ── 613: Analyse's loop is continuous ───────────────────────────────

def test_613_the_loop_refuses_a_discrete_block():
    import control as ctl

    from evans.core.architecture import CourseArchitecture
    arch = CourseArchitecture()
    with pytest.raises(ValueError, match="continuous-time"):
        arch.set_block("G", ctl.tf([0.1], [1, -0.9], 0.1))
    with pytest.raises(ValueError, match="d2c"):
        CourseArchitecture(G=ctl.tf([0.1], [1, -0.9], True))


@pytest.mark.parametrize("call", ["sisotool(Gd)", "pidtuner(Gd)",
                                  "sisotool(tf(1,[1 1]), Gd)"])
def test_613_design_commands_refuse_a_discrete_model(it, call):
    run(it, "Gd = c2d(tf(1,[1 1]),0.1);")
    assert "continuous-time" in error_of(it, call)


# ── 601: a Transport Delay shorter than the old stretch ─────────────

def test_601_a_short_delay_in_a_fast_loop(it):
    build(it, "a", [("Step", "s", "Time", "0"), ("Sum", "e", "Inputs", "+-"),
                    ("Gain", "k", "Gain", "1400"), ("Integrator", "I"),
                    ("Transport Delay", "d", "DelayTime", "0.001"),
                    ("Out1", "y")],
          "s/1>e/1 e/1>k/1 k/1>I/1 I/1>d/1 d/1>e/2 I/1>y/1")
    run(it, "o = sim('a',10); v = interp1(o.tout,o.yout,[0.01 0.02]); "
            "e = o.yout(end);")
    # Euler on the delay equation y' = 1400 (1 - y(t - 0.001)).
    h, lag = 1e-7, 10000
    y = np.zeros(200001)
    for k in range(200000):
        y[k + 1] = y[k] + h * 1400 * (1 - (y[k - lag] if k >= lag else 0.0))
    assert flat(it, "v") == pytest.approx([y[100000], y[200000]], abs=2e-2)
    assert val(it, "e") == pytest.approx(1.0, abs=1e-3)


def test_601_too_many_restarts_is_an_error_not_a_wrong_answer(it):
    build(it, "a", [("Step", "s"), ("Integrator", "I"),
                    ("Transport Delay", "d", "DelayTime", "1e-7"),
                    ("Out1", "y")], "s/1>I/1 I/1>d/1 d/1>y/1")
    assert "Transport Delay" in error_of(it, "o = sim('a',10);")


# ── 604: renumbering a port inside keeps the outer wires ────────────

def _two_port_subsystem(it):
    build(it, "a", [("Constant", "c1", "Value", "1"),
                    ("Constant", "c2", "Value", "2"), ("SubSystem", "sub"),
                    ("In1", "sub/u"), ("In1", "sub/v"), ("Out1", "sub/y"),
                    ("Out1", "sub/w"), ("Out1", "o1"), ("Out1", "o2")], "")
    run(it, """
add_line('a/sub','u/1','y/1'); add_line('a/sub','v/1','w/1');
add_line('a','c1/1','sub/1'); add_line('a','c2/1','sub/2');
add_line('a','sub/1','o1/1'); add_line('a','sub/2','o2/1');
""")


@pytest.mark.parametrize("edit, expected", [
    ("set_param('a/sub/v','Port','1');", [2, 1]),   # inputs swap their names
    ("set_param('a/sub/w','Port','1');", [2, 1]),   # outputs too
    ("set_param('a/sub/v','Port','1'); set_param('a/sub/w','Port','1');",
     [1, 2]),
])
def test_604_outer_wires_follow_their_port(it, edit, expected):
    _two_port_subsystem(it)
    run(it, edit + " o = sim('a',1); y = o.yout(end,:);")
    # c1 still feeds u and c2 feeds v; o1 and o2 stay on y and w.
    assert flat(it, "y") == pytest.approx([1, 2]), edit


def test_604_deleting_a_port_does_not_move_its_wire_to_another(it):
    _two_port_subsystem(it)
    run(it, "delete_block('a/sub/u'); delete_block('a/sub/y');")
    model = it._matlab.models["a"]
    feeds = {str(c.src) for c in model.connections
             if c.dst.block == "sub"}
    assert feeds == {"c2.out"}


# ── 614: root ports stay at the root ────────────────────────────────

@pytest.mark.parametrize("chosen", [["s", "g", "y"], ["g", "y"]])
def test_614_grouping_leaves_the_root_outport(chosen):
    from evans.sim.edit import group_into_subsystem
    m = SimModel("m")
    m.add("Constant", "s", value=3.0)
    m.add("Gain", "g", gain=2.0)
    m.add("Outport", "y")
    m.connect("s", "g")
    m.connect("g", "y")
    group_into_subsystem(m, chosen)
    assert m.block("y").type_name == "Outport"
    result = simulate(m, t_end=1.0)
    assert result.signals[result.outputs[0]][-1, 0] == pytest.approx(6.0)


# ── 620, 621: a vector signal keeps every channel ───────────────────

@pytest.mark.parametrize("block", [
    "Integrator", "PID Controller", "Derivative", "Rate Limiter", "Backlash",
    "Relay", "Unit Delay", "Zero-Order Hold", "Memory",
    "Discrete-Time Integrator", "Discrete Transfer Fcn", "Discrete Filter",
    "Discrete PID Controller", "Discrete FIR Filter", "Rate Transition",
    "Transport Delay",
])
def test_620_621_each_channel_as_if_alone(it, block):
    def last(value):
        build(it, "v", [("Ramp", "c"), ("Gain", "g", "Gain", value),
                        (block, "b"), ("Out1", "y")],
              "c/1>g/1 g/1>b/1 b/1>y/1")
        run(it, "o = sim('v',1); y = o.yout(end,:); close_system('v');")
        return flat(it, "y")

    both = last("[1;2]")
    assert both.size == 2
    assert both == pytest.approx([last("1")[0], last("2")[0]], abs=2e-3)


@pytest.mark.parametrize("block, param", [
    ("Integrator", "InitialCondition"), ("Unit Delay", "InitialCondition"),
    ("Memory", "InitialCondition"),
    ("Discrete-Time Integrator", "InitialCondition"),
])
def test_620_vector_initial_conditions(it, block, param, tmp_path):
    build(it, "v", [("Constant", "c", "Value", "0"),
                    (block, "b", param, "[3;4]"), ("Out1", "y")],
          "c/1>b/1 b/1>y/1")
    run(it, "o = sim('v',0.05); y = o.yout(1,:);")
    assert flat(it, "y") == pytest.approx([3, 4])
    run(it, "save_system('v'); close_system('v'); load_system('v'); "
            "o = sim('v',0.05); y = o.yout(1,:);", folder=tmp_path)
    assert flat(it, "y") == pytest.approx([3, 4])


def test_620_limited_vector_integrator_stops_each_channel(it):
    build(it, "v", [("Constant", "c", "Value", "[1;4]"),
                    ("Integrator", "i", "LimitOutput", "on",
                     "UpperSaturationLimit", "2",
                     "LowerSaturationLimit", "-2"), ("Out1", "y")],
          "c/1>i/1 i/1>y/1")
    run(it, "o = sim('v',1); y = o.yout(end,:);")
    assert flat(it, "y") == pytest.approx([1, 2])


def test_620_widths_that_do_not_match_are_refused(it):
    build(it, "v", [("Constant", "c", "Value", "[1;2]"),
                    ("Integrator", "i", "InitialCondition", "[1 2 3]"),
                    ("Out1", "y")], "c/1>i/1 i/1>y/1")
    assert "values" in error_of(it, "o = sim('v',1);")


@pytest.mark.parametrize("source", [
    ("Step", "c", "After", "[1 2]", "Time", "0"),
    ("Ramp", "c", "slope", "[1 2]"),
    ("Sine Wave", "c", "Amplitude", "[1 2]"),
    ("Pulse Generator", "c", "Amplitude", "[1 2]"),
])
def test_620_a_source_with_vector_parameters(it, source):
    build(it, "v", [source, ("Out1", "y")], "c/1>y/1")
    run(it, "o = sim('v',0.5); y = o.yout(end,:);")
    y = flat(it, "y")
    assert y.size == 2 and y[1] == pytest.approx(2 * y[0])


def test_620_a_block_cannot_drop_channels_silently(it):
    build(it, "v", [("Constant", "c", "Value", "0"),
                    ("Saturation", "s", "UpperLimit", "[1 2]"),
                    ("Out1", "y")], "c/1>s/1 s/1>y/1")
    run(it, "o = sim('v',1); y = o.yout(end,:);")
    assert flat(it, "y") == pytest.approx([0, 0])


# ── 629: the gain's sign for an unstable plant ──────────────────────

@pytest.mark.parametrize("plant", ["tf(1,[1 -1])", "tf(-1,[1 -1])"])
@pytest.mark.parametrize("kind", ["P", "PI"])
def test_629_pidtune_picks_the_stabilising_sign(it, plant, kind):
    run(it, f"G = {plant}; T = feedback(pidtune(G,'{kind}')*G, 1); "
            f"p = max(real(pole(T)));")
    assert val(it, "p") < 0


@pytest.mark.parametrize("call", ["pidtune(tf(1,[1 0 0]),'P')",
                                  "pidtune(tf(1,[1 1 0]),'I')"])
def test_629_pidtune_warns_when_the_loop_is_not_stable(it, call):
    assert "not stable" in printed(run(it, f"C = {call};"))


# ── 611: an unpaired complex root ───────────────────────────────────

def test_611_unpaired_complex_pole_is_refused(it):
    from evans.core.tf_utils import from_zpk
    with pytest.raises(ValueError, match="conjugate"):
        from_zpk([], [1 + 2j], 3)
    with pytest.raises(ValueError, match="conjugate"):
        from_zpk([1j], [], 1)
    assert from_zpk([], [-1 + 2j, -1 - 2j], 3).den[0][0] == pytest.approx(
        [1, 2, 5])
    assert "conjugate" in error_of(it, "z = zpk([],1+2i,3)")


# ── 610: string and char compare by content ─────────────────────────

def test_610_isequal_of_char_and_string(it):
    run(it, """a = isequal('abc',"abc"); b = isequal("abc",'abc','abc');
c = isequal("abc",'abd'); d = isequal(struct('n','x'), struct('n',"x"));""")
    assert [val(it, n) for n in "abcd"] == [True, True, False, True]


# ── 626: stepDataOptions ────────────────────────────────────────────

@pytest.mark.parametrize("make", [
    "o = stepDataOptions; o.StepAmplitude = 3;",
    "o = stepDataOptions('StepAmplitude', 3);",
])
def test_626_the_amplitude_scales_the_step(it, make):
    run(it, make + " y = step(tf(1,[1 1]), 0:1:5, o);")
    assert flat(it, "y") == pytest.approx(3 * (1 - np.exp(-np.arange(6))),
                                          abs=1e-6)


@pytest.mark.parametrize("system", ["tf(1,[1 1])", "ss(-1,1,1,0)"])
def test_626_the_input_offset_is_the_level_before_zero(it, system):
    run(it, "o = stepDataOptions('InputOffset',-1,'StepAmplitude',2); "
            f"y = step({system}, 0:1:5, o);")
    assert flat(it, "y") == pytest.approx(
        -1 + 2 * (1 - np.exp(-np.arange(6))), abs=1e-6)


def test_626_a_misspelt_option_is_an_error(it):
    assert "StepAmp" in error_of(it, "o = stepDataOptions; o.StepAmp = 3;")
    assert "integrator" in error_of(
        it, "y = step(tf(1,[1 0]), 1, stepDataOptions('InputOffset',1));")


# ── 632: one row per time in ``out`` ────────────────────────────────

def test_632_out_has_one_row_per_time_after_the_update(it):
    build(it, "a", [("Ramp", "r"), ("Zero-Order Hold", "h", "SampleTime",
                    "0.25"), ("Out1", "y"),
                    ("To Workspace", "w", "VariableName", "held",
                     "SaveFormat", "Array")],
          "r/1>h/1 h/1>y/1 h/1>w/1")
    run(it, "o = sim('a',1); t = o.tout; y = o.yout; z = o.held; "
            "v = interp1(o.tout, o.yout, 0.5);")
    t = flat(it, "t")
    assert np.all(np.diff(t) > 0)
    assert flat(it, "y").size == t.size == flat(it, "z").size
    assert val(it, "v") == pytest.approx(0.5)      # the value from t = 0.5


# ── 602: filtered PID types ─────────────────────────────────────────

@pytest.mark.parametrize("kind, poles", [("PIDF", 2), ("PDF", 1)])
def test_602_pidtune_takes_the_filtered_types(it, kind, poles):
    run(it, f"G = tf(1,[1 3 3 1]); C = pidtune(G,'{kind}'); "
            "p = pole(C); q = pole(feedback(C*G,1));")
    assert flat_complex(it, "p").size == poles
    assert np.all(flat_complex(it, "q").real < 0)


def flat_complex(it, name):
    return np.ravel(np.asarray(val(it, name), dtype=complex))


# ── 603, 624: add_block ─────────────────────────────────────────────

def test_603_add_block_copies_a_block_of_the_model(it):
    run(it, "new_system('a'); add_block('Gain','a/g','Gain','3'); "
            "add_block('a/g','a/g2'); v = get_param('a/g2','Gain');")
    assert val(it, "v") == "3"


def test_624_add_block_makes_the_name_unique(it):
    run(it, "new_system('t'); add_block('Gain','t/g'); "
            "h = add_block('Gain','t/g','MakeNameUnique','on');")
    assert val(it, "h") == "t/g1"


def test_605_2d_lookup_takes_the_simulink_names(it):
    run(it, "new_system('l'); add_block('2-D Lookup Table','l/t',"
            "'BreakpointsForDimension1','[0 1]',"
            "'BreakpointsForDimension2','[0 2]','Table','[1 2;3 4]'); "
            "v = get_param('l/t','BreakpointsForDimension2');")
    assert val(it, "v") == "[0 2]"


# ── 606, 608, 627, 628, 630, 631: the console ───────────────────────

def test_606_solve_with_abs(it):
    run(it, "syms x; s = double(solve(abs(x)==2));")
    assert sorted(flat(it, "s")) == [-2, 2]


@pytest.mark.parametrize("call", [
    "c2d(G,.01,'tustin','PrewarpFrequency',10)", "c2d(G,.01,'prewarp',10)"])
def test_608_c2d_prewarp_forms(it, call):
    run(it, f"G = tf(1,[1 1 1]); H = {call}; "
            "d = abs(freqresp(H,10) - freqresp(G,10));")
    assert val(it, "d") == pytest.approx(0, abs=1e-10)


def test_627_pid_gains_can_be_set(it):
    run(it, "C = pid(2,1); C.Kp = 5; [n,d] = tfdata(C,'v'); k = C.Kp;")
    assert flat(it, "n") == pytest.approx([5, 1])
    assert val(it, "k") == 5


@pytest.mark.parametrize("poly", [
    "[1 1 2 2 3 5]", "[1 0 0 1]", "[1 2 3 6 2 1]"])
def test_628_routh_with_a_leading_zero(it, poly):
    run(it, f"r = routh({poly}); p = {poly};")
    roots = np.roots(flat(it, "p"))
    assert val(it, "r").n_rhp_poles == np.sum(roots.real > 1e-9)


def test_630_pid_times_state_space_closes_the_loop(it):
    # (s+1) * 1/(s+1) = 1, so the loop closes to (s+1)/(2s+2)
    run(it, "T = feedback(pid(1,0,1)*ss(-1,1,1,0),1); g = dcgain(T); "
            "p = pole(T);")
    assert val(it, "g") == pytest.approx(0.5)
    assert flat_complex(it, "p") == pytest.approx([-1])


def test_631_kalman_takes_nn(it):
    run(it, "sys = ss(-1,[1 1],1,0); [k,L] = kalman(sys,1,0.1,0); "
            "[k,M] = kalman(sys,1,0.1);")
    assert val(it, "L") == pytest.approx(val(it, "M"))


# ── 612: the loop editor's text ─────────────────────────────────────

def test_612_typed_numbers():
    from evans.core.tf_utils import from_expression, parse_values
    assert parse_values("[1 2]") == parse_values("1, 2") == [1, 2]
    assert parse_values("1 -2") == [1, -2]
    assert parse_values("1 - 2") == [-1]
    assert parse_values("-2 + 1j, -2 - 1j") == [-2 + 1j, -2 - 1j]
    assert parse_values("-1+2i") == [-1 + 2j]
    G = from_expression("2(s+1)/(s^2+2s+1)")
    assert G.num[0][0] == pytest.approx([2])
    assert G.den[0][0] == pytest.approx([1, 1])


@pytest.mark.parametrize("text", [
    "__import__('os')", "s.__class__", "open(s)", "9^9^9"])
def test_612_typed_text_runs_no_code(text):
    from evans.core.tf_utils import from_expression, parse_values
    for parse in (from_expression, parse_values):
        with pytest.raises(ValueError):
            parse(text)


# ── 615-619, 625: simulation settings and names ─────────────────────

def test_615_inherited_sample_time(it):
    build(it, "a", [("Constant", "c"), ("Zero-Order Hold", "z", "SampleTime",
                    "0.5"), ("Unit Delay", "u", "SampleTime", "-1"),
                    ("Out1", "y")], "c/1>z/1 z/1>u/1 u/1>y/1")
    run(it, "o = sim('a',2); t = o.tout; y = o.yout; "
            "v = get_param('a/u','SampleTime');")
    assert val(it, "v") == "-1"
    t, y = flat(it, "t"), flat(it, "y")
    assert y[t < 0.5].max() == 0 and y[t >= 0.5].min() == 1


def test_615_nothing_to_inherit_from(it):
    build(it, "a", [("Constant", "c"), ("Unit Delay", "u", "SampleTime",
                    "-1")], "c/1>u/1")
    assert "inherited" in error_of(it, "sim('a')")


def test_616_auto_step_and_tolerances(it):
    run(it, "new_system('p'); set_param('p','FixedStep','auto'); "
            "set_param('p','MaxStep','auto'); set_param('p','RelTol','auto');"
            "v = get_param('p','RelTol');")
    assert float(val(it, "v")) == 1e-6


def test_617_stop_time_as_an_expression(it):
    build(it, "p", [("Clock", "c"), ("Out1", "y")], "c/1>y/1")
    run(it, "T = 3; set_param('p','StopTime','T'); o = sim('p'); "
            "a = o.tout(end); T = 4; o = sim('p'); b = o.tout(end); "
            "o = sim('p','StopTime','2*pi'); c = o.tout(end);")
    assert [val(it, n) for n in "abc"] == pytest.approx([3, 4, 2 * np.pi])


def test_617_an_expression_as_stop_time_counts_as_code():
    from evans.sim.workspace import has_code
    model = SimModel("m")
    model.settings["StopTime"] = "2*pi"
    assert not has_code(model)
    model.settings["StopTime"] = "system('calc')"
    assert has_code(model)


def test_618_simulation_output_methods(it):
    build(it, "p", [("Clock", "c"), ("Out1", "y")], "c/1>y/1")
    run(it, "o = sim('p',1); a = o.get('tout'); b = get(o,'yout'); "
            "c = o.find('tout'); n = o.who;")
    assert flat(it, "a")[-1] == flat(it, "b")[-1] == flat(it, "c")[-1] == 1


@pytest.mark.parametrize("block, name", [
    ("Ramp", "start"), ("Trigonometric Function", "Operator"),
    ("Math Function", "Operator"), ("Switch", "Criteria"),
    ("PID Controller", "UpperSaturationLimit"),
    ("Discrete-Time Integrator", "gainval"),
    ("From Workspace", "VariableName"), ("Scope", "NumInputPorts"),
])
def test_619_simulink_parameter_names(it, block, name):
    run(it, f"new_system('n'); add_block('{block}','n/b'); "
            f"v = get_param('n/b','{name}');")


@pytest.mark.parametrize("block", [
    "Chirp Signal", "Coulomb & Viscous Friction"])
def test_619_simulink_block_names(it, block):
    run(it, f"new_system('n'); add_block('{block}','n/b');")


def test_625_sim_with_three_outputs(it):
    build(it, "p", [("Clock", "c"), ("Integrator", "i"), ("Out1", "y")],
          "c/1>i/1 i/1>y/1")
    run(it, "[t,x,y] = sim('p',1);")
    assert flat(it, "x")[-1] == pytest.approx(0.5)
    assert flat(it, "y")[-1] == pytest.approx(0.5)
    assert flat(it, "t")[-1] == 1


# ── 622, 623: functions ─────────────────────────────────────────────

def test_622_live_script_local_function_in_the_last_section(it):
    from evans.console.live.livem import parse_live_document
    from evans.console.live.runner import LiveRunner
    document = parse_live_document(
        "%% A\ny = sq(3)\n%% B\nz = y + 1\n%% F\n"
        "function r = sq(a)\n r = a^2;\nend\n")
    assert LiveRunner(it).run_all(document)
    assert val(it, "z") == 10


def test_623_handle_of_a_function_a_variable_shadows(it):
    run(it, "length = 3; f = @length; a = f([1 2 3]); "
            "max = 5; c = cellfun(@max,{[1 2]});")
    assert val(it, "a") == 3 and val(it, "c") == 2
