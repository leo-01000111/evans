"""
What the edge probe (``tools/probe_edges.py``) found, steps 1 and 2.

1. A Python conversion error raised inside a library function (a struct,
   cell, text, complex or NaN where it wanted a number) reaches the user as
   a MATLAB-style error that names the function, with the identifier
   ``Evans:invalidInputType`` or ``Evans:invalidInputValue``. An error in
   the user's own code is left as it is.
2. The shared argument helpers: ``dim`` (a positive whole number, or
   ``'all'`` where MATLAB allows it) and the size arguments of ``zeros``
   and the like (``zeros([])`` is 0×0, ``zeros([1;2;3])`` is 1×2×3, a
   negative size is 0, a non-numeric size is MATLAB's error).

``docs/HISTORY.md``, part 4, Phase 6 has the probe numbers before and after.
"""

from __future__ import annotations

import numpy as np
import pytest

from evans.console.matlab_runtime import (
    GENERIC_IDENTIFIERS,
    MatlabError,
    dim_arg,
    friendly,
)

from .test_crash_messages import error_of, it, run, val  # noqa: F401

INVALID_TYPE = "Evans:invalidInputType"
INVALID_VALUE = "Evans:invalidInputValue"


def identifier_of(it, call: str) -> str:  # noqa: F811
    run(it, f"try, {call}; got = 'none'; catch e, got = e.identifier; end")
    return val(it, "got")


def message_of(it, call: str) -> str:  # noqa: F811
    run(it, f"try, {call}; m = 'none'; catch e, m = e.message; end")
    return val(it, "m")


# ──────────────────────────────────────────────────────────────
#  1. The generic layer in friendly()
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("call, ident, words", [
    ("linspace(struct('a',1), 2)", INVALID_TYPE,
     "linspace: Invalid data type. Argument must be numeric, char, or "
     "logical."),
    ("linspace(1, {2})", INVALID_TYPE,
     "linspace: Invalid data type. Argument must be numeric, char, or "
     "logical."),
    ("linspace(1, 2+1i)", INVALID_TYPE,
     "linspace: Invalid data type. Argument must be real."),
    ("linspace(1, 2, NaN)", INVALID_VALUE,
     "linspace: Invalid value. Argument must be a finite whole number."),
    ("char(-5)", INVALID_VALUE,
     "char: Invalid value. Character codes must be whole numbers from 0 "
     "to 1114111."),
])
def test_conversion_error_names_the_function(it, call, ident, words):  # noqa: F811
    assert identifier_of(it, call) == ident
    assert message_of(it, call) == words
    assert error_of(it, call).endswith(words)     # no Python wording shown


def test_generic_error_inside_a_users_function_names_the_library_call(
        it, tmp_path, monkeypatch):  # noqa: F811
    """The user's function called ``linspace`` wrongly: ``linspace`` is
    named, as MATLAB names the built-in that failed."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "spread.m").write_text(
        "function y = spread(n)\n  y = linspace(0, 1, n);\nend\n")
    assert message_of(it, "spread({3})").startswith("linspace: ")
    assert identifier_of(it, "spread({3})") == INVALID_TYPE


def test_users_own_conversion_error_is_not_rewritten(it):  # noqa: F811
    """
    A conversion error in the user's own code is theirs, even when a
    library function (``arrayfun``) called that code: the generic layer
    only speaks for errors raised inside the library.
    """
    rt = it._matlab_runtime()
    scope: dict = {}
    exec(compile("def mine(k):\n    return float('abc')\n", "<user>",
                 "exec"), scope)
    arrayfun = rt.lookup("arrayfun", rt.ns, rt.ns, dispatch=False)
    with pytest.raises(ValueError) as caught:
        rt.call(arrayfun, (scope["mine"], np.array([1.0, 2.0])))
    message, identifier = friendly(caught.value)
    assert identifier == "ValueError"
    assert identifier not in GENERIC_IDENTIFIERS
    assert "abc" in message


def test_users_error_call_is_kept(it):  # noqa: F811
    """``error`` with Python-looking words is the user's message, as is."""
    run(it, "try, error('my:id', 'could not convert string to float'); "
            "catch e, m = e.message; got = e.identifier; end")
    assert val(it, "m") == "could not convert string to float"
    assert val(it, "got") == "my:id"


def test_conversion_error_outside_any_call_is_not_rewritten():
    """No library frame on the traceback: friendly() leaves it alone."""
    try:
        float("abc")
    except ValueError as exc:
        assert friendly(exc)[1] == "ValueError"


# ──────────────────────────────────────────────────────────────
#  2a. dim arguments
# ──────────────────────────────────────────────────────────────

DIM = ("Dimension argument must be a positive integer scalar within "
       "indexing range.")
DIMS = ("Dimension argument must be a positive integer scalar, a vector of "
        "unique positive integers, or 'all'.")


@pytest.mark.parametrize("dim", ["0", "1.5", "-1", "NaN", "Inf", "2+1i",
                                 "struct('a',1)", "{1}", "'abc'", "[]"])
