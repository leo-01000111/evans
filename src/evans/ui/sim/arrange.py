"""
The arrange panel: Fit, Align row, Align column and Space, floating over a
corner of the canvas.

They change how the diagram looks, never what it computes, so they are kept
out of the toolbar beside Run and Linearise. The toolbar has a fixed width
to share, and when they lived there they were among the buttons that pushed
Open and Save out of sight on a narrow window.

The panel sits in the canvas's top-right corner at reduced opacity, so the
diagram shows through it, and comes up to full strength under the mouse.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QSize, Qt
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QMenu,
    QProxyStyle,
    QStyle,
    QToolBar,
    QToolButton,
    QWidget,
)

from .. import iconset, theme

#: Opacity at rest and under the mouse.
REST, HOVER = 0.55, 1.0
#: Distance from the canvas edges, in px.
INSET = 10


class ArrangePanel(QFrame):
    """Four icon buttons over the top-right corner of ``canvas``."""

    def __init__(self, canvas, align, distribute) -> None:
        super().__init__(canvas)
        self.setObjectName("ArrangePanel")
        self._canvas = canvas
        t = theme.tokens()
        self.setStyleSheet(
            f"#ArrangePanel {{ background: {t.surface}; "
            f"border: 1px solid {t.rule}; }}"
            f"#ArrangePanel QToolButton {{ border: none; padding: 4px; }}"
            f"#ArrangePanel QToolButton:hover {{ background: {t.ground}; }}")
        row = QHBoxLayout(self)
        row.setContentsMargins(2, 2, 2, 2)
        row.setSpacing(0)
        self.buttons: dict[str, QToolButton] = {}
        for key, icon, tip, slot in (
            ("fit", "fit", "Fit the whole diagram in view",
             canvas.fit_all),
            ("row", "align-row", "Align the selected blocks on one row",
             lambda: align("y")),
            ("column", "align-column",
             "Align the selected blocks in one column", lambda: align("x")),
            ("space", "distribute", "Space the selected blocks evenly across",
             lambda: distribute("x")),
        ):
            button = QToolButton(self)
            iconset.bind(button, icon)
            button.setIconSize(QSize(18, 18))
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.setAutoRaise(True)
            button.clicked.connect(slot)
            row.addWidget(button)
            self.buttons[key] = button

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(REST)
        self.setGraphicsEffect(self._effect)
        self.setAttribute(Qt.WA_Hover, True)
        # The viewport, not the view: when the view gets its Resize, the
        # viewport inside it still has the old size. Kept as a reference so
        # the filter never has to ask a canvas being destroyed for it.
        self._viewport = canvas.viewport()
        self._viewport.installEventFilter(self)
        canvas.installEventFilter(self)
        self.adjustSize()
        self.place()
        self.raise_()

    @property
    def opacity(self) -> float:
        return self._effect.opacity()

    def place(self) -> None:
        """Keep to the top-right corner of the canvas's visible area."""
        try:
            vp = self._viewport.geometry()
        except RuntimeError:                # the canvas is being destroyed
            return
        self.move(vp.right() - self.width() - INSET + 1, vp.top() + INSET)

    def eventFilter(self, obj, event) -> bool:     # noqa: N802 (Qt API)
        # Only cheap comparisons first: this runs for every event of the
        # canvas, including those sent while it is being destroyed.
        if event.type() in (QEvent.Resize, QEvent.Show) and \
                (obj is self._viewport or obj is self._canvas):
            self.place()
        return False

    def enterEvent(self, event) -> None:         # noqa: N802 (Qt API)
        self._effect.setOpacity(HOVER)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:         # noqa: N802 (Qt API)
        self._effect.setOpacity(REST)
        super().leaveEvent(event)


#: The vertical tab's width: narrow, one letter wide.
WIDTH = 28

#: One letter under another: the label of the closed side panel's tab.
TAB_LABEL = "\n".join("\u2039PROPERTIES")


class PropertiesTab(QToolButton):
    """
    The narrow vertical tab at the canvas's right edge, under the arrange
    panel, while the Model side panel is closed. It opens the panel on
    Properties. Flat, in the design system's frame.
    """

    def __init__(self, canvas, arrange: ArrangePanel) -> None:
        super().__init__(canvas)
        self.setObjectName("PropertiesTab")
        self._canvas = canvas
        self._arrange = arrange
        self.setText(TAB_LABEL)
        self.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.setToolTip("Show the Properties side panel")
        self.setAccessibleName("Show properties")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setProperty("_hp_font", True)
        self.setFont(theme.sign_font(7.5))
        self._restyle()
        theme.notifier().changed.connect(self._restyle)
        self._viewport = canvas.viewport()
        self._viewport.installEventFilter(self)
        canvas.installEventFilter(self)
        self.setFixedWidth(WIDTH)
        self.adjustSize()
        self.place()
        self.hide()

    def _restyle(self, *_ignored) -> None:
        t = theme.tokens()
        self.setStyleSheet(
            f"#PropertiesTab {{ background: {t.surface}; color: {t.ink};"
            f" border: 2px solid {t.frame}; border-right: none;"
            f" border-radius: 0; padding: 6px 1px; }}"
            f"#PropertiesTab:hover {{ background: {t.plate};"
            f" color: {t.on_plate}; }}")

    def place(self) -> None:
        """Right edge of the visible area, below the arrange panel."""
        try:
            vp = self._viewport.geometry()
        except RuntimeError:                # the canvas is being destroyed
            return
        top = self._arrange.y() + self._arrange.height() + INSET
        self.move(vp.right() - self.width() + 1, top)
        self.raise_()

    def eventFilter(self, obj, event) -> bool:     # noqa: N802 (Qt API)
        if event.type() in (QEvent.Resize, QEvent.Show) and \
                (obj is self._viewport or obj is self._canvas):
            self.place()
        return False


