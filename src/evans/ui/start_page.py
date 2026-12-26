"""
The Start page: where Evans opens, and a fourth workspace on the rail.

Everything a session begins from: a transfer function typed in, the preset
plants, the projects and files last used, the example models and a few
links. It has no side panel, no undo stack and an empty bottom bar, and it
computes nothing: every control hands over to the window
(`MainWindow.begin_with`, `open_project`, `open_example`, ...), which goes to
the workspace that does the work.

The layout (redesigned after Leon's review of 2026-11-29). The page uses the
window: a column at most ``COLUMN_MAX`` wide with at least ``SPACE_5`` each
side, centred only past the maximum. Under it:

- a header row: the plate, *Evans* and the version on one baseline, and the
  links on the right;
- two framed cards side by side, *Begin* (5/12) and *Continue* (7/12), each
  as tall as its own content and top-aligned;
- *Examples*, an unframed section (a heading on a 2 px rule, like a card's)
  of framed cards in a grid of 4, 3, 2 or 1 columns by width.

Under ``NARROW_BELOW`` px of column everything stacks into one column.
Colours and fonts come from :mod:`.theme`, spacing from :mod:`.design`; the
small widgets here paint themselves and read the colours at paint time, so a
theme change needs no restyling.

The example pictures are drawn from each model's blocks and wires alone
(:func:`.sim.export.model_pixmap`; the notes are left out), at the card's
width and the screen's pixel ratio, in the theme's colours. They are drawn
one per event-loop turn after the page is shown, and again when the theme or
the card width changes, so they never hold up the window opening.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
    QTextLayout,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..examples import Example, examples
from . import iconset, theme
from .design import NORMAL, PANEL, SECTION, TIGHT, SectionCard

#: The widest the column gets; past it the page centres it.
COLUMN_MAX = 1360
#: The least room each side of the column.
GUTTER = theme.SPACE_5
#: Under this column width everything stacks into one column.
NARROW_BELOW = 900
#: How many projects and files are listed.
RECENT_LIMIT = 8
#: The height of a recent project or file row.
ROW_HEIGHT = 30
#: The transfer-function fields: no wider than this, however wide the card.
FIELD_MAX = 360
#: ... and no narrower than this, however narrow.
FIELD_MIN = 160
#: Example grid columns by column width: (at least this wide, columns).
EXAMPLE_COLUMNS = ((1200, 4), (900, 3), (600, 2), (0, 1))
#: The narrowest an example card may get when a column is added to save a
#: card from sitting alone on the last row.
CARD_MIN = 240
#: A picture's padding round the diagram, in logical pixels.
PICTURE_PAD = SECTION
#: An example picture's width over its height. The examples' diagrams run
#: from 3.5:1 to 10:1, so a 16:9 frame left most of it empty; 2.2:1 fills
#: more of it for every one of them than 2:1 does.
PICTURE_ASPECT = 2.2
#: A picture is drawn again when its card is this much wider or narrower.
REDRAW_STEP = 8

#: Where "What's new" goes: the site's patch notes, at this version.
PATCH_NOTES_URL = "https://evans.leongorecki.eu/patch-notes.html#v{version}"

#: A preset's chip: method -> (short name, formula). The menu's long labels
#: (``MainWindow._PRESETS``) stay the accessible names.
PRESET_CHIPS = {
    "_preset_first_order": ("1st order", "K/(τs+1)"),
    "_preset_so_under": ("2nd order", "ζ = 0.2"),
    "_preset_so_over": ("2nd order", "ζ = 2"),
    "_preset_double_int": ("Double integrator", "1/s²"),
    "_preset_unstable": ("Unstable", "1/(s−1)"),
    "_preset_nmp": ("Non-minimum phase", "(−s+1)/(s+1)²"),
}


# ── Reading a transfer function ───────────────────────────────

def parse_coefficients(text: str, what: str) -> list[float]:
    """
    The numbers in ``text``, separated by spaces or commas, highest power
    first; or those of a polynomial in s, such as ``s(s+1)(s+5)``. Raises ValueError whose message says what is wrong and gives an
    example, ready to show under the field.
    """
    from ..core.tf_utils import in_s, parse_polynomial, refuse_decimal_comma
    example = "Type the coefficients, highest power first, as in 1 or 1 2 4."
    if in_s(text):
        try:
            return parse_polynomial(text)
        except ValueError as exc:
            raise ValueError(f"{what}: {exc}. Type it as in "
                             f"s(s+1)(s+5).") from None
    try:
        refuse_decimal_comma(text)
    except ValueError as exc:
        raise ValueError(f"{what}: {exc}") from None
    tokens = [t for t in re.split(r"[,\s]+", text.strip()) if t]
    if not tokens:
        raise ValueError(f"{what} is empty. {example}")
    values: list[float] = []
    for token in tokens:
        try:
            value = float(token)
        except ValueError:
            raise ValueError(
                f"{what}: '{token}' is not a number. {example}") from None
        if not math.isfinite(value):
            raise ValueError(f"{what}: '{token}' is not a finite number. "
                             f"{example}")
        values.append(value)
    return values


def _degree(coefficients: list[float]) -> int:
    """The degree of the polynomial, leading zeros ignored; -1 for zero."""
    for index, value in enumerate(coefficients):
        if value != 0.0:
            return len(coefficients) - index - 1
    return -1


def parse_transfer_function(numerator: str, denominator: str):
    """
    ``G(s)`` from the two fields. Raises ValueError (one message) for the
    first field that is wrong; the page uses the two ``parse_coefficients``
    calls itself to put each message under its own field.
    """
    from ..core.tf_utils import from_coefficients
    num = parse_coefficients(numerator, "Numerator")
    den = parse_coefficients(denominator, "Denominator")
    return _build(num, den, from_coefficients)


def _build(num: list[float], den: list[float], from_coefficients):
    if _degree(den) < 0:
        raise ValueError("Denominator is zero. Use a polynomial such as 1 2 4 "
                         "(which is s^2 + 2s + 4).")
    if _degree(num) > _degree(den):
        raise ValueError("The numerator has a higher degree than the "
                         "denominator, so G(s) is not proper. Give the "
                         "denominator at least as many coefficients, as in "
                         "1 and 1 2 4.")
    return from_coefficients(num, den)


# ── Example pictures ──────────────────────────────────────────

#: (example file, theme, logical size, pixel ratio) -> picture, or None
#: when it failed to draw. One entry per example and theme is kept: a new
#: size replaces the old one, so dragging the window edge does not pile up.
_THUMBNAILS: dict[tuple[str, str, tuple[int, int], float], QPixmap | None] = {}


def thumbnail(example: Example, size: QSize,
              dpr: float = 1.0) -> QPixmap | None:
    """
    The example's blocks and wires fitted into ``size`` (logical pixels) at
    ``dpr``, on the card's surface in the current theme; drawn on first use
    and kept. None when it cannot be drawn (the card then has no picture).
    """
    tokens = theme.tokens()
    key = (example.file, tokens.name, (size.width(), size.height()),
           round(dpr, 3))
    if key in _THUMBNAILS:
        return _THUMBNAILS[key]
    for old in [k for k in _THUMBNAILS if k[:2] == key[:2]]:
        del _THUMBNAILS[old]
    picture: QPixmap | None
    try:
        from ..sim.model import SimModel
        from .sim.export import model_pixmap
        picture = model_pixmap(SimModel.load(example.path), size, dpr,
                               ground=tokens.surface, padding=PICTURE_PAD)
    except Exception:       # noqa: BLE001 - a bad picture must not stop the page
        picture = None
    _THUMBNAILS[key] = picture
    return picture


# ── Small painted pieces ──────────────────────────────────────

def _colour(role: str) -> QColor:
    return QColor(getattr(theme.tokens(), role))


def short_folder(path: Path) -> str:
    """``path``'s folder, the home folder written as ``~``: on most
    machines that is the part every row repeats."""
    folder = path.parent
    try:
        rest = folder.relative_to(Path.home())
    except ValueError:
        return str(folder)
    return "~" if str(rest) == "." else str(Path("~") / rest)


def _focus_frame(painter: QPainter, rect: QRect) -> None:
    """The house focus mark: a 2 px frame in the edge colour."""
    pen = QPen(_colour("focus"))
    pen.setWidth(theme.STROKE_BOLD)
    pen.setJoinStyle(Qt.MiterJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    painter.drawRect(rect.adjusted(1, 1, -1, -1))


_GLYPHS: dict[tuple[str, str, float], QPixmap] = {}


def _glyph(name: str, colour: str, dpr: float) -> QPixmap:
    key = (name, colour, dpr)
    if key not in _GLYPHS:
        _GLYPHS[key] = iconset.pixmap(name, 16, colour, dpr)
    return _GLYPHS[key]


class _Pressable(QAbstractButton):
    """A button that paints itself; Enter opens it as well as Space."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
            event.accept()
        else:
            super().keyPressEvent(event)

    def _hovered(self) -> bool:
        return self.underMouse() and self.isEnabled()


