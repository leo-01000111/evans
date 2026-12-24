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


def test_partitions_cover_every_row_once():
    _, out = run("""c = cvpartition(10, "HoldOut", 0.3);
disp([sum(test(c)) sum(training(c)) sum(test(c) & training(c))])
c = cvpartition(["a";"a";"a";"a";"b";"b"], "KFold", 2);
disp(c.TestSize), t = test(c, 2); disp(sum(t(1:4)))
disp(all(test(c, 1) + test(c, 2) == 1))""")
    assert out.split() == ["3", "7", "0", "3", "3", "2", "1"]


def test_cropping_and_black_and_white():
    _, out = run("""A = magic(6); disp(isequal(imcrop(A,[2 1 2 3]), A(1:4,2:4)))
disp(sum(sum(imbinarize(uint8([10 20; 200 250])))))""")
    assert out.split() == ["1", "2"]


def test_a_gridded_interpolant_holds_the_nearest_value_outside():
    """It carried the line on, whatever extrapolation was asked for."""
    _, out = run("""F = griddedInterpolant([0 1 2], [0 1 4], 'linear', 'nearest');
disp(F(9)), G = griddedInterpolant({1:3,1:2},[1 2;3 4;5 6],'linear','nearest');
disp(G(10, 1.5))
H = griddedInterpolant([0;1;2], [0 10;1 20;2 30]); disp(H(0.5))""")
    assert out.split() == ["4", "5.5000", "0.5000", "15.0000"]


def test_table_units_follow_the_variables():
    _, out = run("""T = table([1;2], [3;4]); T.Properties.VariableUnits{2} = 'V';
S = T(1, 2); disp(S.Properties.VariableUnits{1})""")
    assert out.split() == ["V"]


def test_histogram_by_a_named_rule():
    _, out = run("""h = histogram([1 1 2 3 3 3], 'BinMethod', 'integers');
disp(h.BinEdges)""")
    assert out.split() == ["0.5000", "1.5000", "2.5000", "3.5000"]


def test_fplot_gives_handles():
    """It gave an empty array."""
    _, out = run("""syms x
ax = axes; h = fplot(ax, sin(x), [0 1], 'r'); disp(h.Color)
g = fplot([sin(x) cos(x)]); disp(numel(g))""")
    assert out.split() == ["1", "0", "0", "2"]


def test_end_in_an_index_into_handles_inside_a_call():
    _, out = run("""h = plot(magic(3)); disp(numel(h(2:end)))
legend(h(2:end), {'a', 'b'})""")
    assert out.split() == ["2"]


def test_package_folders(tmp_path):
    inner = tmp_path / "+geo" / "+flat"
    inner.mkdir(parents=True)
    (tmp_path / "+geo" / "box.m").write_text(
        "function [a, p] = box(x, y)\na = x*y; p = 2*(x + y);\nend\n")
    (inner / "twice.m").write_text(
        "function r = twice(x)\nr = geo.box(x, 2);\nend\n")
    (tmp_path / "+geo" / "Pt.m").write_text(
        "classdef Pt\nproperties\nx = 1\nend\nmethods\nfunction o = Pt(v)\n"
        "if nargin, o.x = v; end\nend\nend\nend\n")
    _, out = run(f"""cd('{tmp_path.as_posix()}')
[a, p] = geo.box(3, 4); disp([a p]), disp(geo.flat.twice(5))
f = @geo.flat.twice; disp(f(4)), disp(cellfun(@geo.flat.twice, {{1, 2}}))
q = geo.Pt(7); disp(q.x)""")
    assert out.split() == ["12", "14", "10", "8", "2", "4", "7"]


def test_plots_against_dates_and_durations():
    it, out = run("""t = datetime(2024,1,1) + days(0:3); h = plot(t, 1:4);
disp(isequal(h.XData, t)), x = xlim; disp(string(x(2)))
hold on, xline(datetime(2024,1,2)), ax = gca;
ax.XLim = [datetime(2024,1,1) datetime(2024,1,9)]; y = xlim; disp(string(y(2)))
w = xticklabels; disp(w{1}), figure, plot(seconds(0:3), 1:4); z = xlim;
disp(seconds(z))""")
    assert out.split("\n")[:4] == ["1", "04-Jan-2024", "09-Jan-2024",
                                   "Jan 02, 2024"]
    assert out.split()[-2:] == ["0", "3"]


