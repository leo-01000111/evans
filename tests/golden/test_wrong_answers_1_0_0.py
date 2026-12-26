"""
Answers Evans 1.0.0 got wrong, each at the console and in the analysis panes.

The expected values are closed forms, or closed-loop poles worked out here.
"""

from __future__ import annotations

import math

import control as ctl
import numpy as np
import pytest

from evans.console.interpreter import Interpreter
from evans.core.collection import SystemCollection
from evans.core.freqresp import bode, nyquist
from evans.core.stability import root_locus
from evans.core.statespace import analyse
from evans.core.timeresp import compute_step_metrics, step_response
from evans.core.tuning import zn_ultimate
from evans.core.viewer import Characteristic, ResponseKind, compute


@pytest.fixture
def it() -> Interpreter:
    return Interpreter()


def run(it, source):
    for result in it.run_matlab(source):
        assert not result.error, f"{result.source}: {result.error}"
    return it.namespace


def error(it, source) -> str:
    return next(r.error for r in it.run_matlab(source) if r.error)


def coefficients(G):
    return G.num[0][0], G.den[0][0]


# ── minreal, balred, the state-space view ────────────────────────

MOTOR = ("J=3.2284e-6; b=3.5077e-6; K=0.0274; R=4; L=2.75e-6; "
         "P = tf(K, [J*L J*R+b*L b*R+K^2 0]);")


@pytest.mark.parametrize("model, num, den", [
    ("tf(1e-10,[1 1])", [1e-10], [1, 1]),
    ("tf(1,poly([-1 -1000 -1e5]))", [1], np.poly([-1, -1000, -1e5])),
    ("tf(1e6*[1 2],conv([1 2],conv([1 1e3],[1 1e3])))", [1e6],
     [1, 2e3, 1e6]),
    ("tf([1 2 1],[1 3 3 1])", [1], [1, 1]),            # repeated roots
    ("tf([1 0],[1 1 0])", [1], [1, 1]),
])
def test_minreal(it, model, num, den):
    G = run(it, f"G = minreal({model});")["G"]
    assert coefficients(G)[0] == pytest.approx(num, rel=1e-9)
    assert coefficients(G)[1] == pytest.approx(den, rel=1e-9)


def test_minreal_of_a_nearly_cancelling_pair_needs_a_tolerance(it):
    ns = run(it, "G = tf([1 1.001],[1 3 2]); A = minreal(G); "
                 "B = minreal(G, 0.01);")
    assert len(coefficients(ns["A"])[1]) == 3
    assert coefficients(ns["B"])[1] == pytest.approx([1, 2])


def test_the_dc_motor_keeps_its_integrator_and_slow_pole(it):
    ns = run(it, MOTOR + "M = minreal(P); T = minreal(P/(1+P)); "
                         "k = dcgain(T); i = dcgain(M);")
    assert len(coefficients(ns["M"])[1]) == 4
    assert ns["i"] == math.inf
    assert ns["k"] == pytest.approx(1.0, rel=1e-9)     # P has an integrator
    info = analyse(ctl.ss(ns["P"]))
    assert info.is_minimal and not info.notes


def test_balred_keeps_the_slow_pole(it):
    ns = run(it, "R = balred(tf(1e8, poly([-1 -1000 -1e5])), 1); "
                 "p = pole(R); k = dcgain(R);")
    assert np.ravel(ns["p"])[0] == pytest.approx(-1.0, rel=0.01)
    assert ns["k"] == pytest.approx(1.0, rel=0.01)


# ── margins ──────────────────────────────────────────────────────

def pane_agrees(G, gm, pm, dm=None, modulus=None):
    data, curve = bode(G), nyquist(G)
    want = 20 * math.log10(gm) if math.isfinite(gm) else gm
    assert data.gm_dB == curve.gm_dB == pytest.approx(want)
    assert data.pm_deg == curve.pm_deg == pytest.approx(pm)
    if dm is not None:
        assert data.dm_s == pytest.approx(dm)
    if modulus is not None:
        assert curve.modulus_margin == pytest.approx(modulus)


@pytest.mark.parametrize("loop, gm", [
    # z + a + K·b = 0 passes -1 at K = (1 - a)/b.
    ("tf(1,[1 -0.5],0.1)", 1.5),
    ("c2d(tf(5,[1 1]),0.1)",
     (1 + math.exp(-0.1)) / (5 * (1 - math.exp(-0.1)))),
])
def test_gain_margin_at_the_nyquist_frequency(it, loop, gm):
    ns = run(it, f"G = {loop}; [Gm,Pm,Wcg,Wcp] = margin(G); "
                 f"S = allmargin(G); g = S.GainMargin; w = S.GMFrequency;")
    assert ns["Gm"] == ns["g"] == pytest.approx(gm)
    assert ns["Wcg"] == ns["w"] == pytest.approx(10 * math.pi)
    pane_agrees(ns["G"], gm, ns["Pm"])


