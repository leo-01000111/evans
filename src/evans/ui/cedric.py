"""
Cedric the shrimp, at the foot of the navigation rail: poke him to ask him.

Cedric is not under the GNU GPL: his name, drawing and the design data in
this file belong to Leon Gorecki. He may be passed on inside unchanged copies
of Evans and used nowhere else. See LICENSE-CEDRIC.

The same Cedric as on leongorecki.eu and in the Cedric app: the shape is the
site's ``assets/cedric/design.js`` (generated there from cedric-lab's
``shrimp.js``), copied in as data, and the palette is the site's coral one —
flat coral with a black eye by day, coral fading to pink with a blue eye at
night. He is twenty-odd straight hatch strokes, so he is painted directly with
``QPainter`` rather than carried as an SVG: that keeps the idle motion (bob,
swim wave, antenna wiggle, blink) the site has without a web view.

Clicking him emits ``clicked``; the rail turns that into ``cedric_requested``
and the main window opens his panel. (He used to ask "need help?" and open
the documentation; that is the rail's *Docs* button now.)
"""

from __future__ import annotations

import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QSizePolicy, QWidget

from . import persist, theme

# ── the shape (design "Cedric", viewBox 152 51 923 658) ─────────────────────
#
# Body: (x0, y0, x1, y1, s) — s runs 0 at the nose to 1 at the tail tip; it
# picks the gradient colour and delays the swim wave. Every stroke is 14 wide.

VIEW = QRectF(152, 51, 923, 658)
BODY_W = 14.0
BODY = (
    (652, 254.3, 749, 215.1, 0.0),
    (542.7, 263.9, 748.5, 180.8, 0.1),
    (363, 163.9, 462.3, 123.8, 0.3),
    (288.2, 228.7, 580.6, 110.6, 0.3),
    (248.2, 279.4, 640.2, 121, 0.3),
    (209.7, 364, 730.4, 153.6, 0.3),
    (201.5, 401.8, 364.5, 335.9, 0.5),
    (198.6, 437.5, 306.9, 393.7, 0.5),
    (201, 471, 286.2, 436.6, 0.6),
    (208.7, 502.4, 279, 474, 0.6),
    (221, 532, 283.6, 506.7, 0.6),
    (237.4, 559.8, 294.9, 536.6, 0.7),
    (257.9, 586.1, 311.9, 564.2, 0.7),
    (283.3, 610.3, 337.5, 588.4, 0.7),
    (316.5, 631.4, 373, 608.6, 0.8),
    (360.6, 648.1, 417, 625.3, 0.8),
    (417.4, 659.7, 472.4, 637.5, 0.9),
    (496.4, 662.3, 542, 643.8, 0.9),
)

# Antennae: (x0, y0, x1, y1, i), 10.5 wide, wiggling about their shared root.
ANT_W = 10.5
ANT_PIVOT = QPointF(772.596, 171.034)
ANTENNAE = (
    (772.6, 171, 958, 96.1, 0),
    (797.3, 195.6, 1029.1, 101.9, 1),
)

# The eye is a short coloured dash riding in a gap of its own hatch line.
EYE_P = (224.112, 323.610)
EYE_DIR = (0.927184, -0.374607)
EYE_LENGTH = 498.377          # of the host line
EYE_U0 = 426.383              # where along it the eye sits
EYE_LEN = 18.0
EYE_CLEAR = 7.0
EYE_S = 0.3

# The site's coral palette (cedric.css): (nose, tail tip, eye).
DAY_INK = ("#f2643f", "#f2643f", "#121314")
NIGHT_INK = ("#ff7048", "#ffa3c2", "#86a8ff")

def _mix(a: QColor, b: QColor, t: float) -> QColor:
    return QColor.fromRgbF(
        a.redF() + (b.redF() - a.redF()) * t,
        a.greenF() + (b.greenF() - a.greenF()) * t,
        a.blueF() + (b.blueF() - a.blueF()) * t,
    )


def _ease(phase: float) -> float:
    """0 → 1 → 0 over one period, eased like CSS ``ease-in-out``."""
    return (1 - math.cos(2 * math.pi * phase)) / 2


