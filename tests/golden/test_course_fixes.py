"""
What running published MATLAB courses turned up: syntax, live scripts,
graphics handles and the common functions Evans lacked. Expected values are
MATLAB's documented ones, or worked out by hand.
"""

import textwrap

import numpy as np
import pytest

from evans.console import figures
from evans.console.interpreter import Interpreter
from evans.console.live.document import Cell, join_open_blocks


@pytest.fixture
def drawn():
    specs: list = []
    old = figures.set_figure_sink(lambda s: specs.append(s))
    yield specs
    figures.set_figure_sink(old)


def run(code: str) -> str:
    """What a script prints; an error in it fails the test."""
    out = []
    for r in Interpreter().run_script(textwrap.dedent(code), "matlab"):
        assert not r.error, r.error
        out.append(r.output)
    return "".join(out)


def error(code: str) -> str:
    return next(r.error for r in Interpreter().run_script(
        textwrap.dedent(code), "matlab") if r.error)


def values(code: str) -> np.ndarray:
    """``x`` after a script, as plain numbers."""
    it = Interpreter()
    for r in it.run_script(textwrap.dedent(code), "matlab"):
        assert not r.error, r.error
    x = it.namespace["x"]
    return np.asarray(getattr(x, "m", x)).squeeze()


def check(code: str, expected, tol: float = 1e-4) -> None:
    np.testing.assert_allclose(values(code), expected, atol=tol)


# ── the language ────────────────────────────────────────────────

@pytest.mark.parametrize("code, out", [
    ("a = 1; b = 2; clearvars -except b\ndisp(exist('a') + 10*exist('b'))",
     "10"),
    ('disp("f = " + 0.1)', "f = 0.1"),
    ('disp("n = " + 3)', "n = 3"),
    ('disp("is " + true)', "is true"),
    ("sprintf('%.d', 2)", "2"),
    ("disp('that isn''t (it')\nsyms u v\ndisp(u + v)", "u + v"),
])
def test_statement(code, out):
    assert out in run(code)


def test_clear_v_clears_only_v():
    """It was read as ``clear variables`` and emptied the workspace."""
    check("a = 1; v = 2;\nclear v\nx = a + exist('v');", 1)
    check("""
        x = f;
        function y = f
            a = 1; v = 2;
            clear v
            y = a;
        end
        """, 1)


def test_matrix_rows_on_their_own_lines_are_not_commands():
    check("""
        a = 1; b = 2; c = 3; d = 4;
        x = [a b
             c d];
        """, [[1, 2], [3, 4]])


def test_name_equals_value(drawn):
    run("plot(1:3, 1:3, LineWidth=2)")
    assert drawn[-1].traces[0].props["linewidth"] == 2


ARGUMENTS = """
    function a = area_of(w, h, opts)
        arguments
            w (1,1) double {mustBePositive}
            h (1,1) double = 2
            opts.Scale = 1
        end
        a = w*h*opts.Scale;
    end
    """


@pytest.mark.parametrize("call, value", [
    ("area_of(3)", 6), ("area_of(3, 4)", 12),
    ("area_of(3, 4, Scale=10)", 120), ("area_of(3, 'Scale', 10)", 60),
])
def test_arguments_block(call, value):
    check(textwrap.dedent(ARGUMENTS) + f"x = {call};", value)


def test_arguments_block_refuses_what_does_not_fit():
    assert "positive" in error(textwrap.dedent(ARGUMENTS) + "area_of(-1)")


def test_arguments_block_with_an_unnamed_input():
    code = """
        function a = f(p, ~, q)
            arguments
                p double
                ~
                q double = 5
            end
            a = p*q;
        end
        """
    check(textwrap.dedent(code) + "x = f(2, 3);", 10)
    assert "1 more input" in error(textwrap.dedent(code) + "f(2)")


def test_a_local_function_runs_by_its_bare_name():
    check("""
        function y = seven
            y = 7;
        end
        x = seven;
        """, 7)


def test_syms_inside_a_function():
    assert "2*t" in run("""
        function show
            syms t
            disp(diff(t^2))
        end
        show
        """)


def test_symbolic_functions_say_they_are_missing():
    assert "Symbolic functions" in error("syms t\nf(t) = t^2")
    assert "Symbolic functions" in error("syms t y(t) c")


