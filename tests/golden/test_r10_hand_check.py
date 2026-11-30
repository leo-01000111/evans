"""Bugs found in the R10 hand check (2026-11-30), one test group each."""

from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _settle(app, rounds: int = 6):
    for _ in range(rounds):
        app.processEvents()

# ── 1. resonant peak Mr ─────────────────────────────────────────

def test_no_resonant_peak_for_monotonic_closed_loop():
    import control as ctl

    from evans.core.freqresp import bode

    bd = bode(ctl.tf([1], [1, 1]))          # T = 1/(s+2): monotonic
    assert np.isnan(bd.Mr) and np.isnan(bd.wr)


def test_resonant_peak_of_underdamped_loop_matches_dense_max():
    import control as ctl

    from evans.core.freqresp import bode

    L = ctl.tf([4], [1, 1, 0])              # T = 4/(s^2+s+4)
    bd = bode(L)
    w = np.logspace(-3, 3, 200001)
    t = np.abs(4 / ((1j * w) ** 2 + 1j * w + 4))
    assert abs(bd.Mr - t.max()) / t.max() < 5e-3
    zeta, wn = 0.25, 2.0                     # analytic: wr = wn*sqrt(1-2z^2)
    assert abs(bd.wr - wn * np.sqrt(1 - 2 * zeta ** 2)) < 0.1


def _scatter_symbols(plot):
    from pyqtgraph import ScatterPlotItem
    return [i.opts.get("symbol") for i in plot.items
            if isinstance(i, ScatterPlotItem)]


def test_mr_star_is_never_drawn_on_the_open_loop_curve(app):
    import control as ctl

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.frequency_tab import FrequencyTab

    arch = CourseArchitecture(G=ctl.tf([4], [1, 1, 0]))   # L = 4/(s(s+1))
    tab = FrequencyTab(arch)
    tab.refresh()
    _settle(app)
    plot = tab._bode_mag.getPlotItem()
    assert "star" not in _scatter_symbols(plot)
    assert "Mr = " in tab._margins_label.text()


def test_mr_star_sits_on_the_T_curve_when_T_is_plotted(app):
    import control as ctl
    from pyqtgraph import ScatterPlotItem

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.frequency_tab import FrequencyTab

    arch = CourseArchitecture(G=ctl.tf([4], [1, 1, 0]))
    tab = FrequencyTab(arch)
    tab._ov_T.setChecked(True)
    tab.refresh()
    _settle(app)
    plot = tab._bode_mag.getPlotItem()
    stars = [i for i in plot.items if isinstance(i, ScatterPlotItem)
             and i.opts.get("symbol") == "star"]
    assert len(stars) == 1
    xs, ys = stars[0].getData()
    # the star is at the peak of the plotted |T| curve (dB), within a pixel
    t = ctl.tf([4], [1, 1, 4])
    w = 10 ** xs[0]
    mag = abs(complex(t(1j * w)))
    assert abs(ys[0] - 20 * np.log10(mag)) < 1e-6


def test_no_resonance_is_said_in_the_readout(app):
    import control as ctl

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.frequency_tab import FrequencyTab

    tab = FrequencyTab(CourseArchitecture(G=ctl.tf([1], [1, 1])))
    tab.refresh()
    assert "no resonant peak" in tab._margins_label.text()
    from evans.core.report import text_report
    assert "none (no resonance)" in text_report(tab._arch)


# ── 2. the System tab's tables fit their column ─────────────────

