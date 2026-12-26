"""
Leon's first-use comments on 0.35.1: the Start page's focus, the palette
closing on any click, the project name in yellow, the Model toolbar giving
up room before More, the snapshot bar off by default, and the About box.
"""
from __future__ import annotations

import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QApplication, QToolButton

from evans.core.architecture import CourseArchitecture
from evans.ui.mainwindow import (
    EVANS_WIKIPEDIA,
    HOME_PAGE,
    KOFI,
    MainWindow,
    about_html,
)
from evans.ui.titlebar import _marked_title
from evans.ui.workspace import Workspace


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _settle(app, rounds: int = 10) -> None:
    for _ in range(rounds):
        app.processEvents()


@pytest.fixture(scope="module")
def win(app):
    window = MainWindow(CourseArchitecture())
    window.show()
    _settle(app)
    yield window
    window.hide()


# ── 1. the Start page has the focus, not the rail ──

def test_the_start_page_takes_the_focus(app, win):
    win.show_workspace(Workspace.ANALYSE)
    win.show_workspace(Workspace.START)
    _settle(app)
    rail = win._stack.rail
    focused = win.focusWidget()
    assert focused is win._start.numerator
    assert not any(rail.button(w) is focused for w in Workspace)


# ── 2. the palette closes on a press outside it ──

@pytest.mark.parametrize("kind", ["caption", "deactivate"])
def test_the_palette_closes_on_a_press_outside_the_window(app, win, kind):
    win.show_workspace(Workspace.ANALYSE)
    win.toggle_search()
    _settle(app)
    popup = win._search
    assert popup.isVisible()
    if kind == "caption":
        event = QEvent(QEvent.NonClientAreaMouseButtonPress)
    else:
        event = QEvent(QEvent.WindowDeactivate)
    popup.eventFilter(win, event)
    _settle(app, 40)
    assert not popup.isVisible()


# ── 3. the project's name in yellow ──

def test_the_project_name_is_marked_and_the_app_title_is_not():
    plain = "Evans — Classical & Modern Control"
    assert _marked_title(plain, plain) == plain
    marked = _marked_title("lab 3 — Evans", "lab 3 — Evans")
    assert marked.startswith('<span style="color:')
    assert ">lab 3</span> — Evans" in marked
    # Elided into the name: all of what is left is the name.
    cut = _marked_title("lab…", "lab 3 — Evans")
    assert cut.endswith(">lab…</span>")
    assert "&lt;b&gt;" in _marked_title("<b> — Evans", "<b> — Evans")


# ── 4. the Model toolbar gives up room before More ──

def test_the_model_toolbar_compacts_in_order_before_more(app):
    from evans.ui.sim.arrange import hidden_actions
    from evans.ui.sim.sim_tab import SimTab

    tab = SimTab()
    tab.show()
    levels = []
    for width in (2400, 1600, 1300, 1100, 900, 600):
        tab.resize(width, 600)
        _settle(app)
        levels.append(tab._compact_level)
        if tab._compact_level < len(tab.COMPACT_STEPS):
            assert not hidden_actions(tab._toolbar), width
    assert levels == sorted(levels)
    assert levels[0] == 0 and levels[-1] == len(tab.COMPACT_STEPS)
    undo = tab._toolbar.widgetForAction(tab._undo_action)
    assert undo.toolButtonStyle() == Qt.ToolButtonIconOnly
    assert "Undo" in undo.toolTip()
    assert tab._t_end.width() <= tab._t_end.sizeHint().width()
    for box in (tab._t_end, tab._step):          # narrowed, never cut
        fm = box.fontMetrics()
        assert box.lineEdit().width() >=             fm.horizontalAdvance(box.text() + "00"), box.text()
    tab.resize(2400, 600)
    _settle(app)
    assert tab._compact_level == 0
    assert undo.toolButtonStyle() == Qt.ToolButtonTextBesideIcon
    tab.deleteLater()


def test_save_as_is_its_own_arrow_beside_save(app):
    from evans.ui.sim.sim_tab import SimTab

    tab = SimTab()
    actions = tab._toolbar.actions()
    texts = [a.text() for a in actions]
    assert "Save As…" not in texts
    save = next(a for a in actions if a.text() == "Save")
    assert save.menu() is None                       # Save only saves
    arrow = tab._save_more
    assert actions.index(tab._save_more_action) == actions.index(save) + 1
    assert [a.text() for a in arrow.menu().actions()] == ["Save As…"]
    assert arrow.popupMode() == QToolButton.InstantPopup
    assert "Save As" in arrow.toolTip()
    tab.deleteLater()


# ── 5. snapshots are off until asked for ──