@pytest.mark.parametrize("code, out", [
    ("char(@sin)", "'sin'"), ("char(@(x) x + 1)", "@(x)x"),
    ("string(@cos)", '"cos"'),
    ("char(@twice)\nfunction y = twice(x)\ny = 2*x;\nend", "'twice'"),
])
def test_text_of_a_function_handle(code, out):
    """It used to be the name of a Python object."""
    assert out in run(code)


def test_syms_over_several_lines():
    code = "syms a b ... % one\n  c ...\n  d\ndisp(a + d)\nnothere"
    assert "line 5" in error(code)
    assert "a + d" in run(code.replace("\nnothere", ""))


# ── live scripts ────────────────────────────────────────────────

def test_text_inside_a_loop_does_not_cut_it():
    cells = join_open_blocks([Cell.code("for k = 1:2"), Cell.text("why"),
                              Cell.code("disp(k)\nend"), Cell.code("a = 1")])
    assert [c.source for c in cells] == [
        "for k = 1:2\n% why\ndisp(k)\nend", "a = 1"]


def test_text_inside_a_function_does_not_cut_it():
    cells = join_open_blocks([Cell.code("function y = f(x)"),
                              Cell.text("Doubles."), Cell.code("y = 2*x;\nend"),
                              Cell.code("function g\nend"), Cell.code("a = 1")])
    assert [c.source for c in cells] == [
        "function y = f(x)\n% Doubles.\ny = 2*x;\nend", "function g\nend",
        "a = 1"]


# ── eigs ────────────────────────────────────────────────────────

def test_eigs_smallestreal():
    check("""
        n = 50; A = spdiags(ones(n,1)*[-1 2 -1], -1:1, n, n);
        x = sort(eigs(A, 2, 'smallestreal'));
        """, 2 - 2 * np.cos(np.array([1, 2]) * np.pi / 51), 1e-8)


def test_eigs_of_a_function():
    check("""
        A = diag(1:20);
        x = eigs(@(v) A*v, 20, 2, 'largestreal');
        """, [20, 19], 1e-6)


# ── graphics handles ────────────────────────────────────────────

def test_a_line_changes_through_its_handle(drawn):
    run("""
        h = plot(1:3, [1 4 9]);
        h.LineWidth = 3;
        set(h, 'YData', [3 2 1])
        """)
    trace = drawn[-1].traces[0]
    assert trace.props["linewidth"] == 3
    assert list(trace.y) == [3, 2, 1]


def test_handles_answer_get_and_isgraphics():
    assert run("""
        h = plot(1:3);
        disp(get(h, 'Type'))
        disp(isgraphics(h))
        delete(h)
        disp(isgraphics(h))
        """).split() == ["line", "1", "0"]


def test_axes_properties_and_ticks(drawn):
    run("""
        plot(1:5); ax = gca;
        ax.XLim = [0 6]; ax.XGrid = 'on';
        xticks([1 3 5]); xticklabels({'a', 'b', 'c'})
        """)
    extra = drawn[-1].extra
    assert tuple(extra["xlim"]) == (0, 6)
    assert list(extra["xtick"]) == [1, 3, 5]
    assert list(extra["xticklabels"]) == ["a", "b", "c"]


def test_line_adds_without_clearing(drawn):
    run("plot(1:3); line([1 2], [3 4])")
    assert len(drawn[-1].traces) == 2


# ── arrays and maths ────────────────────────────────────────────

