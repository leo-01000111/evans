"""
Commands that printed a wrong number without any error.

``docs/HISTORY.md`` (the v2 plan, Part 5) counts this as the worst way for
Evans to fail: a "confident liar". Each test below types the command the way a
user would, at the MATLAB console, and checks it against a value worked out by
hand (or by an independent route), never against what Evans printed before the
fix.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from evans.console import Interpreter, set_figure_sink
from evans.console.figures import recording_sink


@pytest.fixture
def it():
    previous = set_figure_sink(recording_sink())
    yield Interpreter()
    set_figure_sink(previous)


def run(it, source: str):
    """Run MATLAB, insist it succeeded."""
    results = it.run_script(source, "matlab")
    failed = [r for r in results if r.error]
    assert not failed, f"{failed[0].source!r} → {failed[0].error}"


def error_of(it, source: str) -> str:
    """Run MATLAB that must fail; return the error text."""
    results = it.run_script(source, "matlab")
    failed = [r for r in results if r.error]
    assert failed, f"{source!r} ran without an error"
    return str(failed[0].error)


def val(it, name):
    return it.namespace[name]


# ──────────────────────────────────────────────────────────────
#  Discrete models: z = e^{sTs}, not z = s
# ──────────────────────────────────────────────────────────────

def test_damp_maps_discrete_poles_to_the_s_plane(it):
    """
    ``c2d`` maps each pole exactly, ``z = e^{sTs}``, so the s-plane pole comes
    back as ``ln(z)/Ts``. ``1/(s+1)`` has ``ωn = 1, ζ = 1``; the
    ``ωn = 2, ζ = 0.5`` pair keeps those values. ζ was −1 for the first.
    """
    run(it, "Gd = c2d(tf(1,[1 1]),0.1); [wn,z] = damp(Gd);")
    assert val(it, "wn").ravel() == pytest.approx([1.0])
    assert val(it, "z").ravel() == pytest.approx([1.0])
    run(it, "Gd = c2d(tf(4,[1 2 4]),0.1); [wn,z] = damp(Gd);")
    assert val(it, "wn").ravel() == pytest.approx([2.0, 2.0])
    assert val(it, "z").ravel() == pytest.approx([0.5, 0.5])


def test_dcgain_of_discrete_model_is_g_at_one(it):
    """The ZOH equivalent keeps the gain: 2, not ``G(0) = −0.21``."""
    run(it, "k = dcgain(c2d(tf(2,[1 1]),0.1));")
    assert val(it, "k") == pytest.approx(2.0, rel=1e-12)


def test_errconst_of_discrete_loop_uses_z_equals_one(it):
    """
    The ZOH equivalent of ``1/(s(s+1))`` with ``a = e^{−T}`` is

        G(z) = ((T−1+a)z + (1−a−Ta)) / ((z−1)(z−a))

    so ``(z−1)G`` at ``z = 1`` is ``T(1−a)/(1−a) = T`` and ``Kv = T/T = 1``:
    type 1, no step error, ramp error 1. It was reported as type 0.
    """
    run(it, "E = errconst(c2d(tf(1,[1 1 0]),0.1));")
    E = val(it, "E")
    assert E["Type"] == 1
    assert math.isinf(E["Kp"])
    assert E["Kv"] == pytest.approx(1.0, rel=1e-9)
    assert E["ess_step"] == pytest.approx(0.0, abs=1e-12)
    assert E["ess_ramp"] == pytest.approx(1.0, rel=1e-9)


def test_errconst_accepts_state_space(it):
    """``ss`` gave NaN; it is the same loop ``2/(s(s+1))``, Kv = 2."""
    run(it, "E = errconst(ss(tf(2,[1 1 0])));")
    assert val(it, "E")["Kv"] == pytest.approx(2.0, rel=1e-9)


def test_freqresp_of_discrete_model_is_on_the_unit_circle(it):
    """``Gd = (1−a)/(z−a)``, ``a = e^{−0.1}``, evaluated at ``z = e^{j·1·0.1}``."""
    run(it, "Gd = c2d(tf(1,[1 1]),0.1); H = freqresp(Gd, 1);")
    a = math.exp(-0.1)
    expected = (1 - a) / (np.exp(0.1j) - a)
    assert complex(np.ravel(val(it, "H"))[0]) == pytest.approx(expected)


def test_bode_of_discrete_model_stops_at_nyquist(it):
    """Above ``π/Ts`` a sampled response only repeats; MATLAB stops there."""
    run(it, "Gd = c2d(tf(1,[1 1]),0.1); [m,p,w] = bode(Gd);")
    w = np.ravel(val(it, "w"))
    assert w.max() == pytest.approx(math.pi / 0.1)
    assert w.min() < 0.1                        # still spans the corner at 1


# ──────────────────────────────────────────────────────────────
#  Building models
# ──────────────────────────────────────────────────────────────

def test_ss_with_sample_time_keeps_the_discrete_matrices(it):
    """
    MATLAB's ``ss(A,B,C,D,Ts)`` *is* ``x[k+1] = A x[k] + B u[k]``; Evans
    sampled it again by ZOH, so ``A = 0.5`` came out as ``e^{0.05} = 1.05``.
    The pole is therefore 0.5 and the gain ``C(1−A)⁻¹B = 1/(1−0.5) = 2``.
    """
    run(it, "S = ss(0.5,1,1,0,0.1); p = pole(S); k = dcgain(S);")
    S = val(it, "S")
    assert np.asarray(S.A).item() == pytest.approx(0.5)
    assert S.dt == pytest.approx(0.1)
    assert np.ravel(val(it, "p")) == pytest.approx([0.5])
    assert val(it, "k") == pytest.approx(2.0)


def test_tf_with_input_delay_refuses_instead_of_going_discrete(it):
    """``'InputDelay', 2`` was read as ``Ts = 2``: a discrete ``1/(z+1)``."""
    message = error_of(it, "G = tf(1,[1 1],'InputDelay',2)")
    assert "delay" in message and "pade(2, 3)" in message
    run(it, "G = tf(1,[1 1],'InputDelay',0);")       # no delay: nothing lost
    assert val(it, "G").dt == 0


def test_tf_reads_ts_given_as_a_property(it):
    run(it, "G = tf(1,[1 -0.5],'Ts',0.1);")
    assert val(it, "G").dt == pytest.approx(0.1)


def test_zpk_with_sample_time_is_discrete(it):
    """``zpk([],0.5,1,0.1)`` is ``1/(z−0.5)`` at 0.1 s; Ts was dropped."""
    run(it, "Z = zpk([],0.5,1,0.1); k = dcgain(Z);")
    Z = val(it, "Z")
    assert Z.dt == pytest.approx(0.1)
    assert val(it, "k") == pytest.approx(1 / (1 - 0.5))


# ──────────────────────────────────────────────────────────────
#  Analysis
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("source,rhp,jw", [
    ("routh(tf(1,[1 0 1]))", 0, 2),        # 1+G = s²+2: roots ±j√2
    ("routh([1 1 1 1])", 0, 2),            # (s+1)(s²+1)
    ("routh([1 1 2 2 1 1])", 0, 4),        # (s+1)(s²+1)²: ±j twice
    ("routh([1 0 -1])", 1, 0),             # (s−1)(s+1)
])
def test_routh_zero_row_is_marginal_not_stable(it, source, rhp, jw):
    """
    A row of zeros means roots mirrored about the origin. With none in the
    RHP the first column shows no sign change, and ``stable`` came out 1 for
    a loop that oscillates forever. The auxiliary polynomial finds them.
    """
    run(it, f"r = {source};")
    r = val(it, "r")
    assert r.stable is False
    assert r.n_rhp_poles == rhp
    assert r.n_jw_poles == jw
    assert all(np.isfinite(float(c)) for c in r.first_col)


def test_routh_without_axis_roots_is_still_stable(it):
    run(it, "r = routh([1 2 1]);")
    assert val(it, "r").stable is True and val(it, "r").n_jw_poles == 0


def test_stepinfo_of_unstable_system_is_nan_with_infinite_peak(it):
    """
    MATLAB's documented rule: NaN for every characteristic of an unstable
    system except Peak and PeakTime, which are Inf. Evans reported the value
    where its simulation stopped, Peak = 1.9e97.
    """
    for G in ("tf(1,[1 -1])", "tf(1,[1 0])", "c2d(tf(1,[1 -1]),0.1)"):
        run(it, f"S = stepinfo({G});")
        S = val(it, "S")
        assert math.isinf(S.Peak) and math.isinf(S.PeakTime), G
        for field in ("RiseTime", "SettlingTime", "Overshoot", "SteadyState",
                      "SettlingMin", "SettlingMax", "Undershoot"):
            assert math.isnan(S[field]), f"{G}: {field}"


def test_allmargin_delay_margin_with_negative_phase_margin(it):
    """
    ``10/(s+1)³`` crosses 0 dB at ``ω = √(100^{1/3} − 1)`` with phase
    ``−3·atan ω`` ≈ −187°, so PM ≈ −7°. A delay adds lag only, so the next
    −180° crossing needs ``PM + 360°`` of it: ``(PM + 360)·π/180 / ω``.
    ``|PM|/ω`` answered 0.064 s, a delay that would have had to lead.
    """
    run(it, "A = allmargin(tf(10,[1 3 3 1]));")
    w = math.sqrt(100 ** (1 / 3) - 1)
    pm = 180 - 3 * math.degrees(math.atan(w))
    A = val(it, "A")
    assert A["PhaseMargin_deg"] == pytest.approx(pm, rel=1e-6)
    assert A["DelayMargin"] == pytest.approx(math.radians(pm + 360) / w,
                                             rel=1e-6)


def test_allmargin_delay_margin_positive_phase_margin_unchanged(it):
    """``2/(s−1)``: ``|G| = 1`` at ``ω = √3``, phase −120°, PM 60°."""
    run(it, "A = allmargin(tf(2,[1 -1]));")
    assert val(it, "A")["DelayMargin"] == pytest.approx(
        math.radians(60) / math.sqrt(3), rel=1e-6)


def test_dcgain_of_mimo_model_is_the_whole_matrix(it):
    """``−C A⁻¹ B`` with ``A = diag(−1, −2)``, ``B = I``: ``[1 1; 3 2]``."""
    run(it, "k = dcgain(ss([-1 0;0 -2],eye(2),[1 2;3 4],zeros(2)));")
    assert np.asarray(val(it, "k")) == pytest.approx(np.array([[1, 1],
                                                               [3, 2]]))


def test_dcgain_of_product_cancels_the_integrator(it):
    """``s · 1/(s(s+1))`` is ``1/(s+1)`` once the pair cancels: gain 1."""
    run(it, "s = tf('s'); H = 1/(s*(s+1)); k = dcgain(s*H);")
    assert val(it, "k") == pytest.approx(1.0)


def test_rlocus_uses_the_gains_it_is_given(it):
    """
    ``s² + 2s + k = 0`` → ``s = −1 ± √(1−k)``: ``k = 0`` gives 0, −2;
    ``k = 1`` gives −1 twice; ``k = 2`` gives ``−1 ± j``. Evans ignored ``k``
    and returned its own 400 gains.
    """
    run(it, "[r,k] = rlocus(tf(1,[1 2 0]), [0 1 2]);")
    r, k = np.asarray(val(it, "r")), np.ravel(val(it, "k"))
    assert r.shape == (2, 3)
    assert k == pytest.approx([0, 1, 2])
    expected = [[0, -2], [-1, -1], [-1 + 1j, -1 - 1j]]
    for column, roots in zip(r.T, expected):
        assert sorted(column, key=lambda z: (z.real, z.imag)) == \
            pytest.approx(sorted(roots, key=lambda z: (z.real, z.imag)),
                          abs=1e-6)


def test_rlocus_with_one_gain(it):
    run(it, "r = rlocus(tf(1,[1 2 0]), 1);")
    assert np.ravel(val(it, "r")) == pytest.approx([-1, -1], abs=1e-6)


def test_sisotool_refuses_a_negative_gain_compensator(it):
    assert "K ≥ 0" in error_of(it, "sisotool(tf(1,[1 1]), tf(-5,1))")


# ──────────────────────────────────────────────────────────────
#  Arrays
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("source,expected", [
    ("sum([1 2;3 4],2)", [[3], [7]]),          # a column, one sum per row
    ("mean([1 2;3 4],2)", [[1.5], [3.5]]),
    ("sum([1 2;3 4],1)", [4, 6]),
    ("sum([1 2 3],1)", [1, 2, 3]),             # each column is one element
    ("sum([1 2 3],2)", 6),
    ("sum([1 2;3 4],3)", [[1, 2], [3, 4]]),    # size 1 along dim 3
    ("prod([1 2;3 4],2)", [[2], [12]]),
    ("cumsum([1 2 3],1)", [1, 2, 3]),
    ("cumsum([1 2;3 4],2)", [[1, 3], [3, 7]]),
    ("max([1 5;7 2],[],2)", [[5], [7]]),
    ("max([1 5 3],[],1)", [1, 5, 3]),
])
def test_reductions_respect_the_dimension(it, source, expected):
    run(it, f"x = {source};")
    got = val(it, "x")
    if np.ndim(expected) == 0:
        assert np.ndim(got) == 0 and got == pytest.approx(expected)
    else:
        assert np.shape(got) == np.shape(expected), source
        assert np.asarray(got) == pytest.approx(np.asarray(expected))


@pytest.mark.parametrize("source,expected", [
    ("sort([3 1;2 4],2)", [[1, 3], [2, 4]]),   # along each row
    ("sort([3 1;2 4],1)", [[2, 1], [3, 4]]),
    ("sort([3 1;2 4])", [[2, 1], [3, 4]]),
    ("sort([3 1;2 4],2,'descend')", [[3, 1], [4, 2]]),
    ("sort([3 1 2],'descend')", [3, 2, 1]),
])
def test_sort_along_a_dimension(it, source, expected):
    run(it, f"x = {source};")
    assert np.asarray(val(it, "x")).tolist() == expected


def test_sort_complex_by_magnitude_then_angle(it):
    """
    ``|1+i| = 1.41 < |2| = 2 < |−3| = 3``; equal magnitudes go by angle,
    ``−1`` (π) after ``1`` (0) and ``i`` (π/2).
    """
    run(it, "x = sort([-3 1+1i 2]); y = sort([-1 1i 1]);")
    assert np.asarray(val(it, "x")) == pytest.approx([1 + 1j, 2, -3])
    assert np.asarray(val(it, "y")) == pytest.approx([1, 1j, -1])


@pytest.mark.parametrize("fn", ["zeros", "ones", "rand", "randn"])
def test_three_sizes_make_an_nd_array(it, fn):
    run(it, f"x = {fn}(2,3,4); y = {fn}([2 3 4]);")
    assert np.shape(val(it, "x")) == (2, 3, 4)
    assert np.shape(val(it, "y")) == (2, 3, 4)
    run(it, f"x = {fn}(2,3,1);")                # a trailing 1 is still 2-D
    assert np.shape(val(it, "x")) == (2, 3)


def test_logspace_to_pi_ends_at_pi(it):
    """MATLAB: ``logspace(a, pi)`` runs from ``10^a`` to π, not to ``10^π``."""
    run(it, "x = logspace(0,pi,3); y = logspace(0,2,3);")
    assert np.ravel(val(it, "x")) == pytest.approx(
        [1, math.sqrt(math.pi), math.pi])
    assert np.ravel(val(it, "y")) == pytest.approx([1, 10, 100])


def test_repmat_text_with_rows_is_a_char_matrix(it):
    """``'ab'`` for two rows was one row (then, for a while, refused);
    MATLAB: a 2-by-2 char matrix."""
    run(it, "x = repmat('ab',2,1); y = repmat('ab',1,3);")
    assert list(val(it, "x").rows) == ["ab", "ab"]
    assert val(it, "y") == "ababab"


def test_clear_with_wildcard_and_regexp(it):
    run(it, "K1 = 1; K2 = 2; Kp = 3; x = 4; clear K*")
    assert not {"K1", "K2", "Kp"} & set(it.namespace) and "x" in it.namespace
    run(it, "a1 = 1; a2 = 2; ab = 3; clear -regexp ^a[0-9]")
    assert {"a1", "a2"}.isdisjoint(it.namespace) and "ab" in it.namespace


# ──────────────────────────────────────────────────────────────
#  Cells, structs, errors, global and persistent
# ──────────────────────────────────────────────────────────────

def test_a_cell_written_with_semicolons_has_rows(it):
    """``{1,'a';2,'b'}`` is 2×2; it was 1×4, and ``c{2,1}`` read ``c{1}``."""
    run(it, "c = {1,'a';2,'b'}; sz = size(c); x = c{2,1}; y = c{3}; "
            "z = c{end,end}; r = c(:,2); n = numel(c);")
    assert list(np.ravel(val(it, "sz"))) == [2, 2]
    assert val(it, "x") == 2            # row 2, column 1
    assert val(it, "y") == "a"          # linear order runs down the columns
    assert val(it, "z") == "b"
    assert list(val(it, "r")) == ["a", "b"] and val(it, "r").dims == (2, 1)
    assert val(it, "n") == 4


def test_cells_grow_stack_and_transpose_as_tables(it):
    run(it, "c = {1,2}; c{2,3} = 9; sz = size(c); e = c{2,1}; "
            "d = [{1,2}; {3,4}]; t = d'; k = cell(3); f = fieldnames("
            "struct('a',1,'b',2)); q = num2cell([1 2; 3 4]); m = 0; "
            "for col = d, m = m + 1; end")
    assert list(np.ravel(val(it, "sz"))) == [2, 3]
    assert np.size(val(it, "e")) == 0                   # filled with []
    assert val(it, "d").dims == (2, 2) and val(it, "d")[1] == 3
    assert val(it, "t")[1] == 2                         # transposed
    assert val(it, "k").dims == (3, 3)                  # cell(n) is n×n
    assert val(it, "f").dims == (2, 1)                  # a column
    assert val(it, "q").dims == (2, 2) and val(it, "q")[1] == 3
    assert val(it, "m") == 2                            # one pass a column
    assert "consistent" in error_of(it, "c = {1,2;3}")


def test_struct_with_a_cell_value_makes_a_struct_array(it):
    """``struct('a',{1,2})`` is 1×2; a cell inside a cell is the value."""
    run(it, "s = struct('a',{1,2},'b','k'); n = numel(s); a2 = s(2).a; "
            "b2 = s(2).b; t = struct('a',{{1,2}}); tc = class(t.a); "
            "u = struct('a',{7}); ua = u.a;")
    assert val(it, "n") == 2
    assert val(it, "a2") == 2 and val(it, "b2") == "k"
    assert val(it, "tc") == "cell"
    assert val(it, "ua") == 7
    assert "dimensions" in error_of(it, "s = struct('a',{1,2},'b',{1,2,3})")


def test_error_keeps_its_identifier_and_formats_the_message(it):
    """``error(id, fmt, x)`` used the id as the message and lost the id."""
    run(it, "try, error('my:id','boom %d',3); catch e, i1 = e.identifier; "
            "m1 = e.message; end\n"
            "try, error('a:b'); catch e, i2 = e.identifier; m2 = e.message; "
            "end\n"
            "try, try, error('x:y','in'); catch q, rethrow(q); end\n"
            "catch q, i3 = q.identifier; end\n"
            "try, throw(MException('p:q','n=%d',4)); catch r, i4 = "
            "r.identifier; m4 = r.message; end")
    assert (val(it, "i1"), val(it, "m1")) == ("my:id", "boom 3")
    assert (val(it, "i2"), val(it, "m2")) == ("", "a:b")   # alone: a message
    assert val(it, "i3") == "x:y"
    assert (val(it, "i4"), val(it, "m4")) == ("p:q", "n=4")


def test_global_is_shared_between_function_files(it, tmp_path):
    (tmp_path / "bump.m").write_text(
        "function bump()\nglobal counter\ncounter = counter + 1;\nend\n")
    (tmp_path / "readc.m").write_text(
        "function v = readc()\nglobal counter\nv = counter;\nend\n")
    folder = str(tmp_path).replace("\\", "/")
    run(it, f"addpath('{folder}'); global counter; counter = 10; "
            "bump(); bump(); v = readc();")
    assert val(it, "v") == 12
    assert val(it, "counter") == 12     # the workspace sees the change


def test_persistent_keeps_its_value_between_calls(it, tmp_path):
    """It crashed with a Python ``UnboundLocalError``."""
    (tmp_path / "tick.m").write_text(
        "function n = tick()\npersistent k\nif isempty(k)\n    k = 0;\nend\n"
        "k = k + 1;\nn = k;\nend\n")
    folder = str(tmp_path).replace("\\", "/")
    run(it, f"addpath('{folder}'); a = tick(); b = tick(); c = tick();")
    assert (val(it, "a"), val(it, "b"), val(it, "c")) == (1, 2, 3)
    assert "function" in error_of(it, "persistent z")


def test_cells_and_structs_are_values_not_shared(it):
    """``b = c; b{1} = 5`` changed ``c`` too; so did ``t = s; t.a = 9``."""
    run(it, "c = {1,2}; b = c; b{1} = 5; c1 = c{1}; "
            "s.a = 1; t = s; t.a = 9; sa = s.a; "
            "q(1).v = 1; q(2).v = 2; r = q; r(2).v = 8; qv = q(2).v; "
            "n = {c}; n{1}{2} = 0; c2 = c{2};")
    assert val(it, "c1") == 1
    assert val(it, "sa") == 1
    assert val(it, "qv") == 2
    assert val(it, "c2") == 2


def test_struct_arrays_have_a_shape(it):
    """
    ``struct('a',{1;2})`` was 1×2, so ``s(2,1)`` failed and ``s(1,2)``
    worked. The shape follows the cell's, and indexing, growing, ``'``,
    ``[s; t]`` and ``for`` follow the shape as they do for a numeric array.
    """
    run(it, "s = struct('a',{1;2;3}); sz = size(s); b = s(2,1).a; "
            "t = s'; tz = size(t); u = [s(1); s(2)]; uz = size(u); "
            "w = [s(1), s(2)]; wz = size(w); "
            "m = struct('a',{1 2; 3 4}); m21 = m(2,1).a; m3 = m(3).a; "
            "q = struct('a',{1,2}); q(2,2).a = 7; qz = size(q); "
            "q12 = q(1,2).a; q22 = q(4).a; "
            "n = 0; for k = q, n = n + 1; kz = size(k); end")
    assert list(val(it, "sz")) == [3, 1]
    assert val(it, "b") == 2
    assert list(val(it, "tz")) == [1, 3]
    assert list(val(it, "uz")) == [2, 1]
    assert list(val(it, "wz")) == [1, 2]
    assert (val(it, "m21"), val(it, "m3")) == (3, 2)    # column order
    assert list(val(it, "qz")) == [2, 2]
    assert (val(it, "q12"), val(it, "q22")) == (2, 7)
    assert val(it, "n") == 2                           # one per column
    assert list(val(it, "kz")) == [2, 1]


def test_a_global_loop_variable_is_written_back(it, tmp_path):
    """``for g = 1:3`` with ``g`` global left the global at its old value."""
    (tmp_path / "readg.m").write_text(
        "function v = readg()\nglobal g\nv = g;\nend\n")
    (tmp_path / "loopg.m").write_text(
        "function loopg()\nglobal g\nfor g = 4:6\nend\nend\n")
    folder = str(tmp_path).replace("\\", "/")
    run(it, f"addpath('{folder}'); global g; g = 0; "
            "for g = 1:3\nend\na = readg(); loopg(); b = g;")
    assert val(it, "a") == 3
    assert val(it, "b") == 6


def test_clear_resets_globals_and_persistents(it, tmp_path):
    """
    MATLAB's rules: ``clear`` keeps a global's value (only the workspace's
    link goes), ``clear global`` and ``clear all`` remove it, and
    ``clear functions`` and ``clear all`` restart persistents. None of the
    three did anything to globals or persistents.
    """
    (tmp_path / "tick.m").write_text(
        "function n = tick()\npersistent k\nif isempty(k)\n    k = 0;\nend\n"
        "k = k + 1;\nn = k;\nend\n")
    (tmp_path / "readg.m").write_text(
        "function v = readg()\nglobal G\nv = G;\nend\n")
    folder = str(tmp_path).replace("\\", "/")
    run(it, f"addpath('{folder}'); tick(); tick(); clear functions")
    run(it, "a = tick();")
    assert val(it, "a") == 1
    run(it, "tick(); clear all")
    run(it, f"addpath('{folder}'); b = tick();")
    assert val(it, "b") == 1
    run(it, "global G; G = 4; clear")
    run(it, "c = readg(); cx = exist('G');")
    assert (val(it, "c"), val(it, "cx")) == (4, 0)
    run(it, "clear global")
    run(it, "d = isempty(readg());")
    assert val(it, "d") is True
    run(it, "global G; G = 5; clear all")
    run(it, f"addpath('{folder}'); e = isempty(readg());")
    assert val(it, "e") is True


# ──────────────────────────────────────────────────────────────
#  Values written in place only when nobody else holds them
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("source, name, expected", [
    # b = c, then a write through either: the other keeps its value.
    ("c = {1, {2}}; b = c; b{2}{1} = 5; r = c{2}{1};", "r", 2),
    ("c = {1, {2}}; b = c; c{2}{1} = 5; r = b{2}{1};", "r", 2),
    # An element taken out, then the original written to.
    ("c = {1, {2}}; d = c{2}; c{2}{1} = 7; r = d{1};", "r", 2),
    # A builtin that builds a new cell from the old one's elements.
    ("a = {{1}}; b = [a; a]; b{1}{1} = 5; r = a{1}{1} + 10*b{2}{1};", "r", 11),
    # Nested structs, and a struct's cell field.
    ("u.x.y = 1; t = u; t.x.y = 2; r = u.x.y;", "r", 1),
    ("w.x = {1}; t = w.x; w.x{1} = 3; r = t{1};", "r", 1),
    # Stored inside another container, then either written to.
    ("c = {1}; v = {}; v{1} = c; c{1} = 2; r = v{1}{1};", "r", 1),
    ("c = {1}; v = {}; v{1} = c; v{1}{1} = 2; r = c{1};", "r", 1),
    ("c = {1}; v = {c}; c{1} = 2; r = v{1}{1};", "r", 1),
    # A loop variable over a cell's columns.
    ("c = {{1}}; for x = c, y = x; end; c{1}{1} = 9; r = y{1}{1};", "r", 1),
    # A struct array element.
    ("s = struct('a', {1, 2}); t = s; t(2).a = 9; r = s(2).a;", "r", 2),
    # A library function handed the value.
    ("p = struct('a', 1); q = setfield(p, 'a', 2); r = p.a;", "r", 1),
])
def test_writes_never_reach_another_holder(it, source, name, expected):
    run(it, source)
    assert val(it, name) == expected


def test_a_function_writing_its_argument_leaves_the_callers(it, tmp_path):
    (tmp_path / "bump.m").write_text(
        "function r = bump(a)\na{1} = 9;\nr = a;\nend\n")
    folder = str(tmp_path).replace("\\", "/")
    run(it, f"addpath('{folder}'); c = {{1}}; d = bump(c); r = c{{1}};"
            " q = d{1};")
    assert (val(it, "r"), val(it, "q")) == (1, 9)


def test_python_aliases_are_respected(it):
    """``b = c`` typed as Python shares the object; a MATLAB write to ``c``
    afterwards must not reach ``b``."""
    run(it, "c = {1};")
    it.run("b = c")
    run(it, "c{1} = 5; r = b{1};")
    assert val(it, "r") == 1


def test_growing_a_cell_in_a_loop_is_not_quadratic(it):
    """
    Every write used to copy the whole cell, so 10⁴ appends took about 3.5 s.
    Unshared, the cell is written in place. Timed against a loop of the same
    length that does no cell work, so a slow machine slows both.
    """
    import time
    t0 = time.perf_counter()
    run(it, "for k = 1:20000, z = k; end")
    plain = time.perf_counter() - t0
    t0 = time.perf_counter()
    run(it, "c = {}; for k = 1:20000, c{end+1} = k; end; n = numel(c);")
    grown = time.perf_counter() - t0
    assert val(it, "n") == 20000
    assert grown < 10 * plain + 0.5


def test_an_anonymous_function_keeps_the_values_it_was_made_with(it):
    """MATLAB captures the variables when ``@`` runs: later assignments
    don't reach the handle. Evans read them when the handle was called."""
    run(it, "c = {1}; k = 2; g = @() c{1} + k; c{1} = 5; k = 10; r = g();"
            " h = @(z) z + k; k = 0; q = h(1);")
    assert val(it, "r") == 3
    assert val(it, "q") == 11


