"""The same model in other units gives the same answers, only rescaled."""

import control as ctl
import numpy as np
import pytest

from evans.console import Interpreter
from evans.core import (
    discrete,
    freqresp,
    minphase,
    performance,
    pidtune,
    stability,
    statefbk,
    statespace,
    structural,
    timeresp,
    tuning,
)
from evans.core.internal import internal_stability
from evans.core.model import Model
from evans.core.tf_utils import coefficients_str, factored_str, origin_poles, ss_to_tf
from evans.numerics import to_ss
from evans.sim import SimModel, simulate
from evans.sim.compile import compile_model
from evans.sim.linearize import plant_seen_by

POLES = np.array([-0.7, -1.2 + 2j, -1.2 - 2j, -9.0])
ZEROS = np.array([-3.0])


def model(pace=1.0, gain=1.0):
    """The model with its roots at ``pace`` times the usual place."""
    return ctl.tf(gain * 40 * pace**3 * np.poly(ZEROS * pace),
                  np.poly(POLES * pace).real)


@pytest.mark.parametrize("pace", [1e-7, 1e-3, 1e3, 1e7])
def test_another_unit_of_time(pace):
    usual, other = (timeresp.compute_step_metrics(timeresp.step_response(g))
                    for g in (model(), model(pace)))
    assert other.y_inf == pytest.approx(usual.y_inf)
    assert other.Mp_pct == pytest.approx(usual.Mp_pct, abs=0.05)
    assert other.ts_2pct * pace == pytest.approx(usual.ts_2pct, rel=5e-3)
    assert other.tr_1090 * pace == pytest.approx(usual.tr_1090, rel=5e-3)

    usual, other = (performance.analyse_performance(model(p, 0.05))
                    for p in (1.0, pace))
    assert (other.system_type, other.ess_step) == (0, pytest.approx(usual.ess_step))
    assert other.S_dc == pytest.approx(usual.S_dc)

    omega = freqresp.bode(model(pace)).omega
    assert omega[0] < 0.3 * pace and omega[-1] > 20 * pace

    result = pidtune.tune(model(pace), "PI")
    assert result.feasible and result.stable
    assert result.achieved_pm_deg == pytest.approx(60, abs=1)


@pytest.mark.parametrize("gain", [1e-15, 1e12])
def test_another_unit_of_the_output(gain):
    usual, other = (timeresp.compute_step_metrics(timeresp.step_response(g))
                    for g in (model(), model(gain=gain)))
    assert other.y_inf / gain == pytest.approx(usual.y_inf)
    for name in ("Mp_pct", "tr_1090", "ts_2pct", "ts_5pct"):
        assert getattr(other, name) == pytest.approx(getattr(usual, name), rel=1e-6)


@pytest.mark.parametrize("kind", ["impulse", "ramp"])
def test_impulse_and_ramp_in_microseconds(kind):
    respond = getattr(timeresp, f"{kind}_response")
    t = np.linspace(0, 5, 400)
    usual = respond(model(), t=t).y
    other = respond(model(1e6), t=t / 1e6).y
    np.testing.assert_allclose(
        other * {"impulse": 1e-6, "ramp": 1e6}[kind], usual,
        atol=1e-6 * np.abs(usual).max())


def test_a_slow_pole_is_not_an_integrator():
    assert origin_poles(ctl.tf([1], [1, 1e-8])) == 0
    assert origin_poles(ctl.tf([1], [1, 3, 0, 0])) == 2
    split = minphase.minimum_phase_split(ctl.tf([1, -2e-6], [1, 3e-6, 2e-12]))
    assert not split.is_minimum_phase and split.rhp_zeros == [pytest.approx(2e-6)]


def test_small_numerators_keep_every_term():
    small = ctl.tf([4e-15, 5e-15], [1, 3, 2])
    assert to_ss(small)(1j) == pytest.approx(small(1j))
    it = Interpreter()
    out = list(it.run_matlab(
        "[a, b, c, d] = ssdata(ss(tf([4e-15 5e-15], [1 3 2]))); q = c * 1e15;"))
    assert all(r.ok for r in out), out[-1].error
    np.testing.assert_allclose(np.ravel(it.variables()["q"]), [4, 5])


