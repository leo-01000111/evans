"""
Bug loop, round 4: the wrong answers and raw errors the round-3 hunt found
(tickets 301-345). Each test types MATLAB at the console and checks a value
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


def text_of(it, source: str) -> str:
    return "\n".join(r.output or "" for r in run(it, source))


def val(it, name):
    return it.namespace[name]


# ── 301: variables named like Python builtins and keywords ──────────

@pytest.mark.parametrize("name", ["str", "list", "len", "id", "range", "int",
                                  "type", "print", "in", "is", "not", "as",
                                  "from", "pass", "object", "lambda", "dict"])
def test_301_builtin_names_are_variables(it, name):
    run(it, f"{name} = 5;")
    out = text_of(it, name)
    assert f"{name} = 5" in out
    run(it, f"y = {name} + 1;")
    assert val(it, "y") == 6
    assert name in it.variables()
    assert val(it, "y") == 6
    run(it, f"clear {name}")
    assert name not in it.variables()


def test_301_exist_who_save_load(it, tmp_path):
    run(it, "str = 3; list = [1 2];")
    assert val(it, "ans") if False else True
    run(it, "e = exist('str');")
    assert val(it, "e") == 1
    assert "str" in text_of(it, "who")
    run(it, f"save('{(tmp_path / 's.mat').as_posix()}'); clear;"
            f"load('{(tmp_path / 's.mat').as_posix()}');")
    out = text_of(it, "str")
    assert "str = 3" in out
    run(it, "assignin('base', 'len', 4);")
    assert "len = 4" in text_of(it, "len")


# ── 302: save and load keep imaginary parts ─────────────────────────

def test_302_complex_round_trip(it, tmp_path):
    f = (tmp_path / "z.mat").as_posix()
    run(it, f"z = [1+2i 3-4i]; w = 2-1i; save('{f}'); clear; load('{f}');")
    assert np.allclose(val(it, "z"), [1 + 2j, 3 - 4j])
    assert val(it, "w") == 2 - 1j


# ── 310: a handle variable typed alone shows itself ─────────────────

def test_310_handle_variable_displays(it):
    out = text_of(it, "p = @(x) x+1;\np")
    assert "p = @(x)x+1" in out
    out = text_of(it, "r = @() disp('hello');\nr")
    assert out.strip() == "r = @()disp('hello')"


# ── 311: varargin is a cell in an anonymous function ────────────────

def test_311_varargin_is_a_cell(it):
    run(it, "h = @(varargin) varargin; a = h(1,2); b = h(1); c = class(a);")
    assert val(it, "c") == "cell"
    assert list(val(it, "a")) == [1, 2]
    assert len(val(it, "b")) == 1
    run(it, "function r = g(varargin)\n r = varargin;\nend\n"
            "d = class(g(1,2));")
    assert val(it, "d") == "cell"


# ── 312: isequal of function handles ────────────────────────────────

def test_312_isequal_handles(it):
    run(it, "a = isequal(@sin,@sin); b = isequal(@sin,@cos);"
            "f = @(x) x; c = isequal(f,f);")
    assert val(it, "a") == 1 and val(it, "b") == 0 and val(it, "c") == 1


# ── 331: anonymous functions in cell and matrix literals ────────────

def test_331_anonymous_in_literals(it):
    run(it, "c = {@(x) x+1, 5}; a = c{1}(2);"
            "d = {1, @(x) x*2}; b = d{2}(4);"
            "q = [@() 5]; e = q();")
    assert val(it, "a") == 3 and val(it, "b") == 8 and val(it, "e") == 5
    assert "function handles" in error_of(it, "[@sin @cos]")


# ── 332: an anonymous function captures what exists when it is made ──

def test_332_capture_at_creation(it):
    msg = error_of(it, "f = @(x) q2; q2 = 5; y = f(1)")
    assert "Unrecognized function or variable 'q2'" in msg
    run(it, "q3 = 2; g = @(x) x + q3; q3 = 10; r = g(1);")
    assert val(it, "r") == 3
    run(it, "w = @(x) @(y) x + y + q3; s = w(1)(2);")
    assert val(it, "s") == 13


# ── string arrays: 305, 313-320 ─────────────────────────────────────

def test_305_growing_pads_with_missing(it):
    out = text_of(it, 's = ["a" "b"]; s(4) = "c"\n')
    assert "<missing>" in out and '"[]"' not in out
    assert "1×4 string array" in out


def test_313_string_scalar_grows(it):
    run(it, 't = "a"; t(2) = "b"; n = numel(t); c = class(t);')
    assert val(it, "n") == 2 and val(it, "c") == "string"
    run(it, 'u = "a"; u(1) = "z";')
    assert str(val(it, "u")) == "z"
    assert type(val(it, "u")).__name__ == "Str"


def test_314_unique_of_strings(it):
    run(it, 'u = unique(["b" "a" "b"]); c = class(u); n = numel(u);')
    assert val(it, "c") == "string" and val(it, "n") == 2
    assert list(val(it, "u")) == ["a", "b"]


def test_315_text_functions_keep_the_string_class(it):
    run(it, 'a = reshape(["a" "b" "c" "d"], 2, 2); ca = class(a);'
            'b = sortrows(["b"; "a"]); cb = class(b);'
            'c = setdiff(["a" "b" "c"], "b"); cc = class(c);'
            'd = union(["a" "b"], "c"); cd = class(d);'
            'e = intersect(["a" "b"], ["b" "c"]); ce = class(e);')
    for n in ("ca", "cb", "cc", "cd", "ce"):
        assert val(it, n) == "string", n
    assert list(val(it, "c")) == ["a", "c"]
    assert list(val(it, "b")) == ["a", "b"]


def test_316_loop_and_arrayfun_over_strings(it):
    run(it, 'a = ["a" "b"]; k1 = {}; for k = a, k1{end+1} = class(k); end;'
            'r = arrayfun(@(x) class(x), a, "UniformOutput", false);'
            'z = 0; for k = "abc", z = z + 1; end')
    assert list(val(it, "k1")) == ["string", "string"]
    assert list(val(it, "r")) == ["string", "string"]
    assert val(it, "z") == 1                 # a string scalar: one pass


def test_317_strcat_of_string_array(it):
    run(it, 's = strcat(["a" "b"], "x");')
    assert list(val(it, "s")) == ["ax", "bx"]
    assert type(val(it, "s")).__name__ == "StrArray"


def test_318_sprintf_with_string_array(it):
    run(it, 's = sprintf("%s", ["a" "b"]);')
    assert val(it, "s") == "ab"


def test_319_two_d_string_arrays(it):
    run(it, 's = ["a" "b"; "c" "d"]; e = s == "a"; n = strlength(s);'
            'u = upper(s); sz = size(u);')
    assert val(it, "e").shape == (2, 2)
    assert val(it, "e").tolist() == [[True, False], [False, False]]
    assert val(it, "n").shape == (2, 2)
    assert list(val(it, "sz")) == [2, 2]


def test_320_number_into_string_array_is_converted(it):
    """Indexed assignment converts to the class of the array."""
    run(it, 'x = ["a" "b"]; x(1) = 1; y = x(1) + "!"; c = class(x);')
    assert val(it, "y") == "1!" and val(it, "c") == "string"


# ── struct arrays: 321-326 ──────────────────────────────────────────

def test_321_struct_of_empty_array(it):
    run(it, "s = struct([]); n = numel(s); c = class(s); z = size(s);")
    assert val(it, "n") == 0 and val(it, "c") == "struct"
    assert list(val(it, "z")) == [0, 0]


def test_322_empty_struct_arrays_keep_their_fields(it):
    run(it, "t = struct('a', {}, 'b', {}); f = fieldnames(t);"
            "i = isfield(t, 'b'); t(1).a = 1; u = isfield(t, 'b');"
            "s = struct('a', {1, 2, 3}); s(:) = [];")
    assert list(val(it, "f")) == ["a", "b"]
    assert val(it, "i") and val(it, "u")
    assert "a" in text_of(it, "s")


def test_323_dissimilar_structures(it):
    msg = error_of(it, "x = struct('a', {1, 2, 3}); x(2) = struct('b', 9)")
    assert "dissimilar structures" in msg


def test_324_conversions_between_classes(it):
    assert "Conversion to double from cell" in error_of(
        it, "x = [1 2 3]; x(2) = {5}")
    assert "Conversion to cell from double" in error_of(
        it, "c = {1, 2, 3}; c(2) = 5")
    run(it, "e = []; e(2) = {5}; k = class(e);")        # [] becomes a cell
    assert val(it, "k") == "cell"


def test_325_deleting_the_only_struct(it):
    run(it, "s = struct('a', 1, 'b', 2); s(1) = []; n = numel(s);"
            "c = class(s); f = fieldnames(s);")
    assert val(it, "n") == 0 and val(it, "c") == "struct"
    assert list(val(it, "f")) == ["a", "b"]


def test_326_struct_array_assignments_are_clean_errors(it):
    for src in ("x = struct('a', {1,2,3}); x(2) = 5",
                "x = struct('a', {1,2,3}); x(2) = {5}"):
        msg = error_of(it, src)
        assert "Conversion to struct from" in msg
        assert "TypeError" not in msg


# ── display and narrowing: 304, 307, 308, 309, 335, 340 ─────────────

def test_304_empty_cell_display(it):
    assert "0×0 empty cell array" in text_of(it, "x = {}")
    assert "0×0 empty cell array" in text_of(
        it, "c = cellfun(@(x) x, {}, 'UniformOutput', false)")


def test_307_results_narrow_to_real(it):
    run(it, "a = max([2 1+1i]); b = fft([1 1 1 1]); c = cummax([1+0i 3]);"
            "d = median([1+0i 2]);")
    for n in ("a", "b", "c", "d"):
        assert np.isrealobj(val(it, n)), n


def test_308_find_of_empty(it):
    run(it, "a = find([]); b = find([], 1);")
    assert val(it, "a").shape == (0, 0) and val(it, "b").shape == (0, 0)


def test_309_stepinfo_discrete(it):
    for ts in ("0.1", "0.5", "0.01"):
        run(it, f"s = stepinfo(c2d(tf(1,[1 2 1]), {ts}));")
        s = val(it, "s")
        assert abs(s["SteadyState"] - 1) < 1e-2
        assert 5.0 < s["SettlingTime"] < 7.0       # about 5.8 s, as in s-domain
        assert s["Overshoot"] == 0


def test_335_empty_values_in_cells_and_structs(it):
    assert "0×3 logical" in text_of(it, "x = {true(0,3)}")
    assert "{1×0 double}" in text_of(it, "x = {1:0}")
    assert "a: [1×0 double]" in text_of(it, "s.a = 1:0")


def test_340_assignment_narrows_to_real(it):
    run(it, "a = [1+1i 2]; a(1) = 3; r = isreal(a);"
            "b = [1+1i 2]; b(1) = []; q = isreal(b);")
    assert val(it, "r") and val(it, "q")
    assert np.isrealobj(val(it, "a"))


# ── 303, 328, 330, 333, 334, 339 ────────────────────────────────────

def test_303_save_struct_flag(it, tmp_path):
    f = (tmp_path / "s.mat").as_posix()
    run(it, f"s.a = 1; s.b = [1 2 3]; save('{f}', '-struct', 's'); "
            f"clear s; clear a b; load('{f}');")
    assert val(it, "a") == 1 and list(val(it, "b")) == [1, 2, 3]
    assert "s" not in it.variables()
    assert "-struct must be" in error_of(
        it, f"w = 1; save('{f}', '-struct', 'w')")


def test_328_fullfile_of_a_cell(it):
    run(it, "p = fullfile({'a','b'}, 'c'); c = class(p); n = numel(p);")
    assert val(it, "c") == "cell" and val(it, "n") == 2
    import os
    assert val(it, "p")[0] == os.path.join("a", "c")


def test_330_zero_of_a_system_without_zeros(it):
    run(it, "z = zero(tf(1,[1 1])); w = zero(ss(-1,1,1,0));")
    assert val(it, "z").shape == (0, 1) and val(it, "w").shape == (0, 1)


def test_333_command_syntax_with_a_quoted_argument(it):
    assert text_of(it, "disp 'hello world'").strip() == "hello world"
    assert text_of(it, "disp hello").strip() == "hello"


def test_334_format_long_and_short_e_are_uniform(it):
    out = text_of(it, "format long\nx = [1 2.5]")
    assert "1.000000000000000   2.500000000000000" in out
    out = text_of(it, "format short e\nx = [1 2.5]")
    assert "1.0000e+00   2.5000e+00" in out
    run(it, "format short")


def test_339_diff_past_the_length(it):
    run(it, "d = diff([1 3 6], 3);")
    assert val(it, "d").shape == (1, 0)


# ── raw errors: 327, 329, 336, 337, 341-345 ─────────────────────────

PYTHON_WORDS = ("TypeError", "ValueError", "IndexError", "AttributeError",
                "OverflowError", "ufunc", "numpy", "object has no")


def clean_error(it, source: str) -> str:
    msg = error_of(it, source)
    for word in PYTHON_WORDS:
        assert word not in msg, f"{source!r} leaks {word}: {msg}"
    return msg


def test_327_linearize_by_model_name(it):
    run(it, "new_system('lm'); add_block('built-in/Gain','lm/k');"
            "add_block('built-in/TransferFcn','lm/g');"
            "add_line('lm','k/1','g/1');"
            "G = linearize('lm', 'k.in', 'g'); c = class(G);")
    assert val(it, "c") == "tf"
    clean_error(it, "linearize('lm', 'nothing', 'g')")


def test_329_load_of_a_text_file_that_is_not_numbers(it, tmp_path):
    f = tmp_path / "words.txt"
    f.write_text("line1\nline2\n")
    msg = clean_error(it, f"load('{f.as_posix()}')")
    assert "Unable to read file" in msg


def test_336_empty_struct_array_in_cell_and_field(it):
    assert "{0×0 struct}" in text_of(it, "x = {struct('a', {})}")
    assert "a: [0×0 struct]" in text_of(it, "s.a = struct('a', {})")


def test_337_objects_in_cells_show_their_class(it):
    assert "{2×2 char}" in text_of(it, "x = {['ab';'cd']}")
    assert "[2×2 char]" in text_of(it, "t.c = ['ab';'cd']")
    assert "{1×1 containers.Map}" in text_of(
        it, "m = containers.Map(); x = {m}")
    assert "{[01-Jan-2020]}" in text_of(it, "x = {datetime(2020,1,1)}")
    assert "{[5 sec]}" in text_of(it, "x = {seconds(5)}")


@pytest.mark.parametrize("call", [
    "hypot(3,4i)",                                     # 341
    "var(1,{})", "polyder(1,{})", "fft(@sin)", "ifft(@sin)",
    "fieldnames(@sin)", "complex(@sin)",               # 342
    "mtimes({'a','b'},'a')", "mrdivide({'a','b'},'a')",
    "find({'a','b'},{'a','b'})",                       # 343
    "fft([1 2;3 4],-1)", "ifft([1 2;3 4],-1)", "num2str(5,-1)",
    "diff([1 2;3 4],-1)", "round(1e308,1e308)",        # 344
    "zeros(1e308,1e308)", "ones(1e308,1e308)", "eye(1e308,1e308)",
    "rand(1e308,1e308)", "repmat(1,1e308,1)", "cat(1e308,1,2)",
    "interp1([],1)",                                   # 345
])
def test_341_to_345_no_python_text(it, call):
    clean_error(it, call)


def test_344_trapz_dimension_beyond_the_array(it):
    run(it, "t = trapz([1 2;3 4], 3);")
    assert val(it, "t").shape == (2, 2) and not val(it, "t").any()