class LinkButton(_Pressable):
    """A small text link in the muted ink, the ink and underlined under the
    mouse or the focus (the house's quiet text; no link blue). ``baseline`` puts the text's baseline that far from the top,
    so a row of them lines up with a heading beside it."""

    def __init__(self, text: str, baseline: int | None = None,
                 parent=None) -> None:
        super().__init__(parent)
        self.setText(text)
        self.setAccessibleName(text)
        self.setFont(theme.ui_font(9.5, 500))
        self._baseline = baseline
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def _top(self) -> int:
        fm = self.fontMetrics()
        if self._baseline is None:
            return TIGHT
        return max(0, self._baseline - fm.ascent())

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        fm = self.fontMetrics()
        return QSize(fm.horizontalAdvance(self.text()) + 2 * TIGHT,
                     self._top() + fm.height() + TIGHT)

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt API)
        painter = QPainter(self)
        font = QFont(self.font())
        font.setUnderline(self._hovered() or self.hasFocus())
        painter.setFont(font)
        lit = self._hovered() or self.hasFocus()
        painter.setPen(_colour("ink" if lit else "ink_muted"))
        fm = self.fontMetrics()
        painter.drawText(TIGHT, self._top() + fm.ascent(), self.text())
        painter.end()


class PresetChip(_Pressable):
    """A preset plant: its short name and its formula, in a small ghost
    button. A click loads it."""

    def __init__(self, name: str, formula: str, accessible: str,
                 parent=None) -> None:
        super().__init__(parent)
        self.name = name
        self.formula = formula
        self.setText(f"{name} · {formula}")
        self.setAccessibleName(accessible)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._name_font = theme.ui_font(9.5, 600)
        self._formula_font = theme.data_font(8.5)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        name = QFontMetrics(self._name_font).horizontalAdvance(self.name)
        formula = QFontMetrics(self._formula_font).horizontalAdvance(
            self.formula)
        return QSize(SECTION + name + NORMAL + formula + SECTION, ROW_HEIGHT)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        return self.sizeHint()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt API)
        t = theme.tokens()
        painter = QPainter(self)
        rect = self.rect()
        if self.isDown():
            painter.fillRect(rect, QColor(t.rule))
        edge = t.edge if self.hasFocus() else (
            t.ink if self._hovered() else t.ink_muted)
        pen = QPen(QColor(edge))
        pen.setWidth(theme.STROKE_BOLD)
        pen.setJoinStyle(Qt.MiterJoin)
        painter.setPen(pen)
        painter.drawRect(rect.adjusted(1, 1, -1, -1))
        name_fm = QFontMetrics(self._name_font)
        baseline = (rect.height() + name_fm.ascent() - name_fm.descent()) // 2
        painter.setFont(self._name_font)
        painter.setPen(QColor(t.ink))
        painter.drawText(SECTION, baseline, self.name)
        painter.setFont(self._formula_font)
        painter.setPen(QColor(t.ink_muted))
        painter.drawText(SECTION + name_fm.horizontalAdvance(self.name)
                         + NORMAL, baseline, self.formula)
        painter.end()


