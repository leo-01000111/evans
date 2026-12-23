"""
Bug loop, round 11: what the round-10 hunt found (tickets 1001-1006), 1101-1104.

The window tests press real keys where offscreen Qt allows it.
"""

from __future__ import annotations

import os

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from evans.console.interpreter import Interpreter
from evans.core.architecture import CourseArchitecture
from evans.ui import recovery
from evans.ui.mainwindow import MainWindow, Workspace


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def window(app):
    w = MainWindow(CourseArchitecture())
    w.resize(1400, 900)
    w.show()
    pump()
    yield w
    w._console.editor.close_all_settled()
    w._sim_tab.mark_saved()
    w.hide()
    w.deleteLater()          # or it slows every test file after this one


@pytest.fixture
def win(window, monkeypatch):
    w = window
    monkeypatch.setattr(w._console.live, "_ask_to_save", lambda: "discard")
    monkeypatch.setattr(w._console.editor, "_ask_to_save",
                        lambda _d: "discard")
    monkeypatch.setattr(w._sim_tab, "_ask_to_save", lambda: "discard")
    monkeypatch.setattr(w, "_ask_save_loop", lambda: "discard")
    monkeypatch.setattr(recovery, "process_alive", lambda _pid: False)
    monkeypatch.setattr(w, "_ask_recovery", lambda items: "restore")
    yield w
    w._console.editor.close_all_settled()
    w._sim_tab.mark_saved()
    if w.project is not None:
        w.close_project()
    controller = getattr(w, "_recovery", None)
    if controller is not None:
        controller.stop()
        del w._recovery


def pump():
    for _ in range(5):
        QApplication.processEvents()


# ── 1006: saving a restored document over a file changed since ──────


def crash(root, items, pid=999_101):
    store = recovery.RecoveryStore(root, pid=pid, started=float(pid))
    store.begin()
    store.write(items)
    return store


def crash_with_script(win, tmp_path):
    """A script edited but not saved, as the recovery controller writes it."""
    path = tmp_path / "a.m"
    path.write_text("x = 1", encoding="utf-8")
    editor = win._console.editor
    document = editor.load_file(path)
    document.code.setPlainText("x = 2")
    document.code.document().setModified(True)
    root = tmp_path / "recovery"
    crash(root, editor.recovery_items())
    editor.close_all_settled()
    return path, root


def restore_and_press_save(win, root, monkeypatch, answer="cancel"):
    asked = []
    editor = win._console.editor
    monkeypatch.setattr(editor, "_ask_overwrite",
                        lambda p: asked.append(p) or answer)
    win.start_recovery(root=root)
    win._stack.set_current(Workspace.CONSOLE)
    pump()
    code = editor.current_document().code
    code.setFocus()
    QTest.keyClick(code, Qt.Key_S, Qt.ControlModifier)
    pump()
    return asked


def test_1006_script_changed_since_the_crash_asks(win, tmp_path, monkeypatch):
    path, root = crash_with_script(win, tmp_path)
    path.write_text("x = 3  % by another program", encoding="utf-8")
    asked = restore_and_press_save(win, root, monkeypatch)
    assert asked
    assert path.read_text(encoding="utf-8") == "x = 3  % by another program"


def test_1006_script_left_alone_saves_without_asking(win, tmp_path,
                                                     monkeypatch):
    path, root = crash_with_script(win, tmp_path)
    assert not restore_and_press_save(win, root, monkeypatch)
    assert path.read_text(encoding="utf-8") == "x = 2"


def test_1006_still_asks_after_a_second_crash(win, tmp_path, monkeypatch):
    path, root = crash_with_script(win, tmp_path)
    path.write_text("x = 3", encoding="utf-8")
    win.start_recovery(root=root)
    second = tmp_path / "second"
    crash(second, win._console.editor.recovery_items(), pid=999_102)
    win._console.editor.close_all_settled()
    win._recovery.stop()
    del win._recovery
    assert restore_and_press_save(win, second, monkeypatch)
    assert path.read_text(encoding="utf-8") == "x = 3"


@pytest.mark.parametrize("newer", [True, False])
def test_1006_a_copy_from_an_older_evans_goes_by_time(win, tmp_path,
                                                      monkeypatch, newer):
    """No record of what it was based on: a file newer than the copy asks."""
    path = tmp_path / "a.m"
    path.write_text("x = 1", encoding="utf-8")
    root = tmp_path / "recovery"
    store = crash(root, [recovery.Item(recovery.SCRIPT, "script-1", "a.m",
                                       "x = 2", str(path))])
    when = (store.folder / "script-1.txt").stat().st_mtime
    os.utime(path, (when + 60, when + 60) if newer else (when - 60, when - 60))
    assert bool(restore_and_press_save(win, root, monkeypatch)) == newer