@pytest.mark.parametrize("code, expected", [
    ("gradient([1 4 9 16])", [3, 4, 6, 7]),
    ("gradient([1 4 9 16], 2)", [1.5, 2, 3, 3.5]),
    ("gradient([0 1 9], [0 1 3])", [1, 3, 4]),
    ("del2([1 4 9 16 25])", [.5] * 5),
    ("ifft2(fft2([1 2; 3 4]))", [[1, 2], [3, 4]]),
    ("conv2([1 2 3; 4 5 6; 7 8 9], ones(2), 'same')",
     [[12, 16, 9], [24, 28, 15], [15, 17, 9]]),
    ("conv2(magic(3), ones(2), 'valid')", [[17, 19], [21, 23]]),
    ("toeplitz([1 2 3], [1 5 6])", [[1, 5, 6], [2, 1, 5], [3, 2, 1]]),
    ("hankel([1 2 3])", [[1, 2, 3], [2, 3, 0], [3, 0, 0]]),
    ("compan([1 2 3])", [[-2, -3], [1, 0]]),
    ("perms([1 2 3])", [[3, 2, 1], [3, 1, 2], [2, 3, 1], [2, 1, 3],
                        [1, 3, 2], [1, 2, 3]]),
    ("accumarray([1; 2; 1; 4], [10; 20; 30; 40])", [40, 20, 0, 40]),
    ("accumarray([1 1; 2 2; 1 1], [1 2 3])", [[4, 0], [0, 2]]),
    ("accumarray([1; 2; 1], [5; 6; 7], [], @max)", [7, 6]),
    ("histc([1 2 2 3 5], 1:5)", [1, 2, 1, 0, 1]),
    ("setxor([1 2 3], [3 4])", [1, 2, 4]),
    ("maxk([5 2 9 1], 2)", [9, 5]),
    ("not([1 0])", [0, 1]),
    ("rref([1 2 3; 4 5 6])", [[1, 0, -1], [0, 1, 2]]),
    ("besselj(0, [0 1 2])", [1, .7652, .2239]),
    ("ellipke(0.5)", 1.8541),
    ("gammainc(1, 2)", .2642),
    ("betainc(0.5, 2, 3)", .6875),
    ("expint(1)", .2194),
    ("legendre(2, [0 0.5])", [[-.5, -.125], [0, -1.299], [3, 2.25]]),
    ("integral3(@(x, y, z) x.*y.*z, 0, 1, 0, 1, 0, 1)", .125),
    ("deval(ode45(@(t, y) -y, [0 1], 1), 0.5)", np.exp(-.5)),
    ("discretize([1 2.5 5 7], [1 2 3 5])", [1, 2, 3, np.nan]),
    ("pagemtimes(ones(2, 2, 2), [1 0; 0 1])", np.ones((2, 2, 2))),
    ("pagemldivide(cat(3, [2 0; 0 2], eye(2)), [2; 4])", [[1, 2], [2, 4]]),
    ("sort(randsample(4, 4))", [1, 2, 3, 4]),
    ("shiftdim(ones(1, 1, 3))", [1, 1, 1]),
    ("structfun(@(v) 2*v, struct('a', 1, 'b', 2))", [2, 4]),
    ("full(delsq(numgrid('S', 4)))", [[4, -1, -1, 0], [-1, 4, 0, -1],
                                      [-1, 0, 4, -1], [0, -1, -1, 4]]),
])
def test_array_function(code, expected):
    check(f"x = {code};", expected)


def test_fft2_of_real_data_that_transforms_to_real_is_real():
    assert "i" not in run("fft2([1 2; 3 4])")


def test_interpolants():
    check("F = griddedInterpolant([1 2 3], [10 20 40]); x = F(2.5);", 30)
    check("""
        F = scatteredInterpolant([0;1;0;1], [0;0;1;1], [0;1;1;2]);
        x = F(0.5, 0.25);
        """, .75)
    assert "extrapolate" in error("""
        F = scatteredInterpolant([0;1;0;1], [0;0;1;1], [0;1;1;2]);
        F(5, 5)
        """)


def test_boundary_value_problem():
    check("""
        s = bvpinit(linspace(0, 1, 5), [0 0]);
        s = bvp4c(@(t, y) [y(2); -y(1)], @(a, b) [a(1); b(1) - 1], s);
        x = deval(s, 0.5);
        x = x(1);
        """, np.sin(.5) / np.sin(1), 1e-3)


# ── statistics and signals ──────────────────────────────────────