# ──────────────────────────────────────────────────────────────
#  Silent wrong answers found by the MATLAB reference corpus
#  (tools/matlab_reference/evans_reference.mat, R2023a; probe ids in the
#  ids). Each case checks class, size and value as MATLAB recorded them.
# ──────────────────────────────────────────────────────────────

def _numbers(x):
    return np.atleast_1d(np.asarray(x)).reshape(-1, order="F")


def _check(it, code, cls, size, value=None):
    """Run ``code`` (which sets ``out``), then compare ``out`` with MATLAB's."""
    run(it, code)
    run(it, "c__ = class(out); s__ = size(out);")
    assert val(it, "c__") == cls, code
    assert _numbers(val(it, "s__")).tolist() == list(size), code
    if value is None:
        return
    out = val(it, "out")
    if isinstance(value, str):
        assert str(out) == value, code
    else:
        got = _numbers(out)
        want = np.asarray(value)
        assert got.shape == want.shape, code
        np.testing.assert_allclose(got.astype(complex), want.astype(complex),
                                   equal_nan=True, err_msg=code)


REFERENCE_CASES = [
    # id, code, class, size, value
    (252, 'out = double("3.5");', "double", (1, 1), [3.5]),
    (319, "x = 5; x(2) = 7; out = x;", "double", (1, 2), [5, 7]),
    (34, "out = 1 / -0;", "double", (1, 1), [-np.inf]),
    (6, "out = [mod(5.5, 2) mod(5, 0) rem(5, 0)];", "double", (1, 3),
     [1.5, 5, np.nan]),
    (69, "out = size(1:0);", "double", (1, 2), [1, 0]),
    (110, "out = sum(zeros(0, 3));", "double", (1, 3), [0, 0, 0]),
    (114, "out = mean(zeros(0, 3));", "double", (1, 3),
     [np.nan, np.nan, np.nan]),
    (151, "out = sum(ones(2, 3, 4), [1 2]);", "double", (1, 1, 4),
     [6, 6, 6, 6]),
    (30, "out = eps(single(1));", "single", (1, 1), [1.1920929e-07]),
    (318, "for k = 1:0, end, out = exist('k', 'var');", "double", (1, 1), [1]),
    (158, "s = 'abc'; s(5) = 'e'; out = double(s);", "double", (1, 5),
     [97, 98, 99, 0, 101]),
    (176, "out = ['ab'; 'cd'];", "char", (2, 2)),
    (228, "out = lower(['A'; 'B']);", "char", (2, 1)),
    (185, "out = num2str([1.5 2.25; 3 4]);", "char", (2, 15)),
    (189, "out = int2str([2.5 -2.5]);", "char", (1, 4), "3 -3"),
    (188, "out = mat2str(logical([1 0]));", "char", (1, 12), "[true false]"),
    (206, "out = sprintf('%s', 65);", "char", (1, 1), "A"),
    (226, "out = strcmp({'a', 'b'}, 'a');", "logical", (1, 2), [1, 0]),
    (221, r"out = regexp('key=val', '(\w+)=(\w+)', 'tokens');", "cell",
     (1, 1)),
    (175, "out = strcat({'a '}, 'b');", "cell", (1, 1)),
    (251, "out = string(1/3);", "string", (1, 1), "0.33333"),
    (264, 'out = sprintf("%d", 4);', "string", (1, 1), "4"),
    (265, 'out = class(sprintf("%d", 4));', "char", (1, 6), "string"),
    (412, "out = sort(pole(tf(1, [1 3 2])));", "double", (2, 1), [-2, -1]),
    (440, "G = tf([1 2], [1 3 2]); out = sort(pole(G));", "double", (2, 1),
     [-2, -1]),
    (435, "out = squeeze(freqresp(tf(1, [1 1]), [0 1]))';", "double", (1, 2),
     [1, 0.5 + 0.5j]),
    (367, "out = interp1([1 2 3], [10 20 30], 2.5, 'nearest');", "double",
     (1, 1), [30]),
]