class RecentRow(_Pressable):
    """
    One recent project or file on one line: a type glyph, the name in the
    ink, the folder in the muted ink elided in the middle to the room left
    (the full path is the tooltip). A missing project says so in the hold
    colour.
    """

    #: The glyph for each kind of file.
    GLYPHS = {"project": "open", "model": "workspace-model",
              "script": "workspace-console"}

    def __init__(self, path: Path, name: str, kind: str, missing: bool,
                 parent=None) -> None:
        super().__init__(parent)
        self.path = path
        self.kind = kind
        self.missing = missing
        self.setText(name)
        #: What is shown after the name before eliding.
        folder = short_folder(path)
        self.detail = f"not found · {folder}" if missing else folder
        self.setToolTip(f"{path}   (not found)" if missing else str(path))
        self.setAccessibleName(f"Open {path.name}")
        self.setAccessibleDescription(self.detail)
        self.setProperty("path", str(path))
        self.setProperty("missing", missing)
        self.setFixedHeight(ROW_HEIGHT)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self._name_font = theme.ui_font(10, 500)
        self._detail_font = theme.data_font(8)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        return QSize(240, ROW_HEIGHT)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        return QSize(120, ROW_HEIGHT)

    def _name_x(self) -> int:
        return NORMAL + 16 + NORMAL

    def name_width(self) -> int:
        """The width the name needs, uncut."""
        # A pixel or two over: elidedText measures in fractions and cut a
        # name whose rounded width was exactly the room.
        return QFontMetrics(self._name_font).horizontalAdvance(self.text()) + 2

    def set_name_column(self, width: int) -> None:
        """Start the folder ``width`` px after the name's start, so the
        folders of a list line up in a column."""
        self._name_column = width
        self.update()

    def _column(self) -> int:
        room = self.width() - self._name_x() - NORMAL
        wanted = getattr(self, "_name_column", 0) or self.name_width()
        return max(0, min(wanted, int(room * 0.55)))

    def elided_name(self) -> str:
        return QFontMetrics(self._name_font).elidedText(
            self.text(), Qt.ElideRight, self._column())

    def _detail_x(self) -> int:
        return self._name_x() + self._column() + SECTION

    def elided_detail(self) -> str:
        """The folder as drawn: middle-elided to what is left of the row."""
        room = self.width() - self._detail_x() - NORMAL
        return QFontMetrics(self._detail_font).elidedText(
            self.detail, Qt.ElideMiddle, max(0, room))

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt API)
        t = theme.tokens()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, False)
        rect = self.rect()
        if self.isDown():
            painter.fillRect(rect, QColor(t.rule))
        elif self._hovered():
            painter.fillRect(rect, QColor(t.ground))
        glyph = _glyph(self.GLYPHS.get(self.kind, "open"), t.ink_muted,
                       self.devicePixelRatioF())
        painter.drawPixmap(NORMAL, (rect.height() - 16) // 2, glyph)
        name_fm = QFontMetrics(self._name_font)
        baseline = (rect.height() + name_fm.ascent() - name_fm.descent()) // 2
        name = self.elided_name()
        painter.setFont(self._name_font)
        painter.setPen(QColor(t.ink_muted if self.missing else t.ink))
        painter.drawText(self._name_x(), baseline, name)
        painter.setFont(self._detail_font)
        painter.setPen(QColor(t.hold_ink if self.missing else t.ink_muted))
        painter.drawText(self._detail_x(), baseline, self.elided_detail())
        if self.hasFocus():
            _focus_frame(painter, rect)
        painter.end()


class _TwoLines(QWidget):
    """Text wrapped to the width and cut with an ellipsis after two lines."""

    LINES = 2

    def __init__(self, text: str, parent=None) -> None:
        super().__init__(parent)
        self._text = text
        self.setFont(theme.ui_font(9.5))
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setFixedHeight(self.fontMetrics().lineSpacing() * self.LINES)

    def lines(self, width: int | None = None) -> list[str]:
        width = self.width() if width is None else width
        layout = QTextLayout(self._text, self.font())
        layout.beginLayout()
        starts: list[int] = []
        while True:
            line = layout.createLine()
            if not line.isValid():
                break
            line.setLineWidth(max(1, width))
            starts.append(line.textStart())
        layout.endLayout()
        out: list[str] = []
        for index, start in enumerate(starts[:self.LINES]):
            last = index == self.LINES - 1
            end = (len(self._text) if last or index + 1 >= len(starts)
                   else starts[index + 1])
            piece = self._text[start:end].strip()
            if last and len(starts) > self.LINES:
                piece = self.fontMetrics().elidedText(
                    self._text[start:].strip(), Qt.ElideRight, width)
            out.append(piece)
        return out

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt API)
        painter = QPainter(self)
        painter.setFont(self.font())
        painter.setPen(_colour("ink_muted"))
        fm = self.fontMetrics()
        for index, line in enumerate(self.lines()):
            painter.drawText(0, index * fm.lineSpacing() + fm.ascent(), line)
        painter.end()


