"""Bugs found in the third R9 hand check (2026-11-29), one test group each."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _settle(app):
    for _ in range(4):
        app.processEvents()


# ── 1. label collisions across curves ────────────────────────────

def test_bode_labels_of_four_compared_curves_do_not_collide(app):
    import control as ctl
    from pyqtgraph import PlotWidget, TextItem

    from evans.core.collection import SystemCollection
    from evans.core.viewer import CHARACTERISTICS, ResponseKind
    from evans.ui.apps.lti_viewer import LTIViewer

    G = ctl.tf([1], [1, 1])
    L = G
    T = ctl.feedback(L, 1)
    S = ctl.feedback(1, L)
    collection = SystemCollection()
    for name, sys_ in (("L", L), ("T", T), ("G", G), ("S", S)):
        collection.add(name, sys_)
    viewer = LTIViewer(collection, compact=True)
    viewer.set_response(ResponseKind.BODE)
    for ch in CHARACTERISTICS[ResponseKind.BODE]:
        viewer.set_characteristic(ch, True)
    viewer.resize(640, 420)
    viewer.show()
    _settle(app)
    viewer.resize(660, 430)
    _settle(app)
    plots = [w.getPlotItem() for w in viewer.findChildren(PlotWidget)]
    plot = max(plots, key=lambda p: sum(isinstance(i, TextItem)
                                        for i in p.getViewBox().addedItems))
    vb = plot.getViewBox()
    px, py = vb.viewPixelSize()
    (x_lo, x_hi), (y_lo, y_hi) = vb.viewRange()
    boxes = []
    for item in vb.addedItems:
        if isinstance(item, TextItem):
            r = item.boundingRect()
            x, y = item.pos().x(), item.pos().y()
            boxes.append((x, y, x + r.width() * px, y + r.height() * py))
    assert len(boxes) >= 7
    for i, a in enumerate(boxes):
        assert x_lo - 1e-9 <= a[0] and a[2] <= x_hi + 1e-9, ("x", a, x_lo, x_hi)
        assert y_lo - 1e-9 <= a[1] and a[3] <= y_hi + 1e-9, ("y", a, y_lo, y_hi)
        for b in boxes[i + 1:]:
            overlap = a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
            assert not overlap, (a, b)
    viewer.close()


# ── 2. negative zero ─────────────────────────────────────────────

def test_a_value_that_rounds_to_zero_has_no_minus_sign():
    from evans.core.viewer import num
    from evans.ui.plots import format_curve_point
    assert num(-0.0004, ".1f") == "0.0"
    assert num(-0.0, ".2f") == "0.00"
    assert num(-6.02, ".1f") == "-6.0"
    assert "-" not in format_curve_point("bode_mag", 1.0, -0.0004) \
        and "−" not in format_curve_point("bode_mag", 1.0, -0.0004)


def test_bode_peak_label_of_a_flat_curve_reads_zero():
    import control as ctl

    from evans.core.collection import SystemCollection
    from evans.core.viewer import Characteristic, ResponseKind, compute
    c = SystemCollection()
    c.add("G", ctl.tf([1], [1, 1]))
    data = compute(c, ResponseKind.BODE, {Characteristic.PEAK_GAIN})
    mark = data.marks[0]
    assert "-0.0" not in mark.caption and "-0.00" not in mark.label


# ── 3. quick insert matches like Ctrl+K ──────────────────────────

def test_quick_insert_gai_lists_gain_and_not_scattered_matches():
    from evans.ui.sim.quick_insert import rank
    names = rank("gai", limit=50)
    assert names and names[0] == "Gain"
    for loose in ("SignalBuilder", "CompareToZero", "BitwiseOperator"):
        assert loose not in names


def test_quick_insert_still_forgives_a_typo():
    from evans.ui.search import Entry, _best
    from evans.ui.sim.quick_insert import rank
    typo = _best(Entry("block.Gain", "Gain", "Blocks"), "gian")
    assert ("Gain" in rank("gian")) == (typo is not None)


# ── 4. listeners that outlive their widgets ──────────────────────

def test_notifiers_after_a_window_closes_raise_nothing(app, monkeypatch):
    import sys

    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QApplication as QApp

    from evans.ui import theme
    from evans.ui.mainwindow import MainWindow
    from evans.ui.sim import shapes

    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda *a: errors.append(a))
    win = MainWindow()
    win.show()
    _settle(app)
    tab = win._sim_tab
    win.close()
    win.deleteLater()
    QApp.sendPostedEvents(None, QEvent.DeferredDelete)
    _settle(app)
    # a resize queued on the toolbar before it died, and the app-wide notifiers
    tab._update_overflow_hint()
    theme.notifier().changed.emit(theme.tokens())
    shapes.notifier().changed.emit(True)
    _settle(app)
    assert not errors, errors
    assert isinstance(tab, QObject)


# ── 6. the Live toolbar's overflow button ────────────────────────

def test_live_toolbar_overflow_is_a_visible_button_that_reaches_the_rest(app):
    from PySide6.QtWidgets import QToolButton

    from evans.console import Interpreter
    from evans.ui import theme_qt
    from evans.ui.console.live_editor import LiveScriptEditor
    from evans.ui.sim.arrange import hidden_actions

    theme_qt.apply(app)
    editor = LiveScriptEditor(Interpreter())
    editor.resize(380, 500)
    editor.show()
    _settle(app)
    bar = editor._toolbar
    hidden = hidden_actions(bar)
    assert hidden, "the toolbar should be too narrow for every button"
    ext = bar.findChild(QToolButton, "qt_toolbar_ext_button")
    assert ext is not None and ext.isVisible()
    assert ext.text() == "More"                     # a word, not an empty box
    assert ext.width() >= 40
    # a click on the button opens a menu of what is hidden; Save is in it
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QMenu
    QTest.mouseClick(ext, Qt.LeftButton, Qt.NoModifier, QPoint(10, 10))
    _settle(app)
    popup = QApplication.activePopupWidget()
    assert isinstance(popup, QMenu)
    titles = [a.text() for a in popup.actions()]
    assert "Save" in titles and "Open" in titles, titles
    assert len(titles) == len(hidden), (titles, hidden)
    popup.close()
    editor.close()
