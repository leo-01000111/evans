"""Found while writing help pages: each page's examples were run and read."""

from __future__ import annotations

import numpy as np
import pytest

from evans import help as pages
from evans.console import Interpreter


def run(code):
    it = Interpreter()
    results = list(it.run_matlab(code))
    assert all(r.ok for r in results), results[-1].error
    return it.variables()


def test_log2_splits_a_number_into_fraction_and_exponent():
    v = run("[f, e] = log2([10 0 -8 Inf NaN 0.3]); [g, h] = log2(1024);"
            "c = class(log2(single(100)));")
    np.testing.assert_array_equal(np.ravel(v["f"]), [0.625, 0, -0.5, np.inf, np.nan, 0.6])
    np.testing.assert_array_equal(np.ravel(v["e"]), [4, 0, 4, 0, 0, -1])
    assert (v["g"], v["h"], v["c"]) == (0.5, 11, "single")


def test_rat_gives_a_row_of_text_for_each_number():
    v = run("a = rat([0.5 pi; 1e-3 2]); h = rat(0.5);"
            "[n, d] = rat([Inf NaN 0 -0.5 0.1]);")
    assert [r.rstrip() for r in v["a"].rows] == [
        "1 + 1/(-2)", "0 + 1/(1000)", "3 + 1/(7 + 1/(16))", "2"]
    assert v["h"] == "1 + 1/(-2)"
    np.testing.assert_array_equal(np.ravel(v["n"]), [1, 0, 0, -1, 1])
    np.testing.assert_array_equal(np.ravel(v["d"]), [0, 0, 1, 2, 10])


def test_a_family_shares_one_page():
    """``help tinv`` opens the page on distributions, and that page exists,
    names the function, and the function exists."""
    it = Interpreter()
    for name, topic in pages.SHARED.items():
        if pages.path(name).exists():           # its own page comes first
            assert pages.load(name).topic == name
            continue
        assert pages.path(topic).exists(), topic
        assert pages.load(name).topic == topic
        (r,) = it.run_matlab(f"known = exist('{name}');")
        assert r.ok and it.variables()["known"], name


def test_histcounts_says_which_bin_each_value_is_in():
    v = run("[n, e, b] = histcounts([1 2 2 3 5 6 7 NaN -1], [0 2 4 6]);")
    np.testing.assert_array_equal(np.ravel(v["n"]), [1, 3, 2])
    np.testing.assert_array_equal(np.ravel(v["b"]), [1, 2, 2, 2, 3, 3, 0, 0, 0])


def test_a_figure_with_nothing_in_it_can_be_asked_for_and_closed():
    v = run("f = figure; a = isgraphics(f); close(f); b = isgraphics(f);"
            "g = figure; plot(1:3); c = isgraphics(g); close(g); d = isgraphics(g);"
            "e = isgraphics(gcf); h = isgraphics(77);")
    assert [bool(v[k]) for k in "abcdeh"] == [True, False, True, False, True, False]


def test_zeros_poles_and_gain_are_properties_of_a_model():
    v = run("G = zpk(-1, [-2 -3], 5); a = G.K; b = G.Z{1}; c = sort(G.p{1});"
            "G.K = 7; d = dcgain(G); G.P = {[-1 -4]}; e = sort(pole(G)); f = G.k;"
            "M = zpk(0.5, [0.2 0.3], 2, 0.1); M.Z = 0.6; g = M.Ts; h = M.Z{1};")
    assert v["a"] == 5 and v["b"] == -1 and v["f"] == pytest.approx(7)
    np.testing.assert_allclose(np.ravel(v["c"]), [-3, -2])
    assert v["d"] == pytest.approx(7 / 6)
    np.testing.assert_allclose(np.ravel(v["e"]), [-4, -1])
    assert v["g"] == pytest.approx(0.1) and v["h"] == pytest.approx(0.6)


@pytest.mark.parametrize("code", [
    "a = [1 2 3]; a.T", "x = 5; x.real", "s = 'abc'; s.upper", "c = {1, 2}; c.rows",
    "G = tf(1,[1 1]); G.poles", "S = ss(-1,1,1,0); S.nstates", "x = int8(5); x.dtype"])
def test_values_do_not_show_the_attributes_python_gives_them(code):
    assert not list(Interpreter().run_matlab(code))[-1].ok


def test_a_model_name_and_pid_gains_in_any_case():
    v = run("G = tf(1,[1 1]); a = G.name; C = pid(1, 2, 3); b = C.kp; c = C.Kd;")
    assert v["a"] == "" and (v["b"], v["c"]) == (1, 3)


def test_analog_filters_give_b_as_long_as_a():
    v = run("[b, a] = butter(2, 10, 's'); [d, c] = butter(2, 10, 'high', 's');")
    np.testing.assert_allclose(np.ravel(v["b"]), [0, 0, 100])
    np.testing.assert_allclose(np.ravel(v["d"]), [1, 0, 0], atol=1e-12)
    assert np.size(v["a"]) == np.size(v["c"]) == 3


def test_eig_of_two_matrices():
    v = run("K = [2 -1; -1 2]; M = diag([1 2]); e = eig(K, M); [V, D] = eig(K, M);"
            "r = norm(K*V - M*V*D); n = norm(V'*M*V - eye(2));"
            "[W, d] = eig([1 2; 3 4], [0 1; -1 1], 'vector'); q = eig([1 0; 0 2], [1 0; 0 0]);"
            "[U, c] = eig([2 1; 1 2], 'vector'); m = eig([2 1; 1 2], 'matrix');")
    np.testing.assert_allclose(np.ravel(v["e"]), (3 + np.array([-1, 1]) * 3 ** 0.5) / 2)
    assert v["r"] < 1e-12 and v["n"] < 1e-12
    w, d = np.asarray(v["W"]), np.ravel(v["d"])
    a, b = np.array([[1, 2], [3, 4]]), np.array([[0, 1], [-1, 1]])
    np.testing.assert_allclose(a @ w, b @ w * d, atol=1e-12)
    np.testing.assert_allclose(np.max(abs(w.real) + abs(w.imag), axis=0), 1)
    assert sorted(np.ravel(v["q"])) == [1, np.inf]
    assert list(np.ravel(v["c"])) == [1, 3] and np.asarray(v["m"]).shape == (2, 2)
