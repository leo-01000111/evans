"""The grid is drawn under curves, markers and legends, on every plot."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from evans.console.figures import FigureSpec
from evans.ui import theme
from evans.ui.console.figure_view import FigureView
from evans.ui.plots import make_freq_plot, make_plot


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _shown(app, widget: QWidget) -> None:
    widget.resize(500, 360)
    widget.show()
    for _ in range(10):
        app.processEvents()


def _colours_along(widget, plot, y: float, xs) -> set[str]:
    """The colours drawn at data height ``y`` for each view x in ``xs``."""
    image = widget.grab().toImage()
    ratio = image.width() / widget.width()
    out = set()
    for x in xs:
        at = widget.mapFromScene(plot.vb.mapViewToScene(QPointF(x, y)))
        out.add(QColor(image.pixel(int(at.x() * ratio),
                                   int(at.y() * ratio))).name())
    return out


@pytest.mark.parametrize("make", [make_plot, make_freq_plot])
def test_a_thick_line_has_no_notches(app, make):
    widget = make("t")
    plot = widget.getPlotItem()
    plot.plot([1.0, 100.0], [0.0, 0.0], pen={"color": "#00aa00", "width": 9})
    _shown(app, widget)
    (lo, hi), _y = plot.vb.viewRange()
    xs = np.linspace(lo + 0.1 * (hi - lo), hi - 0.1 * (hi - lo), 400)
    assert _colours_along(widget, plot, 0.0, xs) == {"#00aa00"}
    # and the grid is still there beside it
    assert len(_colours_along(widget, plot, 0.23, xs)) > 1
    widget.close()


def test_dragging_and_the_wheel_still_move_the_view(app):
    widget = make_plot("t", "x", "y")
    plot = widget.getPlotItem()
    plot.plot([0.0, 1.0], [0.0, 1.0])
    _shown(app, widget)
    before = plot.vb.viewRange()
    port, start = widget.viewport(), QPoint(250, 150)
    QTest.mousePress(port, Qt.LeftButton, pos=start)
    for step in range(1, 6):
        QTest.mouseMove(port, start + QPoint(12 * step, 0), 20)
    QTest.mouseRelease(port, Qt.LeftButton, pos=start + QPoint(60, 0))
    app.processEvents()
    assert plot.vb.viewRange()[0] != before[0]
    widget.close()


def test_a_figure_background_stays_under_its_grid(app):
    spec = FigureSpec("xy", extra={"background": "#ffeecc"})
    spec.add([0, 1, 2], [0, 1, 0])
    view = FigureView(spec)
    _shown(app, view)
    widget = view.plot_widgets()[0]
    plot = widget.getPlotItem()
    (lo, hi), (ylo, yhi) = plot.vb.viewRange()
    xs = np.linspace(lo + 0.02 * (hi - lo), hi - 0.02 * (hi - lo), 400)
    seen = _colours_along(widget, plot, ylo + 0.93 * (yhi - ylo), xs)
    assert "#ffeecc" in seen and len(seen) > 1
    view.close()


def test_both_themes_show_the_surface_behind_the_data(app):
    widget = make_plot("t")
    plot = widget.getPlotItem()
    plot.plot([0.0, 1.0], [0.0, 1.0])
    _shown(app, widget)
    saved = theme.mode()
    try:
        for mode in (theme.Mode.NIGHT, theme.Mode.DAY):
            theme.set_mode(mode, persist=False)
            app.processEvents()
            xs = np.linspace(0.1, 0.4, 200)
            assert theme.tokens().surface.lower() in _colours_along(
                widget, plot, 0.93, xs)
            assert plot.getAxis("left").zValue() < plot.vb.zValue()
    finally:
        theme.set_mode(saved, persist=False)
    widget.close()


def test_the_saved_page_has_the_grid_under_fills():
    from matplotlib.figure import Figure

    from evans.console import figure_mpl

    spec = FigureSpec("xy")
    spec.add([0, 1, 2], [0, 1, 0], style="area")
    axes = figure_mpl.draw(Figure(), spec)
    assert axes[0].get_axisbelow() is True
