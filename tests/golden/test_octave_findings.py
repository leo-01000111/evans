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