def loop(num, den, step=1.0, **gains):
    m = SimModel("m")
    m.add("Step", "r", step_time=0.0, final=step)
    m.add("Sum", "e")
    m.add("PID", "c", **gains)
    m.add("TransferFcn", "g", num=num, den=den)
    m.add("Outport", "y")
    for wire in (("r", "e.in1"), ("g", "e.in2"), ("e", "c"), ("c", "g"), ("g", "y")):
        m.connect(*wire)
    return m


def test_the_tuner_sees_a_fast_plant_whole():
    seen = plant_seen_by(loop("1e10", "1, 2e5, 1e10"), "c").tf
    assert len(seen.den[0][0]) == 3
    assert seen(1e5j) == pytest.approx(1e10 / (2e5 * 1e5j), rel=1e-6)


def test_a_transfer_function_block_with_a_tiny_gain():
    m = SimModel("m")
    m.add("Step", "r", step_time=0.0)
    m.add("TransferFcn", "g", num="4e-15, 5e-15", den="1, 3, 2")
    m.add("Outport", "y")
    m.connect("r", "g")
    m.connect("g", "y")
    r = simulate(m, t_end=1.0, atol=1e-22)
    want = 2.5 - np.exp(-1.0) - 1.5 * np.exp(-2.0)
    assert r.signals[r.outputs[0]][-1, 0] * 1e15 == pytest.approx(want, rel=1e-3)


def test_a_pi_controller_has_no_derivative_state():
    """The filter's 0.01 s would set the step of a run that takes days."""
    slow = loop("1e-10", "1, 2e-5, 1e-10", Kp=1.0, Ki=1e-5)
    r = simulate(slow, t_end=1e6)
    assert compile_model(slow).n_states == 3 and r.signals[r.outputs[0]][-1, 0] == pytest.approx(1, abs=0.02)


@pytest.mark.parametrize("atol, warned", [(1e-9, True), (1e-15, False)])
def test_signals_under_the_tolerance_are_announced(atol, warned):
    m = loop("3", "1, 4, 3", step=1e-9, Kp=1.0, Ki=0.5)
    r = simulate(m, atol=atol)
    assert any("AbsTol" in w for w in r.warnings) is warned
    if not warned:
        y = np.interp(2.0, r.t, r.signals[r.outputs[0]][:, 0])
        assert y / 1e-9 == pytest.approx(0.7314, abs=1e-3)


@pytest.mark.parametrize("pace", [1e-7, 1.0, 1e7])
def test_an_unstable_cancellation_is_found_at_any_speed(pace):
    m = Model("m")
    m.add_wire("r")
    m.add_input("r")
    m.add_sum("e")
    m.add_block("C", ctl.tf([1, -pace], [1, 5 * pace]))
    m.add_block("G", ctl.tf([3 * pace], [1, -pace]))
    m.add_wire("y")
    m.add_output("y")
    m.connect("r", "e").connect("e", "C").connect("C", "G").connect("G", "y")
    m.connect("y", "e", gain=-1)
    report = internal_stability(m)
    assert report.deceptive and not report.stable and report.word == "unstable"


@pytest.mark.parametrize("gain", [1e-15, 1.0, 1e12])
def test_ziegler_nichols_in_another_unit(gain):
    plant = ctl.tf([1], [1, 6, 8, 3])
    usual, other = (tuning.zn_step(g).PID_params for g in (plant, plant * gain))
    assert other.Kp * gain == pytest.approx(usual.Kp, rel=1e-3)


def test_slow_factors_are_written_in_full():
    slow = ctl.tf([1e-13], [1, 2e-4, 2e-8])
    assert factored_str(slow) == "1e-13 / (s² + 0.0002s + 2e-08)"
    assert coefficients_str(slow) == "(1e-13) / (s^2 + 0.0002s + 2e-08)"
    assert coefficients_str(ctl.tf([1], [1, 3e-7, 2e-14])).endswith("+ 2e-14)")


def test_a_pid_keeps_tiny_gains():
    C = tuning.pid_tf(tuning.PIDParams(Kp=1e-13, Ki=4e-14, Kd=2e-15))
    assert C(2j) == pytest.approx(1e-13 + 4e-14 / 2j + 2e-15 * 2j)


