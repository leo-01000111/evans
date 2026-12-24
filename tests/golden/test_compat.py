"""What scripts written for the desktop expect: lib_compat and friends."""

import numpy as np
import pytest

from evans.console.interpreter import Interpreter


def run(code):
    it = Interpreter()
    results = it.run_script(code, "matlab")
    assert not results[-1].error, results[-1].error
    return it, "".join(r.output for r in results)


def value(code, name="r"):
    it, _ = run(code)
    return np.asarray(it.namespace[name], float)


def test_pdepe_matches_the_heat_equation():
    """MATLAB's own example: u = exp(-t) sin(pi x), with a flux condition."""
    r = value("""
x = linspace(0,1,41); t = linspace(0,2,5);
sol = pdepe(0, @(x,t,u,d) deal(pi^2,d,0), @(x) sin(pi*x), ...
    @(a,ul,b,ur,t) deal(ul,0,pi*exp(-t),1), x, t);
r = max(max(abs(sol - exp(-t')*sin(pi*x))));""")
    assert r < 1e-3


def test_pdepe_in_a_cylinder():
    r = value("""
k = 2.404825557695773; x = linspace(0,1,41);
sol = pdepe(1, @(x,t,u,d) deal(1,d,0), @(x) besselj(0,k*x), ...
    @(a,ul,b,ur,t) deal(0,1,ur,0), x, [0 .1 .2]);
r = max(abs(sol(3,:) - exp(-k^2*.2)*besselj(0,k*x)));""")
    assert r < 1e-3


def test_pdepe_with_two_equations_and_a_changing_coefficient():
    """u1 = exp(-t^2) sin(pi x) needs c = pi^2/(2t+...): c(t) = pi^2/2/t."""
    r = value("""
x = linspace(0,1,41); t = [1 1.25 1.5];
pde = @(x,t,u,d) deal([pi^2/(2*t); pi^2], d, [0; 0]);
bc = @(a,ul,b,ur,t) deal(ul, [0;0], ur, [0;0]);
sol = pdepe(0, pde, @(x) [exp(-1); exp(-1)]*sin(pi*x), bc, x, t);
r = [max(abs(sol(3,:,1) - exp(-1.5^2)*sin(pi*x))), ...
     max(abs(sol(3,:,2) - exp(-1.5)*sin(pi*x))), size(sol)];""").reshape(-1)
    assert r[0] < 1e-3 and r[1] < 1e-3
    assert list(r[2:]) == [3, 41, 2]


@pytest.mark.parametrize("call, kept", [
    ("lowpass(x, 50, fs)", 10), ("highpass(x, 100, fs)", 200),
    ("bandpass(x, [150 250], fs)", 200), ("bandstop(x, [150 250], fs)", 10)])
def test_one_call_filters_keep_the_right_part(call, kept):
    r = value(f"""
fs = 1000; t = (0:1/fs:1)'; x = sin(2*pi*10*t) + sin(2*pi*200*t);
y = {call}; k = 200:800; r = max(abs(y(k) - sin(2*pi*{kept}*t(k))));""")
    assert r < 2e-3


def test_a_short_signal_is_filtered_too():
    assert list(value("r = size(lowpass(rand(1,30), 0.2));").reshape(-1)) \
        == [1, 30]


def test_distribution_objects():
    r = value("""
pd = makedist("Gamma", "a", 2, "b", 3);
r = [pdf(pd,1)-gampdf(1,2,3), cdf(pd,4)-gamcdf(4,2,3), pd.a, ...
     icdf('Normal',0.975,0,1), size(random(pd,2,3))];""").reshape(-1)
    assert np.allclose(r, [0, 0, 2, 1.959964, 2, 3], atol=1e-6)


def test_inputname():
    _, out = run("""
function show(a, b)
    disp("[" + inputname(1) + "|" + inputname(2) + "]")
end
speed = 3;
show(speed, 4)
show(1, ...
     speed)""")
    assert "[speed|]" in out and "[|speed]" in out


def test_left_eigenvectors():
    r = value("""A = [.1 .4 .5; .2 .4 .4; .3 .4 .3];
[~, D, W] = eig(A); r = norm(W'*A - D*W');""")
    assert r < 1e-12


def test_del2_with_a_spacing_per_direction():
    # u = x^2 + 3 y^2 on a grid: del2 is (2 + 6)/4 everywhere.
    r = value("""[X, Y] = meshgrid(0:.5:3, 0:.1:1);
L = del2(X.^2 + 3*Y.^2, .5, .1); r = max(abs(L(:) - 2));""")
    assert r < 1e-10
    r = value("x = [0 1 3 4 7]; L = del2(x.^2, x); r = max(abs(L - .5));")
    assert r < 1e-10