def test_system_tab_tables_need_no_horizontal_scrollbar(app):
    import control as ctl
    from PySide6.QtCore import Qt

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.system_tab import SystemTab

    tab = SystemTab(CourseArchitecture(G=ctl.tf([4], [1, 2, 4])))
    tab.resize(1280, 640)
    tab.show()
    _settle(app)
    for table in (tab._poles_table, tab._zeros_table):
        assert table.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff
        hh = table.horizontalHeader()
        assert hh.length() <= table.viewport().width() + 1, table.objectName()
        for c in range(table.columnCount()):
            label = table.horizontalHeaderItem(c).text()
            assert hh.fontMetrics().horizontalAdvance(label) <= hh.sectionSize(c)
    # complex poles read in full
    pole = tab._poles_table.item(0, 0).text()
    assert "j" in pole
    assert (tab._poles_table.fontMetrics().horizontalAdvance(pole)
            <= tab._poles_table.columnWidth(0))
    tab.close()


def test_the_g_line_wraps_between_factors_not_inside_one(app):
    import control as ctl

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.system_tab import SystemTab, _wrap_at_factors

    assert _wrap_at_factors("G(s) = 4 / (s² + 2s + 4)") ==         "G(s) = 4 / (s² + 2s + 4)"
    tab = SystemTab(CourseArchitecture(G=ctl.tf([4], [1, 2, 4])))
    assert " " in tab._tf_label.text()
    assert " " not in tab._tf_label.toolTip()


# ── 3. metric tables show their names ───────────────────────────

def _names_fit(table):
    fm = table.fontMetrics()
    for r in range(table.rowCount()):
        text = table.item(r, 0).text()
        assert fm.horizontalAdvance(text) <= table.columnWidth(0), text
        assert table.item(r, 0).toolTip() == text


def test_step_metric_names_are_not_cut(app):
    import control as ctl

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.time_tab import TimeTab

    tab = TimeTab(CourseArchitecture(G=ctl.tf([4], [1, 2, 4])))
    tab.resize(1280, 700)
    tab.show()
    tab.refresh()
    _settle(app)
    assert tab._metrics_table.rowCount() >= 8
    _names_fit(tab._metrics_table)
    tab.close()


def test_steady_state_error_names_are_not_cut_and_the_title_wraps(app):
    import control as ctl
    from PySide6.QtWidgets import QLabel

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.performance_tab import PerformanceTab

    tab = PerformanceTab(CourseArchitecture(G=ctl.tf([4], [1, 2, 4])))
    tab.resize(1280, 700)
    tab.show()
    tab.refresh()
    _settle(app)
    _names_fit(tab._ess_table)
    titles = [lab for lab in tab.findChildren(QLabel)
              if lab.text().startswith("Steady-State Errors")]
    assert titles and all(lab.wordWrap() for lab in titles)
    tab.close()


# ── 4. many curves: dots for all, captions for the first ────────

def _step_viewer(n_systems):
    import control as ctl

    from evans.core.collection import SystemCollection
    from evans.core.viewer import CHARACTERISTICS, ResponseKind
    from evans.ui.apps.lti_viewer import LTIViewer

    systems = [ctl.tf(1, [1, 1]), ctl.tf(2, [1, 2, 2]), ctl.tf(3, [1, 3, 3]),
               ctl.tf(4, [1, 1, 4]), ctl.tf(5, [1, 5, 5]), ctl.tf(6, [1, 2, 6]),
               ctl.tf(7, [1, 2, 7])][:n_systems]
    c = SystemCollection()
    for i, sys_ in enumerate(systems):
        c.add(f"S{i}", sys_)
    viewer = LTIViewer(c, compact=True)
    viewer.set_response(ResponseKind.STEP)
    for ch in CHARACTERISTICS[ResponseKind.STEP]:
        viewer.set_characteristic(ch, True)
    viewer.resize(640, 420)
    viewer.show()
    return viewer


def _counts(viewer):
    from pyqtgraph import PlotWidget, ScatterPlotItem, TextItem
    out = []
    for w in viewer.findChildren(PlotWidget):
        vb = w.getPlotItem().getViewBox()
        out.append((sum(isinstance(i, TextItem) for i in vb.addedItems),
                    sum(isinstance(i, ScatterPlotItem) for i in vb.addedItems)))
    return max(out)


