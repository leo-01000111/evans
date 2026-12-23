"""
Bug loop, round 9: what the round-8 hunt found (tickets 801-826) and 800.

The window tests press real keys and buttons: calling the methods directly
is how most of these were missed.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QPlainTextEdit

from evans.core.architecture import CourseArchitecture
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
    w.hide()
    w.deleteLater()          # or it slows every test file after this one


@pytest.fixture
def win(window, monkeypatch):
    w = window
    monkeypatch.setattr(w._console.live, "_ask_to_save", lambda: "discard")
    monkeypatch.setattr(w._console.editor, "_ask_to_save",
                        lambda document: "discard")
    monkeypatch.setattr(w._sim_tab, "_ask_to_save", lambda: "discard")
    w.activateWindow()
    pump()
    yield w
    w._console.editor.close_all_settled()
    w._console.live.new_document()
    w._sim_tab.new_model()
    w.show_workspace(Workspace.ANALYSE)
    w._quit_confirmed = False


@pytest.fixture
def model_tab(win):
    """The window on an empty model: ``(SimTab, canvas)``."""
    win.show_workspace(Workspace.MODEL)
    tab = win._sim_tab
    tab.new_model()
    canvas = tab._canvas
    canvas.resetTransform()
    canvas.centerOn(0, 0)
    pump()
    return tab, canvas


def pump() -> None:
    for _ in range(3):
        QApplication.processEvents()


def press_keys(widget, key, modifiers=Qt.ControlModifier) -> None:
    widget.setFocus()
    pump()
    QTest.keyClick(widget, key, modifiers)
    pump()


def move_to(canvas, point: QPoint) -> None:
    """A mouse move with the button held (QTest.mouseMove does not)."""
    view = canvas.viewport()
    QApplication.sendEvent(view, QMouseEvent(
        QEvent.MouseMove, QPointF(point), QPointF(view.mapToGlobal(point)),
        Qt.NoButton, Qt.LeftButton, Qt.NoModifier))


def drag(canvas, start: QPoint, end: QPoint) -> None:
    view = canvas.viewport()
    QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, start)
    for k in (1, 2, 3, 4):
        move_to(canvas, start + (end - start) * (k / 4))
    QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, end)
    pump()


def centre(canvas, block_id: str) -> QPoint:
    return canvas.mapFromScene(
        canvas._blocks[block_id].sceneBoundingRect().center())


def click_block(canvas, block_id: str) -> None:
    QTest.mouseClick(canvas.viewport(), Qt.LeftButton, Qt.NoModifier,
                     centre(canvas, block_id))
    pump()


def places(canvas) -> dict:
    return {b: (canvas.model.placement(b).x, canvas.model.placement(b).y)
            for b in canvas.model.blocks}


def add(canvas, type_name: str, x: float, y: float) -> str:
    before = set(canvas.model.blocks)
    canvas.add_block(type_name, QPointF(x, y))
    pump()
    return (set(canvas.model.blocks) - before).pop()


# ── 806: a multi-block drag moves them all ──────────────────────

def test_806_dragging_a_selection_moves_every_block_and_note(model_tab):
    _tab, canvas = model_tab
    step = add(canvas, "Step", -200, 0)
    gain = add(canvas, "Gain", 0, 0)
    scope = add(canvas, "Scope", 200, 0)
    canvas.add_annotation(QPointF(0, -80), "note")
    for item in canvas._scene.items():
        if item.flags() & item.GraphicsItemFlag.ItemIsSelectable:
            item.setSelected(True)
    before, note = places(canvas), dict(canvas.model.annotations[0])
    steps = canvas.undo_stack.index()

    start = centre(canvas, gain)
    drag(canvas, start, start + QPoint(0, 100))

    after = places(canvas)
    dy = after[gain][1] - before[gain][1]
    assert dy > 50
    for block in (step, scope, gain):
        assert after[block] == (before[block][0], before[block][1] + dy)
    assert canvas.model.annotations[0]["y"] == note["y"] + dy
    assert canvas.undo_stack.index() == steps + 1
    canvas.undo_stack.undo()
    assert places(canvas) == before
    assert canvas.model.annotations[0]["y"] == note["y"]


# ── 807: a wire dropped on an occupied input ────────────────────

def test_807_wire_on_a_taken_input_is_refused_without_a_step(model_tab,
                                                             monkeypatch):
    import sys
    _tab, canvas = model_tab
    step = add(canvas, "Step", -200, -60)
    constant = add(canvas, "Constant", -200, 60)
    gain = add(canvas, "Gain", 0, 0)
    canvas._edit("wire", lambda m: m.connect(step, gain))
    add(canvas, "Scope", 200, 0)
    canvas.undo_stack.undo()                      # something to redo
    steps = canvas.undo_stack.index()
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *a: errors.append(a))
    said = []
    canvas.status.connect(said.append)

    canvas._pending_port = canvas._blocks[constant].ports[("out", False)]
    canvas._finish_wire(canvas._blocks[gain].ports[("in", True)])
    pump()
    canvas.status.disconnect(said.append)

    assert not errors
    assert "already has a wire" in said[-1]
    assert canvas.undo_stack.index() == steps and canvas.undo_stack.canRedo()


# ── 801: looking inside a subsystem ─────────────────────────────

def test_801_looking_inside_keeps_the_history(model_tab):
    _tab, canvas = model_tab
    sub = add(canvas, "Subsystem", 0, 0)
    add(canvas, "Constant", -200, 0)
    canvas.undo_stack.undo()
    text = canvas.undo_stack.undoText()

    centre_of = centre(canvas, sub)
    QTest.mouseDClick(canvas.viewport(), Qt.LeftButton, Qt.NoModifier,
                      centre_of)
    pump()
    assert canvas.inside_subsystem
    press_keys(canvas, Qt.Key_Escape, Qt.NoModifier)

    assert not canvas.inside_subsystem
    assert canvas.undo_stack.canRedo()
    assert canvas.undo_stack.undoText() == text


# ── 808, 822: undo restores only what the edit changed ──────────

def test_808_undo_keeps_the_model_scripts(model_tab):
    from evans.sim.scripts import ModelScript
    tab, canvas = model_tab
    add(canvas, "Gain", 0, 0)
    canvas.model.scripts = [ModelScript("setup.m")]
    press_keys(canvas, Qt.Key_Z)
    assert [s.path for s in canvas.model.scripts] == ["setup.m"]
    press_keys(canvas, Qt.Key_Y)
    assert [s.path for s in canvas.model.scripts] == ["setup.m"]
    assert tab.is_unsaved()


def test_808_undo_keeps_the_name_the_save_gave(model_tab, tmp_path):
    tab, canvas = model_tab
    add(canvas, "Gain", 0, 0)
    tab._write_model(tmp_path / "plant.evx")
    add(canvas, "Gain", 200, 0)
    canvas.undo_stack.undo()
    assert canvas.model.name == "plant"
    assert not tab.is_unsaved()


def _console(win, source: str):
    results = win._console.interpreter.run_script(source, "matlab")
    assert not [r.error for r in results if r.error]
    pump()


def test_822_a_console_edit_is_an_undo_step(win, model_tab):
    _tab, canvas = model_tab
    gain = add(canvas, "Gain", 0, 0)
    _console(win, f"set_param('untitled/{gain}', 'Gain', '5')")
    assert float(canvas.model.block(gain).raw_params()["gain"]) == 5

    press_keys(canvas, Qt.Key_Z)
    assert float(canvas.model.block(gain).raw_params()["gain"]) == 1
    assert gain in canvas.model.blocks
    press_keys(canvas, Qt.Key_Y)
    assert float(canvas.model.block(gain).raw_params()["gain"]) == 5


def test_822_console_blocks_and_lines_survive_undo_redo(win, model_tab):
    _tab, canvas = model_tab
    gain = add(canvas, "Gain", 0, 0)
    _console(win, "add_block('Constant', 'untitled/C');\n"
                  f"add_line('untitled', 'C/1', '{gain}/1');")
    for _ in range(3):
        canvas.undo_stack.undo()
    assert not canvas.model.blocks
    for _ in range(3):
        canvas.undo_stack.redo()
    assert set(canvas.model.blocks) == {gain, "C"}
    assert len(canvas.model.connections) == 1


def test_822_console_edit_while_inside_a_subsystem(win, model_tab):
    _tab, canvas = model_tab
    sub = add(canvas, "Subsystem", 0, 0)
    gain = add(canvas, "Gain", 200, 0)
    canvas.descend(sub)
    inner = add(canvas, "Constant", 0, 100)
    _console(win, f"set_param('untitled/{gain}', 'Gain', '7')")
    root = canvas.root_model()
    assert float(root.block(gain).raw_params()["gain"]) == 7
    assert inner in root.block(sub).inner_model().blocks
    canvas.undo_stack.undo()                      # the console's edit
    assert float(canvas.model.block(gain).raw_params()["gain"]) == 1
    assert inner in canvas.model.block(sub).inner_model().blocks


# ── 824: Properties follows undo ────────────────────────────────

def test_824_properties_show_the_model_after_undo(model_tab):
    tab, canvas = model_tab
    tf = add(canvas, "TransferFcn", 0, 0)
    click_block(canvas, tf)
    inspector = tab._inspector

    def box(name):
        return inspector._form._editors[name]

    def apply(name, text):
        box(name).selectAll()
        QTest.keyClicks(box(name), text)
        QTest.mouseClick(inspector._apply, Qt.LeftButton)
        pump()

    shown = box("den").text()
    apply("den", "1, 5")
    press_keys(canvas, Qt.Key_Z)
    assert box("den").text() == shown
    apply("den", "1, 5")
    assert str(canvas.model.block(tf).raw_params()["den"]) == "1, 5"
    press_keys(canvas, Qt.Key_Z)                  # the block stays
    press_keys(canvas, Qt.Key_Z)                  # now it goes
    assert inspector.block_id is None


def test_823_a_denominator_takes_spaces(model_tab):
    from evans.sim.block import create
    block = create("TransferFcn", "t", num="1 2 3", den="1 4 5 6")
    assert block.n_states == 3
    tab, canvas = model_tab
    tf = add(canvas, "TransferFcn", 0, 0)
    click_block(canvas, tf)
    form = tab._inspector._form
    form._editors["den"].setText("1 2 3")
    QTest.mouseClick(tab._inspector._apply, Qt.LeftButton)
    pump()
    assert canvas.model.block(tf).n_states == 2


# ── 802, 803: File actions on the Live tab ──────────────────────

def _live(win, tmp_path, text="%% A\nx = 1\n"):
    path = tmp_path / "a.m"
    path.write_text(text, encoding="utf-8")
    win.show_workspace(Workspace.CONSOLE)
    win._console.show_live()
    live = win._console.live
    assert live.open(str(path))
    pump()
    cell = next(c for c in live.findChildren(QPlainTextEdit)
                if "x = 1" in c.toPlainText())
    cell.setFocus()
    cell.moveCursor(cell.textCursor().MoveOperation.End)
    QTest.keyClicks(cell, "9")
    pump()
    assert live.is_unsaved()
    return path, live, cell


def test_802_ctrl_s_saves_a_live_script(win, tmp_path):
    path, live, cell = _live(win, tmp_path)
    press_keys(cell, Qt.Key_S)
    assert not live.is_unsaved()
    assert "x = 19" in path.read_text(encoding="utf-8").replace("\n9", "9")


def test_803_file_save_and_save_as_act_on_the_live_script(win, tmp_path,
                                                          monkeypatch):
    path, live, _cell = _live(win, tmp_path)
    win._act_file_save.trigger()
    pump()
    assert not live.is_unsaved()

    other = tmp_path / "b.m"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(other), "")))
    win._act_file_save_as.trigger()
    assert other.is_file() and live.path == other


def test_803_file_open_opens_in_the_live_editor(win, tmp_path, monkeypatch):
    _path, live, _cell = _live(win, tmp_path)
    other = tmp_path / "c.m"
    other.write_text("%% C\ny = 2\n", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName",
                        staticmethod(lambda *a, **k: (str(other), "")))
    win._act_file_open.trigger()
    assert live.path == other


def test_no_shortcut_of_the_window_is_ambiguous(win, tmp_path):
    """Two live shortcuts on one key fire neither."""
    from PySide6.QtGui import QShortcut
    _path, _live_tab, cell = _live(win, tmp_path)
    clashes = []
    for shortcut in win.findChildren(QShortcut):
        shortcut.activatedAmbiguously.connect(
            lambda s=shortcut: clashes.append(s.key().toString()))
    for key, mods in ((Qt.Key_S, Qt.ControlModifier),
                      (Qt.Key_S, Qt.ControlModifier | Qt.ShiftModifier)):
        QTest.keyClick(cell, key, mods)
        pump()
    assert not clashes


# ── 804: the file changed on disk ───────────────────────────────

def test_804_a_clean_tab_is_reloaded(win, tmp_path):
    path = tmp_path / "a.m"
    path.write_text("x = 1\n", encoding="utf-8")
    editor = win._console.editor
    document = editor.load_file(path)
    path.write_text("x = 2\n", encoding="utf-8")
    assert editor.load_file(path) is document
    assert document.text() == "x = 2\n"
    assert not document.modified


def test_804_saving_over_a_changed_file_asks(win, tmp_path, monkeypatch):
    path = tmp_path / "a.m"
    path.write_text("x = 1\n", encoding="utf-8")
    win.show_workspace(Workspace.CONSOLE)
    win._console.show_script()
    editor = win._console.editor
    document = editor.load_file(path)
    path.write_text("x = 2\n", encoding="utf-8")
    answers, asked = ["cancel", "overwrite"], []

    def ask(changed):
        asked.append(changed)
        return answers.pop(0)

    monkeypatch.setattr(editor, "_ask_overwrite", ask)
    press_keys(document.code, Qt.Key_S)
    assert asked and path.read_text(encoding="utf-8") == "x = 2\n"
    press_keys(document.code, Qt.Key_S)
    assert path.read_text(encoding="utf-8") == "x = 1\n"
    press_keys(document.code, Qt.Key_S)           # ours again: no question
    assert len(asked) == 2


def test_804_the_live_editor_asks_too(win, tmp_path, monkeypatch):
    path, live, cell = _live(win, tmp_path)
    path.write_text("%% A\nx = 2\n", encoding="utf-8")
    asked = []
    monkeypatch.setattr(live, "_ask_overwrite",
                        lambda p: asked.append(p) or "cancel")
    press_keys(cell, Qt.Key_S)
    assert asked and path.read_text(encoding="utf-8") == "%% A\nx = 2\n"
    assert live.is_unsaved()


# ── 821: after a restart or update that did not happen ──────────

def test_821_a_failed_update_asks_again(win, tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(win, "_settle_all", lambda: asked.append(1) or True)
    monkeypatch.setattr(win.updater, "_launch", lambda *a: False)
    monkeypatch.setattr(win.updater, "_tell", lambda *a: None)
    win.updater._install(tmp_path / "inst.exe", relaunch=True)
    win.confirm_quit()
    assert len(asked) == 2


def test_821_a_failed_restart_asks_again(win, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    asked = []
    monkeypatch.setattr(win, "_settle_all", lambda: asked.append(1) or True)
    monkeypatch.setattr(MainWindow, "_start_detached",
                        staticmethod(lambda *a: False))
    monkeypatch.setattr(QMessageBox, "warning",
                        staticmethod(lambda *a, **k: None))
    assert not win._restart()
    win.confirm_quit()
    assert len(asked) == 2


def test_823_spaces_in_block_vectors():
    import numpy as np

    from evans.sim.block import create, is_expression
    assert create("TransferFcn", "t", num="1 2 3", den="1 4 5 6").n_states == 3
    assert create("Mux", "m", n_inputs=2)                # unaffected
    assert not is_expression("float", "1 2")
    assert is_expression("float", "2 * pi")
    assert np.allclose(create("Gain", "g", gain="1 -2").params["gain"], [1, -2])


# ── 805: the shipped non-minimum-phase preset ───────────────────

def test_805_the_nmp_preset_gives_a_proper_loop(win):
    win._preset_nmp()
    G = win._arch.block_tf("G")
    num, den = G.num[0][0], G.den[0][0]
    assert list(num) == [-1.0, 1.0] and list(den) == [1.0, 2.0, 1.0]
    T = win._arch.compl_sensitivity()
    assert len(T.num[0][0]) <= len(T.den[0][0])


# ── 813, 814: the script runner ─────────────────────────────────

@pytest.fixture
def it(tmp_path, monkeypatch):
    from evans.console import Interpreter, set_figure_sink
    from evans.console.figures import recording_sink
    monkeypatch.chdir(tmp_path)
    previous = set_figure_sink(recording_sink())
    yield Interpreter()
    set_figure_sink(previous)


def run(it, source: str, language: str = "matlab"):
    results = it.run_script(source, language)
    failed = [r for r in results if r.error]
    assert not failed, f"{failed[0].source!r} -> {failed[0].error}"
    return results


def test_813_two_statements_on_a_python_line_run_once(it):
    run(it, "x = []\nx.append(1); x.append(2)\nn = 0\nn += 1; n += 10\n"
            "y = 1; z = [y,\n  y]; y += 1", "python")
    assert it.namespace["x"] == [1, 2]
    assert it.namespace["n"] == 11
    assert it.namespace["z"] == [1, 1] and it.namespace["y"] == 2


def test_813_a_decorator_is_part_of_its_function(it):
    run(it, "def twice(f):\n    return lambda: 2 * f()\n\n"
            "@twice\ndef one():\n    return 1\n\nv = one()", "python")
    assert it.namespace["v"] == 2


@pytest.mark.parametrize("source", [
    "x = single(pi)\nclass(x)",
    "lambda = 2\nclass(lambda)",
    "def = 3",
    "with = 4",
])
def test_814_matlab_names_do_not_make_a_script_python(it, source):
    from evans.console.matlab import looks_like_matlab, plainly_python
    assert looks_like_matlab(source)
    assert not plainly_python(source)
    run(it, source, "auto")


@pytest.mark.parametrize("source", [
    "class A:\n    pass", "def f(x):\n    return x", "from math import pi",
    "with open('a') as f:\n    pass",
])
def test_814_python_is_still_python(source):
    from evans.console.matlab import looks_like_matlab
    assert not looks_like_matlab(source)


# ── 812: the Nyquist count ──────────────────────────────────────

LOOPS = [
    ([1], [1, 0, 0]), ([10, 10], [1, 10, 0, 0]), ([1], [1, 1, 0, 0]),
    ([10, 20, 10], [1, 0, 0, 0]), ([1, 1], [1, 0, 0]),
    ([4, 4], [1, 10, 0, 0]), ([1], [1, 0, 0, 0]), ([-1], [1, 0]),
    ([1], [1, 0]), ([5, 5], [1, -1, 0]), ([1, 1], [1, 0, 4]),
    ([10], [1, 3, 2, 0]), ([100, 200, 100], [1, 20, 0, 0, 0]),
    ([2], [1, -1]), ([0.5], [1, -1]), ([-1, 1], [1, 1]),
    ([-3, 3], [1, 2, 1]), ([1], [1, 5, 10, 10, 5, 1]),
    ([200], [1, 5, 10, 10, 5, 1]), ([1], [1, -3, 2]),
    ([1], [1, 0, 2, 0, 1]), ([1, -1], [1, 1, -2]),
]


@pytest.mark.parametrize("num, den", LOOPS)
def test_812_nyquist_counts_match_the_closed_loop_poles(num, den):
    import control as ctl
    import numpy as np

    from evans.core.freqresp import nyquist
    nd = nyquist(ctl.tf(num, den))
    closed = np.roots(np.polyadd(den, num))
    opened = np.roots(den)
    assert nd.Z == sum(closed.real > 1e-6)
    assert nd.P == sum(opened.real > 1e-6)
    assert nd.encirclements == nd.Z - nd.P
    assert nd.on_axis == sum(abs(closed.real) <= 1e-6)


def test_812_discrete_loops_count_outside_the_unit_circle():
    import control as ctl

    from evans.core.freqresp import nyquist
    nd = nyquist(ctl.tf([2], [1, -0.5], 0.1))
    assert (nd.Z, nd.P) == (1, 0)          # closed-loop pole at z = -1.5


def test_812_the_report_says_marginal():
    import control as ctl

    from evans.core.freqresp import nyquist
    from evans.core.report import _nyquist_verdict
    assert "marginal" in _nyquist_verdict(nyquist(ctl.tf([1], [1, 0, 0])))


# ── 819, 820: sharp peaks, notches and high gain ────────────────

@pytest.mark.parametrize("num, den, pick, want", [
    ([100], [1, 0.02, 100], max, 500.0),
    ([1, 0, 1], [1, 0.001, 1], min, 0.0),
    ([1, 0, 1], [1, 0.1, 1], min, 0.0),
    ([1], [1, 0.02, 1], max, 50.0025),
])
def test_819_bode_finds_resonances_and_notches(it, num, den, pick, want):
    run(it, f"[m,p,w] = bode(tf({num}, {den}));")
    mag = it.namespace["m"].ravel()
    assert pick(mag) == pytest.approx(want, rel=1e-4, abs=1e-9)


def test_819_a_notch_adds_no_turn_and_no_bottomless_plot():
    import control as ctl
    import numpy as np

    from evans.core.freqresp import bode
    data = bode(ctl.tf([1, 0, 1], [1, 0.1, 1]))
    assert abs(data.phase_deg[-1]) < 1
    assert data.mag_dB.min() < -200 and data.plot_dB.min() > -150
    assert np.all(np.diff(data.omega) > 0)


def test_819_a_well_damped_model_keeps_its_grid():
    import control as ctl

    from evans.core.freqresp import bode
    assert len(bode(ctl.tf([10], [1, 1])).omega) == 500


def test_819_an_undamped_pole_is_never_sampled():
    import control as ctl
    import numpy as np

    from evans.core.freqresp import bode
    data = bode(ctl.tf([1], [1, 0, 1]))
    assert np.all(np.isfinite(data.mag_dB)) and data.mag_dB.max() < 200


@pytest.mark.parametrize("num, den", [
    ([1e5], [1, 1, 0]), ([1e4], [1, 1, 0]), ([100], [1, 0.02, 0]),
    ([1000], [1, 1]), ([1e6], [1, 10, 0]), ([500], [1, 2, 0]),
])
def test_820_high_gain_loop_metrics(num, den):
    import control as ctl
    import numpy as np

    from evans.core.freqresp import bode
    L = ctl.tf(num, den)
    bd = bode(L)
    ww = np.logspace(-4, 6, 400000)
    s = 1j * ww
    lw = np.polyval(num, s) / np.polyval(den, s)
    ms, mt = np.abs(1 / (1 + lw)), np.abs(lw / (1 + lw))
    assert bd.Ms == pytest.approx(ms.max(), rel=0.01)
    if mt.max() > 1.05:
        assert bd.Mr == pytest.approx(mt.max(), rel=0.01)
    assert bd.bw_3dB == pytest.approx(
        ww[np.argmax(mt < mt[0] / np.sqrt(2))], rel=0.01)
    assert bd.omega[-1] > bd.wc


# ── 811, 809, 810: step metrics and horizons ────────────────────

@pytest.mark.parametrize("num, den", [
    ([1], [1, -3, 3]), ([1], [1, 0, 1]), ([1], [1, 0]), ([1], [1, -1]),
])
def test_811_no_metrics_without_a_final_value(num, den):
    import control as ctl
    import numpy as np

    from evans.core.timeresp import compute_step_metrics, step_response
    metrics = compute_step_metrics(step_response(ctl.tf(num, den)))
    assert all(np.isnan(v) for v in metrics.as_dict().values())


def test_811_a_shared_factor_s_is_not_an_integrator():
    import control as ctl

    from evans.core.timeresp import compute_step_metrics, step_response
    metrics = compute_step_metrics(step_response(ctl.tf([1, 0], [1, 1, 0])))
    assert metrics.y_inf == pytest.approx(1.0)


@pytest.mark.parametrize("tau", [1e4, 1e5])
def test_809_stepinfo_waits_for_a_slow_system(it, tau):
    import math
    run(it, f"S = stepinfo(tf(1, [{tau} 1]));")
    info = it.namespace["S"]
    assert info["SettlingTime"] == pytest.approx(math.log(50) * tau, rel=0.01)
    assert info["RiseTime"] == pytest.approx(math.log(9) * tau, rel=0.01)


def test_810_metrics_and_step_go_past_1000_seconds(it):
    import control as ctl

    from evans.core.timeresp import compute_step_metrics, step_response
    T = ctl.tf([1e-6], [1, 1.4e-3, 2e-6])
    metrics = compute_step_metrics(step_response(T))
    assert metrics.Mp_pct == pytest.approx(16.4, abs=0.5)
    assert 4000 < metrics.ts_2pct < 7000
    run(it, "[y, t] = step(tf(1, [1e4 1]));")
    assert it.namespace["y"].ravel()[-1] > 0.99


# ── 815, 826: state-feedback design ─────────────────────────────

def error_of(it, source: str) -> str:
    failed = [r for r in it.run_script(source, "matlab") if r.error]
    assert failed, f"{source!r} ran without an error"
    return str(failed[0].error)


@pytest.mark.parametrize("source", [
    "[K,S,e] = lqr([0 1;0 0], [0;1], zeros(2), 1)",
    "[Kf,P] = lqe([0 1;0 0], [0;1], [1 0], 0, 1)",
    "K = lqr([0 1;-1 0], [0;1], zeros(2), 1)",
    "K = lqr(ss([0 1;0 0], [0;1], [1 0], 0), diag([0 1]), 1)",
])
def test_815_an_unweighted_mode_on_the_axis_has_no_solution(it, source):
    assert "stabilising" in error_of(it, source + ";")


def test_815_weighted_or_off_axis_modes_still_solve(it):
    run(it, "K1 = lqr([0 1;0 0], [0;1], diag([1 0]), 1);\n"
            "K2 = lqr([0 1;0 -1], [0;1], diag([1e6 1e-6]), 1);\n"
            "K3 = lqr([1 0;0 -2], [1;1], zeros(2), 1);\n"
            "K4 = lqr([0 1;0 0], [0;1], diag([1e-9 0]), 1);\n"
            "L = lqe([0 1;0 0], [0;1], [1 0], 1, 1);")


@pytest.mark.parametrize("source", [
    "K = place(A,B,[-5;-6])", "K = place(A,B,eig(A)-3)",
    "K = acker(A,B,[-5;-6])", "e = estim(ss(A,B,[1 0],0),[-5;-6])",
    "K = place(A',[1 0]',[-5;-6])'",
])
def test_826_a_column_of_poles(it, source):
    run(it, "A = [0 1;-2 -3]; B = [0;1];\n" + source + ";")


# ── 816, 817, 818, 825 ──────────────────────────────────────────

def test_816_hsvd_takes_a_transfer_function(it):
    import numpy as np
    run(it, "a = hsvd(tf(1,[1 -1]));\nb = hsvd(tf(1,[1 1]));\n"
            "c = hsvd(tf(1,[1 0 -1]));")
    assert np.all(np.isinf(np.ravel(it.namespace["a"])))
    assert np.ravel(it.namespace["b"]) == pytest.approx([0.5])
    c = np.ravel(it.namespace["c"])
    assert np.isinf(c[0]) and c[1] == pytest.approx(0.25)


def test_816_balred_of_a_non_minimal_model(it):
    import control as ctl
    run(it, "r = balred(ss(tf([1 2],[1 3 2])), 1);\n"
            "s = balred(tf(1,[1 3 2]), 1);")
    assert it.namespace["r"].nstates == 1
    assert ctl.dcgain(it.namespace["r"]) == pytest.approx(1.0)
    assert isinstance(it.namespace["s"], ctl.TransferFunction)


@pytest.mark.parametrize("source, name, want", [
    ("d = []; d(3) = 'a';", "d", "\0\0a"),
    ("q.name = []; q.name(1:2) = 'ab'; d = q.name;", "d", "ab"),
    ("d = zeros(0,0); d(1,2) = 'z';", "d", "\0z"),
])
def test_817_char_into_an_empty_array(it, source, name, want):
    run(it, source + f"\nc = class({name});")
    assert it.namespace["c"] == "char" and it.namespace[name] == want


def test_817_a_number_array_stays_double(it):
    run(it, "x = [1 2]; x(3) = 'a'; c = class(x);")
    assert it.namespace["c"] == "double"


@pytest.mark.parametrize("inputs, want", [
    ("'/'", 1 / 24), ("'*'", 24.0), ("1", 24.0), ("'1'", 24.0),
])
def test_818_product_with_one_input(it, inputs, want):
    import numpy as np
    run(it, "new_system('m');\n"
            "add_block('Constant','m/c','Value','[2 3 4]');\n"
            f"add_block('Product','m/p','Inputs',{inputs});\n"
            "add_block('To Workspace','m/w','VariableName','y');\n"
            "add_line('m','c/1','p/1'); add_line('m','p/1','w/1');\n"
            "out = sim('m', 1); y = out.y.Data;")
    assert np.ravel(it.namespace["y"])[-1] == pytest.approx(want)


def test_825_db(it):
    import numpy as np
    run(it, "a = db(-10); b = db(1i); c = db(100, 'power');\n"
            "d = db(1, 2); e = db([10 -100], 'voltage'); f = mag2db(10);")
    ns = it.namespace
    assert (ns["a"], ns["b"], ns["c"]) == pytest.approx((20, 0, 20))
    assert ns["d"] == pytest.approx(-3.0103, abs=1e-4)
    assert np.ravel(ns["e"]) == pytest.approx([20, 40])
    assert ns["f"] == pytest.approx(20)
    assert "negative" in error_of(it, "db(-1, 'power')")


# ── 800: linearize round a subsystem ────────────────────────────

SUBSYSTEM = (
    "new_system('m');\n"
    "add_block('In1','m/u'); add_block('Subsystem','m/s');\n"
    "add_block('Out1','m/y');\n"
    "add_block('In1','m/s/a'); add_block('Gain','m/s/g','Gain','3');\n"
    "add_block('Out1','m/s/b');\n"
    "add_line('m/s','a/1','g/1'); add_line('m/s','g/1','b/1');\n"
    "add_line('m','u/1','s/1'); add_line('m','s/1','y/1');\n")


@pytest.mark.parametrize("ports", [
    "'m/u', 'm/y'", "'m/u', 'm/s'", "'m/s', 'm/y'", "'m/s', 'm/s'",
])
def test_800_linearize_through_a_subsystem(it, ports):
    import control as ctl
    run(it, SUBSYSTEM + f"sys = linearize('m', {ports});")
    assert ctl.dcgain(it.namespace["sys"]) == pytest.approx(3.0)


@pytest.mark.parametrize("gain", [1, 0.5, 20])
def test_812_a_state_space_model_counts_the_same(gain):
    import control as ctl

    from evans.core.freqresp import nyquist
    L = ctl.tf([gain], [1, 3, 3, 1])
    a, b = nyquist(L), nyquist(ctl.ss(L))
    assert (a.encirclements, a.P, a.Z) == (b.encirclements, b.P, b.Z)