@pytest.mark.parametrize("code, expected", [
    ("movstd([1 2 4 8], 3)", [.7071, 1.5275, 3.0551, 2.8284]),
    ("movmax([1 5 2 3], 3)", [5, 5, 5, 3]),
    ("zscore([1 2 3])", [-1, 0, 1]),
    ("iqr([1 2 3 4 5 6])", 3),
    ("mad([1 2 3 10])", 3), ("mad([1 2 3 10], 1)", 1),
    ("exppdf(1, 2)", .3033), ("binopdf(2, 5, 0.5)", .3125),
    ("poisscdf(2, 3)", .4232), ("chi2inv(0.95, 3)", 7.8147),
    ("tinv(0.975, 10)", 2.2281), ("fcdf(2, 3, 4)", .7436),
    ("gampdf(1, 2, 3)", .0796), ("geopdf(2, 0.3)", .147),
    ("logncdf(1)", .5), ("wblinv(0.5, 2, 3)", 1.77),
    ("size(exprnd(2, 3, 4))", [3, 4]),
    ("pca([1 2; 3 4; 5 7])", [[.6216, .7833], [.7833, -.6216]]),
    ("square([0 1 4])", [1, 1, -1]),
    ("unwrap([0 3 6 9] - 2*pi*[0 0 1 1])", [0, 3, 6, 9]),
    ("downsample(1:6, 2)", [1, 3, 5]),
    ("upsample(1:3, 2)", [1, 0, 2, 0, 3, 0]),
    ("medfilt1([1 9 2 3 8])", [1, 2, 3, 3, 3]),
    ("polyarea([0 1 1 0], [0 0 1 1])", 1),
    ("inpolygon([0.5 2 1], [0.5 2 0.5], [0 1 1 0], [0 0 1 1])", [1, 0, 1]),
    ("rmmissing([1 NaN 3])", [1, 3]),
    ("fillmissing([1 NaN 3], 'linear')", [1, 2, 3]),
    ("fillmissing([NaN 2 NaN 4 NaN], 'previous')", [np.nan, 2, 2, 4, 4]),
    ("sscanf('1.5,2.5', '%f,')", [1.5, 2.5]),
])
def test_statistics_and_signals(code, expected):
    check(f"x = {code};", expected)


# ── text ────────────────────────────────────────────────────────

@pytest.mark.parametrize("code, out", [
    ('replace("a-b-c", "-", "+")', "a+b+c"),
    ("replace('hello world', {'hello', 'world'}, {'bye', 'all'})", "bye all"),
    ('erase("abcabc", "b")', "acac"),
    ('extractAfter("key=val", "=")', "val"),
    ("extractBefore('key=val', '=')", "key"),
    ('extractBefore("abc", "z")', "<missing>"),
    ('strjoin(extractBetween("<a><b>", "<", ">"), "/")', "a/b"),
    ('replaceBetween("x<a>y", "<", ">", "ZZ")', "x<ZZ>y"),
    ('insertAfter("abc", "b", "--")', "ab--c"),
    ('strip("xxaxx", "left", "x")', "axx"),
    ("reverse('abc')", "cba"),
    ("num2str(count('banana', 'an'))", "2"),
    ('strjoin(compose("x=%d", [1; 2]), ";")', "x=1;x=2"),
    ("validatestring('app', {'apple', 'pear'})", "apple"),
    ("strtrim(evalc('disp(3)'))", "3"),
    ("num2str(nthargout(2, @max, [1 9 3]))", "2"),
])
def test_text_function(code, out):
    text = run(f"s = {code}")
    assert out in text


def test_narginchk_speaks_for_its_caller():
    text = error("""
        function f(a, b)
            narginchk(2, 2)
        end
        f(1)
        """)
    assert "Not enough input arguments" in text


# ── categorical arrays ──────────────────────────────────────────

def test_categorical():
    code = 'c = categorical(["red" "blue" "red"]);'
    check(code + 'x = c == "red";', [1, 0, 1])
    check(code + "x = countcats(c);", [1, 2])
    check(code + 'c(2) = "green"; x = numel(categories(c));', 3)
    assert "blue" in run(code + "c(2)")
    check('o = categorical([1 2 3], 1:3, ["lo" "mid" "hi"], '
          "'Ordinal', true); x = o > \"lo\";", [0, 1, 1])
    assert "not ordinal" in error(code + 'c > "red"')


def test_bars_along_categories(drawn):
    run("bar(categorical({'a', 'b'}), [1 2])")
    assert list(drawn[-1].extra["xticklabels"]) == ["a", "b"]


# ── symbolic ────────────────────────────────────────────────────