@pytest.mark.parametrize("probe, code, cls, size, value", [
    pytest.param(*(c if len(c) == 5 else c + (None,)), id=f"probe{c[0]}")
    for c in REFERENCE_CASES])
def test_reference_corpus_case(it, probe, code, cls, size, value):
    _check(it, code, cls, size, value)


def test_char_matrix_rows_and_codes(it):
    """Probes 176, 228: ``['ab'; 'cd']`` is a 2×2 char, not a cell."""
    run(it, "x = ['ab'; 'cd']; r = x(2, :); k = x(:, 1); d = double(x);")
    assert val(it, "r") == "cd"
    assert str(val(it, "k").rows) == "['a', 'c']"
    assert _numbers(val(it, "d")).tolist() == [97, 99, 98, 100]
    run(it, "y = upper(lower(['A'; 'B']));")
    assert val(it, "y").rows == ["A", "B"]
    assert "not consistent" in error_of(it, "['ab'; 'c']")


def test_num2str_matrix_rows(it):
    """Probe 185: two rows, the blank columns they share dropped."""
    run(it, "x = num2str([1.5 2.25; 3 4]);")
    assert val(it, "x").rows == ["1.5        2.25", "  3           4"]


def test_regexp_tokens_are_one_level_deep(it):
    """Probe 221: ``{ {'key', 'val'} }``, the 1×2 cell inside a 1×1."""
    run(it, r"t = regexp('key=val', '(\w+)=(\w+)', 'tokens'); "
            "a = t{1}{1}; b = t{1}{2}; n = numel(t{1});")
    assert (val(it, "a"), val(it, "b"), val(it, "n")) == ("key", "val", 2)


