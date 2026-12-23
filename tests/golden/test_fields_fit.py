"""Fields, headers and labels have the room their text needs (look by eye, 0.38.3)."""

import control as ctl
import pytest
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from evans.core.architecture import CourseArchitecture


@pytest.fixture
def shown(styled_app):
    """Show a widget off screen, and drop it after the test."""
    made = []

    def show(widget, width=None, height=None):
        made.append(widget)
        if width:
            widget.resize(width, height)
        widget.show()
        for _ in range(4):
            QApplication.processEvents()
        return widget

    yield show
    for widget in made:
        widget.hide()          # close() takes a plot apart
        widget.deleteLater()
    QApplication.processEvents()


def _arch():
    return CourseArchitecture(G=ctl.tf([4], [1, 2, 4]))


def test_an_inputdlg_line_is_shown_whole(shown):
    from evans.ui.console.dialog_host import _Form
    form = shown(_Form(["Gain K"], "", [1], ["1"]))
    box = form.fields[0]
    need = (box.fontMetrics().lineSpacing()
            + 2 * int(box.document().documentMargin()))
    assert box.viewport().height() >= need


def test_the_cedric_panel_fits_the_side_panel(shown):
    from evans.ui.assistant.panel import AssistantPanel
    from evans.ui.side_panel import SidePanel
    panel = shown(AssistantPanel(key_reader=lambda: None))
    panel._stack.setCurrentIndex(panel._stack.count() - 1)
    assert panel._model_box.minimumSizeHint().width() > 80   # it does give way
    assert panel.minimumSizeHint().width() <= SidePanel.DEFAULT_WIDTH


def test_headers_and_buttons_keep_greek_letters(shown):
    from evans.ui.tabs.modern.widgets import make_table
    from evans.ui.tabs.stability_tab import StabilityTab
    from evans.ui.tabs.system_tab import SystemTab
    system = shown(SystemTab(_arch()))
    stability = shown(StabilityTab(_arch()))
    table = shown(make_table(["λ", "ωn", "ζ"]))
    for header in (system._poles_table.horizontalHeader(),
                   stability._routh_table.verticalHeader(),
                   table.horizontalHeader()):
        # What is painted is the viewport's font, not the header's.
        assert header.viewport().font().capitalization() == QFont.MixedCase
    greek, plain = shown(QPushButton("K for ζ")), shown(QPushButton("Reset"))
    assert greek.font().capitalization() == QFont.MixedCase
    assert plain.font().capitalization() == QFont.AllUppercase


def test_a_dialog_is_never_too_short_for_its_wrapped_text(shown):
    from PySide6.QtWidgets import QDialog, QVBoxLayout

    from evans.ui.design import keep_room
    dialog = QDialog()
    text = QLabel("a fairly long sentence that wraps " * 12)
    text.setWordWrap(True)
    QVBoxLayout(dialog).addWidget(text)
    keep_room(dialog)
    shown(dialog, 260, 60)
    assert text.height() >= text.heightForWidth(text.width())
    tall = dialog.minimumHeight()
    dialog.resize(700, 700)
    QApplication.processEvents()
    assert dialog.minimumHeight() < tall


def test_modern_tables_cut_no_header_and_no_value(shown):
    from evans.ui.tabs.modern.widgets import fill_table, make_table
    table = make_table(["λ", "input coupling", "output coupling"])
    shown(table, 200, 120)
    fill_table(table, [["0.8913 + 0.1559j", "0.6455", "1.789"]])
    head = table.horizontalHeader()
    for c in range(3):
        assert table.columnWidth(c) >= max(head.sectionSizeHint(c),
                                           table.sizeHintForColumn(c))


def test_modern_explanations_wrap(shown):
    from evans.ui.tabs.modern.modern_tab import ModernTab
    tab = shown(ModernTab(_arch()), 900, 700)
    cut = [label.text() for label in tab.findChildren(QLabel)
           if len(label.text()) > 60 and not label.wordWrap()]
    assert cut == []


def test_a_pane_picker_shows_its_whole_text_at_its_own_width(shown):
    from PySide6.QtGui import QIcon, QPixmap

    from evans.ui.panes import _FitCombo
    combo = _FitCombo()
    combo.setMinimumContentsLength(7)
    pixmap = QPixmap(16, 16)
    pixmap.fill()
    for text in ("Step response", "Modern control", "T — closed loop r→y"):
        combo.addItem(QIcon(pixmap), text)
    shown(combo)
    for i in range(combo.count()):
        combo.setCurrentIndex(i)
        combo.resize(combo.sizeHint())
        assert combo.shown_text() == combo.currentText()


def test_a_peak_label_stays_inside_the_plot(shown):
    from evans.ui.plots import add_text_annotation, make_plot
    plot = shown(make_plot("t", "x", "y"), 500, 300)
    item = plot.getPlotItem()
    item.setYRange(0, 1, padding=0)
    label = add_text_annotation(item, 0.5, 1.0, "tp=1.19s\nMp=30.5%")
    QApplication.processEvents()
    plot.grab()
    frame = item.getViewBox().sceneBoundingRect()
    assert label.textItem.sceneBoundingRect().top() >= frame.top()


def test_the_step_plot_leaves_room_above_its_peak(shown):
    from evans.ui.tabs.time_tab import TimeTab
    tab = shown(TimeTab(_arch()), 1100, 800)
    tab.refresh()
    QApplication.processEvents()
    top = tab._plot.getPlotItem().viewRange()[1][1]
    assert top > 0.65 * 1.12


def test_edit_block_waits_for_a_block_and_follows_the_loop(shown):
    from evans.ui.block_editor import BlockEditor
    editor = shown(BlockEditor())
    assert not editor._apply_btn.isEnabled()
    assert "Click a block" in editor._info_label.text()
    arch = _arch()
    editor.load_block("G", arch.block_tf("G"), "G(s)")
    assert editor._apply_btn.isEnabled()
    arch.set_block("G", ctl.tf([7], [1, 3]))
    editor.sync(arch)
    assert list(editor._current_tf.num[0][0]) == [7]


def test_properties_fields_stay_together(shown):
    from evans.sim.block import create
    from evans.ui.sim.inspector import BlockInspector
    panel = shown(BlockInspector(), 360, 900)
    panel.show_block(create("TransferFcn", "G"))
    for _ in range(4):
        QApplication.processEvents()
    form = panel._scroll.widget()
    assert panel._scroll.height() <= form.sizeHint().height() + 60
