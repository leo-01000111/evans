"""
The Start page: where Evans opens, and a fourth workspace on the rail.

One scrollable column, at most 880 px wide and centred, with everything a
session begins from: a transfer function typed in, the projects and files
last used, the example models, the preset plants and a few links. It has no
side panel, no undo stack and an empty bottom bar, and it computes nothing:
every control hands over to the window (`MainWindow.begin_with`,
`open_project`, `open_example`, ...), which goes to the workspace that does
the work.

The page is wide enough for two columns at 900 px and over, and stacks to
one under that. Cards are rectangles with the 2 px frame; colours and fonts
come from :mod:`.theme`, spacing from :mod:`.design`.

The example pictures are the Model canvas's own diagram export
(:func:`.sim.export.scene_pixmap`), drawn once per example and theme and kept
in memory. They are drawn one per event-loop turn after the page is first
shown, so they never hold up the window opening.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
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
from .persist import RecentFiles

#: The widest the column gets; the page centres it.
COLUMN_WIDTH = 880
#: Under this page width everything stacks into one column.
NARROW_BELOW = 900
#: How many projects and files are listed.
RECENT_LIMIT = 8
#: An example's picture.
THUMB_SIZE = QSize(240, 120)

#: Where "What is new" goes: the site's patch notes, at this version.
PATCH_NOTES_URL = "https://www.leongorecki.eu/evans/patch-notes.html#v{version}"


# ── Reading a transfer function ───────────────────────────────

def parse_coefficients(text: str, what: str) -> list[float]:
    """
    The numbers in ``text``, separated by spaces or commas, highest power
    first. Raises ValueError whose message says what is wrong and gives an
    example, ready to show under the field.
    """
    example = "Type the coefficients, highest power first, as in 1 or 1 2 4."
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

#: (example file, theme ground) -> picture, or None when it failed to draw.
_THUMBNAILS: dict[tuple[str, str], QPixmap | None] = {}


def thumbnail(example: Example) -> QPixmap | None:
    """
    The example's diagram at 240x120 in the current theme, drawn on first
    use and kept. None when it cannot be drawn (the card then has no
    picture).
    """
    key = (example.file, theme.tokens().ground)
    if key in _THUMBNAILS:
        return _THUMBNAILS[key]
    picture: QPixmap | None
    try:
        from ..sim.model import SimModel
        from .sim.canvas import SimCanvas
        from .sim.export import scene_pixmap
        canvas = SimCanvas(SimModel.load(example.path))
        try:
            picture = scene_pixmap(canvas._scene, THUMB_SIZE)
        finally:
            canvas.deleteLater()
    except Exception:       # noqa: BLE001 - a bad picture must not stop the page
        picture = None
    _THUMBNAILS[key] = picture
    return picture


# ── Pieces ────────────────────────────────────────────────────

class ExampleCard(QFrame):
    """A rectangle in the 2 px frame: picture, title, summary. A click, or
    Enter or Space with the card focused, opens the example."""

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
        column = QVBoxLayout(self)
        column.setContentsMargins(NORMAL, NORMAL, NORMAL, NORMAL)
        column.setSpacing(TIGHT)

        self.picture = QLabel()
        self.picture.setFixedSize(THUMB_SIZE)
        self.picture.setAlignment(Qt.AlignCenter)
        column.addWidget(self.picture)
        self.has_picture = False

        self.title = QLabel(example.title)
        self.title.setFont(theme.ui_font(10, 700))
        self.title.setWordWrap(True)
        column.addWidget(self.title)

        self.summary = QLabel(example.summary)
        self.summary.setWordWrap(True)
        self.summary.setForegroundRole(QPalette.Mid)        # ink_muted
        column.addWidget(self.summary)
        column.addStretch()

    def set_picture(self, picture: QPixmap | None) -> None:
        if picture is None:
            self.picture.hide()                 # a card without a picture
            self.has_picture = False
            return
        self.picture.setPixmap(picture)
        self.picture.show()
        self.has_picture = True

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


class _Column(QWidget):
    """The 880 px column: a grid whose cells the page moves for one or two
    columns."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMaximumWidth(COLUMN_WIDTH)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(PANEL, PANEL, PANEL, PANEL)
        self.grid.setHorizontalSpacing(SECTION)
        self.grid.setVerticalSpacing(SECTION)