def test_strcat_with_a_cell_keeps_trailing_blanks(it):
    """Probe 175: ``strcat({'a '}, 'b')`` is ``{'a b'}``; chars lose them."""
    run(it, "c = strcat({'a '}, 'b'); s = strcat('a ', 'b');")
    assert list(val(it, "c")) == ["a b"]
    assert val(it, "s") == "ab"


def test_margin_at_unit_dc_gain(it):
    """Probe 418: gain exactly 1 at DC gives Pm = -180 at Wcp = 0. (The gain
    margin is 8 here, MATLAB's 8.0011 is its own approximation: probe 419.)"""
    run(it, "[Gm, Pm, Wcg, Wcp] = margin(tf(1, [1 3 3 1]));")
    assert val(it, "Pm") == -180
    assert val(it, "Wcp") == 0
    assert val(it, "Gm") == pytest.approx(8.0)
    assert val(it, "Wcg") == pytest.approx(np.sqrt(3))


def test_rlocus_columns_are_real_when_every_root_is(it):
    """Probe 446: ``r(:, 1)`` is the real column ``[-2; -1]`` at K = 0 and
    the complex pair ``-1.5 ± 1.9365i`` at K = 4."""
    run(it, "[r, k] = rlocus(tf(1, [1 3 2]), [0 1 4]); "
            "a = sort(r(:, 1)); b = sort(r(:, 3)); sa = size(a);")
    assert _numbers(val(it, "sa")).tolist() == [2, 1]
    assert not np.iscomplexobj(val(it, "a"))
    assert _numbers(val(it, "a")).tolist() == [-2, -1]
    assert _numbers(val(it, "b")).tolist() == pytest.approx(
        [-1.5 - 1.93649167j, -1.5 + 1.93649167j])


def test_freqresp_is_ny_by_nu_by_n(it):
    """Probe 435: a SISO response at 3 frequencies is 1×1×3."""
    run(it, "H = freqresp(tf(1, [1 1]), [0 1 2]); s = size(H);")
    assert _numbers(val(it, "s")).tolist() == [1, 1, 3]


def test_a_struct_array_field_is_a_comma_separated_list(it):
    """``s.a`` of a 1x2 struct array is two values: ``{s.a}`` is a 1x2 cell,
    ``[s.a]`` a 1x2 row of text, and a call receives two arguments (it was
    one tuple, so ``{s.a}`` came out 1x1)."""
    run(it, "s = struct('a', {'x', 'yz'}); c = {s.a}; nc = numel(c); "
            "t = [s.a]; q = struct('a', {3, 4}); "
            "m = max(q.a); k = numel({q.a}); r = hypot(q.a);")
    assert _numbers(val(it, "nc")).tolist() == [2]
    assert str(val(it, "t")) == "xyz"
    assert _numbers(val(it, "m")).tolist() == [4]
    assert _numbers(val(it, "k")).tolist() == [2]
    assert _numbers(val(it, "r")).tolist() == pytest.approx([5.0])


def test_a_cs_list_target_beside_other_targets(it):
    """``[a, c{:}] = f()``: the list takes as many outputs as it names (it
    failed with "The number of outputs should match the number of inputs")."""
    run(it, "c = cell(1, 2); [a, c{:}] = deal(1, 2, 3); x = c{1}; y = c{2};\n"
            "d = cell(1, 2); [d{:}, b] = deal(4, 5, 6); z = d{2}; w = b;\n"
            "[p, ~, e{1:2}] = deal(7, 8, 9, 10); q = e{2};")
    got = [_numbers(val(it, k)).tolist() for k in "a x y z w p q".split()]
    assert got == [[1], [2], [3], [5], [6], [7], [10]]


# ──────────────────────────────────────────────────────────────
#  Found while writing help pages (2026-11-24), fixed 2026-11-27
# ──────────────────────────────────────────────────────────────

def test_load_keeps_integer_and_logical_classes(it, tmp_path):
    """``save`` then ``load`` gave every integer and logical back as double."""
    folder = str(tmp_path).replace("\\", "/")
    run(it, f"k = int8(5); L = true; La = [true false]; u = uint16([3 4]);"
            f" save('{folder}/d1.mat'); clear; load('{folder}/d1.mat');"
            " c1 = class(k); c2 = class(L); c3 = class(La); c4 = class(u);")
    assert [val(it, c) for c in ("c1", "c2", "c3", "c4")] == [
        "int8", "logical", "logical", "uint16"]
    assert _numbers(val(it, "u")).tolist() == [3, 4]


def test_trapz_along_dim_2_is_a_column(it):
    """``trapz(x, A, 2)`` was the row ``6.5 15.5``; ``trapz(A, 2)`` failed
    with an IndexError and ``trapz(5)`` failed too."""
    run(it, "a = trapz([0 1 3], [1 2 3; 4 5 6], 2); sa = size(a);"
            "b = trapz([1 2 3; 4 5 6], 2); sb = size(b); c = trapz(5);"
            "d = trapz([1 2 3; 4 5 6]); sd = size(d);")
    assert _numbers(val(it, "sa")).tolist() == [2, 1]
    assert _numbers(val(it, "a")).tolist() == pytest.approx([6.5, 15.5])
    assert _numbers(val(it, "sb")).tolist() == [2, 1]
    assert _numbers(val(it, "b")).tolist() == pytest.approx([4, 10])
    assert val(it, "c") == 0
    assert _numbers(val(it, "sd")).tolist() == [1, 3]
    assert _numbers(val(it, "d")).tolist() == pytest.approx([2.5, 3.5, 4.5])


def test_trapz_rejects_x_of_the_wrong_length(it):
    """``trapz([0 1 2], [1 2])`` returned 3."""
    assert "length of X" in error_of(it, "trapz([0 1 2], [1 2])")


def test_all_and_any_of_a_matrix_work_down_the_columns(it):
    """``all`` and ``any`` of a matrix returned one scalar for the whole
    matrix; ``all(zeros(0,3))`` was 1 and ``all('')`` 0."""
    run(it, "a = all([1 1; 0 1]); b = any([0 0; 0 1]); c = all(zeros(0,3));"
            "d = all(''); e = any(''); f = all([1 2 3]); g = any([0; 0]);"
            "h = all(all([1 1; 1 0])); k = class(all([1 1; 0 1]));")
    assert _numbers(val(it, "a")).tolist() == [0, 1]
    assert _numbers(val(it, "b")).tolist() == [0, 1]
    assert _numbers(val(it, "c")).tolist() == [1, 1, 1]
    assert [bool(val(it, n)) for n in "defgh"] == [True, False, True, False,
                                                  False]
    assert val(it, "k") == "logical"


def test_interp1_rejects_repeated_sample_points(it):
    """``interp1([1 2 2 3], ..., 2)`` picked one of the two values at 2."""
    assert "unique" in error_of(
        it, "interp1([1 2 2 3], [10 20 30 40], 2)")


def test_optimisers_reject_a_vector_valued_function(it):
    """``fminsearch(@(p) p, [1 2])`` ran off to about 1e43; ``fzero`` read
    only the first element."""
    assert "scalar" in error_of(it, "fminsearch(@(p) p, [1 2])")
    assert "scalar" in error_of(it, "fzero(@(x) [x x], 1)")
    run(it, "p = fminsearch(@(p) sum((p - [1 2]).^2), [0 0]);")
    assert _numbers(val(it, "p")).tolist() == pytest.approx([1, 2],
                                                            abs=1e-3)


def test_findpeaks_takes_vectors_and_known_options_only(it):
    """A matrix was flattened, and an unknown option was ignored."""
    assert "vector" in error_of(it, "findpeaks([1 3 2 5 1; 1 2 3 4 5])")
    assert "'Foo'" in error_of(it, "findpeaks([1 3 1], 'Foo', 2)")
    run(it, "[p, l] = findpeaks([1 3 2 5 1], 'MinPeakHeight', 4);")
    assert (val(it, "p"), val(it, "l")) == (5, 4)

def test_ode45_says_which_options_it_ignores(it):
    """An unsupported option (here ``NonNegative``) was dropped silently."""
    results = it.run_script(
        "[t, y] = ode45(@(t, y) -y, [0 1], 1, "
        "odeset('NonNegative', 1, 'RelTol', 1e-6));", "matlab")
    out = "".join(r.output or "" for r in results)
    assert "'NonNegative'" in out and "RelTol" not in out


def test_nan_and_inf_take_dimensions_and_a_class(it):
    """Only the scalar worked: ``nan(2)`` failed with "Index exceeds"."""
    run(it, "a = nan(2); sa = size(a); b = NaN(1, 3); c = inf(2, 'single');"
            "cc = class(c); d = nan('like', 1); e = nan; f = -Inf;")
    assert _numbers(val(it, "sa")).tolist() == [2, 2]
    assert np.isnan(_numbers(val(it, "a"))).all()
    assert _numbers(val(it, "b")).size == 3
    assert val(it, "cc") == "single"
    assert math.isnan(val(it, "d")) and math.isnan(val(it, "e"))
    assert val(it, "f") == -math.inf
    assert "double" in error_of(it, "nan(2, 'int8')")


def _function_file(tmp_path, name, body):
    (tmp_path / f"{name}.m").write_text(body)
    return str(tmp_path).replace("\\", "/")


