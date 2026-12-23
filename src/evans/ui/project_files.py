"""
The open project as the window sees it: where file dialogs start, and the
Console side panel's *Files* tab.

The project itself (``evans/project.py``) is Qt-free; this is the Qt side.
The window tells this module which project is open (`set_project`) so a
file dialog anywhere can start in the project's matching subfolder
(`dialog_folder`) without each dialog's owner being handed the project.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import (
    QDir,
    QModelIndex,
    QSortFilterProxyModel,
    Qt,
    QUrl,
    Signal,
)
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileSystemModel,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from .. import project as projects
from .design import NORMAL, TIGHT

_current: projects.Project | None = None


def set_project(project: projects.Project | None) -> None:
    global _current
    _current = project


def current() -> projects.Project | None:
    return _current


def moved(path, old: Path, new: Path) -> Path | None:
    """Where ``path`` went when ``old`` (a file or folder) became ``new``;
    None if it was not ``old`` or inside it."""
    if path is None:
        return None
    path, old = Path(path).resolve(), Path(old).resolve()
    if not path.is_relative_to(old):
        return None
    return Path(new).resolve() / path.relative_to(old)


def dialog_folder(kind: str, own: Path | str | None = None) -> str:
    """
    Where a file dialog for ``kind`` (``models``, ``scripts``, ``figures``,
    ``data``) starts. A document with a file of its own starts beside it,
    as before; otherwise, with a project open, in the project's subfolder
    (the root if that is gone); otherwise wherever Qt starts (``""``).
    ``own`` may be a file or a folder.
    """
    if own:
        own = Path(own)
        return str(own if own.is_dir() else own.parent)
    if _current is not None:
        return str(_current.subfolder(kind))
    return ""


def dialog_start(kind: str, name: str, own: Path | None = None) -> str:
    """A save dialog's starting file: ``name`` in `dialog_folder`."""
    if own is not None:
        return str(own)
    folder = dialog_folder(kind)
    return str(Path(folder) / name) if folder else name


class _NoDotFolders(QSortFilterProxyModel):
    """Leaves out ``.git`` and the like, which Windows does not count as
    hidden, and ``__pycache__``."""

    def filterAcceptsRow(self, row, parent) -> bool:      # noqa: N802 (Qt API)
        index = self.sourceModel().index(row, 0, parent)
        name = self.sourceModel().fileName(index)
        return not (name.startswith(".") or name == "__pycache__")