@pytest.mark.parametrize("code, out", [
    ("jacobian([x*y; x + z], [x y z])", "[y, x, 0]"),
    ("laplacian(x^2 + y^3, [x y])", "6*y + 2"),
    ("divergence([x^2, y], [x y])", "2*x + 1"),
    ("symsum(x^2, x, 1, 10)", "385"),
    ("symprod(x, x, 1, 5)", "120"),
    ("coeffs(16*x^2 + 19*x + 11)", "[11, 19, 16]"),
    ("coeffs(3*x^2 + 1, x, 'All')", "[3, 0, 1]"),
    ("charpoly([1 2; 3 4], x)", "x^2 - 5*x - 2"),
    ("vpasolve(cos(x) == x, x)", "0.739085133215160641"),
    ("lhs(x == y)", "x"),
    ("subs(piecewise(x < 0, -1, x > 0, 1), x, 3)", "1"),
    ("piecewise(x < 0, -1, x > 0, 1)", "piecewise(x < 0, -1, x > 0, 1)"),
    ("int(x^2, x, [0 1])", "1/3"),
    ("fourier(exp(-x^2))", "exp(-w^2/4)"),
    ("round(sym(7)/2)", "4"),
    ("(x > 0) & (x < 2)", "x > 0 & x < 2"),
    ("~(x > 0)", "x <= 0"),
    ("sum(sym([1 2; 3 4; 5 6]) \\ sym([5; 11; 17]))", "3"),
    ("sum(sym([1 1]) \\ 3)", "3"),
    ("sum([x y])", "x + y"),
])
def test_symbolic(code, out):
    assert out in run(f"syms x y z\nr = {code}").split("r =", 1)[1]


def test_solve_real_only():
    """The complex roots used to be returned as if real."""
    out = run("syms x\nr = solve(x^3 == 1, x, 'Real', true)")
    assert "1i" not in out and "1" in out


def test_assumptions():
    assert run("""
        syms x
        assume(x > 0)
        disp(simplify(sqrt(x^2)))
        disp(solve(x^2 == 4, x))
        assume(x, 'clear')
        disp(simplify(sqrt(x^2)))
        """).split() == ["x", "2", "sqrt(x^2)"]


# ── plots ───────────────────────────────────────────────────────

@pytest.mark.parametrize("code, style", [
    ("spy(eye(3))", "scatter"),
    ("fsurf(@(x, y) x + y)", "surface"),
    ("fmesh(@(x, y) x + y)", "mesh"),
    ("fcontour(@(x, y) x.^2 + y)", "contour"),
    ("fimplicit(@(x, y) x.^2 + y.^2 - 4)", "line"),
    ("contour3(peaks(20))", "contour3"),
    ("stem3(magic(4))", "line3"),
    ("trisurf([1 2 3], [0 1 0], [0 0 1], [0 0 1])", "fill3"),
    ("triplot([1 2 3], [0 1 0], [0 0 1])", "line"),
    ("sphere(8)", "surface"),
    ("pcolor(magic(4))", "surface"),
    ("rectangle('Position', [0 0 2 1])", "fill"),
    ("[X, Y] = meshgrid(-2:2); streamslice(X, Y, -Y, X)", "line"),
    ("waterfall(magic(4))", "line3"),
])
def test_plot_kind(drawn, code, style):
    run(code)
    assert drawn[-1].traces[0].style == style


def test_fplot_of_a_parametric_curve(drawn):
    run("syms t\nfplot(cos(t), sin(t), [0 pi])")
    t = drawn[-1].traces[0]
    np.testing.assert_allclose(np.hypot(t.x, t.y), 1)
    assert min(t.y) > -1e-9


def test_fimplicit_finds_the_circle(drawn):
    run("fimplicit(@(x, y) x.^2 + y.^2 - 4)")
    t = drawn[-1].traces[0]
    r = np.hypot(t.x, t.y)
    np.testing.assert_allclose(r[np.isfinite(r)], 2, atol=2e-3)


def test_animatedline(drawn):
    run("h = animatedline; for k = 1:3, addpoints(h, k, k^2); end")
    assert list(drawn[-1].traces[0].y) == [1, 4, 9]


def test_a_picture_goes_to_a_file_and_back(tmp_path, monkeypatch, drawn):
    monkeypatch.chdir(tmp_path)
    check("""
        A = uint8(cat(3, [255 0], [0 255], [0 0]));
        imwrite(A, 'a.png'); imshow('a.png')
        x = isequal(A, imread('a.png'));
        """, 1)
    assert drawn[-1].traces[0].style == "image"
    assert "does not exist" in error("imread('nope.png')")


