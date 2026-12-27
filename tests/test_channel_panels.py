"""``step`` and ``impulse`` of a model with several inputs or outputs: one
panel for each pair. And sampled models drawn together."""

import numpy as np
import pytest

from evans.console.figures import recording_sink, set_figure_sink
from evans.console.interpreter import Interpreter

P = ("P = ss([-1 1; -3 -2], [1 2; 1 1], eye(2), 0, "
     "'InputName', {'heat', 'valve'}, 'OutputName', {'level', 'flow'}); ")


@pytest.fixture
def figures():
    sink = recording_sink()
    previous = set_figure_sink(sink)
    yield sink
    set_figure_sink(previous)


def run(source):
    results = list(Interpreter().run_matlab(source))
    return results[-1].error if results else ""


def panels(spec):
    assert spec.kind == "subplot"
    return [p["spec"] for p in spec.extra["panes"]]


def test_step_draws_one_panel_for_each_input_and_output(figures):
    assert not run(P + "step(P, 20)")
    found = panels(figures.last)
    assert [s.title for s in found] == ["heat → level", "valve → level",
                                        "heat → flow", "valve → flow"]
    assert figures.last.title == "Step Response"
    # Each curve ends at its own entry of -C*inv(A)*B.
    ends = [s.traces[0].y[-1] for s in found]
    assert ends == pytest.approx([0.6, 1.0, -0.4, -1.0], abs=1e-6)
    assert all(s.traces[0].x.shape == s.traces[0].y.shape for s in found)


def test_impulse_starts_each_panel_at_its_entry_of_cb(figures):
    assert not run(P + "impulse(P)")
    assert [s.traces[0].y[0] for s in panels(figures.last)] == pytest.approx(
        [1, 2, 1, 1])


@pytest.mark.parametrize("source", [
    P + "step(P, 2*P)", P + "step(P); hold on; step(2*P)",
    P + "step(P, c2d(P, 0.1))"])
def test_two_models_share_the_panels(figures, source):
    assert not run(source)
    assert [len(s.traces) for s in panels(figures.last)] == [2]*4


def test_hold_typed_at_the_prompt_keeps_the_panels(figures):
    it = Interpreter()
    for line in (P + "step(P)", "hold on", "step(2*P)"):
        assert not it.command(line).error
    assert [len(s.traces) for s in panels(figures.last)] == [2]*4


@pytest.mark.parametrize("after", ["plot(1:3)", "step(tf(1, [1 1]))"])
def test_the_next_plot_replaces_all_the_panels(figures, after):
    assert not run(P + "step(P); " + after)
    assert figures.last.kind != "subplot"


def test_a_transfer_matrix_and_a_single_column(figures):
    assert not run(P + "step(tf(P))")
    assert len(panels(figures.last)) == 4
    assert not run(P + "step(P(:, 2), 20)")
    assert [s.traces[0].y[-1] for s in panels(figures.last)] == pytest.approx(
        [1.0, -1.0], abs=1e-6)


@pytest.mark.parametrize(("source", "words"), [
    ("step(P, tf(1, [1 1]))", "same number of inputs"),
    ("subplot(1, 2, 1); step(P)", "figure of its own")])
def test_what_cannot_be_drawn_is_said(figures, source, words):
    assert words in run(P + source)


@pytest.mark.parametrize("command", ["step", "impulse"])
def test_sampled_models_are_drawn_together(figures, command):
    """Two of them stopped with a complaint about a time vector that nobody
    had given."""
    assert not run(f"a = c2d(tf(1, [1 1]), 0.1); b = c2d(tf(1, [10 1]), 0.2); "
                   f"{command}(a, b, tf(1, [1 1]))")
    a, b, c = figures.last.traces
    assert np.allclose(np.diff(a.x), 0.1) and np.allclose(np.diff(b.x), 0.2)
    assert a.x[-1] == pytest.approx(c.x[-1], abs=0.2)
    if command == "step":
        assert np.allclose(a.y, 1 - np.exp(-a.x))
        assert np.allclose(b.y, 1 - np.exp(-b.x/10))


@pytest.mark.parametrize("claim", [
    # Each channel against the same command on that channel alone.
    "[y, t] = step(tf(P), 0:0.1:5); near(y(:, 2, 1), step(tf(P(2, 1)), 0:0.1:5))",
    "[y, t] = step(tf(P)); near(y(1, :, :), zeros(1, 2, 2)) && "
    "all(all(abs(squeeze(y(end, :, :)) - dcgain(P)) < 0.05)) && size(y, 1) == numel(t)",
    "y = impulse(tf(P), 0:0.1:1); near(squeeze(y(1, :, :)), [1 2; 1 1])",
    "D = c2d(P, 0.1); [y, t] = step(tf(D)); near(y, step(D, t)) && near(t(2), 0.1)",
    "S = stepinfo(P); near(S(2, 1).SettlingTime, stepinfo(P(2, 1)).SettlingTime)"
    " && near([S.SteadyState]', reshape(dcgain(P), [], 1))",
    # An integrator in one channel does not hide the other's numbers.
    "S = stepinfo(ss([-1 0; 0 0], eye(2), eye(2), 0), 'SettlingTimeThreshold',"
    " 0.05); abs(S(1, 1).SettlingTime - log(20)) < 1e-3 && isnan(S(2, 2).SettlingTime)",
    "[z, p, k, Ts] = zpkdata(ss([-1 0; 0 -2], eye(2), [1 0; 0 3], 0)); "
    "isequal(size(p), [2 2]) && near(p{1, 1}, -1) && near(p{2, 2}, -2) && "
    "isempty(p{1, 2}) && isempty(z{1, 1}) && near(k, [1 0; 0 3]) && Ts == 0"])
def test_the_numbers_come_channel_by_channel(claim):
    it = Interpreter()
    near = ("near = @(a, b) isequal(size(a), size(b)) && "
            "all(abs(a(:) - b(:)) < 1e-6); ")
    results = list(it.run_matlab(near + P + claim))
    assert all(r.ok for r in results), [r.error for r in results if not r.ok]
    assert np.all(it.variables()["ans"])


@pytest.mark.parametrize("call", [
    "bandwidth(P)", "errconst(P)", "ramp(P)", "routh(P)", "pidtune(P, 'pi')",
    "rlocus(P)", "margin(P)", "allmargin(P)"])
def test_a_command_for_one_channel_says_so(call):
    """The first three answered with a number that belonged to no channel."""
    assert f"{call.split('(')[0]}: this is a MIMO model (2 by 2)" in run(P + call)
