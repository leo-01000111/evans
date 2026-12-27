"""
The block inspector: parameters with the diagram still visible.

Block parameters used to be a modal dialog on double-click, which meant you
could not see the block you were editing, could not compare two blocks, and
could not change a gain and watch the wire highlighting at the same time.
A modal dialog is the right shape for a decision; it is the wrong shape for
tuning.

The inspector edits the *selected* block and applies through the same undo
command the dialog used, so an edit made here is undoable in the same way and
is validated on a throwaway instance before the live block is touched.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..design import NORMAL, TIGHT, EmptyState, PanelHeader
from .params import ParamForm, shown_params


class _FormArea(QScrollArea):
    """
    As tall as the form in it, so Apply sits right below the last field; it
    scrolls when the panel is shorter than that. A message fills the panel.
    """

    def setWidget(self, widget: QWidget) -> None:   # noqa: N802 (Qt API)
        fills = isinstance(widget, EmptyState)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding
                           if fills else QSizePolicy.Maximum)
        super().setWidget(widget)
        self.setFocusPolicy(Qt.NoFocus)
        self.updateGeometry()

    def sizeHint(self) -> QSize:                    # noqa: N802 (Qt API)
        form = self.widget()
        if form is None:
            return super().sizeHint()
        height = form.sizeHint().height()
        if form.hasHeightForWidth():
            height = max(form.heightForWidth(self.viewport().width()),
                         form.minimumSizeHint().height())
        return QSize(form.sizeHint().width(), height)

    def resizeEvent(self, event) -> None:           # noqa: N802 (Qt API)
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.updateGeometry()

    def eventFilter(self, obj, event) -> bool:      # noqa: N802 (Qt API)
        if event.type() == QEvent.LayoutRequest and obj is self.widget():
            self.updateGeometry()
        return super().eventFilter(obj, event)


class BlockInspector(QWidget):
    """Parameters for whichever block is selected."""

    #: ``(block_id, {name: value})`` — the canvas turns it into an undoable
    #: command, so the inspector never edits a block directly.
    apply_requested = Signal(str, dict)
    #: The user pressed "Tune…" on a PID; the canvas owns the loop, so it
    #: does the linearising and opens the dialog.
    tune_requested = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.block_id: str | None = None
        self._form: ParamForm | None = None
        #: True while a run locks the model: the form can be read, not used.
        self._read_only = False
        #: The parameters the form was filled from, and whether it is the
        #: one applying them.
        self._shown: dict = {}
        self._applying = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(NORMAL, NORMAL, NORMAL, NORMAL)
        outer.setSpacing(TIGHT)

        self.header = PanelHeader("Properties")
        outer.addWidget(self.header)

        self._scroll = _FormArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.NoFrame)
        outer.addWidget(self._scroll)

        self._apply = QPushButton("Apply")
        self._apply.setToolTip("Apply these parameters (undoable)")
        self._apply.clicked.connect(self.commit)
        self._apply.setEnabled(False)
        outer.addWidget(self._apply)

        self._tune = QPushButton("Tune…")
        self._tune.setToolTip(
            "Tune this PID against the plant it drives, read from the diagram")
        self._tune.clicked.connect(
            lambda: self.block_id and self.tune_requested.emit(self.block_id))
        outer.addWidget(self._tune)

        self._status = QLabel("")
        self._status.setWordWrap(True)
        self._status.setStyleSheet("color: palette(mid);")
        outer.addWidget(self._status)
        outer.addStretch()           # room to spare goes below the buttons

        self.clear()

    # ── contents ────────────────────────────────────────────────

    def clear(self) -> None:
        self.block_id = None
        self._form = None
        self._apply.setEnabled(False)
        self._tune.setVisible(False)
        self.header.set_subtitle("")
        self._scroll.setWidget(EmptyState(
            "No block selected",
            "Click a block on the canvas to edit its parameters."))
        self._status.clear()

    def show_block(self, block) -> None:
        """Rebuild the form for ``block``."""
        if block is None:
            self.clear()
            return
        self.block_id = block.block_id
        self.header.set_subtitle(f"{block.type_name} · {block.block_id}")
        self._form = ParamForm(block)
        self._shown = shown_params(block)
        self._tune.setVisible(block.type_name == "PID")
        if not block.params_spec:
            self._scroll.setWidget(EmptyState(
                f"{block.type_name} has no parameters",
                block.description))
            self._apply.setEnabled(False)
            return
        self._scroll.setWidget(self._form)
        self._apply.setEnabled(not self._read_only)
        self._form.setEnabled(not self._read_only)
        self._status.clear()

    def sync(self, model) -> None:
        """
        Follow the model after it changed: undo, redo and console edits
        replace the block or its values. What is typed but not applied is
        kept while the block's own parameters stay the same.
        """
        if self.block_id is None or self._form is None:
            return
        if self.block_id not in model.blocks:
            self.clear()
            return
        block = model.block(self.block_id)
        same_type = block.type_name == self._form.block.type_name
        if self._applying or (same_type
                              and shown_params(block) == self._shown):
            self._form.block = block
            self._shown = shown_params(block)
        else:
            self.show_block(block)

    def set_read_only(self, read_only: bool) -> None:
        """Lock the form and its buttons (a simulation is running)."""
        self._read_only = read_only
        if self._form is not None:
            self._form.setEnabled(not read_only)
        has_form = self._form is not None and self.block_id is not None
        self._apply.setEnabled(has_form and not read_only
                               and self._scroll.widget() is self._form)
        self._tune.setEnabled(not read_only)
        self._status.setText(
            "Locked while a simulation is running." if read_only else "")

    # ── applying ────────────────────────────────────────────────

    def keyPressEvent(self, event) -> None:       # noqa: N802 (Qt API)
        """
        Return applies, from any one-line field: they pass the key on. In a
        box of several lines it is a new line.
        """
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if self._tune.hasFocus():
                self._tune.click()
            else:
                self.commit()
            event.accept()
            return
        super().keyPressEvent(event)

    def commit_edits(self) -> str:
        """
        Apply what was typed and not applied yet, before the model is used.
        Returns what is wrong with it, or nothing.
        """
        if self._form is None or self._read_only or not self._form.edited:
            return ""
        self.commit()
        return f"{self.block_id}: {self._form.error}" \
            if self._form is not None and self._form.error else ""

    def commit(self) -> bool:
        """Validate and hand the changes to the canvas. True if applied."""
        if self._form is None or self.block_id is None or self._read_only:
            return False
        changes = self._form.commit()
        if changes is None:
            self._status.setText("")
            return False
        if not changes:
            self._status.setText("No changes.")
            return False
        self._applying = True
        try:
            self.apply_requested.emit(self.block_id, changes)
        finally:
            self._applying = False
        self._form.mark_applied()
        self._status.setText(
            f"Applied {', '.join(sorted(changes))}.")
        return True