# ── files on the path ───────────────────────────────────────────

def test_data_files_are_found_on_the_path(tmp_path, monkeypatch):
    """``load``, ``readmatrix`` and ``fopen`` looked in the current folder
    alone, so a project's Data folder was never seen."""
    data, here = tmp_path / "Data", tmp_path / "here"
    data.mkdir(), here.mkdir()
    monkeypatch.chdir(here)
    folder, root = str(data).replace("\\", "/"), str(tmp_path).replace(
        "\\", "/")
    check(f"""
        v = 5; save('{folder}/d.mat', 'v'); writematrix([1 2], '{folder}/m.csv')
        clear v
        addpath('{folder}', '{root}')
        load('d.mat'); a = v; clear v
        load Data/d
        m = readmatrix('m.csv');
        x = [a v m];
        """, [5, 5, 1, 2])


def test_writing_never_goes_to_the_path(tmp_path, monkeypatch):
    data, here = tmp_path / "Data", tmp_path / "here"
    data.mkdir(), here.mkdir()
    monkeypatch.chdir(here)
    (data / "log.txt").write_text("keep")
    folder = str(data).replace("\\", "/")
    run(f"addpath('{folder}')\nf = fopen('log.txt', 'w'); "
        "fprintf(f, 'new'); fclose(f);")
    assert (data / "log.txt").read_text() == "keep"
    assert (here / "log.txt").read_text() == "new"


# ── strings, tables and histograms ──────────────────────────────

def test_a_string_column_of_a_table_stays_a_string():
    """It used to become a cell, and ``T.s == "x"`` was an error."""
    code = 'T = table([1; 2], ["a"; "b"], VariableNames=["n" "s"]);\n'
    assert run(code + "disp(class(T.s))").strip() == "string"
    check(code + 'x = T.n(T.s == "b");', 2)
    check(code + 'T = [T; {3, "c"}]; T.s(1) = "q"; '
          'x = [height(T), T.s(1) == "q", T.s(3) == "c"];', [3, 1, 1])
    assert '"b"' in run(code + "T")
    assert "<missing>" in run(
        'table(Size=[1 1], VariableTypes="string", VariableNames="a")')


def test_strings_broadcast():
    check('s = ["a"; "b"] + ["1" "2" "3"]; x = [size(s), s(2, 3) == "b3"];',
          [2, 3, 1])
    check('s = "v" + [1 2; 3 4]; x = s(2, 1) == "v3";', 1)
    check("""s = "p" + num2str([1; 2]) + "q"; x = s == ["p1q"; "p2q"];""",
          [1, 1])
    check('x = ["a" "b"] == ["a"; "b"];', [[1, 0], [0, 1]])


@pytest.mark.parametrize("args, counts, edges", [
    # MATLAB's documentation: histcounts(X, 6).
    ("[2 3 5 7 11 13 17 19 23 29], 6", [2, 2, 2, 2, 1, 1],
     [0, 4.9, 9.8, 14.7, 19.6, 24.5, 29.4]),
    ("[1 2 2 3]", [1, 2, 1], [.5, 1.5, 2.5, 3.5]),
    ("[5 5 5]", 3, [4.5, 5.5]),
    ("[1 2 2 3 5], 'BinWidth', 2", [1, 3, 1], [0, 2, 4, 6]),
])
def test_histcounts_bins(args, counts, edges):
    check(f"x = histcounts({args});", counts)
    check(f"[~, x] = histcounts({args});", edges)


def test_histogram_counts_new_data_again():
    check("h = histogram([1 2 2 3]); h.Data = [1 1 1]; x = h.Values;",
          [3, 0, 0])
    check("h = histogram(categorical([1 2 2], 1:3)); a = h.Values; "
          "set(h, 'Data', categorical(3, 1:3)); x = [a; h.Values];",
          [[1, 2, 0], [0, 0, 1]])


def test_predict_gives_an_interval():
    check("m = fitlm((1:5)', [1 2 2 4 5]'); [y, c] = predict(m, 1); "
          "x = [y c];", [.8, -.4730, 2.0730])


def test_small_plot_forms():
    run("""
        fig = figure; t = tiledlayout(fig, 1, 2); nexttile(t, 2); plot(1:3)
        a = annotation("doublearrow"); a.X = [0.2 0.4];
        """)
    check("G = tf([1 2], [1 3]); x = G.denom{1};", [1, 3])


