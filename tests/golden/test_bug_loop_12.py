"""
Bug loop, round 12: the short last hunt, tickets 1201 on.
"""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from evans.console.interpreter import Interpreter
from evans.core.architecture import CourseArchitecture
from evans.ui.mainwindow import MainWindow


def run(it, code):
    out = []
    for result in it.run_script(code, "matlab"):
        assert not result.error, str(result.error)
        out.append(result.output or "")
    return "".join(out)


GAIN_MODEL = """
new_system('lab');
add_block('simulink/Sources/In1', 'lab/In');
add_block('simulink/Math Operations/Gain', 'lab/K', 'Gain', 'K');
add_block('simulink/Sinks/Out1', 'lab/Out');
add_line('lab', 'In/1', 'K/1'); add_line('lab', 'K/1', 'Out/1');
"""


def test_1201_linearize_reads_the_workspace():
    it = Interpreter()
    run(it, "K = 4;" + GAIN_MODEL)
    run(it, "a = dcgain(linearize('lab', 'lab/In', 'lab/K'));")
    run(it, "K = 7; b = dcgain(linearize('lab', 'lab/In', 'lab/K'));")
    assert abs(float(it.namespace["a"]) - 4) < 1e-6
    assert abs(float(it.namespace["b"]) - 7) < 1e-6
    # The model keeps the variable's name, not the value it had.
    run(it, "g = get_param('lab/K', 'Gain');")
    assert str(it.namespace["g"]) == "K"


def test_1201_linearize_runs_initfcn_first(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "gains.m").write_text("K = 5;\n", encoding="utf-8")
    it = Interpreter()
    run(it, GAIN_MODEL + "set_param('lab', 'InitFcn', 'gains');")
    run(it, "a = dcgain(linearize('lab', 'lab/In', 'lab/K'));")
    assert abs(float(it.namespace["a"]) - 5) < 1e-6


# ── 1202: a deleted snapshot's curve ────────────────────────────────


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_1202_deleting_a_snapshot_takes_its_curve_off_the_plots(app):
    w = MainWindow(CourseArchitecture())
    try:
        w._snapshot_bar.take("Design 1")
        pane = w._grid.plot_panes()[0]
        pane.tick_compare(("snapshot", "Design 1"))
        assert "Design 1" in pane.content.collection.names
        w._snapshot_bar.delete()
        assert "Design 1" not in pane.content.collection.names
        assert pane.compare_keys == ()
    finally:
        w._sim_tab.mark_saved()
        w._console.editor.close_all_settled()
        w.deleteLater()


def test_1203_the_linearise_button_runs_initfcn_first(app, tmp_path,
                                                      monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "gains.m").write_text("Kbl12 = 5;\n", encoding="utf-8")
    w = MainWindow(CourseArchitecture())
    try:
        monkeypatch.setattr(w._sim_tab, "_ask_to_save", lambda: "discard")
        monkeypatch.setattr(w._sim_tab, "scripts_allowed", lambda *_, **__: True)
        monkeypatch.setattr(w._sim_tab, "code_allowed", lambda *_, **__: True)
        result = w._console.execute(
            "cd('" + tmp_path.as_posix() + "'); new_system('lin'); "
            "open_system('lin'); "
            "add_block('Step','lin/r'); add_block('Gain','lin/K','Gain','Kbl12'); "
            "add_block('Transfer Fcn','lin/P','Denominator','[1 1]'); "
            "add_line('lin','r/1','K/1'); add_line('lin','K/1','P/1'); "
            "set_param('lin','InitFcn','gains');")
        assert not result.error, result.error
        got = []
        w._sim_tab.linearised.connect(lambda tf, _s: got.append(tf))
        w._sim_tab.linearise()
        assert got, w._sim_tab._status.text()
        # The PID block's Tune reads the same names.
        result = w._console.execute(
            "clear; add_block('PID Controller','lin/C'); "
            "delete_line('lin','K/1','P/1'); add_line('lin','K/1','C/1'); "
            "add_line('lin','C/1','P/1'); add_block('Sum','lin/e','Inputs','+-'); "
            "delete_line('lin','r/1','K/1'); add_line('lin','r/1','e/1'); "
            "add_line('lin','e/1','K/1'); add_line('lin','P/1','e/2');")
        assert not result.error, result.error
        dialog = w._sim_tab._canvas.make_tune_dialog("C")
        assert not dialog._error.text(), dialog._error.text()
    finally:
        w._sim_tab.mark_saved()
        w._console.editor.close_all_settled()
        w.deleteLater()


# ── found by CI: a path after a command, on Linux and macOS ─────────


@pytest.mark.parametrize("line, call", [
    ("save /tmp/v.mat", "save('/tmp/v.mat')"),
    ("save /tmp/v.mat x -v7.3", "save('/tmp/v.mat', 'x', '-v7.3')"),
    ("x = 1; load ~/v.mat", "x = 1; load('~/v.mat')"),
    ("cd /;", "cd('/');"),
    ("cd ~", "cd('~')"),
    ("addpath /var/a1/2b  % mine", "addpath('/var/a1/2b')"),
    ("save / 2", "save / 2"),
    ("load = 4; load /2", "load = 4; load /2"),
    ("a /b", "a /b"),
])
def test_a_slash_after_a_file_command_starts_a_path(line, call):
    from evans.console.matlab import _command_syntax
    assert _command_syntax(line).split("%")[0].split() == call.split()