def test_1006_live_script(win, tmp_path, monkeypatch):
    path = tmp_path / "b.m"
    path.write_text("%% one\nx = 1\n", encoding="utf-8")
    live = win._console.live
    live.open(path)
    live.cell_widgets[-1].editor.setPlainText("x = 1\ny = 2")
    root = tmp_path / "recovery"
    crash(root, live.recovery_items())
    live.restore_text("%% one\nx = 1\n", str(path))     # settle the tab
    live.mark_saved()
    path.write_text("%% other\nx = 9\n", encoding="utf-8")
    asked = []
    monkeypatch.setattr(live, "_ask_overwrite",
                        lambda p: asked.append(p) or "cancel")
    win.start_recovery(root=root)
    live.save()
    assert asked
    assert path.read_text(encoding="utf-8") == "%% other\nx = 9\n"


def test_1006_project_loop(win, tmp_path, monkeypatch):
    assert win.new_project(tmp_path / "proj")
    loop = win.project.loop_path
    saved = loop.read_text(encoding="utf-8")
    item = recovery.Item(
        recovery.LOOP, "loop", "proj loop", saved, str(loop),
        {"project": str(win.project.file),
         "base": recovery.fingerprint(loop.read_bytes())})
    root = tmp_path / "recovery"
    crash(root, [item])
    win.close_project()
    loop.write_text(saved + "\n\n", encoding="utf-8")
    asked = []
    monkeypatch.setattr(win, "_ask_overwrite_loop",
                        lambda p: asked.append(p) or "cancel")
    win.start_recovery(root=root)
    assert not win.save_project_loop()
    assert asked
    assert loop.read_text(encoding="utf-8") == saved + "\n\n"


# ── 1002: saving into a folder that does not exist ─────────────────