# ── everyday functions ──────────────────────────────────────────

@pytest.mark.parametrize("code, expected", [
    ("numel(cellstr(['ab '; 'cde']))", 2),
    ("size(strings(0, 1))", [0, 1]),
    ("acosd(0.5)", 60), ("secd(60)", 2), ("acot(1)", np.pi / 4),
    ("acoth(2)", .5493), ("sinpi(1)", 0), ("atan2d(1, 1)", 45),
    ("bitget(5, 1:3)", [1, 0, 1]), ("bitset(0, 3)", 4),
    ("istril([1 0; 1 1])", 1), ("rcond([1 2; 3 4])", .0476),
    ("rcond([1 2; 2 4])", 0),
    ("polyvalm([1 0 1], [1 2; 3 4])", [[8, 10], [15, 23]]),
    ("padarray([1; 2], 1, 0, 'post')", [1, 2, 0]),
    ("topkrows([1 2; 5 1; 3 3], 2)", [[5, 1], [3, 3]]),
    ("size(ipermute(permute(ones(2, 3, 4), [3 1 2]), [3 1 2]))", [2, 3, 4]),
    ("quad(@(x) x.^2, 0, 1)", 1 / 3),
    ("lyap([-1 0; 0 -2], eye(2))", [[.5, 0], [0, .25]]),
    ("lyap(1, 2, 3)", -1), ("dlyap(0.5, 1)", 4 / 3),
    # The double integrator's Riccati solution, by hand.
    ("care([0 1; 0 0], [0; 1], eye(2), 1)",
     [[3 ** .5, 1], [1, 3 ** .5]]),
    ("dlqr(1, 1, 1, 1)", .6180),
    ("getPeakGain(tf(1, [1 0.2 1]))", 5.0252),
    ("order(ss([-1 0; 0 -5], [1; 1], [1 1], 0))", 2),
    ("isproper(tf([1 0 0], [1 1]))", 0),
    ("geomean([1 4])", 2), ("harmmean([1 2 4])", 12 / 7),
    ("corr([1; 2; 3; 4], [1; 3; 2; 5])", .8315),
    ("isoutlier([1 2 1 2 100])", [0, 0, 0, 0, 1]),
    ("rmoutliers([1 2 1 2 100])", [1, 2, 1, 2]),
    ("cconv([1 2 3], [1 1], 3)", [4, 3, 5]),
    ("idct(dct([1; 2; 3]))", [1, 2, 3]),
    ("rgb2hsv([0 1 0])", [1 / 3, 1, 1]), ("eomday(2024, 2)", 29),
])
def test_everyday_function(code, expected):
    check(f"x = {code};", expected)


def test_balreal_has_equal_gramians():
    check("""
        G = ss([-1 0.5; 0 -5], [1; 1], [1 2], 0);
        [B, g] = balreal(G);
        x = [gram(B, 'c'); gram(B, 'o')] - [diag(g); diag(g)];
        """, np.zeros((4, 2)), 1e-10)


def test_coordinates_go_there_and_back():
    check("[t, r] = cart2pol(3, 4); [a, b] = pol2cart(t, r); "
          "[p, q, s] = cart2sph(1, 2, 3); [c, d, e] = sph2cart(p, q, s); "
          "x = [r a b c d e];", [5, 3, 4, 1, 2, 3])


def test_etime():
    # The later time comes first, as in etime(clock, t0).
    check("x = etime([2024 3 1 0 0 1.5], [2024 2 28 23 59 58]);",
          86400 + 3.5)


@pytest.mark.parametrize("code, message", [
    ("poissrnd([1 2 3], [1 2])", "Size information is inconsistent."),
    ("delaunay([1 2 3], [1 2 3])", "collinear"),
    ("sym(zeros(2, 2, 2))", "more than two dimensions"),
    ("syms a\nM = a; M(1, 1, 2) = a", "more than two dimensions"),
])
def test_bad_input_gets_a_readable_error(code, message):
    assert message in Interpreter().run_script(code, "matlab")[-1].error


# ── found by the last course run ────────────────────────────────

