"""
Small wrong answers and misleading errors that a review of Evans found.
"""

import re
from pathlib import Path

import numpy as np
import pytest

from evans.console.interpreter import Interpreter
from evans.sim.compile import CompileError, compile_model
from evans.sim.model import SimModel

PAGES = Path(__file__).resolve().parents[2] / "src/evans/help/pages"


def value(code: str):
    runner = Interpreter()
    for r in runner.run_script(code, "matlab"):
        assert not r.error, r.error
    return runner.namespace["x"]


def error(code: str) -> str:
    return next(r.error for r in Interpreter().run_script(code, "matlab") if r.error)


@pytest.mark.parametrize("code, expected", [
    # The published first column of rng default; rand(5).
    ("rng(0); x = rand(5); x = x(:,1);", [0.8147, 0.9058, 0.1270, 0.9134, 0.6324]),
    ("rng(0); x = rand(2,2,2); x = x(:);",
     [0.8147, 0.9058, 0.1270, 0.9134, 0.6324, 0.0975, 0.2785, 0.5469]),
])
def test_seeded_rand_fills_an_array_column_by_column(code, expected):
    assert np.allclose(np.ravel(value(code)), expected, atol=5e-5)


@pytest.mark.parametrize("code", [
    "c = cellfun(@upper, {'a','b'}, 'uni', 0); x = isequal(c, {'A','B'});",
    "c = arrayfun(@(k) k*2, [1 2], 'Uniform', false); x = isequal(c, {2,4});",
    "S.a = 2; T = structfun(@(v) v*2, S, 'Un', 0); x = isequal(T.a, 4);",
    "x = isequal(arrayfun(@double, 'er'), [101 114]);",       # data, no option
    "x = isequal(colon(1,3), 1:3);",
    "x = isequal(dec2bin(0:3), ['00';'01';'10';'11']);",
    "x = isequal(dec2hex([10 255]), ['0A';'FF']);",
    "x = isequal(bin2dec(dec2bin([5 6])), [5;6]);",
    "x = isa(tf(1,[1 1]), 'lti') && ~isa(3, 'lti');",
])
def test_accepted_as_in_matlab(code):
    assert bool(np.all(value(code)))


@pytest.mark.parametrize("code, words", [
    ("x = 10; x(2) = [];", "past the end of the array"),
    ("x = 'abc'; x(5) = [];", "past the end of the array"),
    ("x = magic(3); x(:,4) = [];", "past the end of the array"),
    ("s = tf('s'); G = exp(-0.5*s)/(s+1);", "pade(T, 3)"),
    ("lead(1, 2, 1)", "use lag(K, alpha, tau)"),
    ("lag(1, 0.5, 1)", "use lead(K, alpha, tau)"),
    ("place(tf(1,[1 3 2]), [-1 -2])", "place(A, B, p)"),
])
def test_an_error_says_what_to_do_without_python_in_it(code, words):
    said = error(code)
    assert words in said
    assert not re.search(r"(Value|Index|Type|Name)Error", said)


def test_no_help_page_denies_a_function_evans_has():
    runner = Interpreter()
    wrong = []
    for page in PAGES.glob("*.md"):
        for sentence in re.split(r"(?<=[.;:])\s", page.read_text(encoding="utf-8")):
            names = re.findall(r"Evans (?:has no|does not have|doesn't have) "
                               r"(?:[\w'-]+ ){0,3}`(\w+)`", sentence)
            names += re.findall(r"`(\w+)`, which Evans does not have", sentence)
            for name in names:
                r = runner.run_script(f"x = exist('{name}');", "matlab")
                if not any(step.error for step in r) \
                        and float(np.ravel(runner.namespace["x"])[0]) in (2, 5):
                    wrong.append(f"{page.name}: {sentence.strip()}")
    assert wrong == []


# ── which block an error is about ───────────────────────────────────

def model(blocks, wires=()):
    m = SimModel("m")
    for type_name, name, params in blocks:
        m.add(type_name, name, **params)
    for a, b in wires:
        m.connect(a, b)
    return m


def fault(m) -> CompileError:
    with pytest.raises(CompileError) as caught:
        compile_model(m)
    return caught.value


def test_an_unknown_variable_is_the_fault_of_its_block_only():
    exc = fault(model([("Constant", "c", {}), ("Gain", "g", {"gain": "Kq"}),
                       ("Sum", "a", {"signs": "++"})],
                      [("c.out", "g.in"), ("g.out", "a.in1"), ("c.out", "a.in2")]))
    assert exc.blocks == ("g",)


@pytest.mark.parametrize("kind", ["Sum", "Product", "MinMax", "RelationalOperator",
                                  "LogicalOperator"])
def test_inputs_of_different_sizes_name_the_block_and_the_sizes(kind):
    m = model([("Constant", "p", {"value": "[1 2 3]"}),
               ("Constant", "q", {"value": "[1 2]"}), (kind, "s", {})],
              [("p.out", "s.in1"), ("q.out", "s.in2")])
    exc = fault(m)
    assert exc.blocks == ("s",)
    assert "in1 has 3 values, in2 has 2 values" in str(exc)