class ProjectFilesPanel(QWidget):
    """
    The project folder as a tree, name column only, dot-folders hidden.
    With no project open it says so and offers to make or open one.
    """

    #: A file to open where it belongs (the window's `open_recent`).
    open_requested = Signal(Path)
    new_project_requested = Signal()
    open_project_requested = Signal()
    #: A new, empty file the panel created (a script or a model) to open.
    created = Signal(Path)
    #: A file or folder renamed here (old, new), or moved to the recycle bin:
    #: the open documents follow.
    renamed = Signal(Path, Path)
    deleted = Signal(Path)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setAccessibleName("Project files")
        self._project: projects.Project | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._stack = QStackedWidget()
        layout.addWidget(self._stack)

        # The empty state.
        empty = QWidget()
        empty_layout = QVBoxLayout(empty)
        empty_layout.setContentsMargins(TIGHT, NORMAL, TIGHT, TIGHT)
        empty_layout.setSpacing(NORMAL)
        self._empty_label = QLabel("No project open")
        self._empty_label.setObjectName("filesEmpty")
        self._empty_label.setWordWrap(True)
        empty_layout.addWidget(self._empty_label)
        buttons = QHBoxLayout()
        buttons.setSpacing(TIGHT)
        self.new_button = QPushButton("New project…")
        self.new_button.setAccessibleName("New project")
        self.new_button.clicked.connect(self.new_project_requested)
        self.open_button = QPushButton("Open project…")
        self.open_button.setAccessibleName("Open project")
        self.open_button.clicked.connect(self.open_project_requested)
        buttons.addWidget(self.new_button)
        buttons.addWidget(self.open_button)
        buttons.addStretch(1)
        empty_layout.addLayout(buttons)
        empty_layout.addStretch(1)
        self._stack.addWidget(empty)

        # The tree.
        self.model = QFileSystemModel(self)
        # Hidden files (dot-folders on Unix, .git) are left out by the filter;
        # NoDotAndDotDot keeps "." and ".." out of every folder.
        self.model.setFilter(QDir.AllEntries | QDir.NoDotAndDotDot
                             | QDir.AllDirs)
        self.model.setReadOnly(True)
        self._proxy = _NoDotFolders(self)
        self._proxy.setSourceModel(self.model)
        self.tree = QTreeView()
        self.tree.setAccessibleName("Project folder")
        self.tree.setModel(self._proxy)
        self.tree.setHeaderHidden(True)
        for column in range(1, self.model.columnCount()):
            self.tree.hideColumn(column)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._context_menu)
        self.tree.doubleClicked.connect(self._on_double_click)
        self._stack.addWidget(self.tree)
        #: Folders read and found empty (see ``_on_loaded``).
        self._empty: set[str] = set()
        self.model.directoryLoaded.connect(self._on_loaded)
        self.tree.expanded.connect(self._on_expanded)

    def _on_loaded(self, path: str) -> None:
        """
        A folder that turns out empty is closed again and drawn without an
        arrow. The tree decided the folder had children before it was read
        (so it showed an arrow); once expanded, an empty one kept the open
        arrow with nothing to collapse. Laying out again asks the model anew.
        """
        index = self._proxy.mapFromSource(self.model.index(path))
        if not index.isValid() or self._proxy.rowCount(index) > 0:
            return
        if self.tree.isExpanded(index):
            self.tree.collapse(index)
        self.tree.doItemsLayout()

    def _on_expanded(self, index: QModelIndex) -> None:
        """Opening a folder already read and found empty closes it again."""
        path = self.model.filePath(self._proxy.mapToSource(index))
        if path in self._empty and self._proxy.rowCount(index) == 0:
            self.tree.collapse(index)

    # ── which project ─────────────────────────────────────────

    @property
    def project(self) -> projects.Project | None:
        return self._project

    def set_project(self, project: projects.Project | None) -> None:
        self._project = project
        if project is None:
            self._stack.setCurrentIndex(0)
            return
        root = str(project.root)
        self.model.setRootPath(root)
        self.tree.setRootIndex(
            self._proxy.mapFromSource(self.model.index(root)))
        self._stack.setCurrentIndex(1)

    def path_at(self, index: QModelIndex) -> Path | None:
        """The file at a row of the tree (an index of the tree's model)."""
        if not index.isValid():
            return None
        return Path(self.model.filePath(self._proxy.mapToSource(index)))

    def _on_double_click(self, index: QModelIndex) -> None:
        path = self.path_at(index)
        if path is not None and path.is_file():
            self.open_requested.emit(path)

    # ── the context menu ──────────────────────────────────────

    def _target_folder(self, path: Path | None) -> Path:
        if path is None:
            return self._project.root if self._project else Path.cwd()
        return path if path.is_dir() else path.parent

    def menu_for(self, path: Path | None) -> QMenu:
        """The context menu for ``path`` (``None``: the folder's background)."""
        menu = QMenu(self)
        if path is not None:
            if path.is_file():
                menu.addAction("Open", lambda: self.open_requested.emit(path))
            menu.addAction("Reveal in the file manager",
                           lambda: self.reveal(path))
            menu.addAction("Rename…", lambda: self.rename(path))
            menu.addAction("Delete…", lambda: self.delete(path))
            menu.addSeparator()
        folder = self._target_folder(path)
        menu.addAction("New script…", lambda: self.new_script(folder))
        menu.addAction("New model…", lambda: self.new_model(folder))
        menu.addAction("New folder…", lambda: self.new_folder(folder))
        return menu

    def _context_menu(self, point) -> None:
        if self._project is None:
            return
        path = self.path_at(self.tree.indexAt(point))
        self.menu_for(path).exec(self.tree.viewport().mapToGlobal(point))

    # Asking the user goes through these, so the tests can answer.

    def _ask_name(self, title: str, label: str, text: str = "") -> str | None:
        name, ok = QInputDialog.getText(self, title, label, text=text)
        name = name.strip()
        return name if ok and name else None

    def _ask_delete(self, path: Path) -> bool:
        what = "folder" if path.is_dir() else "file"
        return QMessageBox.question(
            self, f"Delete {what}?",
            f"Move {path.name} to the recycle bin?") == QMessageBox.Yes

    def _say(self, title: str, text: str) -> None:
        QMessageBox.warning(self, title, text)

    # The actions.

    @staticmethod
    def reveal(path: Path) -> None:
        folder = path if path.is_dir() else path.parent
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def rename(self, path: Path) -> Path | None:
        name = self._ask_name("Rename", "New name:", path.name)
        if name is None or name == path.name:
            return None
        target = path.with_name(name)
        if target.exists():
            self._say("Rename", f"{name} already exists.")
            return None
        try:
            path.rename(target)
        except OSError as exc:
            self._say("Rename", str(exc))
            return None
        self.renamed.emit(path, target)
        return target

    def delete(self, path: Path) -> bool:
        """To the recycle bin where there is one; asks first."""
        if not self._ask_delete(path):
            return False
        from PySide6.QtCore import QFile
        if QFile.moveToTrash(str(path)):
            self.deleted.emit(path)
            return True
        self._say("Delete", f"{path.name} could not be moved to the "
                  "recycle bin, so it was left where it is.")
        return False

    def _new_file(self, folder: Path, title: str, suffix: str,
                  default: str) -> Path | None:
        name = self._ask_name(title, "Name:", default)
        if name is None:
            return None
        if not name.lower().endswith(suffix):
            name += suffix
        target = folder / name
        if target.exists():
            self._say(title, f"{name} already exists.")
            return None
        return target

    def new_script(self, folder: Path) -> Path | None:
        target = self._new_file(folder, "New script", ".m", "untitled")
        if target is None:
            return None
        try:
            target.write_text("", encoding="utf-8")
        except OSError as exc:
            self._say("New script", str(exc))
            return None
        self.created.emit(target)
        return target

    def new_model(self, folder: Path) -> Path | None:
        from ..sim.model import SUFFIX, SimModel
        target = self._new_file(folder, "New model", SUFFIX, "untitled")
        if target is None:
            return None
        try:
            SimModel(target.stem).save(target)
        except OSError as exc:
            self._say("New model", str(exc))
            return None
        self.created.emit(target)
        return target

    def new_folder(self, folder: Path) -> Path | None:
        name = self._ask_name("New folder", "Name:", "New folder")
        if name is None:
            return None
        target = folder / name
        try:
            target.mkdir()
        except OSError as exc:
            self._say("New folder", str(exc))
            return None
        return target