@pytest.mark.parametrize("code, shown", [
    ("M = [a 1; 1 1]; M(1, 2) = a^2;", "[a, a^2; 1, 1]"),
    ("M = zeros(2); M(2, 1) = a;", "[0, 0; a, 0]"),
    ("M = [a 1; 2 3]; M(3) = 5;", "[a, 5; 2, 3]"),
    ("M = a; M(3) = b;", "[a, 0, b]"),
    ("for k = 1:3, M(k) = a^k; end", "[a, a^2, a^3]"),
    ("M = [a 1; 2 b]; M(1, :) = [];", "[2, b]"),
    ("M = [a 1; 2 3]; M(:, 2) = [a b];", "[a, a; 2, b]"),
    ("N = [a 1]; M = N; N(1) = b;", "[a, 1]"),
])
def test_an_element_of_a_symbolic_matrix_can_be_set(code, shown):
    """``M(1, 2) = a^2`` was an error."""
    rows = run(f"syms a b\n{code}\ndisp(M)").strip().splitlines()
    got = "; ".join(" ".join(r.strip(" []").split()) for r in rows)
    assert f"[{got}]".replace(" ,", ",") == shown


def test_syms_matrix_with_a_size_from_a_variable():
    check("""
        x = double(f(2));
        function H = f(n)
            syms H [n n] matrix
            for i = 1:n
                for j = 1:n
                    H(i, j) = sym(10*i + j);
                end
            end
            H = symmatrix2sym(H);
        end
        """, [[11, 12], [21, 22]])


def test_string_of_formulas_is_a_string_array():
    check("""syms a b; s = string([a b^2]);
          x = [size(s), s(2) == "b^2", isstring(string(a))];""",
          [1, 2, 1, 1])


def test_struct_keeps_a_string_array_in_one_field():
    """It was spread over a struct array, as a cell is."""
    check("""s = struct("f", ["x" "y"]); t = struct("f", strings(0, 1));
          x = [size(s), size(s.f), size(t)];""", [1, 1, 1, 2, 1, 1])


def test_pagemtimes_with_a_scalar_per_page():
    check("x = squeeze(sum(pagemtimes(ones(2, 3, 2), "
          "reshape([2 3], 1, 1, 2)), [1 2]))';", [12, 18])


@pytest.fixture
def saved(tmp_path, monkeypatch):
    """A folder holding ``d.mat`` with ``a = 1`` and ``b = [2 3]``."""
    monkeypatch.chdir(tmp_path)
    run("a = 1; b = [2 3]; save('d.mat', 'a', 'b')")


@pytest.mark.parametrize("body, expected", [
    # It kept the old value, and set ``a`` in the workspace instead.
    ("a = 10; load('d.mat', 'a'); z = a;", 1),
    ("load d.mat\nz = a + b(2);", 4),
    ("load d.mat\nf = @(t) t*a; z = f(5) + eval('a');", 6),
    ("for a = 5:6, load('d.mat', 'b'); end, z = [a b];", [6, 2, 3]),
    ("z = 0; z = load('d.mat').a;", 1),
])
def test_load_inside_a_function(saved, body, expected):
    check(f"a = 7;\ny = f; x = [y a exist('b')];\n"
          f"function z = f\n{body}\nend", [*np.atleast_1d(expected), 7, 0])


def test_load_sets_an_output(saved):
    check("x = f;\nfunction a = f\nload('d.mat')\nend", 1)


def test_polyfit_centred_with_error_estimate():
    check("""
        x = (1:5)'; y = [2 4 5 4 5]';
        [p, S, mu] = polyfit(x, y, 1);
        [v, d] = polyval(p, x, S, mu);
        x = [v; d; mu; S.normr];
        """, [2.8, 3.4, 4, 4.6, 5.2, 1.1314, 1.0198, .9798, 1.0198, 1.1314,
              3, 1.5811, 1.5492])


def test_num2cell_by_row():
    check("c = num2cell([1 2; 3 4], 2); x = [size(c), c{2}];", [2, 1, 3, 4])


def test_no_polar_numbers_in_a_wave_packet():
    """SymPy's ``exp_polar`` reached the screen, then a NameError."""
    out = run("""
        syms x k t real
        assume(t > 0)
        psi = ifourier(exp(-(k - 1)^2/2 - 1i*k^2*t/2), k, x)
        """)
    assert "polar" not in out