def test_the_ultimate_gain_of_a_fast_sampled_loop():
    usual, fast = (stability.marginal_gain(ctl.sample_system(
        ctl.tf([p * p], [1, p, 0]), 0.1 / p, "zoh")) for p in (1.0, 1e6))
    assert fast[0] == pytest.approx(usual[0], rel=1e-5)
    assert fast[1] / 1e6 == pytest.approx(usual[1], rel=1e-5)


def test_the_integrator_of_a_sampled_plant_is_at_one():
    assert pidtune._has_integrator(ctl.tf([1], [1, -1], 0.1))
    assert not pidtune._has_integrator(ctl.tf([1], [1, 0], 0.1))


@pytest.mark.parametrize("pace, gain", [(1e-7, 1), (1e7, 1), (1, 1e-13), (1, 1e10)])
def test_state_space_tools_in_other_units(pace, gain):
    A = np.array([[0.2, 1.0, -0.4], [-0.7, -1.1, 0.3], [0.5, -0.2, -0.8]])
    B, C = np.array([[0.3], [1.0], [-0.6]]), np.array([[1.0, -0.5, 0.8]])
    usual = ctl.ss(A, B, C, 0)
    other = ctl.ss(A * pace, B * pace, C * gain, 0)
    report = structural.analyse_structure(other)
    assert report.controllable and report.observable
    np.testing.assert_allclose(
        sorted(abs(m.eigenvalue) / pace for m in report.modes),
        sorted(np.abs(np.linalg.eigvals(A))))
    for form in (statespace.controllable_form, statespace.observable_form,
                 ss_to_tf):
        assert form(other)(1j * pace) / gain == pytest.approx(usual(1j))
    companion = statespace.controllable_form(other)
    np.testing.assert_array_equal(companion.A[1:], np.eye(3)[:-1])
    np.testing.assert_array_equal(companion.B, np.eye(3, 1))


@pytest.mark.parametrize("ts", [1e-9, 1e-6, 1e-3, 1e2])
def test_tuning_does_not_depend_on_the_sample_time(ts):
    usual = ctl.sample_system(ctl.tf([2], [1, 3, 2]), 0.3, "zoh")
    other = ctl.tf(usual.num, usual.den, ts)
    a, b = (pidtune.tune(g, "PI") for g in (usual, other))
    assert b.achieved_pm_deg == pytest.approx(60, abs=0.01)
    assert b.params.Kp == pytest.approx(a.params.Kp, rel=1e-2)
    assert b.params.Ki * ts == pytest.approx(a.params.Ki * 0.3, rel=1e-2)


def sampled(T):
    m = loop(f"{2 / T**2!r}", f"1, {3 / T!r}, {2 / T**2!r}", Kp=1.0)
    m.add("ZeroOrderHold", "h", sample_time=0.1 * T)
    m.add("Outport", "held")
    m.connect("g", "h")
    m.connect("h", "held")
    return m


def rate_limited(T):
    m = SimModel("m")
    m.add("Step", "r", step_time=0.2 * T)
    m.add("RateLimiter", "l", rising=2 / T, falling=-1 / T)
    m.add("Outport", "y")
    m.connect("r", "l")
    m.connect("l", "y")
    return m


def slack(T):
    m = SimModel("m")
    m.add("Sine", "r", frequency=3 / T)
    m.add("Backlash", "b", width=0.4)
    m.add("Outport", "y")
    m.connect("r", "b")
    m.connect("b", "y")
    return m


@pytest.mark.parametrize("build", [sampled, rate_limited, slack])
def test_a_run_of_nanoseconds_or_days(build):
    at = np.linspace(0.013, 4.97, 200)

    def run(T):
        r = simulate(build(T), t_end=5 * T)
        return np.interp(at, r.t / T, r.signals[r.outputs[-1]][:, 0])

    np.testing.assert_allclose(run(1e-9), run(1.0), atol=5e-3)
    np.testing.assert_allclose(run(1e5), run(1.0), atol=5e-3)