def test_an_axis_of_dates_is_labelled_at_round_times():
    from evans.console.lib_dates import Datetime
    from evans.console.time_axis import TimeScale
    scale = TimeScale(Datetime(np.array([["2024-01-01"]],
                                        dtype="datetime64[us]")))
    day = 19723.0                                   # 2024-01-01
    for width, first in ((3000, "2024"), (300, "Jan 2024"),
                         (0.5, "Jan 01, 00:00"), (1e-3, "Jan 01, 00:00:00")):
        ticks = scale.ticks(day, day + width)
        assert 2 <= len(ticks) <= 10
        assert scale.labels(ticks)[0].endswith(first)


def test_retime():
    _, out = run("""T = timetable(datetime(2015,12,18,8,[3 33 63 120],5)', [1;2;3;5]);
a = retime(T, 'hourly', 'mean'); disp(a.Var1')
b = retime(T, 'hourly', 'nearest'); disp(b.Var1'), disp(string(b.Time(end)))
c = retime(T, 'monthly', 'count'); disp(c.Var1)""")
    assert out.split()[:7] == ["1.5000", "3.0000", "5.0000", "1", "3", "5",
                               "5"]
    assert "11:00:00" in out and out.split()[-1] == "4"


def test_imresize():
    _, out = run("""disp(imresize(magic(4), 0.5))
disp(size(imresize(zeros(10, 20, 3), [5 NaN])))
disp(imresize([10 200], [2 4], 'nearest'))""")
    assert out.split() == ["8.5000"] * 4 + ["5", "10", "3"] + [
        "10", "10", "200", "200"] * 2


def test_fit_a_sum_of_sines_normalized():
    _, out = run("""x = linspace(0, 10, 200)'; y = sin(x) + 0.5*sin(3*x + 1);
f = fit(x, y, 'sin2'); fprintf('%.4f %.4f ', f.b1, f.b2)
g = fit(x, y, 'sin2', 'Normalize', 'on'); fprintf('%.4f', g(1) - y(1)*0)""")
    assert out.split() == ["1.0000", "3.0000", "0.4631"]


def test_open_and_edit_hand_files_to_the_app(tmp_path):
    (tmp_path / "hi.m").write_text("disp(1)\n")
    it = Interpreter()
    shown = []
    it.open_file = shown.append
    for r in it.run_script(f"""cd('{tmp_path.as_posix()}')
edit hi
open('hi.m')
x = 4; save('d.mat', 'x'); S = open('d.mat'); disp(S.x)""", "matlab"):
        assert not r.error, r.error
    assert [p.endswith("hi.m") for p in shown] == [True, True]
    assert "4" in r.output


def test_pictures_keep_their_class(tmp_path):
    """imread gave doubles from 0 to 255, which im2double left as they were."""
    _, out = run(f"""cd('{tmp_path.as_posix()}')
imwrite(uint8([0 51; 204 255]), 'q.png'); a = imread('q.png'); disp(class(a))
d = im2double(a); disp(d(1,2)), disp(class(rgb2gray(cat(3, a, a, a))))
disp(class(imcrop(a, [1 1 1 0]))), disp(class(imresize(a, 2)))""")
    assert out.split() == ["uint8", "0.2000", "uint8", "uint8", "uint8"]


def test_a_sum_of_sines_fits_noisy_data_in_reasonable_time():
    """sin8 on a few thousand noisy points ran for minutes."""
    import time
    began = time.perf_counter()
    _, out = run("""rng(1); x = linspace(3, 53, 3000)';
y = 2*sin(1.7*x + 1) + 0.7*sin(9*x) + 0.3*randn(3000, 1);
[f, g] = fit(x, y, 'sin8'); fprintf('%.1f %.2f %d', f.a1, f.b1, g.rmse < 0.31)""")
    assert out.split() == ["2.0", "1.70", "1"]
    assert time.perf_counter() - began < 60


def test_plot_of_a_fit():
    _, out = run("""x = (1:5)'; y = 2*x + [0;1;0;-1;0]; f = fit(x, y, 'poly1');
h = plot(f, x, y); disp(numel(h)), disp(isequal(h(1).YData(:), y))
disp(abs(h(2).YData(end) - f(5)) < 1e-9), figure
r = plot(f, x, y, 'residuals'); disp(max(abs(r(2).YData)))
disp(abs(r(1).YData(2) - (y(2) - f(2))) < 1e-9)""")
    assert out.split() == ["2", "1", "1", "0", "1"]