@pytest.fixture
def it(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return Interpreter()


def errors(it, source: str) -> list[str]:
    return [r.error for r in it.run_script(source, "matlab") if r.error]


def run(it, source: str):
    failed = errors(it, source)
    assert not failed, failed[0]


@pytest.mark.parametrize("command", [
    "save('no/x.mat', 'x')", "save('no/x.txt', 'x', '-ascii')",
    "writematrix(1, 'no/x.csv')", "writematrix(1, 'no/x.xlsx')",
    "writetable(table(1), 'no/x.csv')", "csvwrite('no/x.csv', 1)",
    "dlmwrite('no/x.csv', 1)", "save_system('m', 'no/x.evx')"])
def test_1002_a_missing_folder_is_said_in_words(it, command):
    run(it, "x = 1; new_system('m');")
    [error] = errors(it, command)
    assert "Unable to" in error and "no" in error
    for python in ("FileNotFoundError", "Errno", ".part"):
        assert python not in error


# ── 1001: an inherited sample time on the discrete blocks ──────────


def inherited(it, block: str, ts: str) -> float:
    run(it, "new_system('d'); add_block('simulink/Sources/Sine Wave','d/s');"
            "add_block('simulink/Discrete/Zero-Order Hold','d/z',"
            "'SampleTime','0.5');"
            f"add_block('simulink/Discrete/{block}','d/h');"
            f"set_param('d/h','SampleTime','{ts}');"
            "add_block('simulink/Sinks/Out1','d/o'); add_line('d','s/1','z/1');"
            "add_line('d','z/1','h/1'); add_line('d','h/1','o/1');"
            "o = sim('d','StopTime','3'); y = o.yout(end);")
    return float(np.ravel(it.namespace["y"])[-1])


@pytest.mark.parametrize("block", ["Discrete Transfer Fcn", "Discrete Filter",
                                   "Discrete FIR Filter", "Unit Delay",
                                   "Discrete State-Space",
                                   "Discrete-Time Integrator",
                                   "Discrete PID Controller"])
def test_1001_minus_one_is_the_driving_rate(block):
    assert inherited(Interpreter(), block, "-1") \
        == inherited(Interpreter(), block, "0.5")


# ── 1005: Simulink's name for an action port ───────────────────────


def test_1005_add_line_takes_ifaction(it):
    run(it, "new_system('f'); add_block('simulink/Sources/Sine Wave','f/s');"
            "add_block('simulink/Ports & Subsystems/If','f/if',"
            "'IfExpression','u1 > 0');"
            "add_block('simulink/Ports & Subsystems/Subsystem','f/A');"
            "add_block('simulink/Sources/In1','f/A/In1');"
            "add_block('simulink/Sinks/Out1','f/A/Out1');"
            "add_line('f/A','In1/1','Out1/1');"
            "add_block('simulink/Ports & Subsystems/ActionPort','f/A/act');"
            "add_block('simulink/Sinks/Out1','f/o');"
            "add_line('f','s/1','if/1'); add_line('f','if/1','A/Ifaction');"
            "add_line('f','s/1','A/1'); add_line('f','A/1','o/1');"
            "o = sim('f','StopTime','1'); y = o.yout(end);")
    assert np.ravel(it.namespace["y"])[-1] == pytest.approx(np.sin(1.0))


# ── 1003: set_param renames a block ────────────────────────────────


CHAIN = ("new_system('e'); add_block('simulink/Sources/Constant','e/c',"
         "'Value','3'); add_block('simulink/Math Operations/Gain','e/g',"
         "'Gain','2'); add_block('simulink/Sinks/Out1','e/o');"
         "add_line('e','c/1','g/1'); add_line('e','g/1','o/1');")


def last(it) -> float:
    run(it, "r = sim('e', 'StopTime', '1'); y = r.yout(end);")
    return float(np.ravel(it.namespace["y"])[-1])


def test_1003_rename_keeps_wires_and_names(it):
    run(it, CHAIN)
    model = it._matlab.models["e"]
    model.signal_names["c.out"] = "ref"
    [wire] = [c for c in model.connections if c.src.block == "c"]
    model.bends[str(wire)] = 12.0
    order = list(model.blocks)
    run(it, "set_param('e/c', 'Name', 'k'); n = get_param('e/k', 'Name');")
    model = it._matlab.models["e"]
    assert it.namespace["n"] == "k"
    assert list(model.blocks) == ["k" if b == "c" else b for b in order]
    assert model.signal_names == {"k.out": "ref"}
    assert list(model.bends.values()) == [12.0]
    assert next(iter(model.bends)).startswith("k.")
    assert last(it) == 6.0


@pytest.mark.parametrize("name", ["g", "", "a/b", "/a", "a.b"])
def test_1003_a_taken_or_bad_name_changes_nothing(it, name):
    run(it, CHAIN)
    [error] = errors(it, f"set_param('e/c', 'Value', '5', 'Name', '{name}')")
    assert "set_param: e/c:" in error
    assert last(it) == 6.0


def test_1003_a_subsystem_port_keeps_the_outer_wire(it):
    run(it, "new_system('e');"
            "add_block('simulink/Sources/Constant','e/c','Value','3');"
            "add_block('simulink/Ports & Subsystems/Subsystem','e/s');"
            "add_block('simulink/Sources/In1','e/s/In1');"
            "add_block('simulink/Sinks/Out1','e/s/Out1');"
            "add_line('e/s','In1/1','Out1/1');"
            "add_block('simulink/Sinks/Out1','e/o');"
            "add_line('e','c/1','s/1'); add_line('e','s/1','o/1');"
            "set_param('e/s/In1','Name','u');"
            "set_param('e/s/Out1','Name','w'); set_param('e/s','Name','t');")
    assert len(it._matlab.models["e"].connections) == 2
    assert last(it) == 3.0


@pytest.mark.parametrize("docked", [False, True])
def test_1003_the_canvas_follows_and_undo_brings_it_back(win, docked):
    console = win._console.interpreter
    m = f"e{int(docked)}"
    run(console, f"new_system('{m}'); add_block('simulink/Sources/Constant',"
                 f"'{m}/c'); add_block('simulink/Sinks/Scope','{m}/sc');"
                 f"add_line('{m}','c/1','sc/1'); open_system('{m}');")
    tab = win._sim_tab
    (tab.dock_scope if docked else tab.open_scope_window)("sc")
    run(console, f"set_param('{m}/sc', 'Name', 'view'); "
                 f"set_param('{m}/c', 'Name', 'k');")
    pump()
    canvas = tab._canvas
    assert set(canvas.model.blocks) == {"k", "view"}
    shown = tab._scope_docked if docked else tab._scope_windows
    assert set(shown) == {"view"}
    canvas.undo_stack.undo()
    canvas.undo_stack.undo()
    assert set(canvas.model.blocks) == {"c", "sc"}
    assert len(canvas.model.connections) == 1
    if docked:
        tab.undock_scope("view")
    tab._scope_windows["view"].close()


# ── 1101, 1102: found by this round: the live script's PDF ─────────


def test_1101_a_lone_dollar_in_text_is_a_dollar():
    from evans.console.live.latex_text import latex_text
    assert latex_text("It costs $5.") == r"It costs \$5."
    assert latex_text("both $$ here") == r"both \$\$ here"


def test_1102_accents_in_code_keep_their_letter():
    from evans.console.live.document import Cell, LiveDocument
    from evans.console.live.report import to_tex
    tex = to_tex(LiveDocument([Cell.code("disp('café naïve 😀')")]))
    assert "disp('cafe naive ?')" in tex


# ── 1104: a script that rebuilds the model on screen ────────────────

REBUILD = ("close_system('big',0); new_system('big'); open_system('big'); "
           "add_block('Constant','big/c'); add_block('Out1','big/y'); "
           "add_line('big','c/1','y/1');")


def test_1104_a_rerun_build_script_starts_from_an_empty_model(win):
    it = win._console.interpreter
    canvas = win._sim_tab._canvas
    shown = []
    for _ in range(3):
        results = it.run_script(REBUILD, "matlab")
        assert not [r.error for r in results if r.error]
        shown.append(canvas.root_model())
        assert sorted(shown[-1].blocks) == ["c", "y"]
    assert shown[0] is not shown[1]


def test_1104_a_model_opened_later_still_wins(win):
    from evans.sim.model import SimModel
    it = win._console.interpreter
    it.run_script("new_system('big');", "matlab")
    win._sim_tab.show_model(SimModel("big"))
    results = it.run_script("add_block('Constant','big/c');", "matlab")
    assert not [r.error for r in results if r.error]
    assert "c" in win._sim_tab._canvas.root_model().blocks