def test_the_snapshot_bar_is_off_by_default():
    from evans.ui import persist
    persist.settings().remove(persist.SNAPSHOT_BAR_KEY)
    assert persist.snapshot_bar() is False


# ── 6. About ──

def test_about_has_no_course_and_links_home_and_wikipedia():
    from evans import __version__
    text = about_html()
    assert "CLACO" not in text and "course" not in text.lower()
    assert __version__ in text
    assert f'href="{HOME_PAGE}"' in text
    assert f'href="{EVANS_WIKIPEDIA}"' in text
    assert f'href="{KOFI}"' in text
    assert "since September 2026" in text


def test_the_title_is_in_the_menus_font(app, win):
    bar = win.title_bar
    win.setWindowTitle("lab 3 — Evans")
    _settle(app)
    if bar.chrome_visible:
        assert bar.title.font().family() == bar.menu_bar.font().family()
        assert bar.title.font().pointSizeF() == bar.menu_bar.font().pointSizeF()


# ── the Model canvas: the wheel zooms, Ctrl+wheel scrolls ──

def _wheel(view, dy, modifiers=Qt.NoModifier, pixels=(0, 0)):
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtGui import QWheelEvent
    centre = QPointF(view.viewport().rect().center())
    event = QWheelEvent(centre, QPointF(view.mapToGlobal(centre.toPoint())),
                        QPoint(*pixels), QPoint(0, dy), Qt.NoButton, modifiers,
                        Qt.NoScrollPhase, False)
    view.wheelEvent(event)


def test_the_wheel_zooms_the_canvas_and_ctrl_wheel_scrolls(app):
    from evans.ui.sim.sim_tab import SimTab

    tab = SimTab()
    tab.resize(900, 600)
    tab.show()
    _settle(app)
    view = tab._canvas
    view.scale(3, 3)                        # room to scroll
    _settle(app)
    before = view.transform().m11()
    _wheel(view, 120)
    assert view.transform().m11() == pytest.approx(before * view.WHEEL_ZOOM)
    zoom = view.transform().m11()
    bar = view.verticalScrollBar()
    bar.setValue((bar.minimum() + bar.maximum()) // 2)
    start = bar.value()
    _wheel(view, -120, Qt.ControlModifier)
    assert bar.value() > start              # scrolled down, like a page
    assert view.transform().m11() == zoom   # and did not zoom
    tab.deleteLater()


# ── a touchpad on the Model canvas ──

@pytest.fixture
def view(app):
    from evans.ui.sim.sim_tab import SimTab
    tab = SimTab()
    tab.resize(900, 600)
    tab.show()
    _settle(app)
    tab._canvas.resetTransform()
    yield tab._canvas
    tab.close()
    tab.deleteLater()


def test_fine_wheel_steps_zoom_as_much_as_one_notch(view):
    for _ in range(15):
        _wheel(view, 8)
    assert view.transform().m11() == pytest.approx(view.WHEEL_ZOOM)


def test_the_zoom_stops_at_its_limits(view):
    for _ in range(60):
        _wheel(view, 120)
    assert view.transform().m11() == pytest.approx(view.MAX_ZOOM)
    for _ in range(80):
        _wheel(view, -120)
    assert view.transform().m11() == pytest.approx(view.MIN_ZOOM)


def test_a_diagram_fitted_below_the_limit_does_not_jump(view):
    view.scale(0.05, 0.05)
    _wheel(view, -120)
    assert view.transform().m11() == pytest.approx(0.05)
    _wheel(view, 120)
    assert view.transform().m11() == pytest.approx(0.05 * view.WHEEL_ZOOM)


def test_a_scroll_given_in_pixels_pans(app, view):
    view.scale(3, 3)
    _settle(app)
    across, down = view.horizontalScrollBar(), view.verticalScrollBar()
    for bar in (across, down):
        bar.setValue((bar.minimum() + bar.maximum()) // 2)
    start = across.value(), down.value()
    _wheel(view, -30, pixels=(-7, -20))
    assert (across.value(), down.value()) == (start[0] + 7, start[1] + 20)
    assert view.transform().m11() == pytest.approx(3)


def test_a_pinch_sent_as_fine_ctrl_wheel_zooms(view):
    _wheel(view, 30, Qt.ControlModifier)
    assert view.transform().m11() == pytest.approx(view.WHEEL_ZOOM ** 0.25)


def test_a_native_pinch_zooms(app, view):
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QNativeGestureEvent, QPointingDevice
    at = QPointF(view.viewport().rect().center())
    event = QNativeGestureEvent(
        Qt.ZoomNativeGesture, QPointingDevice.primaryPointingDevice(), 2,
        at, at, at, 0.1, QPointF())
    app.sendEvent(view.viewport(), event)
    assert view.transform().m11() == pytest.approx(1.1)
