"""Bugs found in the R9 hand check (2026-11-29), one test group each."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QStyle, QStyleOptionComboBox  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_log_frequency_axis_label_has_no_si_prefix(app):
    import numpy as np

    from evans.ui.plots import make_freq_plot, plot_freq
    pw = make_freq_plot("Bode", "dB")
    plot = pw.getPlotItem()
    plot_freq(plot, np.logspace(-1, 3, 50), np.zeros(50))
    pw.grab()
    axis = plot.getAxis("bottom")
    assert "(x" not in axis.labelString()


def test_linear_axes_have_no_auto_prefix(app):
    from evans.ui.plots import make_plot
    pw = make_plot("t", "Time (s)", "Amplitude")
    plot = pw.getPlotItem()
    plot.plot([0, 2000], [0, 5000])
    pw.grab()
    for name in ("left", "bottom"):
        assert not plot.getAxis(name).autoSIPrefix


def test_help_is_the_command_and_help_fm_still_works():
    from evans.console import Interpreter
    it = Interpreter()
    first = it.command("help").output
    assert "Build" in first
    assert it.command("help_fm").output == first
    assert "step" in it.command("help step").output


def test_no_leftover_name_in_the_console_texts(app):
    from evans.ui.console.console_widget import ConsoleWidget
    widget = ConsoleWidget()
    assert "help_fm" not in widget._input.placeholderText()
    assert "help_fm" not in widget.toPlainText() if hasattr(
        widget, "toPlainText") else True


def test_a_narrow_pane_combo_elides_with_an_ellipsis(app):
    from evans.ui.panes import Source, _FitCombo
    combo = _FitCombo()
    combo.setMinimumContentsLength(7)
    combo.addItem(Source.CLOSED_LOOP.value)
    combo.setFixedWidth(90)
    combo.show()
    app.processEvents()
    shown = combo.shown_text()
    assert shown.endswith("…") and shown != Source.CLOSED_LOOP.value
    assert combo.toolTip() == Source.CLOSED_LOOP.value or combo.toolTip() == ""
    combo.setFixedWidth(400)
    app.processEvents()
    assert combo.shown_text() == Source.CLOSED_LOOP.value
    combo.close()


def test_satellite_preset_is_gone_double_integrator_stays(app):
    from evans.ui.mainwindow import MainWindow
    from evans.ui.start_page import PRESET_CHIPS
    labels = [label for label, _m in MainWindow._PRESETS]
    assert not [x for x in labels if "atellite" in x]
    assert any(x.startswith("Double integrator") for x in labels)
    assert set(PRESET_CHIPS) == {m for _l, m in MainWindow._PRESETS}
    assert not hasattr(MainWindow, "_preset_satellite")


def test_search_drops_scattered_letter_matches():
    from evans.ui.search import Entry, rank
    entries = [
        Entry("a", "Step response", "Analyse"),
        Entry("b", "Plant preset: Unstable plant 1/(s-1)", "Analyse"),
        Entry("c", "Plant preset: 2nd order overdamped", "Analyse"),
        Entry("d", "Open: C34.fmdl", "Recent",
              keywords=("C:\\Users\\x\\Scratch\\temp\\evaluation",)),
    ]
    assert [e.id for e in rank(entries, "step", None)] == ["a"]
    # typo tolerance stays for a real match
    assert [e.id for e in rank(entries, "stpe", None)] == ["a"]
    assert [e.id for e in rank(entries, "stp", None)] == ["a"]


# ── 2. the console's figure strip ─────────────────────────────

def _window(app):
    from evans.core.architecture import CourseArchitecture
    from evans.ui.mainwindow import MainWindow
    window = MainWindow(CourseArchitecture())
    window.resize(1600, 1000)
    window.show()
    for _ in range(10):
        app.processEvents()
    return window


def _close(window):
    window._ask_save_loop = lambda: "discard"
    window.close()


def test_first_figure_gets_a_readable_share(app):
    window = _window(app)
    try:
        # Squash the strip as a saved layout can.
        window._console_split.setSizes([900, 30])
        window._console.execute("G = tf(4,[1 2 4]); step(G)")
        for _ in range(20):
            app.processEvents()
        assert window._figures.height() >= 200
    finally:
        _close(window)


def test_a_dragged_figure_share_is_left_alone(app):
    window = _window(app)
    try:
        window._on_figure_split_moved(0, 1)
        window._console_split.setSizes([900, 30])
        window._reveal_figures()
        assert window._console_split.sizes()[1] < 100
    finally:
        _close(window)


def test_pane_header_combos_elide_with_their_icons(app):
    """The real pane (icons in both combos, stylesheet on) at 2x2 width."""
    from evans.core.architecture import CourseArchitecture
    from evans.ui import theme_qt
    from evans.ui.panes import AnalysisPane
    theme_qt.apply(app)
    pane = AnalysisPane(CourseArchitecture(), key="step")
    pane.setFixedWidth(420)
    pane.show()
    app.processEvents()
    for combo in (pane._picker, pane._source):
        shown = combo.shown_text()
        option = QStyleOptionComboBox()
        combo.initStyleOption(option)
        room = combo.style().subControlRect(
            QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxEditField,
            combo).width() - option.iconSize.width() - 4
        assert combo.fontMetrics().horizontalAdvance(shown) <= room
        assert shown.endswith("…") or shown == combo.currentText()
        assert combo.toolTip() == combo.currentText()
    pane.close()


def test_bode_marker_labels_in_a_pane_do_not_overlap(app):
    """G = 4/(s^2+2s+4), K = 1: peak, wc and BW all sit near the top."""
    import control as ctl
    import pyqtgraph as pg

    from evans.core.architecture import CourseArchitecture
    from evans.ui.panes import AnalysisPane, Source
    arch = CourseArchitecture()
    arch.set_block("G", ctl.tf([4], [1, 2, 4]))
    arch.set_block("K1", ctl.tf([1], [1]))
    pane = AnalysisPane(arch, "bode", source=Source.OPEN_LOOP)
    pane.resize(820, 430)
    pane.show()
    for _ in range(10):
        app.processEvents()
    checked = 0
    for widget in pane.content.findChildren(pg.PlotWidget):
        vb = widget.getPlotItem().getViewBox()
        px, py = vb.viewPixelSize()
        boxes = []
        for item in vb.allChildren():
            if isinstance(item, pg.TextItem) and item.toPlainText().strip():
                r = item.boundingRect()
                x, y = item.pos().x(), item.pos().y()
                boxes.append((x, y, x + r.width() * px, y + r.height() * py))
        for i, a in enumerate(boxes):
            for b in boxes[i + 1:]:
                assert not (a[0] < b[2] and b[0] < a[2]
                            and a[1] < b[3] and b[1] < a[3]), (a, b)
        checked += len(boxes)
    assert checked >= 4          # peak, wc, BW and PM
    pane.close()