def paint_shape(p: QPainter, scale: float, now: float,
                ink: tuple[QColor, QColor, QColor], *,
                antenna_speed: float = 1.0, blink: float = 1.0) -> None:
    """
    Draw Cedric centred on the painter's origin, ``scale`` painter units per
    design unit, posed at ``now`` seconds into his swim. ``ink`` is (nose,
    tail tip, eye); ``blink`` squeezes the eye, 1 open to 0.05 shut.
    """
    g1, g2, eye_ink = ink
    p.save()
    p.scale(scale, scale)
    p.translate(-VIEW.center())

    def sway(s: float) -> float:
        """The swim wave: 7 units up, head first, every 2.6 s."""
        return -7.0 * _ease((now + s * 1.3 - 3.0) / 2.6)

    # At rail size a 14-unit stroke is barely a pixel; keep the hatching
    # legible rather than faithful.
    thick = max(1.0, 1.5 / (BODY_W * scale))

    def pen(colour: QColor, width: float) -> QPen:
        return QPen(colour, width * thick, Qt.SolidLine, Qt.RoundCap)

    for x0, y0, x1, y1, s in BODY:
        dy = sway(s)
        p.setPen(pen(_mix(g1, g2, s), BODY_W))
        p.drawLine(QPointF(x0, y0 + dy), QPointF(x1, y1 + dy))

    # Antennae wiggle -4°..5° about their root.
    for x0, y0, x1, y1, i in ANTENNAE:
        phase = (now * antenna_speed - i * 0.45) / 3.0
        angle = -4.0 + 9.0 * _ease(phase)
        p.save()
        p.translate(ANT_PIVOT)
        p.rotate(angle)
        p.translate(-ANT_PIVOT)
        p.setPen(pen(g1, ANT_W))
        p.drawLine(QPointF(x0, y0), QPointF(x1, y1))
        p.restore()

    # The eye line: solid, a gap, the eye in the gap, solid again.
    dy = sway(EYE_S)

    def at(u: float) -> QPointF:
        return QPointF(EYE_P[0] + EYE_DIR[0] * u,
                       EYE_P[1] + EYE_DIR[1] * u + dy)

    gap = EYE_LEN + 2 * BODY_W + 2 * EYE_CLEAR
    p.setPen(pen(_mix(g1, g2, EYE_S), BODY_W))
    p.drawLine(at(0), at(EYE_U0 - gap / 2))
    p.drawLine(at(EYE_U0 + gap / 2), at(EYE_LENGTH))
    half = EYE_LEN / 2 * blink
    p.setPen(pen(eye_ink, BODY_W))
    p.drawLine(at(EYE_U0 - half), at(EYE_U0 + half))
    p.restore()


def ink_for(tok) -> tuple[QColor, QColor, QColor]:
    """Cedric's (nose, tail tip, eye) colours for the theme ``tok``."""
    return tuple(QColor(c) for c in (NIGHT_INK if tok.is_night else DAY_INK))


