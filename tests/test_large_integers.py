"""64-bit integers past 2^53, where a double drops the last digits: every
operator and function here against Python's whole numbers."""

import random
from fractions import Fraction

import numpy as np
import pytest

from evans.console.interpreter import Interpreter

LIMITS = {"int64": (-2**63, 2**63 - 1), "uint64": (0, 2**64 - 1)}


def nearest(v: Fraction) -> int:
    q = (2 * abs(v.numerator) + v.denominator) // (2 * v.denominator)
    return q if v >= 0 else -q


def quotient(rounding):
    return lambda a, b: rounding(Fraction(a, b))


def remainder(a, b):
    return abs(a) % abs(b) * (1 if a >= 0 else -1)


EXACT = {
    "a + b": lambda a, b: a + b, "a - b": lambda a, b: a - b,
    "a * b": lambda a, b: a * b, "a .* b": lambda a, b: a * b,
    "a / b": quotient(nearest), "b .\\ a": quotient(nearest),
    "mod(a, b)": lambda a, b: a % b, "rem(a, b)": remainder,
    "idivide(a, b)": quotient(int),
    "idivide(a, b, 'floor')": quotient(lambda v: v.numerator // v.denominator),
    "idivide(a, b, 'ceil')": quotient(lambda v: -(-v.numerator // v.denominator)),
    "idivide(a, b, 'round')": quotient(nearest),
    "-a": lambda a, b: -a, "abs(a)": lambda a, b: abs(a), "round(a)": lambda a, b: a,
    "a == b": lambda a, b: a == b, "a < b": lambda a, b: a < b,
    "a >= b": lambda a, b: a >= b, "a == a - 1": lambda a, b: False,
}


@pytest.mark.parametrize("cls", LIMITS)
@pytest.mark.parametrize("source", EXACT)
def test_the_exact_answer_within_the_limits(source, cls):
    lo, hi = LIMITS[cls]
    rng = random.Random(source + cls)
    it = Interpreter()
    for _ in range(25):
        a = rng.randint(max(lo, -2**62) + 1, 2**62)
        b = rng.choice((rng.randint(max(lo, -2**62), 2**62), rng.randint(1, 50))) or 1
        assert all(r.ok for r in it.run_matlab(
            f"a = {cls}({a}); b = {cls}({b}); q = {source};"))
        got, want = it.variables()["q"], EXACT[source](a, b)
        if isinstance(want, bool):
            assert bool(got) is want, (a, b)
        else:
            assert int(got) == min(max(want, lo), hi), (a, b)
            assert np.asarray(got).dtype == cls


@pytest.mark.parametrize("claim", [
    "num2str(a) == \"9007199254740993\"", "int2str(a) == \"9007199254740993\"",
    "~isequal(a, a - 1)", "~ismember(a, a - 1)", "numel(unique([a a-1 a])) == 2",
    "a ~= 9007199254740992", "a > 9007199254740992 && 9007199254740992 < a",
    "isequal(cumsum([a 1]), [a a+1])", "isequal(diff([a a+3]), 3)",
    "gcd(a, int64(3)) == 3", "lcm(a, int64(1)) == a", "strcmp(class(gcd(a, a)), 'int64')",
    "isequal([a; a+1] / 1, [a; a+1])", "isequal([a a+1] == a, [true false])",
    "a * 0.5 == int64(4503599627370497)", "a * NaN == 0", "a / 0 == intmax('int64')",
    "a < Inf && a > -Inf && a ~= NaN",
    # Only the literal straight inside int64(...) is exact: elsewhere it is a double.
    "int64(9007199254740992 + 1) == a - 1", "int64([9007199254740993 1]) == [a-1 1]",
    "int64(-9007199254740993) == -a", "uint64(18446744073709551615) == intmax('uint64')",
    "uint64(99999999999999999999) == intmax('uint64')", "class(sum([a a])) == \"double\""])
def test_one_claim(claim):
    it = Interpreter()
    results = list(it.run_matlab(f"a = int64(9007199254740993); q = all({claim});"))
    assert all(r.ok for r in results), [r.error for r in results if not r.ok]
    assert it.variables()["q"], claim
