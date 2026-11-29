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


# ──────────────────────────────────────────────────────────────
#  3. Step 3: the rest of the probe's raw errors
# ──────────────────────────────────────────────────────────────

UNDEFINED = "MATLAB:UndefinedFunction"


@pytest.mark.parametrize("call, value", [
    ("sum('abc')", [294]),
    ("mean('abc')", [98]),
    ("max('abc')", [99]),
    ("cumsum('ab')", [97, 195]),
    ("max(3, 'abc')", [97, 98, 99]),
    ("prod('')", [1]),
    ("diff('ace')", [2, 2]),
])
def test_numeric_functions_read_char_as_codes(it, call, value):  # noqa: F811
    run(it, f"x = {call};")
    assert np.atleast_1d(np.asarray(val(it, "x"), float)).tolist() == value


@pytest.mark.parametrize("call, words", [
    ("sum({1})", "Undefined function 'sum' for input arguments of type "
                 "'cell'."),
    ("mean(struct('a',1))", "Undefined function 'mean' for input arguments "
                            "of type 'struct'."),
    ('sum("abc")', "Undefined function 'sum' for input arguments of type "
                   "'string'."),
    ("bitand('a', 1)", "Undefined function 'bitand' for input arguments of "
                       "type 'char'."),
    ("pole(3)", "Undefined function 'pole' for input arguments of type "
                "'double'."),
    ("damp('abc')", "Undefined function 'damp' for input arguments of type "
                    "'char'."),
    ("isstable(struct('a',1))", "Undefined function 'isstable' for input "
                                "arguments of type 'struct'."),
    ("tfdata(3)", "Undefined function 'tfdata' for input arguments of type "
                  "'double'."),
    ("evalfr([1 2;3 4], 2)", "Undefined function 'evalfr' for input "
                             "arguments of type 'double'."),
    ("x = 1:{2}", "Undefined function 'colon' for input arguments of type "
                  "'cell'."),
])
def test_wrong_type_is_an_undefined_function(it, call, words):  # noqa: F811
    assert message_of(it, call) == words
    assert identifier_of(it, call) == UNDEFINED


@pytest.mark.parametrize("call, words", [
    ("atan2([1 2 3], [1 2])", "Arrays have incompatible sizes for this "
                              "operation."),
    ("mod([1 2;3 4], 'all')", "Arrays have incompatible sizes for this "
                              "operation."),
    ("det([1 2 3])", "Matrix must be square."),
    ("eig([1 2 3])", "Matrix must be square."),
    ("svd(NaN)", "Input to SVD must not contain NaN or Inf."),
    ("rank(NaN)", "Input to SVD must not contain NaN or Inf."),
    ("eig(NaN)", "Input to EIG must not contain NaN or Inf."),
    ("mrdivide([1 2 3], [1 2])", "Matrix dimensions must agree."),
    ("contour(3)", "Z must be at least a 2x2 matrix."),
    ("norm([1 2;3 4], 1.5)", "The only matrix norms available are 1, 2, "
                             "inf, and 'fro'."),
    ("reshape('abc', 3)", "Size vector must have at least two elements."),
    ("fieldnames(3)", "Invalid input argument of type 'double'. Input must "
                      "be a structure or a Java or COM object."),
    ("logical('abc')", "Conversion to logical from char is not possible."),
    ("v = [5 6]; v(struct('a',1))", "Unable to use a value of type struct "
                                    "as an index."),
    ("x = -{1}", "Operator '-' is not supported for operands of type "
                 "'cell'."),
    ("sortrows([1 2;3 4], 3)", "Column sorting vector must contain integers "
                               "with absolute value between 1 and the "
                               "number of columns in the first argument."),
    ("struct([1 2], 2)", "Field names must be character vectors or string "
                         "scalars."),
    ("fileread(0)", "A file name must be a character vector or string "
                    "scalar."),
])
def test_matlabs_words_for_library_errors(it, call, words):  # noqa: F811
    assert message_of(it, call) == words


@pytest.mark.parametrize("call", [
    "title()", "xlabel()", "sgtitle()", "bar()", "nyquist()", "pzmap()",
    "dirac()", "duration()",
])
def test_no_inputs_is_not_enough(it, call):  # noqa: F811
    assert message_of(it, call) == "Not enough input arguments."


@pytest.mark.parametrize("call", [
    "kron(1, 1, 1)", "angle(1i, 2)", "interp1(1, 2, 3, 'linear', 0, 1)",
    "butter(2, 0.5, 'low', 's', 1)", "sortrows([1 2], 1, 'ascend', 1)",
])
def test_too_many_inputs(it, call):  # noqa: F811
    assert message_of(it, call) == "Too many input arguments."


@pytest.mark.parametrize("call, words", [
    ("tf()", "tf() with no inputs would be an empty model"),
    ("ss([1 2 3], [1 2 3])", "A must be square"),
    ("nyquist(3)", "nyquist needs a system."),
    ("std([1 2 3], [1 2 3])", "Evans does not support a weight vector"),
    ("pade(-1)", "pade: The time delay T must be"),
    ("imshow([1 2;3 4], 2)", "two-element vector"),
    ("isa(1, 2)", "class name must be"),
    ("fitlm(3)", "fitlm needs the responses"),
])
def test_evans_words_where_matlab_has_none(it, call, words):  # noqa: F811
    assert words in message_of(it, call)
    assert identifier_of(it, call) not in ("StateSpaceError", "ValueError",
                                           "TypeError", "AttributeError")


