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


def test_eig_of_two_matrices_with_symbols_or_a_singular_second_one():
    v = run("syms k m; A = [2*k -k; -k 2*k]; e = eig(A, [m 0; 0 m]); a = subs(e, [k m], [3 2]);"
            "b = double(sort(a)); [V, d] = eig(sym([2 1; 1 2]), [2 0; 0 1], 'vector');"
            "r = simplify(sym([2 1; 1 2])*V - [2 0; 0 1]*V*diag(d)); z = double(r);"
            "q = eig(diag([2 3 1]), [.64 .08 .24; .08 .02 .12; .24 .12 .9]);")
    np.testing.assert_allclose(np.ravel(v["b"]), [1.5, 4.5])
    np.testing.assert_allclose(np.asarray(v["z"], float), 0, atol=1e-12)
    q = np.sort(np.ravel(v["q"]))
    np.testing.assert_allclose(q[:2], [1.0504, 3.6411], rtol=1e-4)
    assert abs(q[2]) > 1e12


SYMS = "syms a b; A = [a 1 b; 4 b a]; S = [a b; b 2]; "


@pytest.mark.parametrize("code, wanted", [
    ("diag(S)", "[a; 2]"), ("diag([a b])", "[a 0; 0 b]"), ("fliplr(A)", "[b 1 a; a b 4]"),
    ("flipud(A)", "[4 b a; a 1 b]"), ("rot90(A)", "[b a; 1 b; a 4]"), ("flip([a b])", "[b a]"),
    ("reshape(A, 3, 2)", "[a b; 4 b; 1 a]"), ("triu(A)", "[a 1 b; 0 b a]"),
    ("circshift([a b 1], 1)", "[1 a b]"), ("permute(A, [2 1])", "A.'"),
    ("mean([a b])", "(a + b)/2"), ("mean(A)", "[(a + 4)/2 (b + 1)/2 (a + b)/2]"),
    ("trapz([a b])", "(a + b)/2"), ("polyval([a b], 2)", "2*a + b"),
    ("cumsum([a; b])", "[a; a + b]"), ("kron([1 a], [b 1])", "[b 1 a*b a]"),
    ("blkdiag(a, [b 1])", "[a 0 0; 0 b 1]"), ("toeplitz([a b])", "[a b; conj(b) a]"),
    ("toeplitz([a b], [1 2])", "[a 2; b a]"), ("hankel([a b], [1 2])", "[a b; b 2]"),
    ("hankel([a b])", "[a b; b 0]"), ("atan2([sym(1) 0], [1 1])", "[sym(pi)/4 0]"), ("toeplitz(sym([1 2i]))", "[1 2i; -2i 1]"),
    ("toeplitz([a b], [1 2 3])", "[a 2 3; b a 2]"),
    ("exp([log(sym(0)) log10(sym(0))])", "[0 0]"), ("max([sym(3) sym(7) sym(5)])", "sym(7)"), ("min(sym([4 2; 1 3]))", "sym([1 2])"),
    ("sort(sym([3 1 2]), 'descend')", "sym([3 2 1])"), ("factor(sym(12))", "sym([2 2 3])")])
def test_symbolic_arrays_change_shape_and_add_up(code, wanted):
    v = run(f"{SYMS} t = simplify({code} - ({wanted})); z = double(sum(abs(t(:))));"
            f" n = isequal(size({code}), size({wanted}));")
    assert v["z"] == 0 and v["n"]


def test_questions_about_symbolic_arrays():
    v = run(f"{SYMS} t = [istriu([a b; 0 a]), istriu(S), isdiag(S), issymmetric(S),"
            "issymmetric([a b]), any(sym([0 1])), all(sym([0 1])), logical(sym(3) > 2)];"
            "f = find([sym(3) > 2, sym(1) > 2, sym(5) > 1]); [m, at] = max(sym([3 7 5]));")
    assert list(np.ravel(v["t"])) == [1, 0, 0, 1, 0, 1, 0, 1]
    assert list(np.ravel(v["f"])) == [1, 3] and v["at"] == 2


@pytest.mark.parametrize("code", ["max([a b])", "sort([a b])", "median([a b])", "range([a b])",
                                  "find([a 0])", "meshgrid([a b])", "compan([a b])",
                                  "mean([a b; 1 2], 3)", "cumsum([a b], 0)",
                                  "sort(sym([1 2]), 'foo')", "mean([a b], 'omitnan')",
                                  "max(sym([1 5; 7 2]), [], [1 2])", "sum([a b; 1 2], [1 2])",
                                  "eig([a b; b a], 'foo')", "issymmetric([a b; b a], 'skew')",
                                  "dot([a b; 1 2], [a b; 1 2])", "xor(sym([1 0]), 0)"])
def test_what_symbols_cannot_answer_stops(code):
    assert not list(Interpreter().run_matlab(f"syms a b; {code}"))[-1].ok


def test_sort_down_keeps_equal_values_in_order():
    v = run("[t, p] = sort([1 2 2 NaN], 'descend'); [~, q] = sort([1 3; 1 3], 2, 'descend');"
            "k = [issymmetric([0 1; -1 0], 'skew'), issymmetric([1 2; 2 1], 'skew'),"
            "ishermitian([1i 2; -2 0], 'skew'), issymmetric([1 2; 2 1], 'nonskew')];")
    assert list(np.ravel(v["p"])) == [4, 2, 3, 1]
    assert np.asarray(v["q"]).tolist() == [[2, 1], [2, 1]]
    assert list(np.ravel(v["k"])) == [1, 0, 1, 1]


@pytest.mark.parametrize("x", ["datetime(2024, [3 1 3], 1)", "seconds([3 1 3])"])
def test_dates_sorted_down_keep_equal_ones_in_order(x):
    v = run(f"[t, p] = sort({x}, 'descend');")
    assert list(np.ravel(v["p"])) == [1, 3, 2]