def test_seven_curves_keep_every_dot_but_caption_only_the_first(app):
    few, many = _step_viewer(3), _step_viewer(7)
    _settle(app)
    texts3, dots3 = _counts(few)
    texts7, dots7 = _counts(many)
    assert dots7 > dots3 * 2                 # every curve keeps its dots
    assert texts7 <= texts3                  # but only the first has text
    few.close()
    many.close()


def test_settling_labels_sit_low_and_y_inf_is_not_on_the_band(app):
    import control as ctl
    from pyqtgraph import InfiniteLine, TextItem

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.time_tab import TimeTab

    tab = TimeTab(CourseArchitecture(G=ctl.tf([4], [1, 2, 4])))
    tab.resize(1280, 700)
    tab.show()
    tab.refresh()
    _settle(app)
    pi = tab._plot.getPlotItem()
    lines = [i for i in pi.items if isinstance(i, InfiniteLine)
             and getattr(i, "label", None) is not None]
    assert lines, "settling lines carry captions"
    assert all(line.label.orthoPos < 0.5 for line in lines)
    texts = [i.toPlainText() for i in pi.items if isinstance(i, TextItem)]
    assert any(t.startswith("y∞=") for t in texts)
    assert not any(isinstance(i, InfiniteLine) and i.angle == 0
                   and getattr(i, "label", None) is not None for i in pi.items)
    tab.close()


# ── 5. proper notation ──────────────────────────────────────────

def test_labels_use_subscripts_and_the_routh_rows_are_powers_of_s(app):
    import control as ctl
    from PySide6.QtWidgets import QLabel

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.frequency_tab import FrequencyTab
    from evans.ui.tabs.stability_tab import StabilityTab

    arch = CourseArchitecture(G=ctl.tf([1], [1, 3, 3, 1]))
    freq = FrequencyTab(arch)
    texts = [lab.text() for lab in freq.findChildren(QLabel)]
    assert "ω<sub>d</sub> (dist. BW):" in texts
    assert "ω<sub>n</sub> (noise from):" in texts
    assert not any("_" in t for t in texts)
    assert all(lab.wordWrap() for lab in freq.findChildren(QLabel)
               if lab.text().startswith("ω<sub>"))

    stab = StabilityTab(arch)
    stab.refresh()
    labels = [lab.text() for lab in stab.findChildren(QLabel)]
    assert "K<sub>max</sub>:" in labels
    heads = [stab._routh_table.verticalHeaderItem(r).text()
             for r in range(stab._routh_table.rowCount())]
    assert heads[-1] == "s⁰" and heads[-2] == "s¹"
    assert all("^" not in h and h.startswith("s") for h in heads)


# ── 6. pole-zero views are padded ───────────────────────────────

def test_pole_zero_view_leaves_room_around_the_extreme_poles(app):
    import control as ctl

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.system_tab import SystemTab

    tab = SystemTab(CourseArchitecture(G=ctl.tf([4], [1, 2, 4])))
    tab.resize(1280, 640)
    tab.show()
    _settle(app)
    (x_lo, x_hi), (y_lo, y_hi) = \
        tab._pz_plot.getPlotItem().getViewBox().viewRange()
    assert x_lo < -1.0 - 0.05 and x_hi > 0.0       # origin in view
    assert y_lo < -1.732 - 0.1 and y_hi > 1.732 + 0.1
    tab.close()


def test_pzmap_pane_is_padded_too(app):
    import control as ctl
    from pyqtgraph import PlotWidget

    from evans.core.collection import SystemCollection
    from evans.core.viewer import ResponseKind
    from evans.ui.apps.lti_viewer import LTIViewer

    c = SystemCollection()
    c.add("G", ctl.tf([4], [1, 2, 4]))
    viewer = LTIViewer(c, compact=True)
    viewer.set_response(ResponseKind.PZMAP)
    viewer.resize(640, 420)
    viewer.show()
    _settle(app)
    vb = viewer.findChildren(PlotWidget)[0].getPlotItem().getViewBox()
    (x_lo, x_hi), (y_lo, y_hi) = vb.viewRange()
    assert x_lo < -1.05 and x_hi > 0 and y_lo < -1.83 and y_hi > 1.83
    viewer.close()