def test_an_integrator_has_no_phase_crossing_at_zero(it):
    ns = run(it, "G = c2d(tf([2 10],[1 0])*tf(5,[1 3]),0.01); "
                 "[Gm,Pm,Wcg] = margin(G);")
    num, den = coefficients(ns["G"])
    # The gain that puts a closed-loop pole at z = -1.
    assert ns["Gm"] == pytest.approx(
        -np.polyval(den, -1) / np.polyval(num, -1), rel=1e-9)
    assert ns["Gm"] == pytest.approx(20.0, rel=1e-3)
    assert ns["Wcg"] == pytest.approx(100 * math.pi)


@pytest.mark.parametrize("ts", [1e-3, 1e-4, 1e-5])
def test_phase_margin_of_a_sampled_plant(it, ts):
    """``|G(jω)| = 1`` where ``ω²(ω² + 1e4)(ω² + 1e6) = 1e12``; the hold adds
    a lag of ``ωTs/2`` and next to nothing to the gain."""
    ns = run(it, f"G = tf(1e6,[1 1100 1e5 0]); "
                 f"[Gm,Pm,Wcg,Wcp] = margin(c2d(G,{ts}));")
    u = np.roots([1, 1.01e6, 1e10, -1e12])
    w = math.sqrt(u[u > 0][0])
    pm = 90 - math.degrees(math.atan(w / 100) + math.atan(w / 1000) + w * ts / 2)
    assert ns["Wcp"] == pytest.approx(w, rel=1e-4)
    assert ns["Pm"] == pytest.approx(pm, abs=1e-3)


def test_phase_margin_where_the_gain_is_one(it):
    ns = run(it, "G = tf(0.021434851672783,[1 -1.8561865191779268 "
                 "1.1771499895583988 -0.3209634703804719],0.1); "
                 "[Gm,Pm,Wcg,Wcp] = margin(G); m = abs(evalfr(G, "
                 "exp(1i*Wcp*0.1)));")
    assert ns["m"] == pytest.approx(1.0, abs=1e-9)
    assert ns["Pm"] == pytest.approx(82.2, abs=0.05)
    pane_agrees(ns["G"], ns["Gm"], ns["Pm"])


def test_delay_margin_is_the_smallest_over_the_crossovers(it):
    ns = run(it, "G = tf(1000,[1 2.4 100.8 200 0]); S = allmargin(G); "
                 "d = S.DelayMargin; w = S.DMFrequency; wp = S.PMFrequency;")
    num, den = coefficients(ns["G"])
    size = np.polysub(np.polymul(den, den * [1, -1, 1, -1, 1]), [1e6])
    found = []
    for w in np.roots(size) / 1j:                   # |G(jω)|² = 1
        if abs(w.imag) < 1e-6 and w.real > 0:
            L = np.polyval(num, 1j * w.real) / np.polyval(den, 1j * w.real)
            found.append((np.angle(-L) % (2 * np.pi) / w.real, w.real))
    assert len(found) > 1
    assert (ns["d"], ns["w"]) == pytest.approx(min(found), rel=1e-6)
    assert ns["d"] == pytest.approx(0.188, abs=1e-3)
    assert ns["w"] != ns["wp"]
    assert bode(ns["G"]).dm_s == pytest.approx(ns["d"])


@pytest.mark.parametrize("loop, distance, at", [
    ("tf(-0.9*[1 0.2 1],conv([1 1],[1 1.5 1]))", 0.1, 0.0),   # |1 + L(0)|
    ("tf(10,[1 1])", 1.0, math.inf),                          # |1 + L(∞)|
])
def test_modulus_margin_at_an_end_of_the_curve(it, loop, distance, at):
    ns = run(it, f"G = {loop}; S = allmargin(G); m = S.ModulusMargin; "
                 f"w = S.MMFrequency;")
    assert ns["m"] == pytest.approx(distance)
    assert ns["w"] == at
    data = nyquist(ns["G"])
    assert (data.modulus_margin, data.w_modulus) == (ns["m"], ns["w"])
    collection = SystemCollection()                 # the pane draws it
    collection.add("L", ns["G"])
    assert compute(collection, ResponseKind.NYQUIST, set(Characteristic)).marks


def test_gain_margin_of_a_loop_with_as_many_zeros_as_poles(it):
    """``1 + s + K(1 − s)/2``: the pole leaves through infinity at K = 2."""
    ns = run(it, "G = tf([-0.5 0.5],[1 1]); [Gm,Pm,Wcg] = margin(G);")
    assert ns["Gm"] == pytest.approx(2.0)
    assert ns["Wcg"] == math.inf
    assert bode(ns["G"]).gm_dB == pytest.approx(20 * math.log10(2))


