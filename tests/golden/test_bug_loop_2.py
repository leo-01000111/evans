"""
Bug loop, round 2: the wrong answers and raw errors the round-1 hunt found
(tickets 101-155). Each test types MATLAB at the console and checks a value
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


def val(it, name):
    return it.namespace[name]


def out_of(it, source: str) -> str:
    return "".join(getattr(r, "output", "") or ""
                   for r in run(it, source))


def no_raw(msg: str) -> None:
    for bad in ("Error:", "AttributeError", "ValueError", "TypeError",
                "NotImplementedError", "IndexError", "OverflowError",
                "ControlMIMO", "object has no attribute", "numpy"):
        assert bad not in msg.replace("Error in line", ""), msg


# 149, 150: logical arithmetic is double
def test_logical_array_arithmetic_is_double(it):
    run(it, "a=[true true]; s=a+a; c=class(s); m=a.*a; p=a*a'; "
            "n=-[true false]; d=[true false]-[false true];")
    assert list(val(it, "s").ravel()) == [2, 2]
    assert val(it, "c") == "double"
    assert val(it, "p") == 2
    assert list(val(it, "n").ravel()) == [-1, 0]
    assert list(val(it, "d").ravel()) == [1, -1]
    assert np.asarray(val(it, "m")).dtype != bool


# 151: a char matrix compares element by element
def test_char_matrix_comparison(it):
    run(it, "a=['ab';'cd']=='a'; b=['ab';'cd']~='a'; "
            "c='abc'==['a';'b';'c']; d=['ab';'cd']>'b';")
    assert val(it, "a").tolist() == [[True, False], [False, False]]
    assert val(it, "b").tolist() == [[False, True], [True, True]]
    assert val(it, "c").shape == (3, 3) and val(it, "c").trace() == 3
    assert val(it, "d").tolist() == [[False, False], [True, True]]


# 111: end inside a function call inside an index
def test_end_inside_a_function_call_in_an_index(it):
    run(it, "x=1:10; a=x(round(end/2)); b=x(min(end,3)); "
            "c=x(ceil(end/2):end); d={1,2,3}; e=d{max(end-1,1)}; "
            "s.a=1:10; g=s.a(round(end/2)); x(round(end/2))=0; "
            "h=@(v) v(max(end-1,1)); k=h(1:5);")
    assert val(it, "a") == 5 and val(it, "b") == 3 and val(it, "e") == 2
    assert val(it, "c").tolist() == [5, 6, 7, 8, 9, 10]
    assert val(it, "g") == 5
    assert val(it, "x")[4] == 0
    assert val(it, "k") == 4


def test_end_outside_an_index_is_still_an_error(it):
    assert "end" in error_of(it, "disp(round(end/2))")


# 117: a symmetric matrix has ascending eigenvalues
def test_eig_of_a_symmetric_matrix_is_ascending(it):
    run(it, "a=eig([4 1;1 3]); b=eig(diag([5 3 4])); [V,D]=eig([1 2;2 1]);")
    assert np.allclose(val(it, "a").ravel(), [(7 - 5 ** .5) / 2, (7 + 5 ** .5) / 2])
    assert val(it, "b").ravel().tolist() == [3, 4, 5]
    assert np.allclose(np.diag(val(it, "D")), [-1, 3])
    assert np.allclose(val(it, "V"), [[-2 ** -.5, 2 ** -.5], [2 ** -.5, 2 ** -.5]])


# 118: A\b of an underdetermined system is a basic solution
def test_underdetermined_backslash_is_a_basic_solution(it):
    run(it, "x=[1 2 3;4 5 6]\\[1;2]; y=[1 2;3 4;5 6]\\[1;2;3];")
    assert np.allclose(val(it, "x").ravel(), [0, 0, 1 / 3])
    assert np.allclose(val(it, "y").ravel(), [0, 0.5])


# 103, 104, 105: stepinfo follows MATLAB's normalised response
def test_stepinfo_negative_gain(it):
    run(it, "S=stepinfo(tf(-1,[1 2]));")
    S = val(it, "S")
    assert S["Overshoot"] == 0 and S["Undershoot"] == 0
    assert S["Peak"] == pytest.approx(0.5, abs=0.01)
    assert S["RiseTime"] == pytest.approx(np.log(9) / 2, abs=0.02)
    assert S["SteadyState"] == pytest.approx(-0.5)


def test_stepinfo_undershoot_is_percent(it):
    run(it, "S=stepinfo(tf([-1 1],[1 2 1]));")
    assert val(it, "S")["Undershoot"] == pytest.approx(21.31, abs=0.05)


def test_stepinfo_discrete_steady_state_is_dc_gain(it):
    run(it, "S=stepinfo(c2d(tf(1,[1 1]),0.1));")
    S = val(it, "S")
    assert S["SteadyState"] == pytest.approx(1.0)
    assert S["Overshoot"] == 0


# 130: pid(Kp,0,Kd,Tf) filters the derivative term only
def test_pd_with_filter_filters_only_the_derivative(it):
    run(it, "G=pid(2,0,1,0.5); v=evalfr(G,1); H=tf(pid(1,0,2,0.5));")
    expected = 2 + 1 / (0.5 + 1)   # evalfr is at s = 1
    assert complex(val(it, "v")) == pytest.approx(expected)
    num = np.asarray(val(it, "H").num[0][0])
    assert num.tolist() == [2.5, 1.0]


# 101: kalman returns [kest, L, P], as MATLAB does
def test_kalman_returns_model_gain_and_covariance(it):
    run(it, "A=[0 1;-2 -3]; B=[0;1]; C=[1 0]; "
            "[kest,L,P]=kalman(ss(A,B,C,0),1,1);")
    assert val(it, "L").shape == (2, 1)
    assert val(it, "P").shape == (2, 2)
    kest = val(it, "kest")
    assert np.allclose(kest.A, np.array([[0, 1], [-2, -3]]) - val(it, "L") @ [[1, 0]])
    assert kest.C.shape == (3, 2)


# 116, 144, 145, 124, 107: small wrong answers
def test_sprintf_numeric_escapes_and_alternate_octal(it):
    run(it, "a=sprintf('\\x41'); b=sprintf('\\101'); c=sprintf('%#o',8);")
    assert (val(it, "a"), val(it, "b"), val(it, "c")) == ("A", "A", "010")


def test_trace_needs_a_square_matrix(it):
    assert "square" in error_of(it, "trace(ones(2,3))")


def test_plot_with_different_lengths_is_an_error(it):
    assert "same length" in error_of(it, "plot(1:3,1:4)")


def test_ss_with_two_arguments_is_an_error(it):
    assert "ss" in error_of(it, "ss(1,1)")


def test_ss2tf_of_integer_data_is_exact(it):
    run(it, "[n,d]=ss2tf([0 1;-2 -3],[0;1],[1 0],0);")
    assert val(it, "n").ravel().tolist() == [0, 0, 1]


# 121, 132, 153, 154, 155: the class of the answer
@pytest.mark.parametrize("expr, cls", [
    ("arrayfun(@(x) int8(x),[1 2])", "int8"),
    ("cellfun(@(x) single(x),{1,2})", "single"),
    ("plus(int8(100),int8(100))", "int8"),
    ("power(single(2),2)", "single"),
    ("uminus(int8(3))", "int8"),
    ("mtimes(int8(3),int8(3))", "int8"),
    ("permute(int8([1 2;3 4]),[2 1])", "int8"),
    ("squeeze(int8([1 2;3 4]))", "int8"),
    ("mode(int8([1 1 2]))", "int8"),
    ("cummax(int8([1 3 2]))", "int8"),
    ("nonzeros(int8([1 0 2]))", "int8"),
    ("kron(int8([1 2]),int8([1 1]))", "int8"),
    ("det(single([1 2;3 4]))", "single"),
    ("inv(single([1 2;3 4]))", "single"),
    ("eig(single([1 2;3 4]))", "single"),
    ("svd(single([1 2;3 4]))", "single"),
    ("expm(single([1 2;3 4]))", "single"),
    ("conv(single([1 2]),single([1 2]))", "single"),
    ("roots(single([1 -3 2]))", "single"),
    ("gamma(single(5))", "single"),
    ("abs(true)", "double"),
    ("diff(logical([1 0 1]))", "double"),
    ("real(true)", "double"),
    ("det([1 2;3 4])", "double"),
])
def test_result_class(it, expr, cls):
    run(it, f"c = class({expr});")
    assert val(it, "c") == cls


def test_saturating_function_forms(it):
    run(it, "a=plus(int8(100),int8(100)); d=diff(logical([1 0 1]));")
    assert int(val(it, "a")) == 127
    assert val(it, "d").ravel().tolist() == [-1, 1]


# 146, 147, 148: containers.Map
def test_map_refuses_a_value_of_the_wrong_type(it):
    assert "value type" in error_of(
        it, "m=containers.Map('KeyType','char','ValueType','double'); "
            "m('a')='x';")


def test_map_keys_without_parentheses_and_vertical_concat(it):
    run(it, "m=containers.Map({'a','b'},[1 2]); k=m.keys; v=m.values; "
            "n=containers.Map({'c'},3); t=[m;n]; c=t.Count;")
    assert list(val(it, "k")) == ["a", "b"]
    assert [float(x) for x in val(it, "v")] == [1.0, 2.0]
    assert val(it, "c") == 3


# 113, 114, 115: format short and its variants
def test_format_short_switches_to_exponent_from_1000(it):
    run(it, "format short; x=1234.5678;")
    assert out_of(it, "x") .strip() == "x = 1.2346e+03"


def test_format_short_common_scale_factor(it):
    text = out_of(it, "x=[1000.5 2]")
    assert "1.0e+03 *" in text
    assert "1.0005" in text and "0.0020" in text


def test_format_variants(it):
    try:
        assert out_of(it, "format bank; pi").strip() == "ans = 3.14"
        assert out_of(it, "format rat; 0.75").strip() == "ans = 3/4"
        assert out_of(it, "format hex; 1").strip() == "ans = 3ff0000000000000"
        assert out_of(it, "format long g; pi").strip() == "ans = 3.14159265358979"
        assert "Unknown format" in error_of(it, "format foo")
    finally:
        run(it, "format")


# 112, 120: struct and cell display
def test_one_field_struct_prints_under_its_name(it):
    text = out_of(it, "t=struct('a',[1 2 3])")
    assert text.startswith("t =\n")
    assert "a: [1 2 3]" in text


def test_cell_display_shows_sizes_and_handles(it):
    text = out_of(it, "c={[1 2;3 4],'abc',@sin,1}")
    assert "{2×2 double}" in text and "{'abc'}" in text
    assert "{@sin}" in text and "{[1]}" in text


# The raw errors: MATLAB-style words, no Python class names
MIMO = "G=tf({1 2;3 4},{[1 1] [1 2];[1 3] [1 4]}); "
RAW_CASES = [
    (MIMO + "feedback(G,eye(2))", "MIMO"),
    (MIMO + "zero(G)", "MIMO"),
    (MIMO + "step(G)", "MIMO"),
    (MIMO + "stepinfo(G)", "MIMO"),
    (MIMO + "margin(G)", "MIMO"),
    (MIMO + "bandwidth(G)", "MIMO"),
    (MIMO + "zpkdata(G)", "MIMO"),
    ("H=ss([-1 0;0 -2],[1 0;0 1],eye(2),zeros(2)); margin(H)", "MIMO"),
    ("H=ss([-1 0;0 -2],[1 0;0 1],eye(2),zeros(2)); tfdata(H)", "MIMO"),
    ("step(tf([1 0 0],[1 1]))", "improper"),
    ("stepinfo(tf([1 0 0],[1 1]))", "improper"),
    ("ss(tf([1 0 0],[1 1]))", "improper"),
    ("step(tf(1,[1 1]),Inf)", "finite"),
    ("step(tf(1,[1 1]),[0 .5 .5 1])", "evenly spaced"),
    ("tf(1,[1 1])*{1}", "not defined"),
    ("tf(1,[1 1])^tf(1,1)", "integer power"),
    ("tf(1,[1 1])^[1 2]", "integer power"),
    ("tf(1,[1 1])>1", "not defined"),
    ("zero(5)", "model"),
    ("tf(1,[1 1],[1 2])", "sample time"),
    ("ss(-1,1,1,0,[1 2])", "sample time"),
    ("ctrb([])", "state-space"),
    ("ctrb(tf(1,[1 1]))", "state-space"),
    ("minreal([])", "state-space"),
    ("isctrb(tf(1,[1 1]))", "state-space"),
    ("ss2tf(tf(1,[1 1]))", "model"),
    ("bandwidth('a')", "Invalid"),
    ("bandwidth({})", "Invalid"),
    ("jury('a')", "Invalid"),
    ("routh('a')", "Invalid"),
    ("balred('a','b')", "Invalid"),
    ("feedback([])", "model"),
    ("errconst('a')", "model"),
    ("pid([])", "model"),
    ("lag([])", "model"),
    ("mpsplit([])", "model"),
    ("series()", "Not enough input"),
    ("parallel()", "Not enough input"),
    ("roots(tf(1,[1 1]))", "Invalid"),
    ("pole(@sin)", "model"),
    ("stepinfo(@sin)", "model"),
    ("initial(ss(-1,1,1,0),[1 2],1)", "initial state"),
    ("zeros(1e10)", "Out of memory"),
    ("eye(1e10)", "Out of memory"),
    ("sim(1e10)", "too large"),
    ("s=struct('a',{1,2}); s.a=5", "Scalar structure required"),
    ("x=5; x.a=1", "dot indexing"),
    ("c={1}; c.a=1", "dot indexing"),
]


@pytest.mark.parametrize("source, words", RAW_CASES)
def test_raw_error_is_matlab_worded(it, source, words):
    msg = error_of(it, source)
    assert words in msg, msg
    no_raw(msg)


def test_static_gain_models(it):
    run(it, "[y,t]=step(tf(2,1),2); a=ss([],[],[],5); g=tf(a);")
    assert val(it, "y").ravel()[-1] == 2
    assert val(it, "t").ravel()[-1] == pytest.approx(2.0)
    assert float(np.asarray(val(it, "g").num[0][0]).ravel()[0]) == 5


def test_char_range_and_char_matrix_functions(it):
    run(it, "a='a':'e'; C=['ab';'cd']; b=abs(C); m=mod(C,2);")
    assert val(it, "a") == "abcde"
    assert val(it, "b").tolist() == [[97, 98], [99, 100]]
    assert val(it, "m").tolist() == [[1, 0], [1, 0]]


def test_set_without_a_semicolon_prints_nothing(it):
    run(it, "d=tf(1,[1 1]);")
    assert "_InPlace" not in out_of(it, "set(d,'Ts',0.1)")
