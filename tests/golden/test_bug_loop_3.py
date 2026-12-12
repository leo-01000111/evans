"""
Bug loop, round 3: the wrong answers and raw errors the round-2 hunt found
(tickets 201-238). Each test types MATLAB at the console and checks a value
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
                "ControlMIMO", "object has no attribute", "numpy",
                "LinAlgError", "bound method"):
        assert bad not in msg.replace("Error in line", ""), msg


def size_of(it, expr: str):
    run(it, f"s__ = size({expr});")
    return tuple(int(v) for v in np.atleast_1d(val(it, "s__")))


# 201 ---------------------------------------------------------------

@pytest.mark.parametrize("expr, shape", [
    ("x(x>5)", (4, 1)),
    ("x([1;2;3])", (3, 1)),
    ("x([1 2;3 4])", (2, 2)),
    ("x([1 2 3])", (1, 3)),
    ("x(logical(eye(3)))", (3, 1)),
    ("x(logical([1 0 1]))", (1, 2)),
    ("v([1 2;1 2])", (2, 2)),
    ("v([1;2])", (1, 2)),
    ("c([1 2])", (2, 1)),
    ("c([1 2;1 2])", (2, 2)),
    ("w([1 1 1])", (1, 3)),
    ("w([1;1])", (2, 1)),
    ("x(false(3))", (0, 1)),
    ("v(logical([0 0 0]))", (1, 0)),
])
def test_201_linear_index_shape(it, expr, shape):
    run(it, "x=magic(3); v=1:3; c=(1:3)'; w=5;")
    assert size_of(it, expr) == shape


def test_201_matrix_index_is_read_down_columns(it):
    run(it, "x=magic(3); y=x([1 2;3 4]);")
    assert val(it, "y").tolist() == [[8, 3], [4, 1]]
    run(it, "z=x(x>5)';")
    assert val(it, "z").tolist() == [8, 9, 6, 7]


# 203 ---------------------------------------------------------------

def test_203_assigning_a_function_without_outputs(it):
    run(it, "function h2()\n  disp('hi')\nend")
    msg = error_of(it, "x = h2();")
    assert "Too many output arguments" in msg
    run(it, "h2();")                       # as a statement it is fine


# 204, 205 ----------------------------------------------------------

@pytest.mark.parametrize("src, want", [
    ("(1+2i)*(1-2i)", 5), ("1i*1i", -1), ("1i^2", -1),
    ("sum([1+2i 3-2i])", 4), ("prod([1+1i 1-1i])", 2), ("1+0i", 1),
])
def test_204_zero_imaginary_is_real(it, src, want):
    run(it, f"x = {src};")
    x = val(it, "x")
    assert not np.iscomplexobj(x) and x == want


def test_204_complex_function_stays_complex(it):
    run(it, "x = complex(1,0); r = isreal(x);")
    assert not val(it, "r")


def test_205_linspace_one_point(it):
    run(it, "a = linspace(0,1,1); b = linspace(2,5,1);")
    assert val(it, "a") == 1 and val(it, "b") == 5


# 220, 214 ----------------------------------------------------------

@pytest.mark.parametrize("src", [
    "tf(1,[1 1])+ss(-2,1,1,0)", "ss(-2,1,1,0)+tf(1,[1 1])",
    "tf(1,[1 1])*ss(-2,1,1,0)", "ss(-2,1,1,0)*tf(1,[1 1])",
    "parallel(tf(1,[1 1]),ss(-2,1,1,0))",
    "series(tf(1,[1 1]),ss(-2,1,1,0))",
    "feedback(tf(1,[1 1]),ss(-2,1,1,0))",
])
def test_220_ss_outranks_tf(it, src):
    run(it, f"c = class({src});")
    assert val(it, "c") == "ss"


@pytest.mark.parametrize("sign", ["3", "0"])
def test_214_feedback_sign_is_plus_or_minus_one(it, sign):
    msg = error_of(it, f"feedback(tf(1,[1 1]),tf(1,[1 2]),{sign});")
    assert "sign" in msg
    no_raw(msg)


# 221 ---------------------------------------------------------------

@pytest.mark.parametrize("src", [
    "roots([1 2;3 4])", "conv([1 2;3 4],[1 2])", "conv([1 2],[1 2;3 4])",
    "polyval([1 2;3 4],2)", "polyder([1 2;3 4])", "polyint([1 2;3 4])",
])
def test_221_polynomial_functions_want_vectors(it, src):
    no_raw(error_of(it, f"x = {src};"))


def test_221_vectors_still_work(it):
    run(it, "r = roots([1 -3 2]); c = conv([1 2]',[1 2]); p = polyval([1 2 3],2);")
    assert val(it, "p") == 11


# 222 ---------------------------------------------------------------

def test_222_pulse_width_is_a_percent_of_the_period(it):
    run(it, "new_system('m'); add_block('Pulse Generator','m/c',"
            "'Period','1','PulseWidth','25'); add_block('Out1','m/y'); "
            "add_line('m','c/1','y/1'); o = sim('m',2); u = unique(o.yout); "
            "w = str2double(get_param('m/c','PulseWidth'));")
    assert np.ravel(val(it, "u")).tolist() == [0, 1]
    assert val(it, "w") == 25
    frac = np.mean(val(it, "o").yout > 0.5)
    assert 0.2 < frac < 0.3


# 210-213, 215, 233 -------------------------------------------------

def test_210_tfdata_of_a_mimo_model(it):
    run(it, "G = tf({1;2},{[1 1];[1 2]}); [n,d] = tfdata(G); "
            "s = size(n); a = n{2}; b = d{2}; "
            "H = tf({1 2;3 4},{[1 1] [1 2];[1 3] [1 4]}); "
            "[m,e] = tfdata(H); t = size(m); c = m{2,1};")
    assert val(it, "s").tolist() == [2, 1]
    assert val(it, "a").tolist() == [0, 2]
    assert val(it, "b").tolist() == [1, 2]
    assert val(it, "t").tolist() == [2, 2]
    assert val(it, "c").tolist() == [0, 3]


def test_211_gram_of_a_stable_discrete_model(it):
    run(it, "w = gram(ss(0.5,1,1,0,0.1),'c'); o = gram(ss(0.5,1,1,0,0.1),'o');")
    assert val(it, "w") == pytest.approx(4 / 3)
    assert val(it, "o") == pytest.approx(4 / 3)
    assert "stable" in error_of(it, "gram(ss(1.5,1,1,0,0.1),'c');")


def test_233_gram_cholesky_factor(it):
    run(it, "r = gram(ss(-1,1,1,0),'cf'); q = gram(ss(-1,1,1,0),'of');")
    assert val(it, "r") == pytest.approx(np.sqrt(0.5))
    assert val(it, "q") == pytest.approx(np.sqrt(0.5))


def test_212_names_in_the_constructor_and_set(it):
    run(it, "H = tf(1,[1 1],'InputName','u','OutputName','y'); "
            "a = H.InputName{1}; b = H.OutputName{1}; "
            "K = ss(-1,1,1,0,'StateName','x'); c = K.StateName{1};")
    assert (val(it, "a"), val(it, "b"), val(it, "c")) == ("u", "y", "x")
    run(it, "H = tf(1,[1 1]);")
    run(it, "set(H,'InputName','v');")          # a separate statement
    run(it, "d = H.InputName{1};")
    assert val(it, "d") == "v"


def test_213_variable_p(it):
    text = out_of(it, "H = tf(1,[1 1],'Variable','p')")
    assert "p + 1" in text and "s + 1" not in text
    no_raw(error_of(it, "tf(1,[1 1],'Variable','q');"))


def test_215_static_gain_display(it):
    for src in ("tf(5)", "tf(1,[1 1])^0", "tf(1,[1 1])-tf(1,[1 1])"):
        text = out_of(it, src)
        assert "Static gain." in text and "Continuous-time" not in text
        assert "/" not in text


# 202, 209, 216, 223: display ---------------------------------------

@pytest.mark.parametrize("src, text", [
    ("x=[5]", "x = 5"), ("x=mod(-7,3)", "x = 2"), ("x=rem(5,3)", "x = 2"),
    ("x=sind(30)", "x = 0.5000"), ("x=[true]", "x = 1"),
    ("x=[int8(5)]", "x = 5"),
    ("x=interp1([1 2],[3 4],1.5)", "x = 3.5000"),
])
def test_202_one_by_one_prints_as_a_scalar(it, src, text):
    assert out_of(it, src).strip() == text


@pytest.mark.parametrize("src, text", [
    ("x=zeros(1,0)", "1×0 empty double row vector"),
    ("x=zeros(0,1)", "0×1 empty double column vector"),
    ("x=1:0", "1×0 empty double row vector"),
    ("x=int8([])", "0×0 empty int8 matrix"),
    ("x=zeros(0,3)", "0×3 empty double matrix"),
])
def test_209_empty_wording(it, src, text):
    assert text in out_of(it, src)


def test_216_disp_of_char_matrix_and_display(it):
    assert out_of(it, "disp(['ab';'cd'])").split() == ["ab", "cd"]
    assert "x = 5" in out_of(it, "x=5; display(x)")


def test_223_disp_with_an_output_returns_the_text(it):
    text = out_of(it, "x = disp(5);")
    assert text == ""
    assert val(it, "x") == "5\n"


# 217-219, 226: display ---------------------------------------------

def test_217_complex_with_rounding_noise_has_one_format(it):
    assert out_of(it, "exp(1i*pi)").strip() == "ans = -1.0000 + 0.0000i"
    assert out_of(it, "(-1)^0.5").strip() == "ans = 0.0000 + 1.0000i"
    assert out_of(it, "3+4i").strip() == "ans = 3 + 4i"


def test_226_mixed_e_and_fixed_row(it):
    assert out_of(it, "x=[1e-4 1]").split() == ["x", "=", "1.0000e-04",
                                                 "1.0000e+00"]
    assert "1.0000e+10   1.0000e+00" in out_of(it, "x=[1e10 1]")


def test_218_empty_and_one_by_one_struct_arrays(it):
    text = out_of(it, "s=struct('a',{})")
    assert "0×0 empty struct array with fields:" in text and "a" in text
    text = out_of(it, "s=struct('a',{}); s(1).a=3; s")
    assert "a: 3" in text and "struct array" not in text


def test_219_matrix_field_keeps_its_shape(it):
    assert "m: [2×2 double]" in out_of(it, "s.m=[1 2;3 4]")
    assert "[1 2 3]" in out_of(it, "s.v=[1 2 3]")


# 206 ---------------------------------------------------------------

def test_206_integer_with_single_is_an_error(it):
    """Reverted 2026-12-12: MATLAB R2023a raises MATLAB:mixedClasses for an
    integer with a single (reference probe 62), whatever the hunter read."""
    assert "same class" in error_of(it, "int8(1)+single(1);")
    assert "same class" in error_of(it, "class(single(1)+int8(1));")
    assert "int16" in error_of(it, "int8(1)+int16(1);")


# 224 ---------------------------------------------------------------

def test_224_sim_with_stop_time_zero_gives_one_sample(it):
    run(it, "new_system('m'); add_block('Constant','m/c','Value','3'); "
            "add_block('Integrator','m/i'); add_block('Out1','m/y'); "
            "add_line('m','c/1','y/1'); add_line('m','c/1','i/1'); "
            "o = sim('m',0); t = o.tout; y = o.yout;")
    assert np.ravel(val(it, "t")).tolist() == [0.0]
    assert np.ravel(val(it, "y")).tolist() == [3.0]
    assert "negative" in error_of(it, "sim('m',-1);")


# 225 ---------------------------------------------------------------

def caught(it, source: str):
    run(it, f"try, {source}, catch e, eid = e.identifier; "
            f"msg = e.message; end")
    return val(it, "eid"), val(it, "msg")


def test_225_error_identifiers_and_texts(it):
    run(it, "s = struct('x',1); x = 1:3; A = zeros(2); B = ones(2,3);")
    assert caught(it, "s.y")[0] == "MATLAB:nonExistentField"
    ident, msg = caught(it, "x{1}")
    assert ident == "MATLAB:cellRefFromNonCell"
    assert msg == "Brace indexing is not supported for variables of this type."
    assert caught(it, "A(3,3)")[1] == ("Index in position 1 exceeds array "
                                       "bounds. Index must not exceed 2.")
    assert caught(it, "x(0)")[1] == ("Index in position 1 is invalid. Array "
                                     "indices must be positive integers or "
                                     "logical values.")
    assert caught(it, "B(7)=1")[1] == ("Attempt to grow array along "
                                       "ambiguous dimension.")


# 229 ---------------------------------------------------------------

def test_229_function_handles_print_as_handles(it):
    assert out_of(it, "f=@sin").strip() == "f = @sin"
    assert out_of(it, "disp(@norm)").strip() == "@norm"
    text = out_of(it, "s.f=@sin")
    assert "@sin" in text and "method" not in text
    assert out_of(it, "g=@(x)x+1").strip() == "g = @(x)x+1"


# 230-238: raw errors made clean ------------------------------------

@pytest.mark.parametrize("src", [
    "step(tf(1,[1 -0.5],0.1),0:0.05:0.2)",
    "c2d(tf(1,[1 1]),'a')",
    "pade(0.5,0)",
    "interp1([1 2 3],[1 2],1.5)",
    "polyfit([1 2],[1 2 3],1)",
    "5/[1 2]",
])
def test_raw_errors_are_clean(it, src):
    no_raw(error_of(it, f"{src};"))


def test_232_c2d_takes_options_after_the_method(it):
    run(it, "a = c2d(tf(1,[1 1]),0.1,'tustin',10); "
            "b = c2d(tf(1,[1 1]),0.1,'tustin',"
            "c2dOptions('PrewarpFrequency',10)); "
            "d = a.Numerator{1} - b.Numerator{1};")
    assert np.allclose(val(it, "d"), 0)


def test_234_colon_with_a_complex_end_uses_the_real_part(it):
    run(it, "x = 1:3+1i;")
    assert val(it, "x").tolist() == [1, 2, 3]


def test_351_discrete_display_has_no_stray_dt_line(it):
    text = out_of(it, "c2d(tf(1,[1 1]),0.1)")
    assert "dt =" not in text and "Sample time" in text