def test_clear_in_a_function_clears_only_the_function(it, tmp_path):
    """``clear`` in a function did nothing to the function's variables and
    deleted the caller's base-workspace variables of the same name."""
    _function_file(tmp_path, "f1", "function r = f1()\n"
                   "x = 1; clear x; r = exist('x');\nend\n")
    _function_file(tmp_path, "f2", "function r = f2()\n"
                   "y = 2; clear; r = exist('y');\nend\n")
    folder = _function_file(tmp_path, "f3", "function r = f3()\n"
                            "a = 1; b = 2; clearvars -except b;\n"
                            "r = [exist('a') exist('b')];\nend\n")
    run(it, f"addpath('{folder}'); x = 5; y = 6; a = f1(); b = f2(); "
            "c = f3();")
    assert (val(it, "a"), val(it, "b")) == (0, 0)
    assert _numbers(val(it, "c")).tolist() == [0, 1]
    assert (val(it, "x"), val(it, "y")) == (5, 6)


def test_a_name_cleared_in_a_function_reads_as_matlab_does(it, tmp_path):
    """After ``clear``, a function's variable is undefined and a hidden
    constant is back."""
    _function_file(tmp_path, "g1", "function r = g1()\n"
                   "pi = 3; clear pi; r = pi;\nend\n")
    folder = _function_file(tmp_path, "g2", "function r = g2()\n"
                            "x = 1; clear x; r = x;\nend\n")
    run(it, f"addpath('{folder}'); p = g1();")
    assert val(it, "p") == pytest.approx(math.pi)
    assert "Unrecognized function or variable 'x'" in error_of(it, "g2()")


# ──────────────────────────────────────────────────────────────
#  Outputs a function never assigns
# ──────────────────────────────────────────────────────────────

def _not_assigned(out, fn):
    return (f'Output argument "{out}" (and possibly others) not assigned a '
            f'value in the execution with "{fn}" function.')


def test_an_unassigned_output_is_an_error_not_an_empty(it, tmp_path):
    """``r = f()`` gave ``r = []`` when ``f`` never set ``r``."""
    _function_file(tmp_path, "u1", "function r = u1()\nend\n")
    _function_file(tmp_path, "u2", "function [a, b] = u2()\na = 1;\nend\n")
    folder = _function_file(tmp_path, "u3", "function r = u3()\n"
                            "r = 1; clear r;\nend\n")
    run(it, f"addpath('{folder}');")
    assert _not_assigned("r", "u1") in error_of(it, "x = u1();")
    assert _not_assigned("r", "u1") in error_of(it, "disp(u1())")
    assert _not_assigned("b", "u2") in error_of(it, "[p, q] = u2();")
    assert _not_assigned("r", "u3") in error_of(it, "x = u3();")


def test_an_unassigned_output_nobody_asked_for_is_fine(it, tmp_path):
    """With no output requested, MATLAB does not mind; nor when only the
    assigned outputs are asked for."""
    folder = _function_file(tmp_path, "u4",
                            "function [a, b] = u4()\na = 7;\nend\n")
    _function_file(tmp_path, "u5", "function r = u5()\nend\n")
    run(it, f"addpath('{folder}'); u5(); u5; x = u4();")
    assert val(it, "x") == 7


def test_unassigned_outputs_in_subfunctions_and_varargout(it, tmp_path):
    folder = _function_file(tmp_path, "u6", "function r = u6()\n"
                            "r = helper();\nend\n"
                            "function q = helper()\nend\n")
    _function_file(tmp_path, "u7", "function [a, varargout] = u7()\n"
                   "varargout{1} = 2;\nend\n")
    run(it, f"addpath('{folder}');")
    assert _not_assigned("q", "helper") in error_of(it, "x = u6();")
    assert _not_assigned("a", "u7") in error_of(it, "[p, q] = u7();")


def test_an_unassigned_method_output_is_an_error(it, tmp_path):
    folder = _function_file(tmp_path, "UCls", "classdef UCls\n"
                            "methods\n"
                            "function r = m(obj)\nend\n"
                            "end\nend\n")
    run(it, f"addpath('{folder}'); o = UCls();")
    assert "not assigned a value" in error_of(it, "x = o.m();")
    run(it, "o.m();")


# ──────────────────────────────────────────────────────────────
#  [c{:}] over structs, single + integer
# ──────────────────────────────────────────────────────────────

def test_concatenating_a_cell_of_structs_gives_a_struct_array(it):
    """``[c{:}]`` with structs inside gave back a cell."""
    run(it, "c = {struct('a', 1), struct('a', 2)}; s = [c{:}]; "
            "k = class(s); n = numel(s); v = s(2).a;")
    assert val(it, "k") == "struct"
    assert val(it, "n") == 2
    assert val(it, "v") == 2


def test_concatenating_structs_gives_a_struct_array(it):
    """``[s, t]`` of two structs also gave a cell (``StructArray`` built
    its result with ``Cell``'s constructor), and ``s = []; s = [s, t]``
    kept the ``[]`` as an element."""
    run(it, "a = struct('a', 1); b = struct('a', 2); s = [a, b]; "
            "k = class(s); t = [a; b]; d = size(t); "
            "g = []; g = [g, a]; g = [g, b]; n = size(g); w = g(2).a;")
    assert val(it, "k") == "struct"
    assert _numbers(val(it, "d")).tolist() == [2, 1]
    assert _numbers(val(it, "n")).tolist() == [1, 2]
    assert val(it, "w") == 2
    assert "Names of fields in structure arrays being concatenated do "         "not match." in error_of(it, "[struct('a', 1), struct('b', 2)]")


def test_single_plus_an_integer_is_an_error(it):
    """MATLAB only combines an integer with a double scalar, never a
    single."""
    msg = "Integers can only be combined with integers of the same class"
    assert msg in error_of(it, "single(1) + int8(1)")
    assert msg in error_of(it, "int16(2) .* single([1 2])")


# ──────────────────────────────────────────────────────────────
#  Text taken for text where MATLAB takes its codes
# ──────────────────────────────────────────────────────────────

def test_char_arithmetic_is_on_codes_not_text(it):
    """``'abc' * 2`` repeated the text and ``'ab' + 'cd'`` joined it."""
    run(it, "a = 'abc' * 2; b = 'ab' + 'cd';")
    assert _numbers(val(it, "a")).tolist() == [194, 196, 198]
    assert _numbers(val(it, "b")).tolist() == [196, 198]


def test_char_of_a_cell_is_a_char_matrix(it):
    """``char({'a', 'bcd'})`` printed the cell's display text as one row."""
    run(it, "x = char({'a', 'bcd'}); s = size(x); r = x(2, :); "
            "y = size(char(['ab'; 'cd']));")
    assert _numbers(val(it, "s")).tolist() == [2, 3]
    assert val(it, "r") == "bcd"
    assert _numbers(val(it, "y")).tolist() == [2, 2]


def test_flipping_a_cell_keeps_it_a_cell(it):
    """``fliplr({1, 'x'})`` gave a numeric array."""
    run(it, "c = fliplr({1, 'x'}); k = class(c); f = c{1}; "
            "d = flipud({1; 2}); g = d{1};")
    assert val(it, "k") == "cell"
    assert val(it, "f") == "x"
    assert val(it, "g") == 2


# ──────────────────────────────────────────────────────────────
#  Found by the edge probe, step 3: answers where MATLAB has an error
#  or a different value
# ──────────────────────────────────────────────────────────────

def test_ss_of_a_matrix_is_a_static_gain_model(it):
    """``ss(3)`` gave the number 3 back, so ``class(ss(3))`` was 'double'."""
    run(it, "k = class(ss(3)); G = ss([1 2;3 4]); s = size(G); "
            "c = class(G); h = class(tf(2));")
    assert val(it, "k") == "ss"
    assert val(it, "c") == "ss"
    assert _numbers(val(it, "s")).tolist() == [2, 2]
    assert val(it, "h") == "tf"


def test_an_unknown_norm_type_is_refused(it):
    """``norm(x, 'abc')`` quietly gave the 2-norm."""
    assert "norm type" in error_of(it, "norm([3 4], 'abc')")


def test_struct_wants_names_and_values_in_pairs(it):
    """``struct('a')`` quietly made a struct with no fields."""
    assert "must come in pairs" in error_of(it, "s = struct('a');")


@pytest.mark.parametrize("code, words", [
    ("v = [5 6]; x = v({1});", "Unable to use a value of type cell as an "
                               "index."),
    ("x = 'abc' + {1};", "Operator is not supported for operands of type "
                         "'cell'."),
    ("x = ~{1};", "Operator '~' is not supported for operands of type "
                  "'cell'."),
])
def test_a_cell_is_not_read_as_its_contents(it, code, words):
    """``v({1})`` indexed with 1, ``'abc' + {1}`` added 1 and ``~{1}`` was
    0: numpy read the cell as the array of its contents."""
    assert words in error_of(it, code)


# ──────────────────────────────────────────────────────────────
#  Runtime leftovers of the edge probe (2026-11-29)
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("source", [
    "if struct('a',1), disp(1), end",
    "while struct('a',1), break, end",
    "x = struct('a',1) && 1;",
    "x = 0 || struct('a',1);",
])
def test_a_struct_is_not_a_condition(it, source):
    """MATLAB cannot convert a struct to logical; Evans ran the branch."""
    assert "Conversion to logical from struct" in error_of(it, source)


def test_diff_takes_a_dimension(it):
    run(it, "A = [1 2; 4 8; 9 9]; a = diff(A, 1, 2); b = diff(A, 1, 1);"
            " c = diff([1 4 9 16], 2, 2); d = diff([1 4 9], 1, 3);")
    assert val(it, "a").tolist() == [[1], [4], [0]]
    assert val(it, "b").tolist() == [[3, 6], [5, 1]]
    assert np.ravel(val(it, "c")).tolist() == [2, 2]
    assert np.size(val(it, "d")) == 0


@pytest.mark.parametrize("call, shape", [
    ("cell(2, 0)", [2, 0]), ("cell(0, 3)", [0, 3]), ("cell(0)", [0, 0]),
    ("cell(2, 3)", [2, 3]),
])
def test_an_empty_cell_keeps_its_size(it, call, shape):
    run(it, f"s = size({call}); e = isempty({call});")
    assert np.ravel(val(it, "s")).tolist() == shape
    assert bool(val(it, "e")) == (0 in shape)


def test_an_empty_cell_prints_its_size(it):
    results = it.run_script("c = cell(2, 0)", "matlab")
    assert "2×0 empty cell array" in results[0].output


def test_relational_operators_take_two_integer_classes(it):
    run(it, "a = int16(2) > int8(1); b = int8([1 2 3]) == int16([1 5 3]);"
            " c = int64(9007199254740993) > uint64(9007199254740992);"
            " d = int8(-1) < uint8(1);")
    assert bool(val(it, "a"))
    assert val(it, "b").tolist() == [True, False, True]
    assert bool(val(it, "c")) and bool(val(it, "d"))
    # Arithmetic between two integer classes is still an error.
    assert "integer classes" in error_of(it, "int16(2) + int8(1)")


def test_ss_expands_a_scalar_d(it):
    run(it, "G = ss([1 0;0 2], [1;1], [1 0;0 1], 0); [a,b,c,d] = ssdata(G);"
            " H = ss(1, [1 1], [1;1], 0); [~,~,~,e] = ssdata(H);")
    assert val(it, "d").shape == (2, 1)
    assert val(it, "e").shape == (2, 2)
    assert not np.any(val(it, "e"))

