"""Mistakes that running the same lines in GNU Octave brought to light
(``tools/compare_octave.py``)."""

import math

import numpy as np
import pytest

from evans.console import Interpreter


def value(source, name="q"):
    it = Interpreter()
    for result in it.run_matlab(source):
        assert result.ok, result.error
    return it.variables()[name]


@pytest.mark.parametrize(("call", "n"), [
    ("[K, S, q] = lqr([0 1;0 0], [0;1], eye(2), 1);", 2),
    ("[K, S, q] = lqi(ss([0 1;0 0], [0;1], [1 0], 0), eye(3), 1);", 3),
    ("[L, P, q] = lqe([0 1;0 0], eye(2), [1 0], eye(2), 1);", 2),
    ("q = hsvd(ss([-1 0;0 -2], [1;1], [1 1], 0));", 2),
])
def test_poles_and_hankel_values_are_columns(call, n):
    assert np.shape(value(call)) == (n, 1)


@pytest.mark.parametrize("text", ["1 2", "3 .5", "1e3 4"])
def test_two_numbers_are_not_one_double(text):
    assert math.isnan(value(f"q = str2double('{text}');"))


@pytest.mark.parametrize(("text", "number"), [
    (" 12 ", 12), ("- 5", -5), ("1 + 2i", 1 + 2j), ("1,200.5", 1200.5)])
def test_blanks_around_a_sign_are_fine(text, number):
    assert value(f"q = str2double('{text}');") == number


def test_a_number_under_a_text_conversion():
    assert value("q = sprintf('%s', 3.5);") == "3.500000e+00"
    assert value("q = sprintf('%s', 65);") == "A"
    assert value("q = sprintf('%s', NaN);") == "NaN"


def test_the_count_of_a_map_is_an_integer():
    assert value("m = containers.Map({'a','b'}, [1 2]); "
                 "q = class(m.Count);") == "uint64"


@pytest.mark.parametrize(("call", "text"), [
    ("sprintf('a%db', [])", "ab"), ("sprintf('x = %d\\n', [])", "x = \n"),
    ("sprintf('%d|%s|', [], '')", "||"), ("sprintf('a%db')", "a"),
    ("sprintf('%d %d,', 1, 2, 3)", "1 2,3 ")])
def test_an_empty_value_leaves_the_rest_of_the_text(call, text):
    assert value(f"q = {call};") == text


@pytest.mark.parametrize(("call", "size"), [
    ("max(zeros(0, 3))", (0, 3)), ("max(zeros(3, 0))", (1, 0)),
    ("min(zeros(0, 3), [], 2)", (0, 1)), ("max([])", (0, 0)),
    ("min(zeros(1, 0))", (1, 0)), ("roots([])", (0, 0)),
    ("roots([0 0])", (0, 0)), ("roots(5)", (0, 1))])
def test_the_size_of_nothing(call, size):
    assert np.shape(value(f"q = {call};")) == size


def test_the_place_of_the_largest_of_nothing():
    assert np.shape(value("[m, q] = max([]);")) == (0, 0)


def test_strtrim_of_a_char_matrix_takes_the_shared_blanks():
    assert value("q = isequal(strtrim(['  a '; ' bb ']), [' a'; 'bb']);")


PLANT = "P = ss([0 1; -2 -3], [0; 1], [1 0], 0); "


def test_estim_with_a_gain_builds_the_estimator():
    """It took MATLAB's estim(sys, L) for poles and gave another gain."""
    assert value(PLANT + "e = estim(P, [1; 2]); q = isequal(e.A, [-1 1; -4 -3])"
                 " && isequal(e.B, [1; 2]) && isequal(e.C, [1 0; 1 0; 0 1]);")
    assert value(PLANT + "e = estim(P, estim(P, [-5 -6])); "
                 "q = norm(sort(pole(e)) - [-6; -5]) < 1e-9;")