@pytest.mark.parametrize("call, words", [
    ("sum([1 2;3 4], {d})", DIMS),
    ("mean([1 2;3 4], {d})", DIMS),
    ("any([1 2;3 4], {d})", DIMS),
    ("max([1 2;3 4], [], {d})", DIMS),
    ("cumsum([1 2;3 4], {d})", DIM),
    ("flip([1 2;3 4], {d})", DIM),
    ("fftshift([1 2;3 4], {d})", DIM),
    ("circshift([1 2;3 4], 1, {d})", DIM),
    ("sort([1 2;3 4], {d})", DIM),
    ("size([1 2;3 4], {d})", DIM),
    ("cat({d}, 1, 2)", DIM),
])
def test_bad_dim_is_matlabs_error(it, call, words, dim):  # noqa: F811
    if dim == "[]" and not call.startswith(("cat", "size", "cumsum")):
        pytest.skip("an empty dim means 'the default' there")
    if dim == "'abc'" and call.startswith("sort"):
        pytest.skip("text there is a sort direction")
    assert message_of(it, call.format(d=dim)) == words


@pytest.mark.parametrize("call, expected", [
    ("sum([1 2;3 4], 'all')", 10.0),
    ("max([1 2;3 4], [], 'all')", 4.0),
    ("min([1 2;3 4], [], 'all')", 1.0),
    ("any([0 0;0 1], 'all')", True),
    ("sum([1 2;3 4], [1 2])", 10.0),
    ("sum([1 2;3 4], int8(2))", [[3.0], [7.0]]),
    ("sum([1 2;3 4], 3)", [[1.0, 2.0], [3.0, 4.0]]),
    ("size([1 2 3;4 5 6], [2 1])", [3.0, 2.0]),
    ("fftshift([1 2;3 4], 3)", [[1.0, 2.0], [3.0, 4.0]]),
])
def test_good_dim(it, call, expected):  # noqa: F811
    run(it, f"out = {call};")
    got = np.asarray(val(it, "out"), float)
    want = np.asarray(expected, float)
    assert got.size == want.size
    assert np.allclose(got.reshape(want.shape), want)


def test_dim_helper():
    assert dim_arg(2.0) == 2
    assert dim_arg(np.int8(3)) == 3
    assert dim_arg("ALL", all_ok=True) == "all"
    assert dim_arg(np.array([2.0, 1.0]), vector_ok=True) == (1, 2)
    for bad in (0.0, 1.5, float("nan"), "all", np.array([1, 2]), 2 + 1j):
        with pytest.raises(MatlabError):
            dim_arg(bad)


def test_sort_rejects_an_unknown_direction(it):  # noqa: F811
    """``sort(A, 'all')`` sorted nothing and said nothing."""
    assert message_of(it, "sort([3 1 2], 'all')") == (
        "Sorting direction must be 'ascend' or 'descend'.")


# ──────────────────────────────────────────────────────────────
#  2b. Size arguments
# ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("fn", ["zeros", "ones", "nan", "inf", "true",
                                "false", "rand", "randn", "eye", "cell"])
def test_empty_size_is_0x0(it, fn):  # noqa: F811
    run(it, f"s = size({fn}([]));")
    assert np.asarray(val(it, "s")).tolist() == [0.0, 0.0]


@pytest.mark.parametrize("fn", ["zeros", "ones", "nan", "inf", "true",
                                "false", "rand", "randn", "cell"])
def test_column_size_vector(it, fn):  # noqa: F811
    run(it, f"s = size({fn}([1;2;3]));")
    assert np.asarray(val(it, "s")).tolist() == [1.0, 2.0, 3.0]


@pytest.mark.parametrize("call, shape", [
    ("zeros(-2, 3)", [0.0, 3.0]),
    ("ones(-1)", [0.0, 0.0]),
    ("ones(2, -4)", [2.0, 0.0]),   # an empty cell is always 0×0 in Evans
    ("zeros(2, [])", [2.0, 0.0]),
    ("repmat(7, [2;3])", [2.0, 3.0]),
    ("zeros(int8(2), true)", [2.0, 1.0]),
])
def test_size_shapes(it, call, shape):  # noqa: F811
    run(it, f"s = size({call});")
    assert np.asarray(val(it, "s")).tolist() == shape


@pytest.mark.parametrize("call, words", [
    ("zeros(struct('a',1))", "Size inputs must be numeric."),
    ("ones({2})", "Size inputs must be numeric."),
    ("cell(2, {3})", "Size inputs must be numeric."),
    ("zeros(1.5)", "Size inputs must be integers."),
    ("rand(2, NaN)", "Size inputs must be integers."),
    ("zeros(2+1i)", "Size inputs must be integers."),
    ("zeros([1 2], 3)", "Size inputs must be scalar."),
    ("zeros([1 2;3 4])",
     "Size vector should be a row vector with real elements."),
])
def test_bad_size_is_matlabs_error(it, call, words):  # noqa: F811
    assert message_of(it, call) == words
