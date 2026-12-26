"""
The first hour with Evans, in the window: a Bode plot one can read, an
unstable loop that says so, the Design controls in reach, figures to export.
"""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6", reason="Qt not available")

import control as ctl
from PySide6.QtWidgets import QApplication, QFileDialog, QPushButton

from evans.core.architecture import CourseArchitecture
from evans.ui.mainwindow import MainWindow
from evans.ui.panes import DEFAULT_LAYOUT

STABLE = ctl.tf([10], [1, 6, 5, 0])
UNSTABLE = ctl.tf([200], [1, 6, 5, 0])


@pytest.fixture
def win(styled_app):
    window = MainWindow(CourseArchitecture())
    window.resize(1280, 720)
    window.show()
    window.set_pane_layout(4)
    window.begin_with(STABLE)
    _settle()
    yield window
    window.hide()
    window.deleteLater()


def _settle(rounds: int = 15) -> None:
    for _ in range(rounds):
        QApplication.processEvents()


def _pane(win, kind: str):
    return next(p for p in win._grid.panes if p.key == kind)


def _plots(pane):
    import pyqtgraph as pg
    shown = [p for p in pane.content.findChildren(pg.PlotWidget)
             if p.isVisible()]
    return sorted(shown, key=lambda p: p.y())


@pytest.mark.parametrize("count, least", [(2, 200), (4, 80)])
def test_bode_is_tall_enough_to_read_at_1280x720(win, count, least):
    win.set_pane_layout(count)
    win._grid.panes[1].set_kind("bode")
    _settle()
    plots = _plots(win._grid.panes[1])
    assert len(plots) == 2
    heights = [p.getPlotItem().vb.height() for p in plots]
    assert min(heights) >= least, heights
    assert abs(heights[0] - heights[1]) <= 12, heights


def test_bode_has_one_frequency_axis(win):
    win._grid.panes[1].set_kind("bode")
    _settle()
    upper, lower = (p.getPlotItem() for p in _plots(win._grid.panes[1]))
    assert not upper.getAxis("bottom").style["showValues"]
    assert lower.getAxis("bottom").style["showValues"]
    assert upper.vb.linkedView(0) is lower.vb


@pytest.mark.parametrize("height, count", [(720, 2), (816, 2), (1000, 4)])
def test_a_first_launch_opens_what_the_height_can_show(win, monkeypatch,
                                                       height, count):
    monkeypatch.setattr(win, "height", lambda: height)
    monkeypatch.setattr(win, "screen", lambda: None)
    assert win.first_pane_layout() == count


def test_a_saved_layout_is_not_changed_by_a_low_window(win):
    from evans.ui.persist import open_settings
    win.set_pane_layout(4)
    win.save_layout()
    other = MainWindow(CourseArchitecture())
    other.resize(1280, 720)
    try:
        assert other.restore_layout()
        assert len(other._grid.panes) == 4
    finally:
        other.deleteLater()
        open_settings(MainWindow.SETTINGS_ORG,
                      MainWindow.SETTINGS_APP).clear()


def test_an_unstable_loop_says_so_next_to_the_loop(win):
    alarm = win._context._alarm
    assert not alarm.isVisible()
    win.begin_with(UNSTABLE)
    _settle()
    assert alarm.isVisible() and "unstable" in alarm.text().lower()


def test_the_locus_legend_does_not_grow_when_the_loop_is_unstable(win):
    def rows():
        _settle()
        return len(_plots(_pane(win, "rlocus"))[0].getPlotItem().legend.items)
    win._grid.set_layout_size(4, DEFAULT_LAYOUT, (None,) * 4)
    before = rows()
    win.begin_with(UNSTABLE)
    assert rows() == before == 3


def test_unstable_metrics_are_one_line(win):
    win._grid.set_layout_size(4, DEFAULT_LAYOUT, (None,) * 4)
    win.begin_with(UNSTABLE)
    _settle()
    text = _pane(win, "metrics").content._body.text()
    assert "unstable" in text and "\n" not in text


def test_the_editor_names_the_block_and_the_loop(win):
    win._on_block_selected("G")
    text = win._editor._info_label.text()
    assert "This block: " in text and "marginally stable" in text
    assert "Closed loop: " in text
    assert "unstable" not in text.lower()