# ── 7. Start page ───────────────────────────────────────────────

@pytest.fixture(scope="module")
def win(app):
    from evans.core.architecture import CourseArchitecture
    from evans.ui.mainwindow import MainWindow

    window = MainWindow(CourseArchitecture())
    window.resize(1280, 720)
    window.show()
    _settle(app, 10)
    yield window
    window.hide()


def test_analyse_on_the_untouched_start_page_uses_the_example(win, app):
    from evans.ui.workspace import Workspace

    page = win._start
    win.show_workspace(Workspace.START)
    page.numerator.clear()
    page.denominator.clear()
    assert page.analyse() is True
    tf = win._arch.block_tf("G")
    assert [float(c) for c in tf.num[0][0]] == [1.0]
    assert [float(c) for c in tf.den[0][0]] == [1.0, 2.0, 4.0]
    assert not page.numerator_error.isVisibleTo(page)
    assert not page.denominator_error.isVisibleTo(page)
    win.show_workspace(Workspace.ANALYSE)


def _focus_changes_look(widget_factory, app) -> bool:
    """Whether a widget draws differently once it has keyboard focus."""
    from PySide6.QtWidgets import QVBoxLayout, QWidget

    host = QWidget()
    lay = QVBoxLayout(host)
    other = widget_factory()
    target = widget_factory()
    lay.addWidget(other)
    lay.addWidget(target)
    host.show()
    host.activateWindow()
    other.setFocus()
    _settle(app)
    before = target.grab().toImage()
    target.setFocus()
    _settle(app)
    assert target.hasFocus()
    after = target.grab().toImage()
    host.close()
    return before != after


@pytest.mark.parametrize("mode", ["DAY", "NIGHT"])
def test_the_primary_button_shows_keyboard_focus(styled_app, mode):
    from PySide6.QtWidgets import QPushButton

    from evans.ui import theme

    theme.set_mode(theme.Mode[mode], persist=False)

    def make():
        b = QPushButton("Analyse")
        b.setProperty("role", "primary")
        return b

    assert _focus_changes_look(make, styled_app)


# ── 8. side panel focus ─────────────────────────────────────────

@pytest.mark.parametrize("mode", ["DAY", "NIGHT"])
def test_side_panel_controls_show_keyboard_focus(styled_app, mode):
    from PySide6.QtWidgets import QPushButton, QTabBar, QTableWidget, QToolButton

    from evans.ui import theme

    theme.set_mode(theme.Mode[mode], persist=False)

    def tool():
        b = QToolButton()
        b.setAutoRaise(True)
        b.setText("x")
        return b

    def flat():
        b = QPushButton("Clear all")
        b.setFlat(True)
        return b

    def bar():
        b = QTabBar()
        b.addTab("Workspace")
        b.addTab("History")
        return b

    def table():
        t = QTableWidget(2, 2)
        t.setMinimumSize(120, 80)
        return t

    for make in (tool, flat, bar, table):
        assert _focus_changes_look(make, styled_app), make.__name__


def test_the_side_panel_controls_can_take_the_tab_key(app):
    from PySide6.QtCore import Qt

    from evans.ui.side_panel import SidePanel

    panel = SidePanel("t")
    assert panel._close.focusPolicy() & Qt.TabFocus
    assert panel._bar.focusPolicy() & Qt.TabFocus


# ── 9. one snapshot store ───────────────────────────────────────