# ── step response ────────────────────────────────────────────────

PI_LOOP = "T = tf(1e5*[1 0.05],[1 100 1e5 5e3]); "


def pi_loop_truth():
    """Peak, 10–90 % rise and 2 % settling time from partial fractions."""
    num, den = 1e5 * np.array([1, 0.05]), np.array([1, 100, 1e5, 5e3])
    p = np.roots(den)
    parts = np.polyval(num, p) / np.polyval(np.polyder(den), p) / p
    t = np.linspace(0, 1, 1_000_001)
    y = 1 + np.real(np.exp(np.outer(t, p)) @ parts)
    rise = t[np.argmax(y >= 0.9)] - t[np.argmax(y >= 0.1)]
    return y.max(), rise, t[np.nonzero(np.abs(y - 1) > 0.02)[0][-1]]


def test_step_metrics_of_a_loop_with_a_slow_pole(it):
    peak, rise, settling = pi_loop_truth()
    assert peak == pytest.approx(1.605, abs=1e-3)
    ns = run(it, PI_LOOP + "S = stepinfo(T); "
             "R = stepinfo(T,'SettlingTimeThreshold',0.02);")
    for S in (ns["S"], ns["R"]):
        assert S["Overshoot"] == pytest.approx(100 * (peak - 1), abs=0.1)
        assert S["RiseTime"] == pytest.approx(rise, rel=2e-3)
        assert S["SettlingTime"] == pytest.approx(settling, rel=2e-3)
    m = compute_step_metrics(step_response(ns["T"]))
    assert m.Mp_pct == pytest.approx(ns["S"]["Overshoot"])
    assert m.tr_1090 == pytest.approx(ns["S"]["RiseTime"])
    assert m.ts_2pct == pytest.approx(ns["S"]["SettlingTime"])


def test_the_step_plot_and_its_data_show_the_transient(it):
    peak, *_ = pi_loop_truth()
    ns = run(it, PI_LOOP + "[y, t] = step(T); a = max(y); d = diff(t); "
             "e = max(d) - min(d); [y, t] = step(T, 5); b = max(y); "
             "step(T, tf(1,[1 1]))")
    assert ns["a"] == pytest.approx(peak, abs=5e-3)
    assert ns["b"] == pytest.approx(peak, abs=5e-3)
    assert ns["e"] < 1e-9                            # even: lsim takes them
    collection = SystemCollection()
    collection.add("T", ns["T"])
    collection.add("slow", ctl.tf([1], [1, 1]))
    curves = compute(collection, ResponseKind.STEP, set()).curves
    assert np.max(curves[0].y) == pytest.approx(peak, abs=5e-3)


def test_a_plain_step_response_keeps_its_samples():
    response = step_response(ctl.tf([4], [1, 2, 4]))
    assert len(response.t) == 2000
    assert np.ptp(np.diff(response.t)) < 1e-12


# ── DC gain ──────────────────────────────────────────────────────

@pytest.mark.parametrize("plant, ts", [
    ("tf(24,poly([-1 -2 -3 -4]))", 1e-3), ("tf(6,poly([-1 -2 -3]))", 1e-4)])
def test_dcgain_at_a_fast_sample_rate(it, plant, ts):
    ns = run(it, f"G = c2d({plant},{ts}); k = dcgain(G); s = isstable(G);")
    assert ns["k"] == pytest.approx(1.0, abs=1e-3)
    assert ns["s"]


# ── Ziegler–Nichols, root locus ──────────────────────────────────

@pytest.mark.parametrize("plant", ["tf([1 1],conv([1 0],conv([1 -1],[1 6])))",
                                   "tf([1 4 4],[1 0 0 0])"])
@pytest.mark.parametrize("kind", ["P", "PI", "PID"])
def test_zn_refuses_a_loop_that_is_stable_only_above_ku(it, plant, kind):
    assert "does not apply" in error(it, f"p = zn({plant},'ultimate','{kind}');")
    G = run(it, f"G = {plant};")["G"]
    with pytest.raises(ValueError, match="does not apply"):
        zn_ultimate(G)


@pytest.mark.parametrize("num, den, ku", [
    ([1], [1, 3, 3, 1], 8), ([-1, 2], [1, 3, 2], 3), ([1, 10], [1, 3, 3, 1],
                                                      8 / 7)])
def test_zn_gains_close_a_stable_loop(it, num, den, ku):
    it.namespace["G"] = ctl.tf(num, den)
    p = run(it, "p = zn(G);")["p"]
    assert p.Kp == pytest.approx(0.6 * ku)
    poles = np.roots(np.polyadd(np.polymul(den, [1, 0]),
                                np.polymul(num, [p.Kd, p.Kp, p.Ki])))
    assert np.all(poles.real < 0)