# ──────────────────────────────────────────────────────────────
#  Comma-separated lists stored whole; bode's shape; string(datetime)
# ──────────────────────────────────────────────────────────────

def test_x_equals_a_struct_array_field_keeps_the_first_value(it):
    """``x = s.a`` stored the Python tuple ``(1, 2)``; MATLAB keeps 1, and
    stops when the list is empty. Lists still expand where they should."""
    run(it, "s = struct('a', {1, 2}); x = s.a; c = {5, 6}; y = c{:};")
    assert val(it, "x") == 1
    assert val(it, "y") == 5
    msg = error_of(it, "e = struct('a', {}); x = e.a;")
    assert "Insufficient number of outputs" in msg
    run(it, "v = [s.a]; w = {s.a}; [p, q] = s.a; m = max(s.a);")
    assert _numbers(val(it, "v")).tolist() == [1, 2]
    assert len(val(it, "w")) == 2
    assert (val(it, "p"), val(it, "q"), val(it, "m")) == (1, 2, 2)


def test_bode_magnitude_and_phase_are_ny_nu_n(it):
    """``[mag, ph] = bode(G, w)`` is ny×nu×N, as ``freqresp`` is: 1×1×3 for
    a SISO model at three frequencies, not 1×3."""
    run(it, "G = tf(1, [1 1]); [mag, ph] = bode(G, [0.5 1 2]); "
            "sm = size(mag); sp = size(ph); sq = size(squeeze(mag)');")
    assert _numbers(val(it, "sm")).tolist() == [1, 1, 3]
    assert _numbers(val(it, "sp")).tolist() == [1, 1, 3]
    assert _numbers(val(it, "sq")).tolist() == [1, 3]
    assert _numbers(val(it, "mag")).ravel() == pytest.approx(
        1 / np.sqrt(1 + np.array([0.25, 1, 4])))


def test_string_of_a_datetime_is_a_string_in_the_format_given(it):
    """``string(datetime(2024,1,31))`` was a char, and ``fmt`` was ignored by
    ``string(d, fmt)`` and ``char(d, fmt)``."""
    run(it, "d = datetime(2024, 1, 31); a = string(d); "
            "b = string(d, 'yyyy-MM-dd'); c = char(d, 'yyyy-MM-dd'); "
            "ka = class(a); kb = class(b); kc = class(c);")
    assert val(it, "ka") == "string" and val(it, "kb") == "string"
    assert val(it, "kc") == "char"
    assert str(val(it, "a")) == "31-Jan-2024"
    assert str(val(it, "b")) == "2024-01-31"
    assert val(it, "c") == "2024-01-31"


# ──────────────────────────────────────────────────────────────
#  Empty cells keep their size; char of datetimes; MIMO frequency outputs
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("code, shape", [
    ("cell(2, 0)'", [0, 2]),
    ("[cell(2, 0), cell(2, 0)]", [2, 0]),
    ("[cell(2, 0); cell(2, 0)]", [4, 0]),
    ("[cell(0, 3); cell(0, 3)]", [0, 3]),
    ("[cell(0, 3), cell(0, 3)]", [0, 6]),
    ("reshape(cell(2, 0), 0, 2)", [0, 2]),
    ("reshape(cell(2, 0), [0 5])", [0, 5]),
    ("c(:, [])", [2, 0]),
    ("c(1, :)", [1, 0]),
    ("c(:)", [0, 1]),
])
def test_an_empty_cell_keeps_its_size_through_operations(it, code, shape):
    """``cell(2, 0)'`` and ``[c, c]`` were 0×0; MATLAB gives 0×2 and 2×0."""
    run(it, f"c = cell(2, 0); s = size({code}); e = isempty({code}); "
            f"n = numel({code});")
    assert np.ravel(val(it, "s")).tolist() == shape
    assert bool(val(it, "e")) and val(it, "n") == 0


def test_a_transposed_empty_cell_prints_its_size(it):
    results = it.run_script("c = cell(2, 0); d = c'", "matlab")
    assert "0×2 empty cell array" in results[-1].output


def test_char_of_a_datetime_array_is_a_padded_char_matrix(it):
    """``char(d)`` of an array was a cell; MATLAB has one row per element."""
    run(it, "d = [datetime(2024,1,31) datetime(2024,2,1)]; "
            "x = char(d); s = size(x); k = class(x); y = string(d); "
            "sy = size(y); t = [seconds(5) minutes(2)]; z = char(t); "
            "sz = size(z);")
    assert val(it, "k") == "char"
    assert _numbers(val(it, "s")).tolist() == [2, 11]
    assert _numbers(val(it, "sy")).tolist() == [1, 2]
    assert _numbers(val(it, "sz")).tolist() == [2, 7]
    assert val(it, "z").rows == ["5 sec  ", "120 sec"]
    run(it, "one = char(datetime(2024,1,31));")
    assert val(it, "one") == "31-Jan-2024"


@pytest.mark.parametrize("fn", ["bode", "nyquist", "nichols"])
def test_frequency_outputs_of_a_mimo_model_are_ny_nu_n(it, fn):
    """``[m, p] = bode(G, w)`` of a 2×2 model crashed; MATLAB: 2×2×N."""
    run(it, "G = ss([-1 0; 0 -2], eye(2), eye(2), 0); w = [1 2 3]; "
            f"[m, p, ww] = {fn}(G, w); sm = size(m); sp = size(p); "
            f"H = freqresp(G, w);")
    assert _numbers(val(it, "sm")).tolist() == [2, 2, 3]
    assert _numbers(val(it, "sp")).tolist() == [2, 2, 3]
    assert _numbers(val(it, "ww")).ravel().tolist() == [1, 2, 3]
    m, p = np.asarray(val(it, "m")), np.asarray(val(it, "p"))
    h = np.asarray(val(it, "H"))
    if fn == "bode":
        assert m == pytest.approx(np.abs(h))
        assert m[0, 1, :] == pytest.approx(0.0)
        assert m[1, 1, :] == pytest.approx(1 / np.sqrt(4 + np.array([1, 4, 9])))
    elif fn == "nyquist":
        assert m == pytest.approx(h.real)
        assert p == pytest.approx(h.imag)


@pytest.mark.parametrize("fn", ["bode", "nyquist", "nichols"])
def test_plotting_a_mimo_frequency_response_is_refused_clearly(it, fn):
    run(it, "G = ss([-1 0; 0 -2], eye(2), eye(2), 0);")
    msg = error_of(it, f"{fn}(G)")
    assert "MIMO" in msg and "not supported" in msg
    run(it, f"[m, p, w] = {fn}(G); sm = size(m);")     # no automatic grid
    assert _numbers(val(it, "sm")).tolist()[:2] == [2, 2]


# ──────────────────────────────────────────────────────────────
#  Empty cells keep their size, the rest (2026-11-29): repmat, cat, sort,
#  circshift, flip, cellfun/arrayfun, N-D empties and mismatched joins
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("code, shape", [
    ("repmat(c, 2, 3)", [4, 0]),
    ("repmat(c, 1, 1)", [2, 0]),
    ("repmat(d, 2, 2)", [0, 6]),
    ("repmat(cell(0, 0), 2, 3)", [0, 0]),
    ("repmat({1}, 0, 2)", [0, 2]),
    ("repmat(c, [2 3])", [4, 0]),
    ("cat(1, c, c)", [4, 0]),
    ("cat(2, c, c)", [2, 0]),
    ("cat(1, d, d)", [0, 3]),
    ("cat(2, d, d)", [0, 6]),
    ("sort(c)", [2, 0]),
    ("sort(d)", [0, 3]),
    ("sort(c, 2, 'descend')", [2, 0]),
    ("circshift(c, 1)", [2, 0]),
    ("circshift(d, [1 1])", [0, 3]),
    ("circshift(c, 1, 2)", [2, 0]),
    ("flip(c)", [2, 0]),
    ("fliplr(c)", [2, 0]),
    ("flipud(c)", [2, 0]),
    ("flip(d)", [0, 3]),
    ("cellfun(@(x) x, c, 'UniformOutput', false)", [2, 0]),
    ("cellfun(@numel, d, 'UniformOutput', false)", [0, 3]),
    ("arrayfun(@(x) {x}, zeros(2, 0), 'UniformOutput', false)", [2, 0]),
    ("n3(:, :, 1)", [2, 0]),
    ("n3(1, :, :)", [1, 0, 3]),
    ("n3(:, :, [1 3])", [2, 0, 2]),
    ("n3(:, :)", [2, 0]),
    ("n3(:)", [0, 1]),
    ("cat(3, c, c)", [2, 0, 2]),
    ("permute(n3, [2 1 3])", [0, 2, 3]),
    ("cell(0, 0)(:)", [0, 1]),
])
def test_an_empty_cell_keeps_its_size_in_the_rest_of_the_functions(
        it, code, shape):
    run(it, "c = cell(2, 0); d = cell(0, 3); n3 = cell(2, 0, 3); "
            f"q = {code}; s = size(q); e = isempty(q); n = numel(q);")
    assert np.ravel(val(it, "s")).tolist() == shape
    assert bool(val(it, "e")) and val(it, "n") == 0


@pytest.mark.parametrize("code", [
    "[cell(2, 0), {1}]", "[{1}, cell(2, 0)]", "[cell(2, 0); {1}]",
    "[cell(0, 3), {1}]", "[cell(0, 3); {1, 2}]", "[cell(2, 0), {1, 2}]",
    "cat(2, cell(2, 0), {1})", "cat(1, cell(2, 0), {1})",
    "[cell(2, 0), {1; 2; 3}]",
])
def test_joining_empty_cells_of_different_sizes_is_an_error(it, code):
    """MATLAB: "Dimensions of arrays being concatenated are not consistent."
    (It used to drop the empty cell and answer 1×1.)"""
    assert "not consistent" in error_of(it, f"q = {code};")


@pytest.mark.parametrize("code, shape", [
    ("[cell(2, 0), {1; 2}]", [2, 1]),
    ("[cell(1, 0), {1}]", [1, 1]),
    ("[cell(0, 0), {1}]", [1, 1]),
    ("[cell(0, 3); {1, 2, 3}]", [1, 3]),
    ("[{1}, []]", [1, 1]),
    ("[cell(2, 0), cell(2, 0), {1; 2}]", [2, 1]),
])
def test_joining_empty_cells_that_fit_is_not_an_error(it, code, shape):
    run(it, f"q = {code}; s = size(q);")
    assert np.ravel(val(it, "s")).tolist() == shape


def test_repmat_of_a_cell_is_a_cell(it):
    """``repmat({1, 2}, 2, 2)`` came back a numeric 2×4 matrix."""
    run(it, "q = repmat({1, 'a'}, 2, 2); k = class(q); s = size(q); "
            "w = q{2, 4};")
    assert val(it, "k") == "cell"
    assert np.ravel(val(it, "s")).tolist() == [2, 4]
    assert val(it, "w") == "a"
    run(it, "t = repmat(struct('a', 1), 1, 3); k2 = class(t); n = numel(t);")
    assert val(it, "k2") == "struct" and val(it, "n") == 3
    run(it, "u = repmat(\"ab\", 2, 2); k3 = class(u); s3 = size(u);")
    assert val(it, "k3") == "string"
    assert np.ravel(val(it, "s3")).tolist() == [2, 2]


