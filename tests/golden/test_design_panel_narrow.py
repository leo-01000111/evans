"""
The Design tab at the side panel's 240 px minimum: nothing is clipped.

A hand check at 1280x720 found the Gain page's "Set K for ..." buttons and
the root locus cut off at the right with no way to reach them. Every page
must either fit the viewport or show a horizontal scrollbar.
"""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtWidgets import QAbstractButton, QApplication

from evans.core.architecture import CourseArchitecture
from evans.ui.design_panel import MODES, DesignPanel
from evans.ui.side_panel import SidePanel


def _check_pages() -> None:
    app = QApplication.instance()
    panel = SidePanel("t")
    design = DesignPanel(CourseArchitecture(), lambda *_a: None)
    panel.add_tab("design", "Design", design)
    panel.resize(SidePanel.MINIMUM_WIDTH, 700)
    panel.show()
    scroll = panel._pages["design"]
    for mode in MODES:
        design.set_mode(mode)
        app.processEvents()
        view = scroll.viewport()
        if scroll.horizontalScrollBar().isVisible():
            assert mode == "pid", f"{mode} page needs a scrollbar at 240 px"
            continue                    # reachable by scrolling: not clipped
        page = design._stack.currentWidget()
        for child in page.findChildren(QAbstractButton):
            if not child.isVisibleTo(page):
                continue
            right = child.mapTo(view, child.rect().topRight()).x()
            assert right <= view.width() + 1, (mode, child.text(), right)
        # The plot shrinks with the panel: it never sticks out past it.
        right = page.mapTo(view, page.rect().topRight()).x()
        assert right <= view.width() + 1, (mode, "page", right)
    panel.close()


def test_design_pages_fit_or_scroll_at_minimum_width():
    QApplication.instance() or QApplication([])
    _check_pages()


def test_design_pages_fit_or_scroll_at_minimum_width_styled(styled_app):
    _check_pages()


def test_gain_page_is_narrower_than_the_pid_page():
    """Only the page in view sets the stack's minimum width."""
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    design = DesignPanel(CourseArchitecture(), lambda *_a: None)
    design.set_mode("pid")
    design.set_mode("gain")
    assert design.minimumSizeHint().width() < design.tuner.minimumSizeHint(
    ).width() + 1