def test_arrayfun_makes_a_string_array():
    _, out = run("""p = arrayfun(@(s) "<" + s + ">", ["a" "bcd"]);
disp(class(p)), disp(size(p)), disp(p(2))""")
    assert out.split() == ["string", "1", "2", "<bcd>"]


def test_a_group_is_set_and_deleted_as_one():
    _, out = run("""g = hggroup;
p = patch([0 1 1], [0 0 1], 'r', 'Parent', g);
plot([0 1], [2 3], 'Parent', g);
disp(numel(g.Children)), disp(numel(get(gca, 'Children')))
g.Visible = 'off'; disp(p.Visible)
delete(g), disp(numel(get(gca, 'Children')))""")
    assert out.split() == ["2", "1", "off", "0"]


def test_a_patch_of_many_faces_is_one_object():
    _, out = run("""
p = patch('Faces', [1 2 3; 2 3 4], 'Vertices', [0 0; 1 0; 0 1; 1 1]);
disp(numel(p)), p.Vertices(:,1) = [5 6 7 8]; disp(p.Vertices(3,:))
q = fill([0 1 1], [0 0 1], 'r'); q.Vertices(:,2) = [4 5 6];
disp(q.YData(:)')""")
    assert out.split() == ["1", "7", "1", "4", "5", "6"]


def test_data_tip_rows_are_kept():
    _, out = run("""s = scatter(1:3, 4:6);
s.DataTipTemplate.DataTipRows(end+1) = dataTipTextRow("P", [1 2 3]);
disp(numel(s.DataTipTemplate.DataTipRows))
disp(s.DataTipTemplate.DataTipRows(3).Label)""")
    assert out.split() == ["3", "P"]


def test_the_search_plot_and_a_plot_function():
    it, out = run("""
function stop = watch(x, v, state)
    if strcmp(state, 'done'), disp(v.fval < 1e-6), end
    stop = false;
end
x = fminsearch(@(x) (x-2)^2, 0, optimset('PlotFcns', @watch));
y = fminsearch(@(x) (x-2)^2, 0, optimset('PlotFcns', @optimplotfval));""")
    assert out.split() == ["1"]


def test_kronecker_delta():
    _, out = run("""syms k; f = kroneckerDelta(k, 2);
disp(double(subs(f, k, 2))), disp(double(subs(f, k, 3)))
disp(kroneckerDelta(4, 4))""")
    assert out.split() == ["1", "0", "1"]


def test_an_animated_gif_and_two_figures(tmp_path):
    from PIL import Image
    path = (tmp_path / "wave.gif").as_posix()
    run(f"""plot(1:3); plot(3:-1:1); exportgraphics(gcf, '{path}')
plot(1:2); exportgraphics(gcf, '{path}', 'Append', true)""")
    with Image.open(path) as gif:
        assert gif.n_frames == 2


def test_whos_file_and_other_small_calls(tmp_path):
    path = (tmp_path / "v.mat").as_posix()
    _, out = run(f"""a = 1; b = 'xy'; save('{path}', 'a', 'b')
clear a b, w = whos('-file', '{path}'); disp({{w.name}})
T = timetable([1;2;3], 'SampleRate', 10); disp(seconds(T.Time(3)))
t = array2table(["a" "b"]); disp(class(t.Var1))
text(1, 1, {{'one', 'two'}})
h = text(1, 1, 'abc'); disp(numel(h.Extent))""")
    assert "'a'" in out and "'b'" in out
    assert out.split()[-3:] == ["0.2000", "string", "4"]


def test_a_table_variable_may_be_a_matrix(tmp_path):
    path = (tmp_path / "t.csv").as_posix()
    _, out = run(f"""A = [4 5.5 6; 1 2 3]; T = table(A, [7; 8]);
disp(size(T)), disp(T.A(2,3)), disp(size(T{{:,:}})), disp(size([T; T].A))
T.A(1,:) = [9 9 9]; disp(sum(T.A(1,:)))
S = sortrows(T); disp(S.Var2(1))
writetable(T, '{path}'); disp(fileread('{path}'))""")
    assert out.split()[:9] == ["2", "2", "3", "2", "4", "4", "3", "27", "8"]
    assert "A_1,A_2,A_3,Var2\n9,9,9,7\n1,2,3,8" in out.replace("\r", "")


def test_handles_in_an_array_of_zeros():
    _, out = run("""h = zeros(1, 2); h(1) = plot(1:3); h(2) = yline(0);
disp(numel(h)), disp(h(1).YData)""")
    assert out.split() == ["2", "1", "2", "3"]