class _Picture(QWidget):
    """An example's picture: the card's full width at ``PICTURE_ASPECT``."""

    resized = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)

    def pixmap(self) -> QPixmap | None:
        return self._pixmap

    def set_pixmap(self, pixmap: QPixmap | None) -> None:
        self._pixmap = pixmap
        self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        self.resized.emit()

    def paintEvent(self, _event) -> None:  # noqa: N802 (Qt API)
        if self._pixmap is None or self._pixmap.isNull():
            return
        painter = QPainter(self)
        size = self._pixmap.deviceIndependentSize().toSize()
        if size == self.size():
            painter.drawPixmap(0, 0, self._pixmap)
        else:       # the card was resized; a new picture is on its way
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawPixmap(self.rect(), self._pixmap)
        painter.end()


class ExampleCard(QFrame):
    """A rectangle in the 2 px frame: the picture across its width, a 2 px
    rule, the title and the summary cut at two lines. A click, or Enter or
    Space with the card focused, opens the example."""

    clicked = Signal()

    def __init__(self, example: Example, parent=None) -> None:
        super().__init__(parent)
        self.example = example
        self.setFrameShape(QFrame.StyledPanel)
        self.setProperty("hp", "panel")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(f"Example: {example.title}")
        self.setAccessibleDescription(example.summary)
        self.setToolTip(example.summary)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        frame = theme.STROKE_BOLD
        column = QVBoxLayout(self)
        column.setContentsMargins(frame, frame, frame, frame)
        column.setSpacing(0)

        self.picture = _Picture(self)
        column.addWidget(self.picture)
        self.has_picture = False
        #: The (size, ratio, theme) the picture was drawn for.
        self.drawn_for: tuple | None = None

        rule = QFrame(self)
        rule.setProperty("hp", "headrule")
        rule.setFixedHeight(theme.STROKE_BOLD)
        column.addWidget(rule)
        self._rule = rule

        text = QVBoxLayout()
        text.setContentsMargins(SECTION, SECTION, SECTION, SECTION)
        text.setSpacing(TIGHT)
        self.title = QLabel(example.title, self)
        self.title.setFont(theme.ui_font(10.5, 700))
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        text.addWidget(self.title)
        self.summary = _TwoLines(example.summary, self)
        text.addWidget(self.summary)
        column.addLayout(text)

    def set_width(self, width: int) -> None:
        """Size the card for a grid column ``width`` wide."""
        # The picture sits inside the 2 px border, which the frame width
        # covers in part (how much depends on the style): the layout's
        # margin makes up the rest.
        margin = max(0, theme.STROKE_BOLD - self.frameWidth())
        self.layout().setContentsMargins(margin, margin, margin, margin)
        inner = max(1, width - 2 * theme.STROKE_BOLD)
        self.picture.setFixedHeight(round(inner / PICTURE_ASPECT))
        self.setFixedHeight(self.sizeHint().height())

    def picture_size(self) -> QSize:
        return self.picture.size()

    def set_picture(self, picture: QPixmap | None) -> None:
        self.has_picture = picture is not None
        self.picture.set_pixmap(picture)
        self.picture.setVisible(picture is not None)
        self._rule.setVisible(picture is not None)

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.button() == Qt.LeftButton:
            self.setFocus(Qt.MouseFocusReason)
            self.clicked.emit()
            event.accept()
        else:
            super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:  # noqa: N802 (Qt API)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit()
            event.accept()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().paintEvent(event)
        if self.hasFocus():
            painter = QPainter(self)
            pen = QPen(theme.tokens().focus)
            pen.setWidth(theme.STROKE_BOLD)
            painter.setPen(pen)
            painter.drawRect(self.rect().adjusted(3, 3, -4, -4))
            painter.end()


class FlowLayout(QLayout):
    """Widgets left to right, wrapping onto new lines (the preset chips)."""

    def __init__(self, parent=None, spacing: int = NORMAL) -> None:
        super().__init__(parent)
        self._items = []
        self._gap = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802 (Qt API)
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index):  # noqa: N802 (Qt API)
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):  # noqa: N802 (Qt API)
        return (self._items.pop(index) if 0 <= index < len(self._items)
                else None)

    def expandingDirections(self):  # noqa: N802 (Qt API)
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt API)
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt API)
        return self._place(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect) -> None:  # noqa: N802 (Qt API)
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt API)
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802 (Qt API)
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def _place(self, rect: QRect, move: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            hint = item.sizeHint()
            if x + hint.width() > rect.right() + 1 and line > 0:
                x = rect.x()
                y += line + self._gap
                line = 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._gap
            line = max(line, hint.height())
        return y + line - rect.y()


def _caption(text: str, parent=None) -> QLabel:
    """A small-caps key above a group: the house's field label."""
    label = QLabel(text, parent)
    label.setFont(theme.label_font())
    label.setForegroundRole(QPalette.Mid)               # ink_muted
    return label


def _muted(text: str, parent=None) -> QLabel:
    label = QLabel(text, parent)
    label.setForegroundRole(QPalette.Mid)               # ink_muted
    label.setWordWrap(True)
    return label


class _Card(SectionCard):
    """A Start card: a ``SectionCard`` with the wider panel margins, as tall
    as its content."""

    def __init__(self, title: str, parent=None) -> None:
        super().__init__(title, parent)
        self.layout().setContentsMargins(PANEL, PANEL, PANEL, PANEL)
        self.layout().setSpacing(SECTION)
        self.body.setSpacing(SECTION)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)


# ── The page ──────────────────────────────────────────────────