def _flat_button(text: str, name: str | None = None) -> QPushButton:
    button = QPushButton(text)
    button.setFlat(True)
    button.setAccessibleName(name or text)
    button.setCursor(Qt.PointingHandCursor)
    return button


# ── The page ──────────────────────────────────────────────────

class StartPage(QScrollArea):
    """The Start workspace. ``window`` is the MainWindow it hands over to."""

    def __init__(self, window, parent=None) -> None:
        super().__init__(parent)
        self._window = window
        self._recents: RecentFiles = window.recent_files
        self._narrow = False
        self._pictures_pending: list[ExampleCard] = []
        self._open_url = QDesktopServices.openUrl      # tests replace it
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setAccessibleName("Start page")

        content = QWidget()
        row = QHBoxLayout(content)
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch(1)
        self._column = _Column()
        row.addWidget(self._column, 100)
        row.addStretch(1)
        self.setWidget(content)

        self._build_title()
        self._build_begin()
        self._build_projects()
        self._build_files()
        self._build_examples()
        self._build_presets()
        self._build_links()
        for card in (self._begin, self._projects, self._files, self._presets):
            card.layout().addStretch(1)      # content at the top of the card
        self._reflow()
        self.refresh()
        theme.notifier().changed.connect(self._on_theme)

    # ── building ──────────────────────────────────────────────

    def _build_title(self) -> None:
        self._title_row = QWidget()
        row = QHBoxLayout(self._title_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(NORMAL)
        plate = QLabel()
        plate.setFixedSize(40, 40)
        plate.setPixmap(iconset.app_icon().pixmap(40, 40))
        plate.setAccessibleName("Evans")
        row.addWidget(plate)
        name = QLabel("Evans")
        name.setFont(theme.title_font(20))
        row.addWidget(name)
        version = QLabel(f"version {__version__}")
        version.setFont(theme.data_font(9.5))
        version.setForegroundRole(QPalette.Mid)             # ink_muted
        version.setAccessibleName("Version")
        row.addWidget(version, alignment=Qt.AlignBottom)
        row.addStretch()

    def _build_begin(self) -> None:
        card = SectionCard("Begin with a transfer function")
        self._begin = card
        hint = QLabel("G(s) = numerator / denominator, coefficients from "
                      "the highest power down.")
        hint.setWordWrap(True)
        hint.setForegroundRole(QPalette.Mid)
        card.add(hint)

        def field(label: str, example: str):
            caption = QLabel(label)
            caption.setFont(theme.label_font())
            caption.setForegroundRole(QPalette.Mid)
            card.add(caption)
            edit = QLineEdit()
            edit.setPlaceholderText(example)
            edit.setFont(theme.data_font(10))
            edit.setAccessibleName(label)
            card.add(edit)
            error = QLabel()
            error.setWordWrap(True)
            error.setAccessibleName(f"{label} error")
            error.hide()
            card.add(error)
            return edit, error

        self.numerator, self.numerator_error = field("Numerator", "1")
        self.denominator, self.denominator_error = field("Denominator",
                                                         "1 2 4")
        self.analyse_button = QPushButton("Analyse")
        self.analyse_button.setProperty("role", "primary")
        self.analyse_button.setAccessibleName("Analyse this transfer function")
        self.analyse_button.setToolTip(
            "Make this G(s) and open the Analyse workspace")
        self.analyse_button.setDefault(True)
        buttons = QHBoxLayout()
        buttons.addWidget(self.analyse_button)
        buttons.addStretch()
        card.body.addLayout(buttons)
        self.analyse_button.clicked.connect(self.analyse)
        self.numerator.returnPressed.connect(self.analyse)
        self.denominator.returnPressed.connect(self.analyse)
        self.numerator.textEdited.connect(
            lambda _t: self._show_error(self.numerator_error, ""))
        self.denominator.textEdited.connect(
            lambda _t: self._show_error(self.denominator_error, ""))

    def _build_projects(self) -> None:
        card = SectionCard("Projects")
        self._projects = card
        buttons = QHBoxLayout()
        buttons.setSpacing(NORMAL)
        self.new_project_button = QPushButton("New project…")
        self.open_project_button = QPushButton("Open project…")
        for button in (self.new_project_button, self.open_project_button):
            button.setAccessibleName(button.text().rstrip("…"))
            buttons.addWidget(button)
        buttons.addStretch()
        card.body.addLayout(buttons)
        self.new_project_button.clicked.connect(self._new_project)
        self.open_project_button.clicked.connect(self._open_project)
        self._project_list = QVBoxLayout()
        self._project_list.setSpacing(TIGHT)
        card.body.addLayout(self._project_list)
        self._project_empty = QLabel("No recent projects.")
        self._project_empty.setForegroundRole(QPalette.Mid)
        card.add(self._project_empty)
        #: The recent project rows now shown.
        self.project_rows: list[QPushButton] = []

    def _build_files(self) -> None:
        card = SectionCard("Recent files")
        self._files = card
        self._file_list = QVBoxLayout()
        self._file_list.setSpacing(TIGHT)
        card.body.addLayout(self._file_list)
        self._file_empty = QLabel("No recent models or scripts.")
        self._file_empty.setForegroundRole(QPalette.Mid)
        card.add(self._file_empty)
        #: The recent file rows now shown.
        self.file_rows: list[QPushButton] = []

    def _build_examples(self) -> None:
        self._examples = QWidget()
        column = QVBoxLayout(self._examples)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(NORMAL)
        heading = QLabel("Examples")
        heading.setFont(theme.title_font(11))
        column.addWidget(heading)
        self._example_grid = QGridLayout()
        self._example_grid.setSpacing(NORMAL)
        column.addLayout(self._example_grid)
        self.cards: list[ExampleCard] = []
        for example in examples():
            card = ExampleCard(example)
            card.clicked.connect(lambda e=example: self._open_example(e))
            self.cards.append(card)
        self._pictures_pending = list(self.cards)

    def _build_presets(self) -> None:
        card = SectionCard("Preset plants")
        self._presets = card
        self._preset_grid = QGridLayout()
        self._preset_grid.setSpacing(NORMAL)
        card.body.addLayout(self._preset_grid)
        self.preset_buttons: list[QPushButton] = []
        for label, method in self._window._PRESETS:
            button = QPushButton(label)
            button.setAccessibleName(f"Preset plant: {label}")
            button.setToolTip("Load this plant and open the Analyse workspace")
            button.clicked.connect(
                lambda _checked=False, m=method: self._load_preset(m))
            self.preset_buttons.append(button)

    def _build_links(self) -> None:
        self._links = QWidget()
        row = QHBoxLayout(self._links)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(NORMAL)
        self.docs_button = _flat_button("Documentation")
        self.shortcuts_button = _flat_button("Keyboard shortcuts")
        self.new_button = _flat_button(f"What is new in {__version__}")
        for button in (self.docs_button, self.shortcuts_button,
                       self.new_button):
            row.addWidget(button)
        row.addStretch()
        self.docs_button.clicked.connect(self._window.open_documentation)
        self.shortcuts_button.clicked.connect(self._window.show_shortcuts)
        self.new_button.clicked.connect(self._open_whats_new)

    # ── layout: one column or two ─────────────────────────────

    def _reflow(self) -> None:
        """Put the sections in the grid for the width the page has now."""
        grid = self._column.grid
        for widget in (self._title_row, self._begin, self._projects,
                       self._files, self._examples, self._presets,
                       self._links):
            grid.removeWidget(widget)
        if self._narrow:
            for row, widget in enumerate((
                    self._title_row, self._begin, self._projects, self._files,
                    self._examples, self._presets, self._links)):
                grid.addWidget(widget, row, 0, 1, 2)
        else:
            grid.addWidget(self._title_row, 0, 0, 1, 2)
            grid.addWidget(self._begin, 1, 0, 1, 2)
            grid.addWidget(self._projects, 2, 0)
            grid.addWidget(self._files, 2, 1)
            grid.addWidget(self._examples, 3, 0, 1, 2)
            grid.addWidget(self._presets, 4, 0, 1, 2)
            grid.addWidget(self._links, 5, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        grid.setRowStretch(6, 1)
        self._reflow_grids()

    def _reflow_grids(self) -> None:
        """The example cards and the presets: two columns, or one."""
        columns = 1 if self._narrow else 2
        for grid, widgets in ((self._example_grid, self.cards),
                              (self._preset_grid, self.preset_buttons)):
            for widget in widgets:
                grid.removeWidget(widget)
            for index, widget in enumerate(widgets):
                grid.addWidget(widget, index // columns, index % columns)
            for column in range(2):
                grid.setColumnStretch(column, 1 if column < columns else 0)

    @property
    def narrow(self) -> bool:
        """Whether the page is stacked in one column."""
        return self._narrow

    def resizeEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().resizeEvent(event)
        narrow = self.viewport().width() < NARROW_BELOW
        if narrow != self._narrow:
            self._narrow = narrow
            self._reflow()

    # ── showing ───────────────────────────────────────────────

    def showEvent(self, event) -> None:  # noqa: N802 (Qt API)
        super().showEvent(event)
        self.refresh()
        if self._pictures_pending:
            QTimer.singleShot(0, self._draw_next_picture)

    def refresh(self) -> None:
        """Re-read the recent projects and files; restyle the text."""
        self._restyle()
        stored = self._recents.stored()
        projects = [p for p in stored
                    if p.suffix.lower() == ".evproj"][:RECENT_LIMIT]
        files = [p for p in stored if p.suffix.lower() != ".evproj"
                 and p.is_file()][:RECENT_LIMIT]
        self.project_rows = self._fill(self._project_list, projects,
                                       self._open_recent_project, True)
        self.file_rows = self._fill(self._file_list, files,
                                    self._open_recent_file, False)
        self._project_empty.setVisible(not projects)
        self._file_empty.setVisible(not files)

    def _fill(self, layout: QVBoxLayout, paths: list[Path], opener,
              mark_missing: bool) -> list[QPushButton]:
        while layout.count():
            item = layout.takeAt(0)
            old = item.widget()
            if old is not None:
                old.setParent(None)                 # gone now, not next turn
                old.deleteLater()
        rows: list[QPushButton] = []
        tokens = theme.tokens()
        for path in paths:
            gone = mark_missing and not path.is_file()
            holder = QWidget()
            lines = QVBoxLayout(holder)
            lines.setContentsMargins(0, 0, 0, 0)
            lines.setSpacing(0)
            button = _flat_button(path.stem if mark_missing else path.name,
                                  f"Open {path.name}")
            button.setToolTip(str(path))
            button.setStyleSheet("text-align: left;")
            button.setProperty("path", str(path))
            button.setProperty("missing", gone)
            button.clicked.connect(
                lambda _checked=False, p=path: opener(p))
            lines.addWidget(button)
            folder = QLabel(f"{path.parent}   ·   not found" if gone
                            else str(path.parent))
            folder.setFont(theme.data_font(8))
            folder.setContentsMargins(NORMAL, 0, 0, 0)
            if gone:
                folder.setStyleSheet(f"color: {self._hold(tokens)};")
            else:
                folder.setForegroundRole(QPalette.Mid)     # ink_muted
            folder.setWordWrap(True)
            lines.addWidget(folder)
            layout.addWidget(holder)
            rows.append(button)
        return rows

    @staticmethod
    def _hold(tokens) -> str:
        return tokens.hold_ink

    def _restyle(self) -> None:
        colour = self._hold(theme.tokens())
        for label in (self.numerator_error, self.denominator_error):
            label.setStyleSheet(f"color: {colour};")

    def _on_theme(self, _tokens=None) -> None:
        self.refresh()
        for card in self.cards:                 # drawn again in the new colours
            card.picture.clear()
            card.picture.show()
        self._pictures_pending = list(self.cards)
        if self.isVisible():
            QTimer.singleShot(0, self._draw_next_picture)

    # ── the example pictures, one per turn of the event loop ──

    def _draw_next_picture(self) -> None:
        if not self._pictures_pending or not self.isVisible():
            return
        card = self._pictures_pending.pop(0)
        card.set_picture(thumbnail(card.example))
        if self._pictures_pending:
            QTimer.singleShot(0, self._draw_next_picture)

    def render_pictures(self) -> None:
        """Draw every picture now (what the timer does, one at a time)."""
        while self._pictures_pending:
            card = self._pictures_pending.pop(0)
            card.set_picture(thumbnail(card.example))

    # ── what the controls do ──────────────────────────────────

    @staticmethod
    def _show_error(label: QLabel, text: str) -> None:
        label.setText(text)
        label.setVisible(bool(text))

    def analyse(self) -> bool:
        """*Analyse*: G(s) from the two fields, then the Analyse workspace.
        A mistake is shown under its field and nothing changes."""
        from ..core.tf_utils import from_coefficients
        problems = {self.numerator_error: "", self.denominator_error: ""}
        num = den = None
        try:
            num = parse_coefficients(self.numerator.text(), "Numerator")
        except ValueError as exc:
            problems[self.numerator_error] = str(exc)
        try:
            den = parse_coefficients(self.denominator.text(), "Denominator")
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