def test_sort_of_a_cellstr_sorts_it(it):
    """``sort({'b', 'a'})`` came back a char array of 'a', 'b'."""
    run(it, "[s, i] = sort({'b', 'a', 'c', 'a'}); k = class(s); "
            "t = sort({'b'; 'a'}, 'descend'); [~, j] = sort({'b', 'a', "
            "'c', 'a'}, 'descend'); m = sort({'b', 'a'; 'a', 'z'});")
    assert val(it, "k") == "cell"
    assert list(val(it, "s")) == ["a", "a", "b", "c"]
    assert np.ravel(val(it, "i")).tolist() == [2, 4, 1, 3]
    assert list(val(it, "t")) == ["b", "a"]
    assert np.ravel(val(it, "j")).tolist() == [3, 1, 2, 4]
    assert list(val(it, "m")) == ["a", "b", "a", "z"]       # column by column
    assert "character vectors" in error_of(it, "sort({1, 2})")


def test_circshift_of_a_cell_is_a_cell(it):
    """``circshift({1, 2, 3}, 1)`` came back a numeric array."""
    run(it, "q = circshift({1, 2, 3}, 1); k = class(q); "
            "r = circshift({1, 2; 3, 4}, 1, 2);")
    assert val(it, "k") == "cell"
    assert [float(v) for v in val(it, "q")] == [3, 1, 2]
    assert [float(v) for v in val(it, "r")] == [2, 4, 1, 3]   # column-major


def test_an_empty_cell_prints_its_size_after_repmat_and_cellfun(it):
    results = it.run_script("c = cell(2, 0); a = repmat(c, 1, 3); "
                            "b = cellfun(@(x) x, c, 'UniformOutput', false)",
                            "matlab")
    assert "2×0 empty cell array" in results[-1].output
    results = it.run_script("a", "matlab")
    assert "2×0 empty cell array" in results[-1].output


# ── 2026-11-29, Phase 0: a char 0 and sized empties in a join ─────────

def test_a_char_zero_survives_indexing(it):
    """``t = 'ab'; t(5) = 'e'; t(3)`` came back empty, not ``char(0)``."""
    run(it, "t = 'ab'; t(5) = 'e'; z = t(3); n = numel(z); d = double(z); "
            "w = t(3:4); dw = double(w); dt = double(t); L = length(t); "
            "u = [t char(0)]; Lu = length(u); c = char([65 0 66]); "
            "dc = double(c); lc = length(c); dd = double(t(2:3));")
    assert val(it, "n") == 1
    assert float(val(it, "d")) == 0
    assert np.ravel(val(it, "dw")).tolist() == [0, 0]
    assert np.ravel(val(it, "dt")).tolist() == [97, 98, 0, 0, 101]
    assert val(it, "L") == 5
    assert val(it, "Lu") == 6
    assert np.ravel(val(it, "dc")).tolist() == [65, 0, 66]
    assert val(it, "lc") == 3
    assert np.ravel(val(it, "dd")).tolist() == [98, 0]


def test_a_sized_numeric_empty_in_a_join_must_agree(it):
    """``[zeros(2, 0), 1]`` answered 1; the row counts differ."""
    msg = "Dimensions of arrays being concatenated are not consistent."
    assert msg in error_of(it, "x = [zeros(2, 0), 1]")
    assert msg in error_of(it, "x = [zeros(0, 3); 1]")
    assert msg in error_of(it, "x = [zeros(0, 3), 1]")
    assert msg in error_of(it, "x = horzcat(zeros(2, 0), 1)")
    assert msg in error_of(it, "x = vertcat(zeros(0, 3), 1)")
    assert msg in error_of(it, "x = cat(2, zeros(2, 0), 1)")


def test_numeric_empties_that_agree_still_join(it):
    run(it, "a = [zeros(2, 0), ones(2, 1)]; b = [zeros(0, 3); ones(1, 3)]; "
            "c = [zeros(1, 0), 5]; d = [[], 1, []]; e = [1, 2; []]; "
            "f = [[], 3]; g = horzcat([], 4); sa = size(a); sb = size(b);")
    assert np.ravel(val(it, "sa")).tolist() == [2, 1]
    assert np.ravel(val(it, "sb")).tolist() == [1, 3]
    assert val(it, "c").tolist() == [5]
    assert val(it, "d").tolist() == [1]
    assert np.ravel(val(it, "e")).tolist() == [1, 2]
    assert np.ravel(val(it, "f")).tolist() == [3]
    assert np.ravel(val(it, "g")).tolist() == [4]


# ── 2026-11-29, Phase 0: a 1×0 is not a 0×0 ───────────────────────────

def test_a_one_by_zero_keeps_its_size(it):
    """``zeros(1, 0)`` and a row picked by an empty mask were 0×0."""
    run(it, "x = [1 2 3]; a = zeros(1, 0); b = ones(1, 0); c = nan(1, 0); "
            "d = rand(1, 0); e = true(1, 0); f = repmat(1, 1, 0); "
            "g = reshape([], 1, 0); h = x(x > 9); i = find(x > 9); "
            "j = x(1, []); k = x(1:0); l = x([]); m = find([0; 0]); "
            "n = find(5 > 9); o = [h, []]; p = [h, 4];")
    for name in "abcdefghijk":
        assert eval_size(it, name) == [1, 0], name
    assert eval_size(it, "l") == [0, 0]
    assert eval_size(it, "m") == [0, 1]
    assert eval_size(it, "n") == [0, 0]
    assert eval_size(it, "o") == [1, 0]
    assert np.ravel(val(it, "p")).tolist() == [4]


def eval_size(it, name):
    run(it, f"zz = size({name});")
    return np.ravel(val(it, "zz")).tolist()


def test_a_one_by_zero_in_a_vertical_join_stops(it):
    msg = "Dimensions of arrays being concatenated are not consistent."
    assert msg in error_of(it, "x = [zeros(1, 0); 5]")
    assert msg in error_of(it, "x = vertcat(zeros(1, 0), 5)")
    assert msg in error_of(it, "x = [1 2 3]; y = [x(x > 9); 5]")
    run(it, "a = [zeros(1, 0); zeros(1, 0)]; s = size(a); "
            "b = [zeros(1, 0), 2]; c = [1:0, 2]; d = [zeros(1, 0); []];")
    assert np.ravel(val(it, "s")).tolist() == [2, 0]
    assert np.ravel(val(it, "b")).tolist() == [2]
    assert np.ravel(val(it, "c")).tolist() == [2]


def test_nd_cat_skips_only_a_zero_by_zero(it):
    msg = "Dimensions of arrays being concatenated are not consistent."
    assert msg in error_of(it, "x = cat(3, zeros(2, 0), ones(2, 1))")
    assert msg in error_of(it, "x = cat(1, zeros(1, 0), 5)")
    run(it, "a = cat(3, [], ones(2)); b = cat(1, zeros(0, 3), ones(1, 3)); "
            "sa = size(a); sb = size(b);")
    assert np.ravel(val(it, "sa")).tolist() == [2, 2]
    assert np.ravel(val(it, "sb")).tolist() == [1, 3]


# ──────────────────────────────────────────────────────────────
#  ODE options: Events, Mass, Jacobian were named in a warning and dropped
# ──────────────────────────────────────────────────────────────

def test_ode45_terminal_event_stops_at_the_ground(it):
    """
    A ball dropped from h = 10 m hits the ground at sqrt(2h/g); the solver
    ran on to the end of tspan instead, through the floor.
    """
    run(it, "g = 9.81; h = 10;\n"
            "ev = @(t, y) deal(y(1), 1, -1);\n"
            "opts = odeset('Events', ev, 'RelTol', 1e-9, 'AbsTol', 1e-10);\n"
            "[t, y, te, ye, ie] = ode45(@(t, y) [y(2); -g], [0 5], "
            "[h; 0], opts);")
    want = math.sqrt(2 * 10 / 9.81)
    assert val(it, "te").ravel() == pytest.approx([want], abs=1e-6)
    assert val(it, "t")[-1, 0] == pytest.approx(want, abs=1e-6)
    assert val(it, "y")[-1, 0] == pytest.approx(0, abs=1e-6)
    assert val(it, "ye").ravel() == pytest.approx([0, -9.81 * want],
                                                  abs=1e-5)
    assert val(it, "ie").ravel().tolist() == [1]
    assert val(it, "te").shape == (1, 1) and val(it, "ye").shape == (1, 2)


def test_ode_event_direction_filters_the_crossings(it):
    """Zeros of sin: all at k*pi, only rising ones at 2*k*pi, falling at odd."""
    run(it, "f = @(t, y) cos(t);\n"
            "o0 = odeset('Events', @(t, y) deal(y, 0, 0), 'RelTol', 1e-9, "
            "'AbsTol', 1e-10);\n"
            "o1 = odeset('Events', @(t, y) deal(y, 0, 1), 'RelTol', 1e-9, "
            "'AbsTol', 1e-10);\n"
            "o2 = odeset('Events', @(t, y) deal(y, 0, -1), 'RelTol', 1e-9, "
            "'AbsTol', 1e-10);\n"
            "[~, ~, a] = ode45(f, [0.5 10], sin(0.5), o0);\n"
            "[~, ~, b] = ode45(f, [0.5 10], sin(0.5), o1);\n"
            "[~, ~, c] = ode45(f, [0.5 10], sin(0.5), o2);")
    # y = sin(t): zeros at k*pi, rising at 2*pi, falling at pi and 3*pi
    assert val(it, "a").ravel() == pytest.approx(
        [math.pi * k for k in (1, 2, 3)], abs=1e-5)
    assert val(it, "b").ravel() == pytest.approx([math.pi * 2], abs=1e-5)
    assert val(it, "c").ravel() == pytest.approx(
        [math.pi, 3 * math.pi], abs=1e-5)


def test_ode45_event_struct_and_empty_outputs(it):
    run(it, "ev = @(t, y) deal(y(1) - 5, 0, 0);\n"
            "sol = ode45(@(t, y) 1, [0 3], 0, odeset('Events', ev));\n"
            "[t, y, te, ye, ie] = ode45(@(t, y) 1, [0 3], 0, "
            "odeset('Events', ev));\n"
            "[~, ~, e0] = ode45(@(t, y) 1, [0 3], 0);")
    assert val(it, "te").size == 0 and val(it, "ie").size == 0
    assert val(it, "sol").xe.size == 0
    assert val(it, "e0").size == 0


def test_ode45_event_with_tspan_vector_ends_at_the_event(it):
    run(it, "ev = @(t, y) deal(y - 0.5, 1, 0);\n"
            "[t, y, te] = ode45(@(t, y) 1, [0 0.25 0.75 1], 0, "
            "odeset('Events', ev));")
    assert val(it, "t").ravel() == pytest.approx([0, 0.25, 0.5], abs=1e-6)
    assert val(it, "te").ravel() == pytest.approx([0.5], abs=1e-6)