class StartPage(QScrollArea):
    """The Start workspace. ``window`` is the MainWindow it hands over to."""

    def __init__(self, window, parent=None) -> None:
        super().__init__(parent)
        self._window = window
        self._recents = window.recent_files
        self._narrow = False
        self._example_columns = 0
        self._pictures_pending: list[ExampleCard] = []
        self._drawing = False
        self._listening_to_shapes = False
        self._shown_recents: tuple | None = None
        self._open_url = QDesktopServices.openUrl      # tests replace it
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setAccessibleName("Start page")

        content = QWidget()
        self._page = QVBoxLayout(content)
        self._page.setContentsMargins(GUTTER, GUTTER, GUTTER, theme.SPACE_6)
        self._page.setSpacing(theme.SPACE_5)
        #: The column: everything on the page is in it.
        self._column = content
        self.setWidget(content)

        self._build_header()
        self._build_begin()
        self._build_continue()
        self._top = QWidget(content)
        self._top_grid = QGridLayout(self._top)
        self._top_grid.setContentsMargins(0, 0, 0, 0)
        self._top_grid.setHorizontalSpacing(PANEL)
        self._top_grid.setVerticalSpacing(PANEL)
        self._build_examples()
        self._page.addWidget(self._header)
        self._page.addWidget(self._top)
        self._page.addWidget(self._examples)
        self._page.addStretch(1)
        self._reflow()
        self.refresh()
        theme.notifier().changed.connect(self._on_theme)

    # ── building ──────────────────────────────────────────────

    def _build_header(self) -> None:
        self._header = QWidget(self.widget())
        self._header_grid = QGridLayout(self._header)
        self._header_grid.setContentsMargins(0, 0, 0, 0)
        self._header_grid.setHorizontalSpacing(PANEL)
        self._header_grid.setVerticalSpacing(NORMAL)
        self._mark = QWidget(self._header)
        row = QHBoxLayout(self._mark)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(SECTION)
        plate = QLabel(self._mark)
        plate.setFixedSize(40, 40)
        plate.setPixmap(iconset.app_icon().pixmap(40, 40))
        plate.setAccessibleName("Evans")
        row.addWidget(plate, alignment=Qt.AlignVCenter)

        # The name, the version and the links share one baseline: each is
        # top-aligned in a strip as tall as the name, with its text pushed
        # down to the name's baseline.
        title_font = theme.title_font(20)
        title_fm = QFontMetrics(title_font)
        baseline = title_fm.ascent()
        strip = title_fm.height()
        name = QLabel("Evans", self._mark)
        name.setFont(title_font)
        name.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        name.setFixedHeight(strip)
        row.addWidget(name, alignment=Qt.AlignVCenter)
        version = QLabel(f"version {__version__}", self._mark)
        version.setFont(theme.label_font(8.5))
        version.setForegroundRole(QPalette.Mid)             # ink_muted
        version.setAccessibleName("Version")
        version.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        version.setContentsMargins(
            0, baseline - QFontMetrics(version.font()).ascent(), 0, 0)
        version.setFixedHeight(strip)
        row.addWidget(version, alignment=Qt.AlignVCenter)
        self.version_label = version
        self.title_label = name

        links = QWidget(self._header)
        links.setFixedHeight(strip)
        line = QHBoxLayout(links)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(NORMAL)
        self.docs_button = LinkButton("Documentation", baseline, links)
        self.shortcuts_button = LinkButton("Keyboard shortcuts", baseline,
                                           links)
        self.new_button = LinkButton(f"What's new in {__version__}", baseline,
                                     links)
        for index, button in enumerate((self.docs_button,
                                        self.shortcuts_button,
                                        self.new_button)):
            if index:
                dot = QLabel("·", links)
                dot.setFont(button.font())
                dot.setForegroundRole(QPalette.Mid)
                dot.setAlignment(Qt.AlignLeft | Qt.AlignTop)
                dot.setContentsMargins(
                    0, baseline - QFontMetrics(dot.font()).ascent(), 0, 0)
                line.addWidget(dot, alignment=Qt.AlignTop)
            line.addWidget(button, alignment=Qt.AlignTop)
        self._links = links
        self._links_below: bool | None = None
        self.docs_button.clicked.connect(self._window.open_documentation)
        self.shortcuts_button.clicked.connect(self._window.show_shortcuts)
        self.new_button.clicked.connect(self._open_whats_new)

    def _build_begin(self) -> None:
        card = _Card("Begin", self.widget())
        self._begin = card
        card.add(_muted("Type a transfer function and analyse it. Each part "
                        "is a polynomial, s(s+1)(s+5), or its coefficients, "
                        "1 6 5 0.", card))

        fraction = QGridLayout()
        fraction.setContentsMargins(0, TIGHT, 0, 0)
        fraction.setHorizontalSpacing(SECTION)
        fraction.setVerticalSpacing(TIGHT)
        g = QLabel("G(s) =", card)
        g.setFont(theme.data_font(11, 500))
        fraction.addWidget(g, 0, 0, 3, 1, Qt.AlignVCenter)

        def field(label: str, example: str) -> QLineEdit:
            edit = QLineEdit(card)
            edit.setPlaceholderText(example)
            edit.setFont(theme.data_font(10))
            edit.setAccessibleName(label)
            edit.setToolTip(f"{label}: a polynomial in s, or its coefficients, "
                            f"highest power first")
            edit.setAlignment(Qt.AlignCenter)
            return edit

        self.numerator = field("Numerator", "1")
        self.denominator = field("Denominator", "1 2 4")
        bar = QFrame(card)
        bar.setProperty("hp", "headrule")
        bar.setFixedHeight(theme.STROKE_BOLD)
        self.fraction_rule = bar
        fraction.addWidget(self.numerator, 0, 1)
        fraction.addWidget(bar, 1, 1)
        fraction.addWidget(self.denominator, 2, 1)

        self.analyse_button = QPushButton("Analyse", card)
        self.analyse_button.setProperty("role", "primary")
        self.analyse_button.setAccessibleName("Analyse this transfer function")
        self.analyse_button.setToolTip(
            "Make this G(s) and open the Analyse workspace")
        self.analyse_button.setDefault(True)
        fraction.addWidget(self.analyse_button, 0, 2, 3, 1, Qt.AlignVCenter)
        fraction.setColumnStretch(3, 1)          # the fraction keeps left
        self._g_label = g
        card.body.addLayout(fraction)
        self._fraction = fraction

        def error(label: str) -> QLabel:
            out = QLabel(card)
            out.setWordWrap(True)
            out.setAccessibleName(f"{label} error")
            out.hide()
            card.add(out)
            return out

        self.numerator_error = error("Numerator")
        self.denominator_error = error("Denominator")

        presets = QVBoxLayout()
        presets.setContentsMargins(0, NORMAL, 0, 0)
        presets.setSpacing(NORMAL)
        presets.addWidget(_caption("Or start from a preset plant", card))
        chips = QWidget(card)
        flow = FlowLayout(chips, spacing=NORMAL)
        self.preset_buttons: list[PresetChip] = []
        for label, method in self._window._PRESETS:
            short, formula = PRESET_CHIPS.get(method, (label, ""))
            chip = PresetChip(short, formula, f"Preset plant: {label}", chips)
            chip.setToolTip(f"{label}. Load this plant and open the Analyse "
                            f"workspace")
            chip.clicked.connect(
                lambda _checked=False, m=method: self._load_preset(m))
            flow.addWidget(chip)
            self.preset_buttons.append(chip)
        self._chips = chips
        presets.addWidget(chips)
        card.body.addLayout(presets)

        self.analyse_button.clicked.connect(self.analyse)
        self.numerator.returnPressed.connect(self.analyse)
        self.denominator.returnPressed.connect(self.analyse)
        self.numerator.textEdited.connect(
            lambda _t: self._show_error(self.numerator_error, ""))
        self.denominator.textEdited.connect(
            lambda _t: self._show_error(self.denominator_error, ""))

    def _build_continue(self) -> None:
        card = _Card("Continue", self.widget())
        self._continue = card
        buttons = QHBoxLayout()
        buttons.setSpacing(NORMAL)
        self.new_project_button = QPushButton("New project…", card)
        self.open_project_button = QPushButton("Open project…", card)
        for button in (self.new_project_button, self.open_project_button):
            button.setAccessibleName(button.text().rstrip("…"))
            buttons.addWidget(button)
        buttons.addStretch()
        card.body.addLayout(buttons)
        self.new_project_button.clicked.connect(self._new_project)
        self.open_project_button.clicked.connect(self._open_project)

        def group(title: str, empty: str):
            box = QWidget(card)
            column = QVBoxLayout(box)
            column.setContentsMargins(0, NORMAL, 0, 0)
            column.setSpacing(TIGHT)
            column.addWidget(_caption(title, box))
            rows = QVBoxLayout()
            rows.setSpacing(0)
            column.addLayout(rows)
            label = _muted(empty, box)
            label.setContentsMargins(NORMAL, TIGHT, 0, TIGHT)
            column.addWidget(label)
            column.addStretch(1)
            return box, rows, label

        self._project_box, self._project_list, self._project_empty = group(
            "Recent projects", "No recent projects.")
        self._file_box, self._file_list, self._file_empty = group(
            "Recent files", "No recent models or scripts.")
        self._lists = QGridLayout()
        self._lists.setContentsMargins(0, 0, 0, 0)
        self._lists.setHorizontalSpacing(PANEL)
        self._lists.setVerticalSpacing(SECTION)
        card.body.addLayout(self._lists)
        #: The recent project and file rows now shown.
        self.project_rows: list[RecentRow] = []
        self.file_rows: list[RecentRow] = []

    def _build_examples(self) -> None:
        self._examples = QWidget(self.widget())
        column = QVBoxLayout(self._examples)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        heading = QLabel("Examples", self._examples)
        heading.setFont(theme.title_font(11))
        column.addWidget(heading)
        column.addSpacing(NORMAL)
        rule = QFrame(self._examples)
        rule.setProperty("hp", "headrule")
        rule.setFixedHeight(theme.STROKE_BOLD)
        column.addWidget(rule)
        column.addSpacing(PANEL)
        self._example_grid = QGridLayout()
        self._example_grid.setContentsMargins(0, 0, 0, 0)
        self._example_grid.setSpacing(PANEL)
        column.addLayout(self._example_grid)
        self.cards: list[ExampleCard] = []
        for example in examples():
            card = ExampleCard(example, self._examples)
            card.clicked.connect(lambda e=example: self._open_example(e))
            card.picture.resized.connect(
                lambda c=card: self._picture_resized(c))
            self.cards.append(card)
        self._pictures_pending = list(self.cards)

    # ── layout ────────────────────────────────────────────────

    def column_width(self) -> int:
        """The width the column has inside its margins now."""
        return self.viewport().width() - 2 * self._side_margin()

    def _side_margin(self) -> int:
        return max(GUTTER, (self.viewport().width() - COLUMN_MAX) // 2)

    @property
    def narrow(self) -> bool:
        """Whether the page is stacked in one column."""
        return self._narrow

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        self._reflow()

    def _reflow(self) -> None:
        """Lay the page out for the width it has now."""
        side = self._side_margin()
        margins = self._page.contentsMargins()
        if margins.left() != side:
            self._page.setContentsMargins(side, margins.top(), side,
                                          margins.bottom())
        width = self.column_width()
        self._place_links(width)
        narrow = width < NARROW_BELOW
        changed = narrow != self._narrow or self._top_grid.count() == 0
        self._narrow = narrow
        grid = self._top_grid
        if changed:
            for widget in (self._begin, self._continue):
                grid.removeWidget(widget)
            if narrow:
                grid.addWidget(self._begin, 0, 0, Qt.AlignTop)
                grid.addWidget(self._continue, 1, 0, Qt.AlignTop)
            else:
                grid.addWidget(self._begin, 0, 0, Qt.AlignTop)
                grid.addWidget(self._continue, 0, 1, Qt.AlignTop)
        gap = grid.horizontalSpacing()
        if narrow:
            grid.setColumnMinimumWidth(0, 0)
            grid.setColumnMinimumWidth(1, 0)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 0)
            right = width
        else:
            left = round((width - gap) * 5 / 12)
            right = width - gap - left
            grid.setColumnMinimumWidth(0, left)
            grid.setColumnMinimumWidth(1, right)
            grid.setColumnStretch(0, 5)
            grid.setColumnStretch(1, 7)
        self._size_fraction(width if narrow else left)
        self._place_lists(right)
        self._reflow_examples(width)

    def _place_links(self, width: int) -> None:
        """The links on the title's row, right-aligned; under the title
        when the row is too narrow for both."""
        grid = self._header_grid
        below = (self._mark.sizeHint().width() + grid.horizontalSpacing()
                 + self._links.sizeHint().width()) > width
        if below == self._links_below:
            return
        self._links_below = below
        grid.removeWidget(self._mark)
        grid.removeWidget(self._links)
        grid.addWidget(self._mark, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
        if below:
            grid.addWidget(self._links, 1, 0, Qt.AlignLeft | Qt.AlignVCenter)
            grid.setColumnStretch(1, 0)
            grid.setColumnStretch(0, 1)
        else:
            grid.addWidget(self._links, 0, 1, Qt.AlignRight | Qt.AlignVCenter)
            grid.setColumnStretch(0, 1)
            grid.setColumnStretch(1, 0)

    def _size_fraction(self, card_width: int) -> None:
        """The fields as wide as the Begin card leaves beside G(s) = and
        Analyse, between ``FIELD_MIN`` and ``FIELD_MAX``."""
        inner = card_width - 2 * PANEL - 2 * theme.STROKE_BOLD
        gaps = 2 * self._fraction.horizontalSpacing()
        room = (inner - self._g_label.sizeHint().width()
                - self.analyse_button.sizeHint().width() - gaps)
        field = max(FIELD_MIN, min(FIELD_MAX, room))
        for widget in (self.numerator, self.denominator, self.fraction_rule):
            widget.setFixedWidth(field)

    def _place_lists(self, card_width: int) -> None:
        """Recent projects and files side by side when the Continue card is
        wide enough for both to show a useful folder, else one above the
        other."""
        inner = card_width - 2 * PANEL - 2 * theme.STROKE_BOLD
        side_by_side = inner >= 2 * 340 + PANEL
        lists = self._lists
        for box in (self._project_box, self._file_box):
            lists.removeWidget(box)
        if side_by_side:
            lists.addWidget(self._project_box, 0, 0)
            lists.addWidget(self._file_box, 0, 1)
            lists.setColumnStretch(0, 1)
            lists.setColumnStretch(1, 1)
        else:
            lists.addWidget(self._project_box, 0, 0)
            lists.addWidget(self._file_box, 1, 0)
            lists.setColumnStretch(0, 1)
            lists.setColumnStretch(1, 0)

    @staticmethod
    def example_columns(width: int, count: int) -> int:
        """
        How many example columns ``width`` px take: 4, 3, 2 or 1 by width;
        then, so no card sits alone on the last row, one more column if the
        cards would still be ``CARD_MIN`` wide, else one fewer.
        """
        columns = next(c for least, c in EXAMPLE_COLUMNS if width >= least)
        columns = max(1, min(columns, count))
        if columns > 1 and count > columns and count % columns == 1:
            wider = columns + 1
            card = (width - (wider - 1) * PANEL) / wider
            columns = wider if card >= CARD_MIN else columns - 1
        return columns

    def _reflow_examples(self, width: int) -> None:
        grid = self._example_grid
        columns = self.example_columns(width, len(self.cards))
        gap = grid.horizontalSpacing()
        card_width = (width - (columns - 1) * gap) // columns
        if columns != self._example_columns:
            for card in self.cards:
                grid.removeWidget(card)
            for index, card in enumerate(self.cards):
                grid.addWidget(card, index // columns, index % columns)
            for column in range(4):
                grid.setColumnStretch(column, 1 if column < columns else 0)
                grid.setColumnMinimumWidth(column, 0)
            self._example_columns = columns
        for column in range(columns):
            grid.setColumnMinimumWidth(column, card_width)
        for card in self.cards:
            card.set_width(card_width)

    # ── showing ───────────────────────────────────────────────

    def showEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().showEvent(event)
        self.refresh()
        self._schedule_pictures()

    def refresh(self) -> None:
        """Re-read the recent projects and files; restyle the text."""
        self._restyle()
        stored = self._recents.stored()
        projects = [p for p in stored
                    if p.suffix.lower() == ".evproj"][:RECENT_LIMIT]
        files = [p for p in stored if p.suffix.lower() != ".evproj"
                 and p.is_file()][:RECENT_LIMIT]
        shown = (tuple((p, p.is_file()) for p in projects), tuple(files))
        if shown == self._shown_recents:
            return                      # nothing to rebuild
        self._shown_recents = shown
        self.project_rows = self._fill(self._project_list, self._project_box,
                                       projects, self._open_recent_project,
                                       True)
        self.file_rows = self._fill(self._file_list, self._file_box, files,
                                    self._open_recent_file, False)
        self._project_empty.setVisible(not projects)
        self._file_empty.setVisible(not files)
        self._order_tabs()

    def _order_tabs(self) -> None:
        """Tab runs down the page as it reads: Begin, Continue, the
        examples, then the links (the header's, though they come first on
        the screen, are the least used)."""
        chain = [self.numerator, self.denominator, self.analyse_button,
                 *self.preset_buttons, self.new_project_button,
                 self.open_project_button, *self.project_rows,
                 *self.file_rows, *self.cards, self.docs_button,
                 self.shortcuts_button, self.new_button]
        for first, second in zip(chain, chain[1:], strict=False):
            QWidget.setTabOrder(first, second)

    def _fill(self, layout: QVBoxLayout, box: QWidget, paths: list[Path],
              opener, projects: bool) -> list[RecentRow]:
        # The old rows are hidden and deleted, never unparented: a widget
        # given setParent(None) is a window, and one with a show still queued
        # from being laid out flashed up on the desktop for a moment.
        while layout.count():
            item = layout.takeAt(0)
            old = item.widget()
            if old is not None:
                old.hide()
                old.deleteLater()
        rows: list[RecentRow] = []
        for path in paths:
            if projects:
                kind, name = "project", path.stem
                gone = not path.is_file()
            else:
                kind = "model" if path.suffix.lower() in (".evx", ".fmdl") \
                    else "script"
                name, gone = path.name, False
            row = RecentRow(path, name, kind, gone, box)
            row.clicked.connect(lambda _checked=False, p=path: opener(p))
            layout.addWidget(row)
            rows.append(row)
        column = max((row.name_width() for row in rows), default=0)
        for row in rows:
            row.set_name_column(column)
        return rows

    def _restyle(self) -> None:
        colour = theme.tokens().hold_ink
        for label in (self.numerator_error, self.denominator_error):
            label.setStyleSheet(f"color: {colour};")

    def _on_theme(self, _tokens=None) -> None:
        self._restyle()
        self._redraw_pictures()

    def _redraw_pictures(self, *_ignored) -> None:
        """Draw every picture again (a new theme or block style)."""
        for card in self.cards:
            card.drawn_for = None
        self._pictures_pending = list(self.cards)
        self._schedule_pictures()

    # ── the example pictures, one per turn of the event loop ──

    def _wanted(self, card: ExampleCard) -> tuple:
        return (card.picture_size().width(), card.picture_size().height(),
                round(card.devicePixelRatioF(), 3), theme.tokens().name)

    def _picture_resized(self, card: ExampleCard) -> None:
        drawn = card.drawn_for
        size = card.picture_size()
        if drawn is not None and drawn[2:] == self._wanted(card)[2:] and (
                abs(drawn[0] - size.width()) < REDRAW_STEP
                and abs(drawn[1] - size.height()) < REDRAW_STEP):
            return
        if card not in self._pictures_pending:
            self._pictures_pending.append(card)
        self._schedule_pictures()

    def _schedule_pictures(self) -> None:
        if self._pictures_pending and not self._drawing and self.isVisible():
            self._drawing = True
            QTimer.singleShot(0, self, self._draw_next_picture)

    def _draw_one(self, card: ExampleCard) -> None:
        if not self._listening_to_shapes:
            # The block style (Preferences, classic boxes) changes the
            # pictures too. Connected on first use, so the page costs the
            # start-up nothing; a bound method, so it goes with the page.
            from .sim import shapes
            shapes.notifier().changed.connect(self._redraw_pictures)
            self._listening_to_shapes = True
        size = card.picture_size()
        if size.width() < 8 or size.height() < 8:
            return
        wanted = self._wanted(card)
        card.set_picture(thumbnail(card.example, size, wanted[2]))
        card.drawn_for = wanted

    def _draw_next_picture(self) -> None:
        self._drawing = False
        if not self._pictures_pending or not self.isVisible():
            return
        self._draw_one(self._pictures_pending.pop(0))
        self._schedule_pictures()

    def render_pictures(self) -> None:
        """Draw every picture now (what the timer does, one at a time)."""
        while self._pictures_pending:
            self._draw_one(self._pictures_pending.pop(0))

    # ── what the controls do ──────────────────────────────────

    @staticmethod
    def _show_error(label: QLabel, text: str) -> None:
        label.setText(text)
        label.setVisible(bool(text))

    @staticmethod
    def _text_of(edit: QLineEdit) -> str:
        """What the field holds, or the example it shows when it is empty: the
        grey example looks like a value, so Analyse on a fresh page uses it."""
        return edit.text() if edit.text().strip() else edit.placeholderText()

    def analyse(self) -> bool:
        """*Analyse*: G(s) from the two fields, then the Analyse workspace.
        A mistake is shown under the fraction and nothing changes."""
        from ..core.tf_utils import from_coefficients
        problems = {self.numerator_error: "", self.denominator_error: ""}
        num = den = None
        try:
            num = parse_coefficients(self._text_of(self.numerator), "Numerator")
        except ValueError as exc:
            problems[self.numerator_error] = str(exc)
        try:
            den = parse_coefficients(self._text_of(self.denominator), "Denominator")
        except ValueError as exc:
            problems[self.denominator_error] = str(exc)
        tf = None
        if num is not None and den is not None:
            try:
                tf = _build(num, den, from_coefficients)
            except ValueError as exc:
                problems[self.denominator_error] = str(exc)
        for label, text in problems.items():
            self._show_error(label, text)
        if tf is None:
            return False
        self._window.begin_with(tf)
        return True

    def _load_preset(self, method: str) -> None:
        self._window.apply_preset(method)

    def _open_example(self, example: Example) -> None:
        self._window.open_example(example)

    def _new_project(self) -> None:
        if self._window.new_project():
            self._leave()

    def _open_project(self) -> None:
        if self._window.open_project_dialog():
            self._leave()

    def _open_recent_project(self, path: Path) -> None:
        if not path.is_file():
            self._recents.remove(path)
            self.refresh()
            self._window.statusBar().showMessage(
                f"{path.name} was not found, so it was removed from the "
                f"list", 6000)
            return
        if self._window.open_recent(path):
            self._leave()

    def _open_recent_file(self, path: Path) -> None:
        self._window.open_recent(path)
        self.refresh()

    def _leave(self) -> None:
        """A project opened from here: Start is done, unless the project's
        own workspace took over."""
        from .workspace import Workspace
        if self._window.current_workspace is Workspace.START:
            self._window.show_workspace(Workspace.ANALYSE)

    def _open_whats_new(self) -> None:
        self._open_url(QUrl(PATCH_NOTES_URL.format(version=__version__)))