@pytest.mark.parametrize("a, g", [(1e-7, 1.0), (1e7, 1.0), (1.0, 1e-14), (1.0, 1e10)])
@pytest.mark.parametrize("expression, time, gain", [
    ("norm(G)", 0.5, 1), ("norm(G, Inf)", 0, 1), ("getPeakGain(G)", 0, 1),
    ("hsvd(G)", 0, 1), ("dcgain(balred(ss(G), 2))", 0, 1),
    ("dcgain(c2d(G, .1/a))", 0, 1), ("dcgain(c2d(G, .1/a, 'tustin'))", 0, 1),
])
def test_console_figures_in_other_units(expression, time, gain, a, g):
    def value(a, g):
        it = Interpreter()
        out = list(it.run_matlab(
            f"a = {a!r}; g = {g!r}; G = tf(9*g*a^2*[1 2*a], "
            f"poly([-1+3i, -1-3i, -4]).*a.^(0:3)); q = {expression};"))
        assert all(r.ok for r in out), out[-1].error
        return np.ravel(it.variables()["q"])

    np.testing.assert_allclose(
        value(a, g) / (a ** time * g ** gain), value(1.0, 1.0), rtol=1e-3)


def test_a_state_space_model_has_no_zero_near_infinity():
    rng = np.random.default_rng(0)
    for _ in range(50):
        A, B, C = rng.normal(size=(3, 3)), rng.normal(size=(3, 1)), rng.normal(size=(1, 3))
        for pace, gain in ((1, 1), (1e7, 1), (1, 1e-14)):
            found = statespace.zeros_of(ctl.ss(A * pace, B * pace, C * gain, 0))
            assert len(found) == 2
            np.testing.assert_allclose(
                sorted(np.abs(found)) / np.float64(pace),
                sorted(np.abs(statespace.zeros_of(ctl.ss(A, B, C, 0)))), rtol=1e-4)


@pytest.mark.parametrize("pace", [1e-7, 1e7])
def test_pole_placement_at_any_speed(pace):
    A = np.array([[0.2, 1.0, -0.4], [-0.7, -1.1, 0.3], [0.5, -0.2, -0.8]])
    B, want = np.array([[0.3], [1.0], [-0.6]]), np.array([-1, -2, -5.0])
    for design in (statefbk.place, statefbk.acker):
        usual = design(ctl.ss(A, B, np.eye(3), 0), want).K
        other = design(ctl.ss(A * pace, B * pace, np.eye(3), 0), want * pace).K
        np.testing.assert_allclose(other, usual, rtol=1e-6)


@pytest.mark.parametrize("pace", [1e-7, 1e-3, 1e3, 1e7])
def test_pole_placement_for_a_transfer_function_in_state_space(pace):
    """Its companion form has entries from 1 to pace cubed."""
    plant = ctl.tf2ss([pace ** 3], np.poly(np.array([-1, -2, -3.0]) * pace))
    A, B = np.asarray(plant.A), np.asarray(plant.B)
    want = np.array([-6, -5, -4.0]) * pace
    for design in (statefbk.place, statefbk.acker):
        K = design(plant, want).K
        closed = np.poly(want)[1:]
        np.testing.assert_allclose(-(A - B @ K)[0], closed, rtol=1e-6)


@pytest.mark.parametrize("pace", [1e-7, 1e4, 1e7])
def test_forms_of_a_transfer_function_in_state_space(pace):
    it = Interpreter()
    results = list(it.run_matlab(
        f"a = {pace!r}; G = ss(tf(a^2*[1 2*a], poly([-1 -2.5 -4]*a)));"
        "m = canon(G,'modal'); c = canon(G,'companion');"
        "[b, g, T, Ti] = balreal(G); d = d2c(c2d(G, 0.2/a));"
        "r = minreal(G*tf([1 a],[1 a]));"
        "gains = [dcgain(m) dcgain(c) dcgain(b) dcgain(d) dcgain(r)];"
        "poles = sort([pole(m) pole(b) pole(d) pole(r)])/a;"
        "same = norm(T*G.A*Ti - b.A)/a + norm(T*Ti - eye(3));"
        "flat = norm(gram(b,'c') - diag(g)) + norm(gram(b,'o') - diag(g));"))
    assert all(r.ok for r in results), results[-1].error
    found = it.variables()
    np.testing.assert_allclose(np.ravel(found["gains"]), 0.2, rtol=1e-6)
    np.testing.assert_allclose(
        found["poles"], np.array([[-4, -2.5, -1.0]] * 4).T, rtol=1e-6)
    assert found["same"] < 1e-6 and found["flat"] < 1e-9