def test_a_design_snapshot_is_in_the_windows_store(win, app):
    tab = win._make_tab("design", win._arch)
    assert tab.snapshots is win.snapshots
    tab._refresh_from_arch()
    before = len(win.snapshots)
    tab._take_snapshot()
    assert len(win.snapshots) == before + 1
    label = win.snapshots.labels[-1]
    assert win._snapshot_bar._combo.currentText() == label
    assert win._snapshot_bar._status.text() != "no snapshots yet"
    # restorable: change K2, restore, K2 is back
    from evans.core.tf_utils import unity
    k2_before = win._arch.block_tf("K2")
    win._arch.set_block("K2", unity() * 7)
    win.restore_snapshot()
    assert float(win._arch.block_tf("K2").num[0][0][0]) == pytest.approx(
        float(k2_before.num[0][0][0]))
    win.snapshots.clear()
    win._snapshot_bar.refresh()


def test_search_has_a_restore_snapshot_entry(win):
    from evans.ui import search_registry

    titles = [e.title for e in search_registry.collect(win)]
    assert "Take snapshot" in titles and "Restore snapshot" in titles


# ── 10. one time horizon ────────────────────────────────────────

def test_design_step_curves_share_one_time_horizon(win, app):
    from pyqtgraph import PlotDataItem

    tab = win._make_tab("design", win._arch)
    tab._Kp.setValue(0.2)           # a slow loop: its own horizon is long
    tab._on_param_change()
    tab._take_snapshot()
    tab._Kp.setValue(8.0)           # a fast one: its own horizon is short
    tab._on_param_change()
    plot = tab._step_plot.getPlotItem()
    ends = [float(i.getData()[0][-1]) for i in plot.items
            if isinstance(i, PlotDataItem) and i.getData()[0] is not None
            and len(i.getData()[0]) > 100]
    assert len(ends) >= 2
    assert max(ends) - min(ends) < 1e-9
    win.snapshots.clear()
    win._snapshot_bar.refresh()


# ── 11. a project that is gone ──────────────────────────────────

def test_reopening_a_missing_last_project_says_so(win, app, monkeypatch, tmp_path):
    from evans.ui import persist

    gone = tmp_path / "Vanished.evproj"
    monkeypatch.setattr(persist, "startup_show", lambda: "reopen")
    monkeypatch.setattr(persist, "last_project", lambda: str(gone))
    win._status.clearMessage()
    win.apply_startup(restored=True)
    assert ("Vanished.evproj was not found, so it was not reopened"
            in win._status.currentMessage())


# ── 12. no stray top-level window while the window is built ─────

def test_building_panes_opens_no_window_of_their_own(app):
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QWidget

    from evans.core.architecture import CourseArchitecture
    from evans.ui.panes import AnalysisPane
    from evans.ui.sim.palette import PaletteDock
    from evans.ui.sim.scope import ScopeWidget

    shown: list[str] = []

    class Spy(QObject):
        def eventFilter(self, obj, event):       # noqa: N802
            if (event.type() == QEvent.Show and isinstance(obj, QWidget)
                    and obj.isWindow()):
                shown.append(type(obj).__name__)
            return False

    spy = Spy()
    app.installEventFilter(spy)
    try:
        arch = CourseArchitecture()
        panes = [AnalysisPane(arch, key) for key in ("step", "bode", "rlocus")]
        dock = PaletteDock()
        scope = ScopeWidget()
        _settle(app)
    finally:
        app.removeEventFilter(spy)
    assert shown == []
    del panes, dock, scope


def test_system_tab_headers_keep_greek_letters_lowercase(app, styled_app):
    """The global header face is uppercase: ωn came out as ΩN, ζ as Z, τ as T."""
    import control as ctl
    from PySide6.QtGui import QFont

    from evans.core.architecture import CourseArchitecture
    from evans.ui.tabs.system_tab import SystemTab

    tab = SystemTab(CourseArchitecture(G=ctl.tf([4], [1, 2, 4])))
    tab.show()
    _settle(app)
    head = tab._poles_table.horizontalHeader()
    assert head.font().capitalization() == QFont.MixedCase
    tab.close()