def test_estim_with_a_column_of_poles_warns():
    it = Interpreter()
    out = "".join(r.output for r in it.run_matlab(
        PLANT + "q = estim(P, [-5; -6]); r = estim(P, [-5 -6]);"))
    assert out.count("Warning: estim read the column as pole locations") == 1
    assert np.allclose(it.variables()["q"], it.variables()["r"])


def test_etime_takes_the_later_time_first():
    assert value("t0 = clock; pause(0.01); q = etime(clock, t0) > 0;") is True
    assert value("q = etime([2016 1 1 0 1 0], [2016 1 1 0 0 0]);") == 60


def test_textscan_gives_the_class_of_its_conversion():
    assert value("c = textscan('a 1 b 2', '%s %d'); q = class(c{2});") == "int32"
    assert value("c = textscan('1 2 3', '%d8 %u16 %f32'); "
                 "q = [class(c{1}) class(c{2}) class(c{3})];") == "int8uint16single"
    assert value("c = textscan('9007199254740993', '%d64'); "
                 "q = c{1} == int64(9007199254740993);") == 1
    assert value("c = textscan('1,2', '%d %d', 'Delimiter', ',', 'CollectOutput', 1); "
                 "q = isequal(c{1}, int32([1 2]));") is True


def test_tfdata_pads_the_shorter_one():
    assert value("[n, d] = tfdata(1 / tf(1, [1 1]), 'v'); q = [n; d];").tolist() \
        == [[1, 1], [0, 1]]


def test_small_ones():
    assert value("q = isobject(containers.Map());") is True
    assert value("q = datestr(736330.75, 'HH:MM PM');") == " 6:00 PM"


def test_nearest_goes_up_half_way():
    assert value("q = interp2(1:3, 1:2, [1 2 3; 4 5 6], 2.5, 1.5, 'nearest');") == 6
    assert value("q = interp2([1 2; 3 4], [1.4 1.5 2], [1 1 1], 'nearest');").tolist() \
        == [1, 2, 2]
    assert value("F = griddedInterpolant({1:2, 1:3}, [1 2 3; 4 5 6], 'nearest'); "
                 "q = F(1.5, 2.5);") == 6


def test_zeros_are_a_column():
    assert value("q = isequal(size(zero(tf([1 2 3], [1 1 1 1]))), [2 1]);")
    assert value("[z, q] = zero(tf([2 4], [1 1 1]));") == pytest.approx(2)


def test_randi_and_randperm_give_the_documented_numbers():
    # The values printed in the public documentation of the two functions.
    assert value("rng default; q = randi([-10 10], 1, 10, 'logical');").tolist() \
        == [1, 1, 0, 1, 1, 0, 0, 1, 1, 1]
    assert value("rng default; q = randi([-10 10], 1, 10);").tolist() \
        == [7, 9, -8, 9, 3, -8, -5, 1, 10, 10]
    assert value("rng(0); q = randi(100, 1, 4, 'int16');").tolist() == [82, 91, 13, 92]
    assert value("rng(0); q = randperm(8);").tolist() == [6, 3, 7, 8, 5, 1, 2, 4]
    assert value("rng(0); q = class(randi([0 1], 5, 'logical'));") == "logical"
    assert value("q = isequal(size(randi(5, 0, 3)), [0 3]) && randi(1) == 1;") is True


def test_a_cell_takes_the_shape_of_its_index():
    assert value("c = {1, 2, 3, 4}; q = size(c([1 2; 3 4]));").tolist() == [2, 2]
    assert value("c = {1 2; 3 4}; q = size(c([1; 2; 3]));").tolist() == [3, 1]
    assert value("c = {1; 2; 3; 4}; q = size(c([1 2 3]));").tolist() == [3, 1]
    assert value("c = {1 2; 3 4}; q = size(c(logical([1 0; 1 1])));").tolist() == [3, 1]
    assert value("s = struct('a', {1, 2, 3}); q = size(s([1; 2]));").tolist() == [1, 2]