def test_edit_loop_takes_a_product_of_factors(win):
    from evans.ui.block_editor import BlockEditor
    editor = win._editor
    assert isinstance(editor, BlockEditor)
    win._on_block_selected("G")
    editor._den_edit.setText("s(s+2)(s+5)")
    editor._num_edit.setText("10")
    editor._apply()
    _settle()
    assert list(win._arch.block_tf("G").den[0][0]) == [1, 7, 10, 0]


def test_start_takes_a_product_of_factors(win):
    start = win._start
    start.numerator.setText("10")
    start.denominator.setText("s(s+1)(s+5)")
    start.analyse()
    _settle()
    assert list(win._arch.block_tf("G").den[0][0]) == [1, 6, 5, 0]


@pytest.mark.parametrize("mode", ["gain", "compensator", "pid"])
def test_design_controls_come_before_the_plot(win, mode):
    import pyqtgraph as pg
    design = win.show_design(mode)
    _settle(30)
    page = design._stack.currentWidget()
    plot = next(p for p in page.findChildren(pg.PlotWidget) if p.isVisible())
    top = plot.mapTo(page, plot.rect().topLeft()).y()
    readout = page._readout
    bottom = readout.mapTo(page, readout.rect().bottomLeft()).y()
    assert bottom < top
    assert plot.height() <= 420


def test_gain_controls_are_all_in_view_at_1280x720(win):
    page = win.show_design("gain")._stack.currentWidget()
    _settle(30)
    buttons = [b for b in page.findChildren(QPushButton) if b.text() == "Set"]
    assert len(buttons) == 3
    assert len({b.mapTo(page, b.rect().topLeft()).x() for b in buttons}) == 1
    for button in buttons:
        assert not button.visibleRegion().isEmpty()
        assert button.accessibleName().startswith("Set K for")


def test_the_panels_locus_is_red_only_when_unstable(win):
    from evans.ui import theme
    danger = theme.plot_colour("danger")

    def reds():
        page = win.show_design("gain")._stack.currentWidget()
        _settle(30)
        return sum(p.pen().color().name() == danger.lower()
                   for p in page._pole_markers.points())
    assert reds() == 0
    win.begin_with(UNSTABLE)
    assert reds() == 2


def test_the_active_pane_is_saved_as_a_figure(win, tmp_path, monkeypatch):
    target = tmp_path / "bode.svg"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(target), ""))
    pane = win._grid.panes[1]
    pane.set_kind("bode")
    win._grid.set_active_index(win._grid.panes.index(pane))
    win._act_export_figure.trigger()
    assert "<svg" in target.read_text(encoding="utf-8")
    assert "bode.svg" in win._status.currentMessage()


def test_a_pane_that_is_no_plot_is_saved_as_a_picture(win, tmp_path,
                                                      monkeypatch):
    target = tmp_path / "metrics.png"
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(target), ""))
    pane = win._grid.panes[3]
    pane.set_kind("metrics")
    win._grid.set_active_index(win._grid.panes.index(pane))
    win._act_export_figure.trigger()
    assert target.stat().st_size > 0


def test_a_pane_copies_its_figure(win):
    pane = win._grid.panes[1]
    pane.set_kind("bode")
    pane._fill_plot_menu()
    copy = next(a for a in pane._plot_menu.actions()
                if a.text() == "Copy figure")
    copy.trigger()
    image = QApplication.clipboard().image()
    assert image.width() > 800
    assert image.pixelColor(0, 0).name() == "#ffffff"


def test_the_figure_is_zoomed_as_the_pane_is(win):
    pane = win._grid.panes[1]
    pane.set_kind("nyquist")
    _settle()
    plot = _plots(pane)[0].getPlotItem()
    plot.setRange(xRange=(-2, 1), yRange=(-1, 1), padding=0)
    spec = pane.content.figure_spec()
    assert spec.extra["xlim"][0] == pytest.approx(plot.viewRange()[0][0])
    assert -6 < spec.extra["xlim"][0] and spec.extra["xlim"][1] < 5
