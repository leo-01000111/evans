"""
Bug loop, round 5: the wrong answers and raw errors the round-4 hunt found
(tickets 401-439). Each test types MATLAB at the console and checks a value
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


def run(it, source: str, folder=None):
    results = it.run_script(source, "matlab",
                            folder=None if folder is None else str(folder))
    failed = [r for r in results if r.error]
    assert not failed, f"{failed[0].source!r} -> {failed[0].error}"
    return results


def error_of(it, source: str, folder=None) -> str:
    results = it.run_script(source, "matlab",
                            folder=None if folder is None else str(folder))
    failed = [r for r in results if r.error]
    assert failed, f"{source!r} ran without an error"
    return str(failed[0].error)


def text_of(it, source: str, folder=None) -> str:
    return "\n".join(r.output or "" for r in run(it, source, folder))


def val(it, name):
    return it.namespace[name]


def clean(message: str) -> None:
    """The message is MATLAB-style, not a Python exception leaking."""
    for bad in ("Traceback", "TypeError", "IndexError", "AttributeError",
                "KeyError", "ValueError", "NameError", "numpy", "ndarray",
                "object has no", "RecursionError"):
        assert bad not in message, message


# ── 422: nested anonymous functions keep what they captured ─────────

def test_422_nested_anonymous_function_keeps_captures(it):
    run(it, "a = 5; g = @(x) @(y) x + y + a; r = g(1)(2);")
    assert val(it, "r") == 8
    run(it, "a = 0; r2 = g(1)(2);")
    assert val(it, "r2") == 8


def test_422_anonymous_inside_arrayfun_and_cellfun(it):
    run(it, "a = 5; g = @(x) arrayfun(@(y) y + a, x); r = g([1 2]);")
    np.testing.assert_array_equal(np.ravel(val(it, "r")), [6, 7])
    run(it, "h = @() cellfun(@(y) y + a, {1 2}); a = 0; r = h();")
    np.testing.assert_array_equal(np.ravel(val(it, "r")), [6, 7])


def test_422_in_a_function_file(it, tmp_path):
    (tmp_path / "mk.m").write_text(
        "function r = mk(k)\n a = k;\n g = @(x) arrayfun(@(y) y + a, x);\n"
        " r = g([1 2]);\nend\n")
    run(it, "r = mk(10);", tmp_path)
    np.testing.assert_array_equal(np.ravel(val(it, "r")), [11, 12])


# ── 421: the catch identifier stays ─────────────────────────────────

def test_421_catch_identifier_is_kept(it):
    run(it, "try, error('x'), catch ME, d = 1; end; m = ME.message; "
            "c = class(ME);")
    assert val(it, "m") == "x" and val(it, "c") == "MException"


@pytest.mark.parametrize("name", ["class", "def", "str", "list", "in"])
def test_421_catch_identifier_named_like_python(it, name):
    run(it, f"try, error('x'), catch {name}, end; m = {name}.message;")
    assert val(it, "m") == "x"


# ── 423: NaN has no truth value ─────────────────────────────────────

@pytest.mark.parametrize("src", ["if NaN, end", "NaN & 1", "NaN | 1", "~NaN",
                                 "NaN && 1", "if [1 NaN], end",
                                 "x = NaN; while x, end"])
def test_423_nan_in_a_logical_context(it, src):
    assert "NaN's cannot be converted to logicals" in error_of(it, src)


def test_423_logical_of_a_cell(it):
    assert "Conversion to logical from cell" in error_of(it, "logical({1})")
    run(it, "a = [1 NaN] > 0; b = isnan(NaN) && true;")
    assert val(it, "b") is True or val(it, "b") == 1


def size_of(it, expr):
    run(it, f"sz = size({expr});")
    return tuple(int(v) for v in np.ravel(val(it, "sz")))


# ── 409, 410: an empty result is a whole [] ─────────────────────────

@pytest.mark.parametrize("expr", ["find(0)", "find(false)", "find(5>6)",
                                  "strfind('abc','z')", "strfind('','a')",
                                  "strfind('abc','abcd')",
                                  "regexp('abc','z','once')"])
def test_409_410_empty_result_is_zero_by_zero(it, expr):
    assert size_of(it, expr) == (0, 0)
    run(it, f"k = {expr}; r = k + 1; s.x = k; c = {{k}}; q = isequal(k, []);")
    assert val(it, "q") in (True, 1)
    assert np.size(val(it, "r")) == 0


# ── 424: deleting every element ─────────────────────────────────────

@pytest.mark.parametrize("src, dims", [
    ("x = 1:5; x(1:5) = [];", (1, 0)),
    ("x = 1:3; x(x > 0) = [];", (1, 0)),
    ("x = [1 2 3]; x(x > 0) = [];", (1, 0)),
    ("x = (1:3)'; x(1:3) = [];", (0, 1)),
    ("x = 1:5; x(:) = [];", (0, 0)),
])
def test_424_deleting_every_element(it, src, dims):
    run(it, src)
    assert size_of(it, "x") == dims


# ── 411: empty and false masks ──────────────────────────────────────

def test_411_false_mask_on_a_scalar(it):
    run(it, "x = 5; y = x(x > 6); z = x(false);")
    assert size_of(it, "y") == (0, 0) and size_of(it, "z") == (0, 0)
    assert text_of(it, "class(y)").strip().endswith("'double'")


def test_411_empty_char_and_cell_picks(it):
    assert text_of(it, "s = 'abc'; r = s(s == 'z')").strip().endswith("''")
    run(it, "r = 'abc'(1:0);")
    assert val(it, "r") == ""
    run(it, "c = {1, 2}; d = c(logical([0 0]));")
    assert size_of(it, "d") == (1, 0)


# ── 428: empty struct arrays keep their fields ──────────────────────

@pytest.mark.parametrize("expr, dims", [
    ("arr(1:0)", (1, 0)), ("arr([])", (0, 0)),
    ("arr(false(1,3))", (1, 0)), ("repmat(struct('a',1),0,1)", (0, 1))])
def test_428_empty_struct_array_keeps_fields(it, expr, dims):
    run(it, "arr = struct('a', {1, 2, 3}); e = " + expr + ";"
            " f = fieldnames(e);")
    assert size_of(it, "e") == dims
    assert list(val(it, "f")) == ["a"]


# ── 416: a global declared at the prompt is shared with functions ───

def test_416_global_at_the_prompt_reaches_a_function_file(it, tmp_path):
    (tmp_path / "fglob.m").write_text(
        "function fglob()\nglobal GG\nif isempty(GG), GG = 0; end\n"
        "GG = GG + 1;\nfprintf('GG=%d\\n', GG);\nend\n")
    run(it, "global GG\nGG = 10;", tmp_path)
    out = text_of(it, "fglob()", tmp_path) + text_of(it, "fglob()", tmp_path)
    run(it, "x = GG;", tmp_path)
    assert "GG=11" in out and "GG=12" in out
    assert val(it, "x") == 12


# ── 404: clear fname resets a function file's persistent ────────────

def test_404_clear_function_resets_its_persistent(it, tmp_path):
    (tmp_path / "cnt.m").write_text(
        "function n = cnt()\npersistent k\nif isempty(k), k = 0; end\n"
        "k = k + 1;\nn = k;\nend\n")
    run(it, "cnt(); cnt(); a = cnt(); clear cnt; b = cnt();", tmp_path)
    assert val(it, "a") == 3 and val(it, "b") == 1
    run(it, "cnt(); clear all; c = cnt();", tmp_path)
    assert val(it, "c") == 1


# ── 413: clear brings back what a variable hid ──────────────────────

@pytest.mark.parametrize("cmd", ["clear", "clear all", "clearvars",
                                 "clear s"])
def test_413_clear_restores_the_predefined_s(it, cmd):
    run(it, "s = 3;")
    run(it, cmd)
    assert text_of(it, "class(s)").strip().endswith("'tf'")
    run(it, "pi = 3;")
    run(it, "clear")
    assert abs(val(it, "pi") - 3.14159) < 1e-4


# ── 408: a colon range ends at its limit ────────────────────────────

def test_408_colon_range_never_overshoots(it):
    run(it, "x = 0:0.1:0.3; a = x(end) <= 0.3; b = x(end) == 0.3;"
            " z = 0:0.1:1; c = z(end) == 1; n = numel(z);"
            " w = 1:-0.1:0; d = w(end) == 0; m = numel(w);"
            " k = numel(0:0.1:0.35);")
    assert val(it, "a") and val(it, "b") and val(it, "c") and val(it, "d")
    assert (val(it, "n"), val(it, "m"), val(it, "k")) == (11, 11, 4)


# ── 420: rng(0) is MATLAB's default generator state ─────────────────

@pytest.mark.parametrize("seed", ["0", "'default'"])
def test_420_rng_zero_gives_matlabs_first_numbers(it, seed):
    run(it, f"rng({seed}); x = rand(1, 5);")
    np.testing.assert_allclose(np.ravel(val(it, "x")),
                               [0.8147, 0.9058, 0.1270, 0.9134, 0.6324],
                               atol=5e-5)


# ── 406: a fixed-step solver steps by FixedStep ─────────────────────

DECAY = ("new_system('m4'); add_block('simulink/Continuous/Integrator',"
         "'m4/I','InitialCondition','1'); add_block('simulink/Math "
         "Operations/Gain','m4/K','Gain','-1'); add_block("
         "'simulink/Sinks/To Workspace','m4/W','VariableName','yy',"
         "'SaveFormat','Array'); add_line('m4','I/1','K/1'); "
         "add_line('m4','K/1','I/1'); add_line('m4','I/1','W/1');")


def test_406_fixed_step_euler(it):
    run(it, DECAY + "set_param('m4','StopTime','1','Solver','ode1',"
                    "'FixedStep','0.25'); out = sim('m4'); y = out.yy; "
                    "t = out.tout;")
    np.testing.assert_allclose(np.ravel(val(it, "t")),
                               [0, 0.25, 0.5, 0.75, 1.0])
    assert abs(float(np.ravel(val(it, "y"))[-1]) - 0.75 ** 4) < 1e-12


def test_406_fixed_step_option_of_sim(it):
    run(it, DECAY + "set_param('m4','StopTime','1','Solver','ode1'); "
                    "out = sim('m4', 'FixedStep', 0.5); t = out.tout;")
    np.testing.assert_allclose(np.ravel(val(it, "t")), [0, 0.5, 1.0])


# ── 407: find_system by Type ────────────────────────────────────────

def test_407_find_system_type_block_leaves_out_the_root(it):
    run(it, DECAY + "a = find_system('m4', 'Type', 'block');"
                    "b = find_system('m4', 'Type', 'block_diagram');"
                    "c = find_system('m4');")
    assert sorted(val(it, "a")) == ["m4/I", "m4/K", "m4/W"]
    assert list(val(it, "b")) == ["m4"]
    assert "m4" in list(val(it, "c"))


# ── 405, 414, 426, 427: display of small values ─────────────────────

def test_405_string_array_deleted_to_one_is_a_scalar(it):
    out = text_of(it, 's = ["a" "b"]; s(1) = []\nclass(s)')
    assert "1×1 string array" not in out and '"b"' in out
    assert out.strip().endswith("'string'")


def test_414_disp_of_a_one_element_struct_array(it):
    out = text_of(it, "t = struct('a', {1, 2}); t(1) = []; disp(t)")
    assert "struct array" not in out and "a: 2" in out


def test_426_empty_field_shows_brackets(it):
    out = text_of(it, "u.a = []; u")
    assert "a: []" in out and "0×0" not in out


def test_427_cell_holding_a_string_array(it):
    assert "{1×2 string}" in text_of(it, 'p = {["a" "b"]}')
    assert "{2×1 string}" in text_of(it, 'p = {["a"; "b"]}')


# ── 436: warning with no arguments ──────────────────────────────────

def test_436_warning_alone_returns_the_states(it):
    out = text_of(it, "w = warning; a = w(1).identifier; b = w(1).state;")
    assert "Warning:" not in out
    assert val(it, "a") == "all" and val(it, "b") == "on"
    assert "All warnings have the state 'on'" in text_of(it, "warning")


# ── 425: input, output and state names show in a model's display ────

def test_425_names_in_the_display(it):
    out = text_of(it, "G = ss([-1 0; 0 -2], [1; 1], [1 1], 0, 'StateName',"
                      " {'a','b'}, 'InputName', 'u', 'OutputName', 'y')")
    assert "a" in out and "x1" not in out and "u1" not in out
    assert "y1" not in out
    out = text_of(it, "H = tf(1, [1 1], 'InputName', 'u', 'OutputName', 'y')")
    assert 'From input "u" to output "y":' in out
    assert "From input" not in text_of(it, "H2 = tf(1, [1 1])")


# ── 429, 430: format long under a scale factor, format short g ──────

def test_429_format_long_keeps_its_digits_under_the_factor(it):
    out = text_of(it, "format long\n[pi; exp(1)] * 1000")
    run(it, "format short")
    assert "1.0e+03 *" in out
    assert "3.141592653589793" in out and "2.718281828459045" in out


def test_430_format_short_g_has_no_scale_factor(it):
    out = text_of(it, "format short g\n[pi 1e5 1e-5]")
    run(it, "format short")
    assert "*" not in out
    assert "3.1416" in out and "1e+05" in out and "1e-05" in out


# ── 417: help of a user's function file ─────────────────────────────

def test_417_help_prints_the_files_comment_block(it, tmp_path):
    (tmp_path / "fcomment.m").write_text(
        "function y = fcomment(x)\n% FCOMMENT Summary line\n%   more text\n"
        "y = x;\nend\n")
    out = text_of(it, "help fcomment", tmp_path)
    assert "FCOMMENT Summary line" in out and "more text" in out
    assert "No help page" not in out
    (tmp_path / "nocomment.m").write_text("function y = nocomment(x)\ny=x;\n")
    assert "No help found for nocomment" in text_of(it, "help nocomment",
                                                    tmp_path)


# ── raw errors made clean: 412, 415, 419, 431-439 ───────────────────

def test_412_polyfit_of_nothing(it):
    msg = error_of(it, "polyfit([], [], 1)")
    clean(msg)
    assert "polyfit" in msg


def test_415_recursion_limit(it, tmp_path):
    (tmp_path / "frec.m").write_text(
        "function r = frec(n)\nif n == 0\n r = 0;\nelse\n"
        " r = 1 + frec(n - 1);\nend\nend\n")
    run(it, "r = frec(400);", tmp_path)
    assert val(it, "r") == 400
    msg = error_of(it, "frec(600)", tmp_path)
    assert "Maximum recursion limit of 500 reached" in msg
    assert len(msg.splitlines()) < 12
    clean(msg)


def test_419_linearize_without_ports_is_clean(it):
    run(it, DECAY)
    for call in ("linearize('m4')", "linearize('m4', 'R')"):
        msg = error_of(it, call)
        clean(msg)
        assert "linearize" in msg


def test_431_exception_throw_and_rethrow(it):
    assert error_of(it, "e = MException('a:b', 'm'); e.throw()") == \
        "Error in line 1: m"
    run(it, "e = MException('a:b', 'm'); try, e.rethrow(), catch q, "
            "ident = q.identifier; end")
    assert val(it, "ident") == "a:b"


@pytest.mark.parametrize("expr", ["strcmp('abc', {})", "strcmpi('abc', {})",
                                  "strcmp({'a'}, {})", "strcmp([1 2 3], {})"])
def test_432_strcmp_with_an_empty_cell(it, expr):
    run(it, f"r = {expr};")
    assert np.size(val(it, "r")) == 0


@pytest.mark.parametrize("call", [
    "sin(containers.Map())", "rms(@sin)", "vecnorm(@sin)", "power(@sin, 1)",
    "fieldnames(containers.Map())", "uminus(containers.Map())",
    "abs(containers.Map())", "inv(containers.Map())",
    "poly(containers.Map())"])
def test_433_functions_given_maps_and_handles(it, call):
    clean(error_of(it, call))


@pytest.mark.parametrize("call", [
    "floor(tf(1, [1 1]))", "ceil(tf(1, [1 1]))", "fix(tf(1, [1 1]))",
    "det(tf(1, [1 1]))", "rank(tf(1, [1 1]))", "det(ss(-1, 1, 1, 0))",
    "deal(@sin)", "circshift(@sin, 1)", "angle(tf(1, [1 1]))",
    "deconv(tf(1, [1 1]), 1)"])
def test_434_functions_given_systems_and_handles(it, call):
    clean(error_of(it, call))


@pytest.mark.parametrize("call", [
    "kurtosis([1 2 3], {})", "skewness([1 2 3], {})", "normest([1 2 3], {})",
    "fzero([1 2 3], {})", "fminunc([1 2 3], {})", "fminsearch([1 2 3], {})",
    "decimate([], [])", "deconv([], [])", "fir1([], [])",
    "sparse([], [])", "speye([], [])", "hann({[]})", "kaiser({[]})",
    "freqz([], [])", "xcorr(1:0)", "findgroups(ones(2,2,2))",
    "fsolve([1 2 3], {})", "lsqnonlin([1 2 3], {})", "chol([], [])",
    "lu([], [])"])
def test_435_empty_arguments(it, call):
    clean(error_of(it, call))


def test_437_complex_block_parameter(it):
    run(it, "new_system('m7'); add_block('simulink/Math Operations/Gain',"
            "'m7/K', 'Gain', '2');")
    msg = error_of(it, "set_param('m7/K', 'Gain', 1+2i)")
    clean(msg)
    assert "real" in msg


@pytest.mark.parametrize("call", [
    "histcounts(1:5, 5:-1:1)", "hist(magic(3), -1)",
    "sortrows(magic(3), 1, 2)", "addtodate(737791, 1, 2)",
    "evalfr(tf(1, [1 1]), 'abc')", "initial(tf(1, [1 1]), 'abc')",
    "sparse(zeros(0,3), 1)",
    "reshape({[]})", "cheby1(1, 1, 1, 1, 1)", "fill(magic(3), 1, 2)",
    "tfdata(ss(-1, 1, 1, 0), 1:5)", "xlsread(1:5, 1:5, 1:5)"])
def test_439_assorted_bad_calls(it, call):
    clean(error_of(it, call))


# CI, 2026-12-19: python-control 0.10.2 converts a MIMO state-space model
# and expands a SISO model against a matrix, where 0.10.1 raised. Evans now
# does both itself, so the answer no longer depends on the version.

def test_tfdata_of_a_mimo_state_space_model(it):
    run(it, "H = ss([-1 0;0 -2],[1 0;0 1],eye(2),zeros(2)); [n,d] = tfdata(H);"
            " t = size(n); g11 = polyval(n{1,1},1)/polyval(d{1,1},1);"
            " g22 = polyval(n{2,2},1)/polyval(d{2,2},1); z = any(n{1,2});")
    assert val(it, "t").tolist() == [2, 2]
    assert val(it, "g11") == pytest.approx(1 / 2)
    assert val(it, "g22") == pytest.approx(1 / 3)
    assert not val(it, "z")


@pytest.mark.parametrize("source, gains", [
    ("G = minus(tf(1, [1 1]), 0:0.5:1);", [[1.0, 0.5, 0.0]]),
    ("G = [1 2] - tf(1, [1 1]);", [[0.0, 1.0]]),
    ("G = plus(tf(1, [1 1]), [1 2]);", [[2.0, 3.0]]),
    ("G = ss(-1, 1, 1, 0) - [1 2; 3 4];", [[0.0, -1.0], [-2.0, -3.0]]),
])
def test_siso_model_expands_against_a_matrix(it, source, gains):
    run(it, source + " k = dcgain(G);")
    np.testing.assert_allclose(np.atleast_2d(val(it, "k")), gains,
                               atol=1e-12)