@pytest.mark.parametrize("code, value", [
    ("x = flip(3);", [3]),
    ("x = fliplr(3);", [3]),
    ("x = sort(3);", [3]),
    ("[~, x] = sort(5);", [1]),
    ("x = fftshift(4);", [4]),
    ("x = norm(3);", [3]),
    ("x = norm(-4);", [4]),
    ("x = norm([]);", [0]),
    ("x = round(norm([1;2;3], 3) ^ 3);", [36]),   # a column is a vector
    ("x = rank([]);", [0]),
    ("x = poly([]);", [1]),
    ("x = sign(true);", [1]),
    ("x = inv(0);", [np.inf]),
    ("x = size(diff(5));", [0, 0]),
    ("x = size(fft([]));", [0, 0]),
    ("x = size(fft([1 2;3 4], 0));", [0, 2]),
    ("x = size(jet(-1));", [0, 3]),
    ("x = size(peaks(-1));", [0, 0]),
    ("x = size(NaT(-1));", [0, 0]),
    ("x = size(cumtrapz([]));", [0, 0]),
    ("x = size(logm([]));", [0, 0]),
    ("x = sqrtm(NaN);", [np.nan]),
    ("[~, x] = lu(NaN);", [np.nan]),
    ("x = numel(stepinfo([0 0; 1 2; 1 2]));", [2]),
])
def test_values_matlab_gives(it, code, value):  # noqa: F811
    run(it, code)
    got = np.atleast_1d(np.asarray(val(it, "x"), float)).tolist()
    np.testing.assert_array_equal(got, value)


def test_values_matlab_gives_for_text_and_complex(it):  # noqa: F811
    run(it, "a = sort('cab'); [b, i] = sort('cab', 'descend'); "
            "c = mat2str([1.23456 2], 3); d = mat2str('it''s'); "
            "e = deg2rad(180i); f = det(2+1i); g = fzero('sin', 3); "
            "[n, m] = tfdata(tf(3), 'v'); h = size(tf([1 2;3 4]));")
    assert val(it, "a") == "abc"
    assert val(it, "b") == "cba"
    assert np.asarray(val(it, "i")).reshape(-1).tolist() == [1, 3, 2]
    assert val(it, "c") == "[1.23 2]"
    assert val(it, "d") == "'it''s'"
    assert val(it, "e") == pytest.approx(np.pi * 1j)
    assert val(it, "f") == 2 + 1j
    assert val(it, "g") == pytest.approx(np.pi)
    assert np.atleast_1d(val(it, "n")).tolist() == [3]
    assert np.atleast_1d(val(it, "m")).tolist() == [1]
    assert np.asarray(val(it, "h")).tolist() == [2, 2]


def test_singular_inverse_warns_and_is_inf(it):  # noqa: F811
    out = run(it, "x = inv([1 2;2 4]);")
    assert "Matrix is singular to working precision." in out
    assert np.all(np.isinf(val(it, "x")))


def test_bar_of_nothing_draws_no_bars(it):  # noqa: F811
    run(it, "bar([]); barh([]);")


def _load_probe():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "tools" / "probe_edges.py"
    spec = importlib.util.spec_from_file_location("probe_edges", path)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    return probe


def test_the_probe_finds_no_raw_errors_in_the_fixed_functions():
    """The functions step 3 fixed, probed again: no raw Python error."""
    probe = _load_probe()
    names = ["sum", "pole", "tfdata", "flip", "sort", "norm", "mat2str",
             "contour", "fieldnames", "stepinfo", "fft", "pade", "jet"]
    _chosen, _calls, found, _generic, _slow = probe.probe(names, 60.0)
    assert not found, sorted(found)[:5]


# ──────────────────────────────────────────────────────────────
#  4. The release check: a clean probe over every function
# ──────────────────────────────────────────────────────────────

def test_the_probe_finds_no_raw_errors_in_any_function(tmp_path, monkeypatch):
    """
    Part of the release checks (roadmap, Phase 6): ``tools/probe_edges.py``
    over every console function (about 19,000 calls, 10 s) leaks no raw
    Python error. A new function that does fails here with the MATLAB line
    that reproduces it; run ``python tools/probe_edges.py NAME`` to see it.
    The probe's "generic" list (conversion errors shown in MATLAB's words)
    is not checked: it is a list to review, not to empty.
    """
    probe = _load_probe()
    monkeypatch.chdir(tmp_path)           # the probe's calls write files
    chosen, calls, found, _generic, _slow = probe.probe(None, 60.0)
    assert calls > 15000 and len(chosen) > 600     # it really ran
    leaks = [f"{name}: {kind}: {message} ({lines[0]})"
             for (name, kind, message), lines in sorted(found.items())]
    assert not leaks, chr(10).join(leaks[:10])