@pytest.mark.parametrize("num, den, angles", [
    ([-1, 2], [1, 3, 2], [0]), ([-1], [1, 3, 2, 0], [0, 120, 240]),
    ([1], [1, 3, 2, 0], [60, 180, 300])])
def test_asymptotes_point_where_the_branches_go(num, den, angles):
    locus = root_locus(ctl.tf(num, den))
    assert locus.asymptote_angles == pytest.approx(angles)
    far = np.roots(np.polyadd(den, 1e9 * np.array(num)))
    far = far[np.abs(far) > 100]
    # At a huge gain the escaping roots lie along the asymptotes.
    assert sorted(np.degrees(np.angle(far)) % 360 % 359.9) == pytest.approx(
        angles, abs=1.0)


# ── damp, zeros, d2c ─────────────────────────────────────────────

def test_damp_lists_the_slowest_pole_first(it):
    ns = run(it, "[wn,z,p] = damp(tf(1,conv([1 10],[1 1]))); "
                 "[wd,zd,pd] = damp(c2d(tf(1,conv([1 10],[1 1])),0.1));")
    assert np.ravel(ns["wn"]) == pytest.approx([1, 10])
    assert np.ravel(ns["p"]) == pytest.approx([-1, -10])
    assert np.ravel(ns["wd"]) == pytest.approx([1, 10])
    assert np.ravel(ns["pd"]) == pytest.approx([math.exp(-0.1), math.exp(-1)])


def test_zeros_of_a_model_with_two_inputs(it):
    ns = run(it, "S = ss([0 1;-2 -3],[0 0;1 1],[3 1],[0 0]); z = zero(S);")
    assert np.ravel(ns["z"]) == pytest.approx([-3])   # C(sI-A)⁻¹B ∝ s + 3
    info = analyse(ns["S"])
    assert info.transmission_zeros == pytest.approx([-3])
    assert info.notes == []


@pytest.mark.parametrize("num, den", [
    ([1], [1, 1, 0]), ([1], [1, 0, 0]), ([1, 2], [1, 4, 5, 0])])
def test_d2c_of_an_integrator(it, num, den):
    it.namespace["G"] = ctl.tf(num, den)
    ns = run(it, "H = d2c(c2d(G,0.1)); k = dcgain(H);")
    got_num, got_den = coefficients(ns["H"])
    assert got_den == pytest.approx(den, abs=1e-9)
    assert np.pad(num, (len(got_num) - len(num), 0)) == pytest.approx(
        got_num, abs=1e-9)
    assert ns["k"] == math.inf


def test_d2c_of_a_state_space_integrator(it):
    ns = run(it, "S = d2c(c2d(ss([0 1;0 -1],[0;1],[1 0],0),0.1)); "
                 "A = S.A; B = S.B;")
    assert np.asarray(ns["A"]) == pytest.approx(
        np.array([[0, 1], [0, -1]]), abs=1e-12)
    assert np.ravel(ns["B"]) == pytest.approx([0, 1], abs=1e-12)


def test_the_design_tab_does_not_load_gains_that_destabilise():
    pytest.importorskip("PySide6", reason="Qt not available")
    from PySide6.QtWidgets import QApplication

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.design_tab import DesignTab

    QApplication.instance() or QApplication([])
    tab = DesignTab(CourseArchitecture(
        G=ctl.tf([1, 1], np.poly([0, 1, -6]))))
    before = tab._Kp.value(), tab._Ki.value(), tab._Kd.value()
    tab._zn_ultimate()
    assert "does not apply" in tab._zn_result_label.text()
    assert (tab._Kp.value(), tab._Ki.value(), tab._Kd.value()) == before
    tab._arch = CourseArchitecture(G=ctl.tf([1], [1, 3, 3, 1]))
    tab._zn_ultimate()
    assert "Ku=8" in tab._zn_result_label.text()


def test_the_design_tab_draws_a_fast_transient_beside_a_slow_pole():
    """Its window is over 100 s and the 60 % overshoot peaks at 10 ms."""
    pytest.importorskip("PySide6", reason="Qt not available")
    from PySide6.QtWidgets import QApplication

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.design_tab import DesignTab
    app = QApplication.instance() or QApplication([])
    tab = DesignTab(CourseArchitecture(
        G=ctl.tf([1e5, 5e3], [1, 100, 0, 0]), K2=ctl.tf([1], [1])))
    tab._draw_step()
    curve = tab._step_plot.getPlotItem().listDataItems()[0]
    assert np.max(curve.yData) == pytest.approx(1.605, abs=0.002)
    tab.deleteLater()
    app.processEvents()
