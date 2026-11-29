"""
Leon's hand check (2026-11-29), second round: a .mlx opens in the Live tab,
a file Evans cannot open says so in words, the project's scripts are trusted
once per project, and the Model workspace has the Files tab.
"""

from __future__ import annotations

import time

import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtWidgets import QApplication, QMessageBox

from evans import project as projects
from evans.console import Interpreter, matlab_runtime  # noqa: F401
from evans.console.live import Cell, LiveDocument, write_mlx
from evans.core.architecture import CourseArchitecture
from evans.sim.blocks import by_category  # noqa: F401  (registers library)
from evans.sim.model import SimModel
from evans.sim.scripts import BEFORE_RUN, ModelScript
from evans.ui import persist, project_files
from evans.ui.console.console_widget import ConsoleWidget
from evans.ui.mainwindow import MainWindow
from evans.ui.sim.sim_tab import SimTab
from evans.ui.workspace import Workspace


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _settle(app, rounds: int = 30) -> None:
    for _ in range(rounds):
        app.processEvents()
        time.sleep(0.01)


@pytest.fixture
def win(app):
    window = MainWindow(CourseArchitecture())
    window.show()
    _settle(app, 10)
    yield window
    window._ask_save_loop = lambda: "discard"
    window._console.editor._ask_to_save = lambda _d: "discard"
    window._console.live._ask_to_save = lambda: "discard"
    window._sim_tab._ask_to_save = lambda: "discard"
    window.close_project()
    window.hide()
    window.deleteLater()


@pytest.fixture
def project(win, tmp_path):
    made = projects.create(tmp_path / "Lab")
    assert win.open_project(made.root, settled=True)
    return made


# ── 1. what the Files tab can open ──────────────────────────────

def test_an_mlx_from_the_files_tab_lands_in_the_live_tab(win, project):
    path = project.root / "scripts" / "demo.mlx"
    write_mlx(LiveDocument([Cell.code("x = 1;")]), path)
    win._files.open_requested.emit(path)
    assert win._stack.current is Workspace.CONSOLE
    assert win._console._tabs.currentWidget() is win._console.live
    assert win._console.live.path == path.resolve()


def test_a_file_evans_cannot_open_says_so_in_words(
        win, project, monkeypatch):
    path = project.root / "data" / "sound.wav"
    path.write_bytes(b"RIFF\xd9\xff\xfe\x00\x80binary")
    shown = []
    monkeypatch.setattr(
        QMessageBox, "information",
        lambda _parent, title, text, *a, **k: shown.append((title, text)))
    assert win.open_recent(path) is False
    assert len(shown) == 1
    text = shown[0][1]
    assert "Evans cannot open .wav files" in text
    assert "Reveal in the file manager" in text
    assert "codec" not in text and "utf-8" not in text


def test_a_pdf_goes_to_the_system_viewer(win, project, monkeypatch):
    path = project.root / "figures" / "plot.pdf"
    path.write_bytes(b"%PDF-1.4\n")
    handed = []
    monkeypatch.setattr(MainWindow, "_open_with_system",
                        staticmethod(lambda p: handed.append(p) or True))
    assert win.open_recent(path) is True
    assert handed == [path]


# ── 3. the Model workspace's Files tab ──────────────────────────

def test_the_model_side_panel_has_a_files_tab(app, win, project):
    side = win.side_panel_of(Workspace.MODEL)
    assert "files" in side.keys
    panel = win._model_files
    assert panel.project is project or panel.project.root == project.root
    _settle(app, 60)
    root = panel.tree.rootIndex()
    names = {panel._proxy.index(row, 0, root).data()
             for row in range(panel._proxy.rowCount(root))}
    assert "models" in names


def test_double_clicking_a_model_in_it_opens_the_canvas(app, win, project):
    model = SimModel("m")
    model.add("Step", "r", step_time=0.0)
    path = project.root / "models" / "m.evx"
    model.save(path)
    panel = win._model_files
    _settle(app, 30)
    index = panel._proxy.mapFromSource(panel.model.index(str(path)))
    panel._on_double_click(index)
    assert win._stack.current is Workspace.MODEL
    assert win._sim_tab._canvas.root_model().name == "m"


def test_no_project_shows_the_empty_state_on_model_too(win):
    assert win._model_files.project is None