class CedricButton(QWidget):
    """Cedric on his own; the whole of him is one button."""

    clicked = Signal()

    FPS = 24

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip("Ask Cedric")
        self.setAccessibleName("Cedric")
        self.setAccessibleDescription("Opens Cedric, the assistant")
        self.setMouseTracking(True)

        self._t0 = time.monotonic()
        self._hover = False
        self._pressed = False
        self._hop_at = -1e9
        self._blink_at = -1e9
        self._next_blink = 3.0

        self._timer = QTimer(self)
        self._timer.setInterval(1000 // self.FPS)
        self._timer.timeout.connect(self._tick)
        app = QApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(self._sync_timer)
        theme.notifier().changed.connect(self._theme_changed)

    def _theme_changed(self, *_ignored) -> None:
        # A bound method, not a lambda: Qt drops it with the widget.
        self.update()

    # ── size ────────────────────────────────────────────────

    # Narrower than the rail's workspace buttons, so he never widens it:
    # the window's minimum width has to stay inside the 1280 px budget.
    def sizeHint(self) -> QSize:
        return QSize(56, 48)

    def minimumSizeHint(self) -> QSize:
        return QSize(40, 40)

    # ── animation clock ──────────────────────────────────────
    #
    # Only ticks while he can be seen: hidden, minimised or in a background
    # window he holds still instead of repainting the rail 24 times a second.

    def _sync_timer(self, *_args) -> None:
        app = QApplication.instance()
        active = app is None or app.applicationState() == Qt.ApplicationActive
        if self.isVisible() and active and not persist.reduce_motion():
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self) -> None:
        if persist.reduce_motion():      # turned on while he was moving
            self._timer.stop()
        self.update()

    def _now(self) -> float:
        return time.monotonic() - self._t0

    # ── input ───────────────────────────────────────────────

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self._pressed = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._pressed:
            self._pressed = False
            if self.rect().contains(event.position().toPoint()):
                self._poke()
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self._poke()
            return
        super().keyPressEvent(event)

    def _poke(self) -> None:
        self._hop_at = self._now()
        self._blink_at = self._hop_at
        self.update()
        self.clicked.emit()

    # ── painting ────────────────────────────────────────────

    def paintEvent(self, _event) -> None:
        tok = theme.tokens()
        g1, g2, eye_ink = ink_for(tok)
        now = self._now() if self._timer.isActive() else 0.0
        fast = 2.0 if self._hover else 1.0

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())

        # Cedric, fitted with room for the bob.
        box = QRectF(1, 4, r.width() - 2, r.height() - 8)
        scale = min(box.width() / VIEW.width(), box.height() / VIEW.height())
        w, h = VIEW.width() * scale, VIEW.height() * scale
        ox = box.left() + (box.width() - w) / 2
        oy = box.top() + (box.height() - h) / 2

        p.translate(ox + w / 2, oy + h / 2)
        # Idle bob: float up 5 % and rock ±1.5° over 4.2 s.
        bob = _ease(now / 4.2)
        p.translate(0, -0.05 * h * bob)
        p.rotate(-1.5 + 3.0 * bob)
        # Poke: a soft hop backwards, tail first, then settle.
        hop = (now - self._hop_at) / 1.1
        if 0 <= hop < 1:
            lift = math.sin(math.pi * hop)
            p.translate(-0.06 * w * lift, -0.09 * h * lift)
            p.rotate(-5 * lift)
        if self._pressed:
            p.translate(0, 1)
        if now > self._next_blink:
            self._blink_at = now
            self._next_blink = now + random.uniform(3.5, 6.5)
        k = 1.0
        pb = (now - self._blink_at) / 0.18
        if 0 <= pb < 1:
            k = 1 - 0.95 * math.sin(math.pi * pb)
        paint_shape(p, scale, now, (g1, g2, eye_ink), antenna_speed=fast,
                    blink=k)

        p.end()

        if self.hasFocus():
            q = QPainter(self)
            q.setPen(QPen(QColor(tok.focus), 1.5, Qt.DotLine))
            q.drawRect(self.rect().adjusted(1, 1, -2, -2))
            q.end()


class CedricMark(QWidget):
    """
    Cedric small, without his callout: the assistant panel's header.

    He holds still until :meth:`set_swimming` is on — while a reply streams
    in — and then swims, so the panel shows it is working without a spinner.
    """

    FPS = 24

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFixedSize(QSize(34, 26))
        self.setAccessibleName("Cedric")
        self._t0 = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setInterval(1000 // self.FPS)
        self._timer.timeout.connect(self.update)
        theme.notifier().changed.connect(self._theme_changed)

    def _theme_changed(self, *_ignored) -> None:
        # A bound method, not a lambda: Qt drops it with the widget.
        self.update()

    @property
    def swimming(self) -> bool:
        return self._timer.isActive()

    def set_swimming(self, on: bool) -> None:
        if on:
            self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._timer.stop()

    def paintEvent(self, _event) -> None:
        now = time.monotonic() - self._t0 if self.swimming else 0.0
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 2, -1, -2)
        scale = min(r.width() / VIEW.width(), r.height() / VIEW.height())
        p.translate(r.center())
        if self.swimming:
            bob = _ease(now / 1.4)
            p.translate(0, -0.06 * r.height() * bob)
        paint_shape(p, scale, now, ink_for(theme.tokens()),
                    antenna_speed=2.0 if self.swimming else 1.0)


def cedric_icon(width: int = 30, height: int = 21) -> QIcon:
    """
    Cedric as a still icon for a button, in the current theme's ink.

    Drawn at twice the size and scaled down by the device-pixel ratio, so
    his hatching stays crisp on a high-density screen.
    """
    ratio = 2.0
    pixmap = QPixmap(int(width * ratio), int(height * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(0, 0, width, height).adjusted(0.5, 1, -0.5, -1)
    scale = min(r.width() / VIEW.width(), r.height() / VIEW.height())
    p.translate(r.center())
    paint_shape(p, scale, 0.0, ink_for(theme.tokens()))
    p.end()
    return QIcon(pixmap)