def test_ode45_mass_matrix_is_divided_out(it):
    """``M y' = f`` with M = diag([2 1]) is ``y' = [-y1/2; -y2]``."""
    run(it, "M = diag([2 1]); o = odeset('Mass', M, 'RelTol', 1e-8, "
            "'AbsTol', 1e-10);\n"
            "[t, y] = ode45(@(t, y) [-y(1); -y(2)], [0 1], [1; 1], o);\n"
            "[~, z] = ode45(@(t, y) [-y(1)/2; -y(2)], [0 1], [1; 1], "
            "odeset('RelTol', 1e-8, 'AbsTol', 1e-10));\n"
            "w = ode45(@(t, y) -y, [0 1], 1, odeset('Mass', @(t, y) 2));")
    y = val(it, "y")
    assert y[-1] == pytest.approx([math.exp(-0.5), math.exp(-1)], abs=1e-6)
    assert y[-1] == pytest.approx(val(it, "z")[-1], abs=1e-6)


def test_ode_time_dependent_mass_function(it):
    run(it, "o = odeset('Mass', @(t) 1 + t, 'StateDependence', 'none', "
            "'RelTol', 1e-9, 'AbsTol', 1e-11);\n"
            "[t, y] = ode45(@(t, y) 1, [0 1], 0, o);")
    # (1+t) y' = 1  ->  y = ln(1+t)
    assert val(it, "y")[-1, 0] == pytest.approx(math.log(2), abs=1e-7)


def test_ode_singular_mass_is_a_dae_error(it):
    msg = error_of(it, "ode45(@(t, y) [y(2); y(1)], [0 1], [1; 1], "
                       "odeset('Mass', [1 0; 0 0]));")
    assert "differential-algebraic" in msg


def test_ode15s_with_a_jacobian_matches_the_analytic_solution(it):
    """A stiff linear system y' = A y, A = [-1000 0; 1 -1]."""
    run(it, "A = [-1000 0; 1 -1];\n"
            "o = odeset('Jacobian', A, 'RelTol', 1e-8, 'AbsTol', 1e-10);\n"
            "[t, y] = ode15s(@(t, y) A*y, [0 1], [1; 0], o);\n"
            "o2 = odeset('Jacobian', @(t, y) A, 'RelTol', 1e-8, "
            "'AbsTol', 1e-10);\n"
            "[~, y2] = ode23s(@(t, y) A*y, [0 1], [1; 0], o2);\n"
            "[~, y3] = ode45(@(t, y) A*y, [0 1], [1; 0], o);")
    c = 1 / 999
    want = [math.exp(-1000), c * (math.exp(-1) - math.exp(-1000))]
    assert val(it, "y")[-1] == pytest.approx(want, abs=1e-6)
    assert val(it, "y2")[-1] == pytest.approx(want, abs=1e-6)
    assert val(it, "y3")[-1] == pytest.approx(want, abs=1e-3)   # ignored


def test_supported_ode_options_print_no_warning(it):
    results = it.run_script(
        "o = odeset('Events', @(t, y) deal(y, 0, 0), 'Mass', 1, "
        "'Jacobian', -1); [t, y] = ode15s(@(t, y) -y, [0 1], 1, o);",
        "matlab")
    assert not [r for r in results if r.error]
    assert all("ignores" not in r.output for r in results)


# ──────────────────────────────────────────────────────────────
#  The edge probe, step 4 (2026-11-29): inputs MATLAB accepts
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("call, text", [
    ("sprintf('%d', Inf)", "Inf"),
    ("sprintf('%d', -Inf)", "-Inf"),
    ("sprintf('%f', NaN)", "NaN"),
    ("sprintf('%5.1f|', Inf)", "  Inf|"),
    ("sprintf('%-6d|', -Inf)", "-Inf  |"),
    ("sprintf('%05d', Inf)", "  Inf"),
    ("sprintf('%+d', Inf)", "+Inf"),
    ("sprintf('%d,', [1 NaN Inf])", "1,NaN,Inf,"),
    ("mat2str([1 Inf NaN])", "[1 Inf NaN]"),
    ("mat2str(-Inf)", "-Inf"),
    ("mat2str(1+2i)", "1+2i"),
    ("mat2str([1+2i 3-1i])", "[1+2i 3-1i]"),
])
def test_sprintf_and_mat2str_spell_inf_and_nan_as_matlab(it, call, text):
    """``sprintf('%d', Inf)`` wrote ``inf`` (C's spelling), and ``mat2str``
    wrote ``[1 inf nan]`` and ``(1+2j)``."""
    run(it, f"x = {call};")
    assert val(it, "x") == text


def test_min_and_max_of_a_matrix_skip_nan(it):
    """``min([4 NaN; 1 5])`` was ``[1 NaN]``: NaN won along a column or row
    (a vector was right). MATLAB: ``[1 5]``."""
    run(it, "a = min([4 NaN; 1 5]); b = max([4 NaN; 1 5], [], 2); "
            "c = max([NaN NaN; NaN 5]); d = max(cat(3, [1 NaN], [NaN 2]), "
            "[], 3); e = max([1 NaN 3], [], 'omitnan');")
    assert np.ravel(val(it, "a")).tolist() == [1, 5]
    assert np.ravel(val(it, "b")).tolist() == [4, 5]
    c = np.ravel(val(it, "c"))
    assert np.isnan(c[0]) and c[1] == 5
    assert np.ravel(val(it, "d")).tolist() == [1, 2]
    assert val(it, "e") == 3
    run(it, "[m, i] = max([1 NaN 3], [], 'includenan');")
    assert np.isnan(val(it, "m")) and val(it, "i") == 2


def test_round_of_complex_and_text(it):
    """``round(2.5+3.5i)`` was 3 (the imaginary part dropped); MATLAB
    rounds both parts, and ``round('abc')`` is the codes."""
    run(it, "a = round(2.5+3.5i); b = round(-2.5-0.5i); c = round('abc');")
    assert val(it, "a") == 3 + 4j
    assert val(it, "b") == -3 - 1j
    assert np.ravel(val(it, "c")).tolist() == [97, 98, 99]


def test_polynomials_with_complex_coefficients(it):
    """``polyder`` and ``polyint`` read the coefficients as real numbers
    (the imaginary parts dropped, with a Python warning); ``roots`` and
    ``polyder`` of a complex scalar errored."""
    run(it, "a = polyder([1+1i 2 3]); b = polyder([1+1i 2], [1 1i]); "
            "c = polyint([1+1i 2]); d = polyint(2+1i); e = polyder(2+1i); "
            "f = roots(2+1i); g = roots([1 -3+1i 2]);")
    np.testing.assert_allclose(np.ravel(val(it, "a")), [2 + 2j, 2])
    np.testing.assert_allclose(np.ravel(val(it, "b")), [2 + 2j, 1 + 1j])
    np.testing.assert_allclose(np.ravel(val(it, "c")),
                               [0.5 + 0.5j, 2, 0])
    np.testing.assert_allclose(np.ravel(val(it, "d")), [2 + 1j, 0])
    assert val(it, "e") == 0
    assert np.size(val(it, "f")) == 0
    g = np.ravel(val(it, "g"))
    np.testing.assert_allclose(sorted(g, key=lambda z: z.real),
                               [0.6340 + 0.3660j, 2.3660 - 1.3660j],
                               atol=1e-4)


def test_int2str_of_nan_inf_and_text(it):
    run(it, "a = int2str(NaN); b = int2str(-Inf); c = int2str('a'); "
            "d = int2str([1.5 NaN 3]);")
    assert val(it, "a") == "NaN"
    assert val(it, "b") == "-Inf"
    assert val(it, "c") == "97"
    assert "NaN" in str(val(it, "d"))


def test_sort_of_a_char_matrix_sorts_its_columns(it):
    """``sort(['b'; 'a'])`` came back unsorted."""
    run(it, "a = sort(['bd'; 'ac']); b = sort(['bd'; 'ac'], 2, 'descend');")
    assert list(val(it, "a").rows) == ["ac", "bd"]
    assert list(val(it, "b").rows) == ["db", "ca"]


def test_inv_of_a_model_is_the_inverse_model(it):
    """``inv(tf(1, [1 1]))`` ended in numpy's "Cannot cast ufunc 'inv'
    input from dtype('O')"."""
    run(it, "g = inv(tf([1 1], [1 2])); [n, d] = tfdata(g, 'v'); "
            "h = inv(ss(-1, 1, 1, 2)); [a, b, c, dd] = ssdata(h);")
    assert np.ravel(val(it, "n")).tolist() == [1, 2]
    assert np.ravel(val(it, "d")).tolist() == [1, 1]
    assert float(np.ravel(val(it, "a"))[0]) == pytest.approx(-1.5)
    assert float(np.ravel(val(it, "dd"))[0]) == pytest.approx(0.5)
    assert "invertible" in error_of(it, "inv(ss(-1, 1, 1, 0))")
    assert "same number" in error_of(it, "inv(ss(-1, [1 1], 1, [0 0]))")


def test_mod_and_rem_refuse_complex_in_matlabs_words(it):
    """``mod(5+1i, 3)`` ended in numpy's "ufunc 'remainder' not
    supported"."""
    assert error_of(it, "mod(5+1i, 3)").endswith("Argument must be real.")
    assert error_of(it, "rem(7, 2+1i)").endswith("Argument must be real.")


# ──────────────────────────────────────────────────────────────
#  Edge probe, tier 2: MATLAB answers, Evans said NaN or refused
# ──────────────────────────────────────────────────────────────

def test_max_of_two_arrays_skips_nan(it):
    """``max(NaN, 1)`` was NaN. MATLAB skips NaN (``'omitnan'`` is the
    default for ``max`` and ``min``): 1. ``'includenan'`` brings NaN back."""
    run(it, "a = max(NaN, 1); b = min([1 NaN], [2 0]); "
            "c = max(NaN, 1, 'includenan'); d = max([1 NaN], [2 0]);")
    assert val(it, "a") == 1
    assert np.ravel(val(it, "b")).tolist() == [1, 0]
    assert np.isnan(val(it, "c"))
    assert np.ravel(val(it, "d")).tolist() == [2, 0]


def test_asin_and_acos_past_one_are_complex(it):
    """``asin(2)`` and ``acos(2)`` were NaN. MATLAB: ``1.5708 - 1.3170i``
    and ``0 + 1.3170i``; the negative side by oddness / ``acos = pi/2 -
    asin``."""
    run(it, "a = asin(2); b = acos(2); c = asin(-2); d = acos(-2); "
            "e = asin([0.5 1]);")
    assert val(it, "a") == pytest.approx(complex(math.pi / 2, -1.3169578969))
    assert val(it, "b") == pytest.approx(complex(0, 1.3169578969))
    assert val(it, "c") == pytest.approx(complex(-math.pi / 2, 1.3169578969))
    assert val(it, "d") == pytest.approx(complex(math.pi, -1.3169578969))
    assert np.ravel(val(it, "e")) == pytest.approx([math.asin(0.5),
                                                    math.pi / 2])
