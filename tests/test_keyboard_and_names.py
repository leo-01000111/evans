"""The diagram without a mouse, and the names a screen reader reads out."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from evans.sim.model import SimModel
from evans.ui.sim.canvas import SimCanvas


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def canvas(app):
    model = SimModel("m")
    model.add("Step", "a", x=0, y=0)
    model.add("Gain", "b", x=120, y=0)
    model.add("Scope", "c", x=240, y=0)
    view = SimCanvas(model)
    view.show()
    yield view
    view.close()


def chosen(canvas):
    item = canvas._chosen()
    return item.block_id if item else None


def test_tab_walks_the_blocks_and_then_leaves(canvas):
    seen = []
    for _ in range(3):
        assert canvas.focusNextPrevChild(True)
        seen.append(chosen(canvas))
    assert seen == ["a", "b", "c"]
    assert canvas.accessibleDescription() == "Selected: c"
    canvas.focusNextPrevChild(False)
    assert chosen(canvas) == "b"
    canvas.focusNextPrevChild(True)
    canvas.focusNextPrevChild(True)                 # past the last one
    assert chosen(canvas) is None


def test_arrows_move_what_is_selected_and_undo_takes_it_back(canvas):
    canvas.focusNextPrevChild(True)
    QTest.keyClick(canvas, Qt.Key_Right)
    QTest.keyClick(canvas, Qt.Key_Down)
    place = canvas.model.placement("a")
    assert (place.x, place.y) == (10, 10)
    assert chosen(canvas) == "a"                    # still selected
    canvas.undo_stack.undo()
    place = canvas.model.placement("a")
    assert (place.x, place.y) == (0, 0)

    canvas.select_all()
    QTest.keyClick(canvas, Qt.Key_Up)
    assert [canvas.model.placement(b).y for b in "abc"] == [-10] * 3


def test_enter_opens_the_selected_block(canvas):
    opened = []
    canvas.scope_requested.connect(opened.append)
    canvas.focusNextPrevChild(False)                # the last one, the scope
    QTest.keyClick(canvas, Qt.Key_Return)
    assert opened == [canvas.block_path("c")]


def test_plots_say_what_they_show(app):
    from evans.ui.plots import make_freq_plot, make_plot, set_title

    plain = make_plot("", "Time (s)", "y(t)")
    assert plain.accessibleName() == "Plot: y(t) against Time (s)"
    set_title(plain.getPlotItem(), "Step <b>response</b>")
    assert plain.accessibleName() == "Plot: Step response"
    assert not make_freq_plot("", "w", "dB").focusPolicy() & Qt.TabFocus


def test_the_console_and_the_block_list_have_names(app):
    from evans.ui.console.console_widget import ConsoleWidget
    from evans.ui.sim.palette import BlockPalette

    console, palette = ConsoleWidget(), BlockPalette()
    assert console._transcript.accessibleName() == "Console output"
    assert console._input.accessibleName() == "Command line"
    assert palette._tree.accessibleName() == "Block library"
