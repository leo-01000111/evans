"""Values typed in the block panels are the ones used: Return, and Run."""

from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from evans.sim.model import SimModel


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def tab(app, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    from evans.ui import persist
    from evans.ui.sim.sim_tab import SimTab
    store = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    monkeypatch.setattr(persist, "settings", lambda: store)
    made = SimTab()
    model = SimModel("m")
    model.add("Step", "r", step_time=0.0)
    model.add("TransferFcn", "G", x=200, num="1", den="1, 1")
    model.add("Gain", "K", x=400, gain=1 / 3)
    model.connect("r", "G")
    model.connect("G", "K")
    made._canvas.set_model(model)
    yield made
    made.mark_saved()
    made.close()
    made.deleteLater()


def _select(tab, name):
    canvas = tab._canvas
    canvas._scene.clearSelection()
    canvas._blocks[name].setSelected(True)
    assert tab._inspector.block_id == name
    return tab._inspector._form._editors


def _retype(edit, text):
    edit.selectAll()
    QTest.keyClicks(edit, text)


def _compiled_by_run(tab, monkeypatch):
    """What Run hands to the solver, without starting it."""
    from evans.sim.solver import SimulationError
    from evans.ui.sim import sim_tab
    held = []

    class Worker(sim_tab._Worker):
        def __init__(self, compiled, _options):
            held.append(compiled)
            raise SimulationError("stop here")
    monkeypatch.setattr(sim_tab, "_Worker", Worker)
    tab.run_simulation()
    return held


def test_return_applies_a_block_parameter(tab):
    edit = _select(tab, "G")["den"]
    _retype(edit, "1, 6, 5")
    assert tab._canvas.model.block("G").n_states == 1
    QTest.keyClick(edit, Qt.Key_Return)
    assert tab._canvas.model.block("G").n_states == 2
    tab._canvas.undo_stack.undo()
    assert tab._canvas.model.block("G").n_states == 1


def test_run_uses_the_value_on_the_panel(tab, monkeypatch):
    _retype(_select(tab, "G")["den"], "1, 6, 5")
    compiled, = _compiled_by_run(tab, monkeypatch)
    assert compiled.n_states == 2
    assert tab._canvas.undo_stack.count() == 1          # one undoable edit


def test_linearise_uses_the_value_on_the_panel(tab):
    _retype(_select(tab, "G")["den"], "1, 4")
    got = []
    tab.linearised.connect(lambda tf, _s: got.append(tf))
    tab.linearise()
    # 1/(s + 4), then the gain of 1/3
    assert float(got[0].dcgain().real) == pytest.approx(1 / 12, rel=1e-6)


def test_a_refused_value_stops_the_run(tab, monkeypatch):
    _retype(_select(tab, "G")["den"], "0")
    assert _compiled_by_run(tab, monkeypatch) == []
    assert tab._inspector._form._error.text()
    assert tab._canvas.model.block("G").n_states == 1


def test_a_run_with_nothing_typed_changes_nothing(tab, monkeypatch):
    """1/3 is shown to twelve digits; running must not store those."""
    _select(tab, "K")
    assert len(_compiled_by_run(tab, monkeypatch)) == 1
    assert tab._canvas.undo_stack.count() == 0
    assert tab._canvas.model.block("K").params["gain"] == 1 / 3


def test_save_writes_the_value_on_the_panel(tab, tmp_path):
    path = tmp_path / "m.evx"
    tab._write_model(path)
    _retype(_select(tab, "G")["den"], "1, 6, 5")
    tab.save_model()
    assert SimModel.load(path).block("G").n_states == 2
    assert not tab.is_unsaved()


def test_save_as_writes_the_value_on_the_panel(tab, tmp_path, monkeypatch):
    from evans.ui.sim import sim_tab
    path = tmp_path / "other.evx"
    monkeypatch.setattr(sim_tab.QFileDialog, "getSaveFileName",
                        lambda *_a, **_k: (str(path), ""))
    _retype(_select(tab, "G")["den"], "1, 6, 5")
    tab.save_model_as()
    assert SimModel.load(path).block("G").n_states == 2


def test_a_refused_value_stops_the_save(tab, tmp_path):
    path = tmp_path / "m.evx"
    tab._write_model(path)
    before = path.read_bytes()
    _retype(_select(tab, "G")["den"], "0")
    tab.save_model()
    assert path.read_bytes() == before
    assert tab._error_banner.has_error


def _click(tab, name):
    canvas = tab._canvas
    canvas.fit_all()
    at = canvas.mapFromScene(canvas._blocks[name].sceneBoundingRect().center())
    QTest.mouseClick(canvas.viewport(), Qt.LeftButton, Qt.NoModifier, at)


def test_clicking_another_block_applies_the_value(tab, app):
    tab.resize(1200, 700)
    tab.show()
    app.processEvents()
    _retype(_select(tab, "G")["den"], "1, 6, 5")
    _click(tab, "K")
    assert tab._inspector.block_id == "K"
    assert tab._canvas.model.block("G").n_states == 2
    tab._canvas.undo_stack.undo()
    assert tab._canvas.model.block("G").n_states == 1


def test_clicking_another_block_says_a_value_was_refused(tab, app):
    tab.resize(1200, 700)
    tab.show()
    app.processEvents()
    _retype(_select(tab, "G")["den"], "0")
    _click(tab, "K")
    assert tab._inspector.block_id == "K"
    assert tab._canvas.model.block("G").n_states == 1
    assert tab._status.text().startswith("Not applied. G: ")


# ── Analyse ▸ Edit loop ─────────────────────────────────────────

@pytest.fixture
def editor(app):
    import control as ctl

    from evans.ui.block_editor import BlockEditor
    made = BlockEditor()
    made.load_block("G", ctl.tf([1], [1, 1]))
    made.show()
    made.got = []
    made.tf_changed.connect(lambda _b, tf: made.got.append(tf))
    yield made
    made.close()
    made.deleteLater()


def test_return_applies_the_loop_block(editor):
    _retype(editor._den_edit, "1, 6, 5")
    QTest.keyClick(editor._den_edit, Qt.Key_Return)
    tf, = editor.got
    assert np.asarray(tf.den[0][0]).tolist() == [1, 6, 5]


def test_return_applies_an_expression_and_a_preset(editor):
    editor._mode_combo.setCurrentIndex(1)
    _retype(editor._expr_edit, "2/(s+3)")
    QTest.keyClick(editor._expr_edit, Qt.Key_Return)
    editor._mode_combo.setCurrentIndex(3)
    _retype(editor._fo_K.lineEdit(), "4")
    QTest.keyClick(editor._fo_K, Qt.Key_Return)
    first, second = editor.got
    assert float(first.dcgain().real) == pytest.approx(2 / 3)
    assert float(second.dcgain().real) == pytest.approx(4)


def test_return_says_what_is_wrong(editor):
    _retype(editor._den_edit, "1, x")
    QTest.keyClick(editor._den_edit, Qt.Key_Return)
    assert editor.got == []
    assert "Parse error" in editor._info_label.text()
