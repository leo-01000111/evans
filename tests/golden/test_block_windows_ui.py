"""Code in a block runs on the solver's thread: it may not open windows."""

from __future__ import annotations

import threading

import pytest
from PySide6.QtCore import QEventLoop, QThread, QTimer
from PySide6.QtWidgets import QApplication

from evans.console.interpreter import Interpreter
from evans.sim.block import BlockError
from evans.sim.compile import compile_model
from evans.sim.model import SimModel
from evans.sim.solver import simulate


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def panel(app):
    from evans.ui.console.console_dock import ConsolePanel, FigureArea
    area = FigureArea()
    made = ConsolePanel(area)
    yield made
    made.deleteLater()
    area.deleteLater()


def _model(command: str) -> SimModel:
    m = SimModel("m")
    m.add("Constant", "c", value=2.0)
    m.add("MATLABFunction", "f",
          code=f"function y = fcn(u)\n{command}\ny = u;\n")
    m.add("Terminator", "s")
    m.connect("c", "f")
    m.connect("f", "s")
    return m


COMMANDS = ["step(tf(1, [1 1]));", "bode(tf(1, [1 1]));", "plot(1:3);",
            "figure; plot(1:3);", "subplot(2, 1, 1); plot(1:3);",
            "surf(magic(4));", "title('x');", "msgbox('hello');",
            "a = input('value? ');", "h = waitbar(0.5);"]


@pytest.mark.parametrize("command", COMMANDS)
def test_a_window_from_a_block_is_refused_in_words(panel, command):
    """The whole path of Run: a real worker thread and the real panel."""
    from evans.ui.sim.sim_tab import _Worker
    compiled = compile_model(_model(command), panel.interpreter.evaluate)
    assert panel.figures._views == []             # nor while compiling
    worker = _Worker(compiled, {"t_end": 0.01, "solver": "ode45",
                                "max_step": None, "rtol": 1e-6,
                                "atol": 1e-9, "n_points": 20})
    thread = QThread()
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    loop = QEventLoop()
    said = []
    worker.failed.connect(lambda e: said.append(str(e)))
    worker.finished.connect(lambda _r: said.append(""))
    worker.failed.connect(thread.quit)
    worker.finished.connect(thread.quit)
    thread.finished.connect(loop.quit)
    QTimer.singleShot(20_000, loop.quit)
    thread.start()
    loop.exec()
    thread.quit()
    assert thread.wait(5000)
    QApplication.processEvents()
    assert panel.figures._views == []
    assert len(said) == 1
    assert "plot commands and dialogs do not work in a MATLAB Function" \
        in said[0]
    assert "'f'" in said[0]


def test_an_expression_block_is_refused_too():
    m = SimModel("m")
    m.add("Constant", "c", value=2.0)
    m.add("Fcn", "f", expr="numel(step(tf(1, [1 1]))) + input('v') + u")
    m.add("Terminator", "s")
    m.connect("c", "f")
    m.connect("f", "s")
    with pytest.raises(BlockError, match="do not work in the expr"):
        simulate(compile_model(m), 0.01)


def test_values_without_a_plot_still_work_in_a_block():
    """``[y, t] = step(G)`` draws nothing: 1 - exp(-t) at its last time."""
    m = _model("[z, t] = step(tf(1, [1 1]));\n"
               "u = u + z(end) - (1 - exp(-t(end)));")
    result = simulate(compile_model(m), 0.01, n_points=3)
    assert result.signal("f").reshape(-1)[-1] == pytest.approx(2.0, abs=1e-6)


def test_the_console_still_plots_after_a_block_was_refused(panel):
    with pytest.raises(BlockError):
        simulate(compile_model(_model("step(tf(1, [1 1]));")), 0.01)
    panel.execute("step(tf(1, [1 1]))")
    assert len(panel.figures._views) == 1


def test_the_figure_area_refuses_another_thread(panel):
    from evans.console.figures import FigureSpec
    said = []

    def other():
        try:
            panel.figures.show_figure(FigureSpec(kind="xy"))
        except RuntimeError as exc:
            said.append(str(exc))
    t = threading.Thread(target=other)
    t.start()
    t.join()
    assert "own thread" in said[0]
    assert panel.figures._views == []


def test_a_block_uses_matlabs_functions_and_the_workspaces_values():
    """``zeros(3)`` is 3 by 3 in MATLAB code, not numpy's three zeros."""
    interp = Interpreter()
    interp.run("gain = 5;")
    m = _model("u = numel(zeros(3)) + gain;")
    result = simulate(compile_model(m, interp.evaluate), 0.01)
    assert result.signal("f").reshape(-1)[-1] == 14.0