@pytest.mark.parametrize("pace", [1e-7, 1e4, 1e7])
def test_lqr_and_lyap_of_a_transfer_function_in_state_space(pace):
    def answers(a):
        it = Interpreter()
        results = list(it.run_matlab(
            f"a = {a!r}; G = ss(tf(a^2*[1 2*a], poly([-1 -2.5 -4]*a)));"
            "K = lqr(G, G.C'*G.C, 1); p = sort(eig(G.A - G.B*K))/a;"
            "x = G.C*lyap(G.A, G.B*G.B')*G.C'/a;"
            "D = c2d(G, 0.2/a); y = D.C*dlyap(D.A, D.B*D.B')*D.C';"))
        assert all(r.ok for r in results), results[-1].error
        found = it.variables()
        return np.array([*np.ravel(found["p"]), found["x"], found["y"]])
    np.testing.assert_allclose(answers(pace), answers(1.0), rtol=1e-6)


def test_an_indefinite_weight_is_refused_at_any_size():
    plant = ctl.ss([[0, 1], [-2, -3]], [[0], [1]], np.eye(2), 0)
    for size in (1e-12, 1.0, 1e12):
        with pytest.raises(statefbk.DesignError, match="semi-definite"):
            statefbk.lqr(plant, np.diag([1, -1e-3]) * size)


@pytest.mark.parametrize("pace", [1e-7, 1.0, 1e4, 1e7])
def test_a_repeated_pole_has_no_modal_form(pace):
    for poles in ([-1, -1, -1], [-2, -2, -2], [-1, -1, -2], [-1, -1, -1, -5]):
        den = np.poly(np.array(poles, dtype=float) * pace)
        plant = ctl.tf2ss([den[-1]], den)
        with pytest.raises(statespace.StateSpaceError, match="defective"):
            statespace.modal_form(plant)
    # Two states of one pole that do have their eigenvectors are fine.
    plain = ctl.ss(np.diag([-1.0, -1, -2]) * pace, np.ones((3, 1)), np.ones((1, 3)), 0)
    assert statespace.modal_form(plain).nstates == 3


@pytest.mark.parametrize("method", ["zoh", "tustin", "foh"])
def test_sampling_keeps_the_names(method):
    names = {"inputs": ["force"], "outputs": ["place"]}
    for plant in (ctl.tf([1], [1, 3, 2], **names),
                  ctl.ss([[0, 1], [-2, -3]], [[0], [1]], [[1, 0]], 0,
                         states=["pos", "vel"], **names)):
        sampled = discrete.c2d(plant, 0.1, method)
        assert (sampled.input_labels, sampled.output_labels) == (["force"], ["place"])
    assert sampled.state_labels == ["pos", "vel"]


@pytest.mark.parametrize("period", [1e-2, 1e-3, 1e-4])
def test_a_model_sampled_fast_has_the_figures_of_the_continuous_one(period):
    """In z its poles crowd at 1, and the usual states are nearly equal."""
    it = Interpreter()
    results = list(it.run_matlab(
        f"T = {period!r}; G = tf(12, poly([-1 -2 -3])); M = c2d(G, T);"
        "a = [norm(G,inf) norm(G) getPeakGain(G) hsvd(G)'];"
        "b = [norm(M,inf) norm(M)/sqrt(T) getPeakGain(M) hsvd(M)'];"
        "c = [dcgain(balred(G,2)) dcgain(minreal(ss(M)))];"
        "d = [dcgain(balred(M,2)) dcgain(M)]; p = max(step(M));"))
    assert all(r.ok for r in results), results[-1].error
    found = {k: np.ravel(it.variables()[k]) for k in "abcdp"}
    np.testing.assert_allclose(found["b"], found["a"], rtol=max(4 * period, 2e-4))
    np.testing.assert_allclose(found["d"], found["c"], rtol=max(period, 2e-4))
    assert found["p"] > 1.95            # the whole response, not its start