def hidden_actions(bar: QWidget) -> list[str]:
    """
    The toolbar entries that do not fit and are behind the overflow button.

    Qt hides the widget of each action that does not fit; separators and
    actions hidden on purpose (the subsystem Up button) are not counted.
    """
    names = []
    for action in bar.actions():
        if action.isSeparator() or not action.isVisible():
            continue
        widget = bar.widgetForAction(action)
        if widget is not None and not widget.isVisible():
            text = action.text() or action.toolTip()
            if not text and isinstance(widget, QAbstractButton):
                text = widget.text()
            if not text and hasattr(widget, "findChildren"):
                # A labelled spin box or combo added as a widget.
                labels = [w.text() for w in widget.findChildren(QWidget)
                          if hasattr(w, "text") and w.text()]
                if not widget.findChildren(QWidget):
                    continue            # a bare spacer between groups
                text = labels[0] if labels else "setting"
            names.append(text.replace("…", "").replace("&", ""))
    return names


class OverflowStyle(QProxyStyle):
    """A toolbar's style, with room for a labelled "More" button."""

    #: Wide enough for "MORE" in the sign font, with its padding.
    EXTENT = 64

    def __init__(self) -> None:
        # By name, so it owns a Fusion of its own. Left out, the base is the
        # platform's style and not the application's: on Windows 11 that drew
        # the arrows of a number box in the toolbar as two empty buttons.
        super().__init__("Fusion")

    def pixelMetric(self, metric, option=None, widget=None):  # noqa: N802
        if metric == QStyle.PM_ToolBarExtensionExtent:
            return self.EXTENT
        return super().pixelMetric(metric, option, widget)


def style_overflow_button(bar: QToolBar) -> QToolButton | None:
    """
    Turn ``bar``'s overflow button into a visible, labelled "More" button.

    Qt's own is a 10 px chevron, which the application's button style turns
    into an empty framed box. The button is given the highlight colour and its
    tooltip is kept by the caller (see :func:`hidden_actions`). Returns the
    button, or None when the toolbar has none. The style it installs is owned
    by ``bar`` (its base is a style of its own: a QProxyStyle takes ownership of
    its base, and the application's own style would be freed twice at exit).
    """
    style = OverflowStyle()
    style.setParent(bar)
    bar.setStyle(style)
    button = bar.findChild(QToolButton, "qt_toolbar_ext_button")
    if button is None:
        return None
    t = theme.tokens()
    button.setText("More")
    button.setToolButtonStyle(Qt.ToolButtonTextOnly)
    button.setStyleSheet(
        f"QToolButton {{ background: {t.signal}; color: {t.on_signal}; "
        f"font-weight: 700; padding: 2px 8px; border: none; }}")
    return button


def fill_overflow_menu(bar: QToolBar, menu: QMenu) -> None:
    """
    Fill ``menu`` with one entry for each button of ``bar`` that does not fit.

    Qt's own overflow popup moves the hidden widgets into a floating panel,
    and with the application's button style it opened as nothing at all on the
    Live toolbar. A button with its own menu (a split Save) becomes a submenu;
    a checkable one stays checkable.
    """
    menu.clear()
    for action in bar.actions():
        if action.isSeparator() or not action.isVisible():
            continue
        widget = bar.widgetForAction(action)
        if widget is None or widget.isVisible():
            continue
        if not isinstance(widget, QAbstractButton) or not widget.text():
            continue
        text = widget.text().replace("&", "")
        sub = widget.menu() if hasattr(widget, "menu") else None
        if sub is not None:
            menu.addMenu(sub).setText(text)
            continue
        entry = menu.addAction(text)
        entry.setToolTip(widget.toolTip())
        entry.setEnabled(widget.isEnabled())
        if widget.isCheckable():
            entry.setCheckable(True)
            entry.setChecked(widget.isChecked())
        entry.triggered.connect(lambda _c=False, w=widget: w.click())


class _OverflowMenu(QMenu):
    """The menu of a toolbar's hidden buttons, refilled each time it opens."""

    def __init__(self, bar: QToolBar) -> None:
        super().__init__(bar)
        self._bar = bar
        self.aboutToShow.connect(self.refill)

    def refill(self) -> None:
        """Match the buttons that are hidden now (never leave it empty)."""
        fill_overflow_menu(self._bar, self)
        if self.isEmpty():
            self.addAction("Nothing is hidden").setEnabled(False)


class _OpenMenu(QObject):
    """
    Opens ``menu`` under ``button`` when the overflow button is pressed.

    Qt gives the overflow button a menu of its own (empty for a toolbar made
    of widgets) and replaces any menu set on it, so a click opened nothing.
    The press is taken here instead, and Qt's panel never opens.
    """

    def __init__(self, button: QToolButton, menu: _OverflowMenu) -> None:
        super().__init__(button)
        self._button = button
        self._menu = menu
        button.installEventFilter(self)

    def open(self) -> None:
        self._menu.popup(self._button.mapToGlobal(
            self._button.rect().bottomLeft()))

    def eventFilter(self, obj, event) -> bool:       # noqa: N802 (Qt API)
        kind = event.type()
        if kind == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self.open()
            return True
        if kind == QEvent.MouseButtonRelease:
            return True
        if kind == QEvent.KeyPress and event.key() in (
                Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.open()
            return True
        return False


def attach_overflow_menu(bar: QToolBar, button: QToolButton) -> _OverflowMenu:
    """Make ``button`` (the overflow button) open the menu of hidden buttons."""
    menu = _OverflowMenu(bar)
    opener = _OpenMenu(button, menu)
    menu.opener = opener
    return menu