# ── 2. trust per project ────────────────────────────────────────

@pytest.fixture
def console(app):
    widget = ConsoleWidget(Interpreter())
    yield widget
    widget.deleteLater()


@pytest.fixture
def tab(app, console):
    widget = SimTab()
    widget.set_evaluator(console.interpreter.evaluate)
    widget.set_script_console(console)
    yield widget
    deadline = time.monotonic() + 10
    while widget._thread is not None and time.monotonic() < deadline:
        QApplication.processEvents()
    widget.deleteLater()


@pytest.fixture
def lab(tmp_path):
    """A project with two scripts, and a model that runs them."""
    made = projects.create(tmp_path / "Lab")
    (made.root / "scripts" / "setup.m").write_text("Kp = 3;\n")
    (made.root / "scripts" / "extra.m").write_text("Ki = 4;\n")
    model = SimModel("m")
    model.add("Step", "r", step_time=0.0)
    model.scripts = [
        ModelScript("../scripts/setup.m", on_open=True, before_run=True),
        ModelScript("../scripts/extra.m", on_open=True)]
    path = made.root / "models" / "m.evx"
    model.save(path)
    project_files.set_project(made)
    yield made, path
    project_files.set_project(None)


def _answer_project(monkeypatch, tab, *replies):
    asked = []

    def ask(project):
        asked.append(project.name)
        return replies[len(asked) - 1]
    monkeypatch.setattr(tab, "_ask_project_trust", ask)
    return asked


def _fail_model_prompt(monkeypatch, tab):
    def ask(model, when):
        raise AssertionError("asked per model")
    monkeypatch.setattr(tab, "_ask_trust", ask)


def test_two_scripts_in_a_project_ask_once_in_all(
        tab, console, lab, monkeypatch):
    made, path = lab
    asked = _answer_project(monkeypatch, tab, True)
    _fail_model_prompt(monkeypatch, tab)
    tab.load_model(path)
    model = tab._canvas.root_model()
    assert tab.run_model_scripts(model, BEFORE_RUN) == 1
    tab.load_model(path)
    assert asked == ["Lab"]
    assert console.interpreter.namespace.get("Kp") == 3
    assert console.interpreter.namespace.get("Ki") == 4


def test_the_answer_is_kept_for_the_project_across_sessions(
        app, console, lab, monkeypatch):
    made, path = lab
    first = SimTab()
    first.set_script_console(console)
    _answer_project(monkeypatch, first, True)
    first.load_model(path)
    first.deleteLater()
    assert persist.project_scripts_trusted(made.root)
    second = SimTab()
    second.set_script_console(console)
    asked = _answer_project(monkeypatch, second)
    second.load_model(path)
    assert asked == []
    second.deleteLater()


def test_a_script_outside_the_project_still_asks_per_model(
        tab, console, lab, tmp_path, monkeypatch):
    made, path = lab
    outside = tmp_path / "outside.m"
    outside.write_text("Ko = 5;\n")
    model = SimModel("o")
    model.add("Step", "r", step_time=0.0)
    model.scripts = [ModelScript(str(outside), on_open=True)]
    other = made.root / "models" / "o.evx"
    model.save(other)
    asked_project = _answer_project(monkeypatch, tab)
    asked = []
    monkeypatch.setattr(
        tab, "_ask_trust", lambda m, when: asked.append(m.name) or "run")
    tab.load_model(other)
    assert asked == ["o"]
    assert asked_project == []
    assert console.interpreter.namespace.get("Ko") == 5


def test_no_is_remembered_for_the_session(tab, console, lab, monkeypatch):
    made, path = lab
    asked = _answer_project(monkeypatch, tab, False)
    _fail_model_prompt(monkeypatch, tab)
    tab.load_model(path)
    tab.load_model(path)
    from evans.sim.scripts import ScriptError
    model = tab._canvas.root_model()
    with pytest.raises(ScriptError):
        tab.run_model_scripts(model, BEFORE_RUN)
    assert asked == ["Lab"]
    assert console.interpreter.namespace.get("Kp") is None
    assert not persist.project_scripts_trusted(made.root)
    notes = [t for t, _k in console._log if "did not run" in t]
    assert len(notes) == 1