@pytest.mark.parametrize("poles, period", [
    ([-1, -2, -3, -100], 0.005), ([-1, -2, -3, -700], 0.002),
    ([-1, -2, -3, -700], 0.001), ([-1, -2, -3], 0.005), ([-1, -2, -3, -5], 0.02)])
def test_the_peak_gain_of_a_sampled_plant_with_one_fast_pole(poles, period):
    """Its largest gain is the one at rest, 2."""
    it = Interpreter()
    results = list(it.run_matlab(
        f"d = poly({poles}); M = c2d(tf(2*d(end), d), {period});"
        "a = [norm(M,inf) getPeakGain(M) norm(ss(M),inf) dcgain(M)];"))
    assert all(r.ok for r in results), results[-1].error
    np.testing.assert_allclose(np.ravel(it.variables()["a"]), 2, rtol=1e-3)


def test_the_peak_gain_of_a_model_with_a_delay_step():
    it = Interpreter()
    (r,) = it.run_matlab("a = [norm(tf(1,[1 -.5 0],1),inf) norm(tf(1,[1 0 0],1),inf)];")
    assert r.ok, r.error
    np.testing.assert_allclose(np.ravel(it.variables()["a"]), [2, 1], rtol=1e-6)


@pytest.mark.parametrize("poles, period", [
    ([-1, -2, -3], 1e-3), ([-1, -2, -3], 2e-3), ([-1, -2, -3, -5], 0.01)])
def test_distinct_poles_close_together_still_have_a_modal_form(poles, period):
    den = np.poly(poles)
    plant = to_ss(discrete.c2d(ctl.tf([2 * den[-1]], den), period))
    modal = statespace.modal_form(plant)
    np.testing.assert_allclose(np.squeeze(modal(1)), 2, rtol=1e-4)


@pytest.mark.parametrize("poles, period", [
    ([-1, -2, -3], 1e-3), ([-1.4, -3.6, -0.2 + 1.4j, -0.2 - 1.4j], 9e-3),
    ([-6, -77, -19, -2 + 5j, -2 - 5j], 2e-3)])
def test_state_space_of_a_sampled_transfer_function_keeps_its_norms(poles, period):
    """``ss(M)`` has nearly equal states; ``c2d(ss(G))`` does not."""
    den = np.poly(poles).real
    it = Interpreter()
    results = list(it.run_matlab(
        f"G = tf({den[-1]!r}, [{' '.join(map(repr, map(float, den)))}]);"
        f"S = ss(c2d(G, {period})); R = c2d(ss(G), {period});"
        "a = [norm(S) norm(S,inf) hsvd(S)' dcgain(balred(S,2))];"
        "b = [norm(R) norm(R,inf) hsvd(R)' dcgain(balred(R,2))];"))
    assert all(r.ok for r in results), results[-1].error
    a, b = (np.ravel(it.variables()[k]) for k in "ab")
    np.testing.assert_allclose(a, b, rtol=1e-3, atol=1e-6)


@pytest.mark.parametrize("p, m", [(1, 2), (1, 3), (2, 1), (3, 1), (2, 3), (3, 2)])
@pytest.mark.parametrize("dt", [0, 0.1])
def test_peak_gain_with_more_inputs_than_outputs_or_fewer(p, m, dt):
    from evans.console.matlab_runtime import _lti_norm
    rng = np.random.default_rng(p * 10 + m)
    a = np.diag([-1.0, -2.0, -0.5]) + np.triu(rng.normal(size=(3, 3)), 1)
    if dt:
        a = np.diag([0.9, -0.5, 0.3]) + np.triu(rng.normal(size=(3, 3)), 1) / 5
    b, c, d = (rng.normal(size=s) for s in ((3, m), (p, 3), (p, m)))
    w = np.linspace(0, np.pi / dt, 20001) if dt else \
        np.concatenate([[0], np.logspace(-3, 6, 20001)])
    s = np.exp(1j * w * dt) if dt else 1j * w
    g = c @ np.linalg.solve(s[:, None, None] * np.eye(3) - a, b.astype(complex)) + d
    peak = np.linalg.svd(g, compute_uv=False).max()
    assert _lti_norm(ctl.ss(a, b, c, d, dt), np.inf) == pytest.approx(peak, rel=1e-5)
