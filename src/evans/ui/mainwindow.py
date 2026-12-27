r"""
Main application window.
========================

::

  ┌──────────────────────────────────────────────────────────┐
  │ ▣ File Edit View Help             Evans — …          ─ □ ✕ │  title bar
  ├──────────────────────────────────────────────────────────┤
  │ G(s) = …   K₂(s) = …                  [Plant] [Edit loop] │  context bar
  ├──────────────────────────────────────────────────────────┤
  │ 📌 Snapshot  [ … ]  Restore  Delete  Compare   (hideable)│
  ├──────────────────────────────────────────────────────────┤
  │ System │ Time │ Frequency │ … │ Simulink │ Modern        │
  │                                                          │
  │                    the analysis area                     │
  ├──────────────────────────────────────────────────────────┤
  │ message                      ● stable   PM 60°  GM  ωc   │  status bar
  └──────────────────────────────────────────────────────────┘

Each workspace page is ``[content | side panel]`` (:mod:`.side_panel`), the
panel opened and closed with View ▸ Side panel (Ctrl+\). On Analyse its
*Loop* tab holds the architecture diagram and the block editor, which used
to occupy 420–760 px on every tab and then a dock left of the rail; what is
always visible instead is the context bar (what is loaded) and, in the status
bar, the stability lamp and the margins. Cedric is the last tab of every panel: one
assistant panel, moved into the workspace in view.

Geometry, each side panel (open, tab, width) and the current workspace are
saved on close and restored on launch; View ▸ Reset layout puts them back to
the defaults.

The title bar (:mod:`.titlebar`) carries the menus. On Windows it replaces
the native caption while keeping the native frame (:mod:`.winframe`), so the
window still snaps, resizes and casts its shadow; Edit ▸ Preferences turns
that off, and everywhere else the caption is the system's own.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import control as ctl
from PySide6.QtCore import QByteArray, QProcess, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QUndoGroup, QUndoStack
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMenuBar,
    QMessageBox,
    QSplitter,
    QStatusBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import project as projects
from ..console.apps import AppRequest, release_app_sink, set_app_sink
from ..core.architecture import CourseArchitecture, check_continuous
from ..core.collection import SnapshotStore, SystemCollection
from ..core.report import text_report
from ..core.session import (
    architecture_from_session,
    load_session_dict,
    session_dict,
)
from ..core.tf_utils import (
    first_order,
    second_order,
    ss_to_tf,
    unity,
)
from ..files import write_text
from ..sim.model import is_model_file, preferred_file
from . import (
    help,
    iconset,
    keys,
    persist,
    project_files,
    recovery,
    theme,
    winframe,
)
from .apps import SnapshotBar
from .assistant import AssistantPanel, LoopSource, ModelSource
from .block_editor import BlockEditor
from .console import ConsolePanel, FigureArea
from .context_bar import ContextBar
from .design import TIGHT
from .design_panel import DesignPanel
from .diagram.fixed_diagram import FixedDiagramView
from .loop_undo import ReplaceLoop
from .panes import DEFAULT_LAYOUT, LAYOUTS, PANE_KINDS, PaneGrid, Source
from .persist import RecentFiles
from .project_files import ProjectFilesPanel
from .search_field import SearchField
from .side_panel import SidePanel, page_with_panel
from .sim.sim_tab import SimTab
from .start_page import StartPage
from .tabs.modern import ModernTab
from .titlebar import TitleBar
from .unsaved import ask_overwrite, disk_bytes
from .updater import Updater
from .workspace import Workspace, WorkspaceStack

#: The Loop tab's diagram gets this share (percent) of the height the tab
#: has to spare; the rest is left below the block editor.
LOOP_DIAGRAM_SHARE = 45


#: Files the Live tab opens (an .mlx is a zip; .livem is Evans' own).
LIVE_SUFFIXES = frozenset({".mlx", ".livem"})
#: Files the operating system's default app opens: figures and documents.
OS_OPENED_SUFFIXES = frozenset({".pdf", ".png", ".svg", ".eps", ".jpg",
                                ".jpeg"})


class MainWindow(QMainWindow):

    APP_TITLE = "Evans — Classical & Modern Control"

    def __init__(self, arch: CourseArchitecture | None = None) -> None:
        super().__init__()
        self._arch = arch or CourseArchitecture(
            G  = first_order(1.0, 1.0),
            K2 = unity(),
            K1 = unity(),
            H  = unity(),
        )
        self.setWindowTitle(self.APP_TITLE)
        self.resize(1400, 850)
        #: Undo for the loop (G, K1, K2, H); the Model workspace keeps the
        #: canvas's own stack. `_loop_baseline` is the loop as last seen, so a
        #: change made by a widget that writes the architecture directly can
        #: still be recorded with the state it started from.
        self._loop_undo = QUndoStack(self)
        self._loop_undo.setUndoLimit(200)
        self._loop_baseline = session_dict(self._arch)
        #: The loop Evans opens with when nothing better is known.
        self._start_loop = self._loop_baseline
        self._undo_seen: dict = {}
        #: The open project (`open_project`), and the loop as written to its
        #: loop.json at the last save or load: the loop is unsaved while it
        #: differs. Without a project it is never asked about, but kept for
        #: the next start (`reopen_loop`).
        self._project: projects.Project | None = None
        self._loop_saved: dict | None = None
        #: loop.json's bytes as last read or written here (None: unknown).
        self._loop_on_disk: bytes | None = None
        #: Autosave for crash recovery; Preferences changes it (`set_autosave`).
        self._autosave_enabled = recovery.saved_enabled()
        self._autosave_interval = recovery.saved_interval()
        #: Preferences, built on first use (`preferences_dialog`).
        self._prefs = None
        #: The command palette and the shortcut sheet, built on first use.
        self._search = None
        self._shortcuts = None
        #: Help ▸ Report a problem, once it has been opened.
        self._report = None
        #: Snapshots are shared: the bar above the tabs, the Compare button
        #: and the console all read the same store.
        self.snapshots = SnapshotStore()
        #: Scripts and models opened or saved, for File ▸ Open recent.
        self.recent_files = RecentFiles()
        #: Unsaved scripts were settled for quitting; see `confirm_quit`.
        self._quit_confirmed = False
        # Before the menus: the title bar holds the menu bar they fill.
        self._title_bar = TitleBar(self)
        #: Help ▸ Check for updates; before the menus, which call it.
        self.updater = Updater(self)
        # Looked up at click time, not bound now, so the tests can patch them.
        self._title_bar.minimize_requested.connect(lambda: self.showMinimized())
        self._title_bar.maximize_requested.connect(
            lambda: self.toggle_maximized())
        self._title_bar.close_requested.connect(lambda: self.close())
        self.setMenuWidget(self._title_bar)
        self._native_frame = winframe.NativeFrame(self, self._title_bar)
        self._build_ui()
        self._build_menus()
        self._build_status_bar()
        self.updater.status.connect(self._status.showMessage)
        #: The one search field: in the title strip, or floating over the
        #: content where there is no integrated title bar.
        self._search_field = SearchField(self)
        self._search_field.clicked.connect(lambda: self.toggle_search())
        self.set_integrated_title_bar(
            persist.integrated_title_bar(default=winframe.supported()),
            remember=False)
        # Global, so handed back as the window goes: ``ltiview`` run after
        # it is deleted records its request instead of opening into it.
        sink = self.open_app
        set_app_sink(sink)
        self.destroyed.connect(lambda *_: release_app_sink(sink))

    # ── Title bar ─────────────────────────────────────────────

    def menuBar(self) -> QMenuBar:          # noqa: N802 (Qt API)
        """
        The menu bar inside the title bar.

        ``QMainWindow.menuBar()`` would make a new, empty one and put it in
        place of the title bar, since the menu widget is not a QMenuBar.
        """
        return self._title_bar.menu_bar

    @property
    def title_bar(self) -> TitleBar:
        return self._title_bar

    @property
    def integrated_title_bar(self) -> bool:
        """Whether the native caption is gone and our strip replaces it."""
        return self._title_bar.chrome_visible

    def toggle_maximized(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def set_integrated_title_bar(self, on: bool, *, remember: bool = True
                                 ) -> bool:
        """
        Menus and window buttons in one strip, or the system's caption.

        Only on Windows; elsewhere, or if Windows refuses, the caption stays
        and the strip is a plain menu bar. ``remember`` keeps the choice for
        the next launch. Returns whether the strip is now integrated.
        """
        if remember:
            persist.set_integrated_title_bar(on)
        active = False
        if on:
            self._title_bar.set_chrome_visible(True)
            active = self._native_frame.install()
        if not active:
            self._native_frame.uninstall()
            self._title_bar.set_chrome_visible(False)
        self._sync_preferences()
        self._search_field.place()
        return active

    def nativeEvent(self, event_type, message):   # noqa: N802 (Qt API)
        frame = getattr(self, "_native_frame", None)
        if frame is not None and frame.enabled:
            try:
                handled, result = frame.handle(int(message))
            except Exception:                       # noqa: BLE001
                # Never take the window down with us: stop handling at once,
                # and put the system caption back once this message is done.
                frame.enabled = False
                QTimer.singleShot(0, self, self._native_frame_failed)
                return False, 0
            if handled:
                return True, result
        return super().nativeEvent(event_type, message)

    def _native_frame_failed(self) -> None:
        self._native_frame.uninstall()
        self._title_bar.set_chrome_visible(False)
        self._search_field.place()
        self._status.showMessage(
            "The integrated title bar failed; using the system's instead",
            8000)

    # ── UI construction ───────────────────────────────────────

    def _build_ui(self) -> None:
        self._stack = WorkspaceStack()
        self.setCentralWidget(self._stack)
        self._stack.changed.connect(self._on_workspace_changed)
        self._stack.rail.help_requested.connect(help.open_help)
        self._stack.rail.cedric_requested.connect(
            lambda: self.set_cedric_visible(True))

        self._stack.add_page(Workspace.ANALYSE, self._build_analyse())
        # The Simulink tab becomes the Model workspace outright: it is a
        # different model with its own undo stack and file format, not another
        # view of the architecture the other panels share.
        self._sim_tab = SimTab()
        # The same project tree as the Console's, beside the properties.
        self._model_files = self._make_files_panel()
        self._sim_tab.side_panel.add_tab("files", "Files", self._model_files)
        self._sim_tab._canvas.path_changed.connect(
            lambda _path: self._sync_undo_group())
        self._stack.add_page(Workspace.MODEL, self._sim_tab)
        self._stack.add_page(Workspace.CONSOLE, self._build_console())
        # Start has no side panel (so none in `_side_panels`), no undo stack
        # and an empty bottom bar. Added last so Analyse stays the page the
        # stack opens on.
        self._start = StartPage(self)
        self._stack.add_page(Workspace.START, self._start)
        self._context.set_plant_menu(self._build_plant_menu())
        #: Each workspace's side panel; Cedric is the last tab of each.
        self._side_panels: dict[Workspace, SidePanel] = {
            Workspace.ANALYSE: self._analyse_side,
            Workspace.MODEL: self._sim_tab.side_panel,
            Workspace.CONSOLE: self._console_side,
        }
        self._build_cedric()

        # ── Connections ──
        self._diagram.block_selected.connect(self._on_block_selected)
        self._diagram.signal_selected.connect(self._on_signal_selected)
        self._diagram.architecture_changed.connect(self._on_arch_changed)
        self._editor.tf_changed.connect(self._on_tf_edited)
        self._sim_tab.linearised.connect(self._on_linearised)
        self._sim_tab.file_used.connect(self.recent_files.add)
        self._console.editor.file_used.connect(self.recent_files.add)
        # Files dropped on the window open where they belong; the canvas
        # keeps block drops for itself and hands file drops up.
        self.setAcceptDrops(True)
        self._sim_tab.files_dropped.connect(self.open_files)

    def _build_analyse(self) -> QWidget:
        central = QWidget()
        main_lay = QVBoxLayout(central)
        main_lay.setContentsMargins(0, 0, 0, 0)
        main_lay.setSpacing(TIGHT)

        # ── the model context bar ──
        #
        # What used to be a permanent 420–760 px column is now one strip. The
        # diagram and the block editor are the side panel's Loop tab, opened
        # on demand (Ctrl+\), so the analysis area gets the width instead of
        # a picture of an architecture most panes do not need.
        self._context = ContextBar(self._arch)
        self._context.edit_requested.connect(self.toggle_loop_editor)
        self._context.design_requested.connect(self.toggle_design)
        main_lay.addWidget(self._context)

        # ── the snapshot bar ──
        #
        # Above the tabs because a snapshot is of the whole architecture, not
        # of whatever panel happens to be open — taking one on the Frequency
        # tab and restoring it on the Time tab is the point.
        self._snapshot_bar = SnapshotBar(self._arch, self.snapshots)
        self._snapshot_bar.restored.connect(self._on_snapshot_restored)
        self._snapshot_bar.compare_requested.connect(self._compare_snapshots)
        self._snapshot_bar.setVisible(persist.snapshot_bar())
        # A project's loop.json keeps its snapshots: a change to them
        # makes the loop unsaved, as a change to a block does.
        self._snapshot_bar.changed.connect(self._sync_title)
        main_lay.addWidget(self._snapshot_bar)

        # The pane grid *is* the analysis area. It used to sit beside a
        # second "Tabs" view of the same widgets; every workflow that view
        # held (System, Time, Frequency, ...) is now a pane kind, so nothing
        # is reachable only from a tab bar, and tuning stays a matter of
        # watching several views move together.
        self._grid = PaneGrid(self._arch, tab_factory=self._make_tab)
        # Every plot pane's Compare menu lists the snapshots.
        self._grid.snapshots = self.snapshots
        # A deleted snapshot's curve leaves with it, before a new one can
        # take its name.
        self._snapshot_bar.changed.connect(self._refresh_compared)
        main_lay.addWidget(self._wrap_grid(), stretch=1)
        self._sync_layout_buttons()

        # ── the side panel: Loop · Design · Cedric, closed by default ──
        side = SidePanel("analyse")
        loop = side.add_tab("loop", "Loop")
        # The diagram takes about the upper 45 % of the height the panel has
        # to spare (150 px at least), the block editor sits directly under
        # it at its natural height, and the rest is left below the editor.
        self._diagram = FixedDiagramView(self._arch)
        self._diagram.setMinimumHeight(150)
        loop.layout().addWidget(self._diagram, stretch=LOOP_DIAGRAM_SHARE)
        self._editor = BlockEditor()
        loop.layout().addWidget(self._editor, stretch=0)
        loop.layout().addStretch(100 - LOOP_DIAGRAM_SHARE)
        # Gain · Compensator · PID; what the three docked apps were.
        self._design = DesignPanel(self._arch, self._apply_design)
        side.add_tab("design", "Design", self._design)
        side.set_open(False)
        self._analyse_side = side
        return page_with_panel(central, side)


    def _wrap_grid(self) -> QWidget:
        """
        The pane grid, its layout selector at the right of the top-right
        pane's header rather than on a row of its own.
        """
        selector = QWidget()
        row = QHBoxLayout(selector)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(TIGHT)
        self._layout_buttons = {}
        # Pictograms, not "Panes: 1  1 × 2  2 × 2": a pane's header has the
        # width of one pane, which with the apps docked is not much.
        for count, label, name in ((1, "1", "grid-1"), (2, "1 × 2", "grid-1x2"),
                                   (4, "2 × 2", "grid-2x2")):
            button = QToolButton()
            button.setText(label)
            iconset.bind(button, name)
            button.setToolButtonStyle(Qt.ToolButtonIconOnly)
            button.setCheckable(True)
            button.setAutoRaise(True)
            button.setToolTip(f"{label}: show {count} analysis pane"
                              f"{'s' if count > 1 else ''}")
            button.setAccessibleName(f"{count} panes")
            button.clicked.connect(
                lambda _checked=False, n=count: self.set_pane_layout(n))
            row.addWidget(button)
            self._layout_buttons[count] = button
        self._grid.exported.connect(
            lambda text: self._status.showMessage(text, 4000))
        self._grid.set_corner(selector)
        return self._grid

    def set_snapshot_bar_visible(self, on: bool) -> None:
        """View ▸ Snapshot bar (or Preferences), remembered for next launch."""
        persist.set_snapshot_bar(on)
        self._snapshot_bar.setVisible(on)
        self._set_checked(self._act_snapshot_bar, on)
        self._sync_preferences()

    #: Below this window height (logical pixels) four panes are too low to
    #: read a Bode plot in, so a first launch opens two.
    FOUR_PANES_HEIGHT = 850

    def first_pane_layout(self) -> int:
        """How many panes a first launch opens; a saved layout overrides it."""
        height = self.height()
        screen = self.screen()
        if screen is not None:
            height = min(height, screen.availableGeometry().height())
        return 4 if height >= self.FOUR_PANES_HEIGHT else 2

    def set_pane_layout(self, count: int) -> None:
        """1, 2 or 4 panes. A fresh 2×2 opens on step, Bode, locus, metrics."""
        keys = None if self._grid.count else DEFAULT_LAYOUT
        self._grid.set_layout_size(count, keys)
        self._sync_layout_buttons()
        self._status.showMessage(
            f"{count} analysis pane{'s' if count > 1 else ''}", 3000)

    def _sync_layout_buttons(self) -> None:
        for size, button in self._layout_buttons.items():
            button.blockSignals(True)
            button.setChecked(size == self._grid.count)
            button.blockSignals(False)

    def _make_tab(self, name: str, arch):
        """
        Which widget a pane gets when it asks for a whole workflow.

        Each pane owns its own instance (a widget lives in one place), so the
        signals that used to be wired once, at construction, are wired here,
        once per instance the grid creates.
        """
        from .tabs.design_tab import DesignTab
        from .tabs.frequency_tab import FrequencyTab
        from .tabs.performance_tab import PerformanceTab
        from .tabs.stability_tab import StabilityTab
        from .tabs.system_tab import SystemTab
        from .tabs.time_tab import TimeTab

        factory = {"system": SystemTab, "time": TimeTab,
                   "frequency": FrequencyTab, "stability": StabilityTab,
                   "performance": PerformanceTab, "design": DesignTab,
                   "modern": ModernTab}.get(name)
        if factory is None:
            return None
        widget = factory(arch)
        if name == "design":
            widget.controller_changed.connect(self._on_controller_designed)
            # The window's one snapshot store: a Design snapshot is listed in
            # the bar, restorable and comparable everywhere.
            widget.snapshots = self.snapshots
            widget.snapshot_taken.connect(
                lambda _s: self._snapshot_bar.refresh_to_latest())
            self._snapshot_bar.changed.connect(widget.refresh_snapshots)
        elif name == "modern":
            widget.ctx.status.connect(
                lambda m: self._status.showMessage(m, 6000))
            widget.model_sent_to_analysis.connect(
                self._on_modern_model_sent)
        return widget

    def _build_console(self) -> QWidget:
        """
        The Console workspace: transcript and variables over the figures.

        The console used to be a dock hidden by default, which made a
        first-class way of driving this application into a panel you had to
        know existed. Plot commands drew into a second hidden dock.
        """
        self._figures = FigureArea()
        self._console = ConsolePanel(self._figures,
                                     extra=self._console_state())
        self._sim_tab.set_evaluator(self._console.interpreter.evaluate)
        runtime = self._console.interpreter._matlab_runtime
        self._sim_tab.set_script_console(
            self._console.console,
            lambda: [runtime().folder, *runtime().path])
        self._console.interpreter.open_file = self.open_recent
        self._console.interpreter.simulink = self._sim_tab.bridge(
            lambda model: self._on_console_model(model.name, model))
        self._sim_tab.simulated.connect(self._on_simulated)
        self._sim_tab.running_changed.connect(
            lambda _running: self._sync_undo_group())
        self._console.open_system.connect(self._on_console_system)
        self._console.console.executed.connect(self._on_console_executed)
        self._console.open_model.connect(self._on_console_model)
        help.set_console(self._run_from_help, lambda: self._console.running)
        # A figure drawn from anywhere pulls the workspace into view, so
        # `step(G)` typed on the Analyse page does not draw somewhere unseen.
        # Not for a model's setup script: that runs in the background of the
        # Model page, and its figures wait on the Console page.
        self._figures.figure_added.connect(self._reveal_figures)

        split = QSplitter(Qt.Vertical)
        split.addWidget(self._console)
        split.addWidget(self._figures)
        # Hidden on the Live tab: its figures are inline under their cells,
        # and a strip of the same figures below them only takes room.
        self._console.figure_area_wanted.connect(self._figures.setVisible)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        self._console_split = split
        self._figure_share_dragged = False
        split.splitterMoved.connect(self._on_figure_split_moved)
        # The workspace and history beside every Console tab, not only the
        # first: the side panel is outside the console's own tabs.
        side = SidePanel("console")
        # The open project's folder, first (R7); an empty state without one.
        self._files = self._make_files_panel()
        side.add_tab("files", "Files", self._files)
        side.add_tab("workspace", "Workspace", self._console.workspace)
        side.add_tab("history", "History", self._console.history)
        self._console.side_requested.connect(self._show_console_side)
        self._console_side = side
        return page_with_panel(split, side)

    def _make_files_panel(self) -> ProjectFilesPanel:
        """A project file tree wired to the window: a file opens where it
        belongs. The Console and the Model side panels each have one."""
        panel = ProjectFilesPanel()
        panel.open_requested.connect(lambda p: self.open_recent(p))
        panel.created.connect(lambda p: self.open_recent(p))
        panel.renamed.connect(self._follow_rename)
        panel.deleted.connect(self._follow_delete)
        panel.new_project_requested.connect(lambda: self.new_project())
        panel.open_project_requested.connect(
            lambda: self.open_project_dialog())
        return panel

    def _follow_rename(self, old: Path, new: Path) -> None:
        """A file or folder renamed: what is open saves to the new name."""
        persist.move_trust(old, new)
        self._console.editor.follow_rename(old, new)
        self._console.live.follow_rename(old, new)
        self._sim_tab.follow_rename(old, new)
        for name, model in list(self._console.interpreter.runtime.models.items()):
            target = project_files.moved(model.path, old, new)
            if target is None:
                continue
            if model is not self._sim_tab._canvas.root_model():
                model.path, model.name = target, target.stem
            del self._console.interpreter.runtime.models[name]
            self._console.interpreter.runtime.models[model.name] = model

    def _follow_delete(self, path: Path) -> None:
        """A file or folder deleted: what is open is no longer on disk."""
        self._console.editor.follow_delete(path)
        self._console.live.follow_delete(path)
        self._sim_tab.follow_delete(path)

    def _show_console_side(self, key: str) -> None:
        self._console_side.set_current(key)
        self._console_side.set_open(True)
        self._sync_side_action()

    def _on_figure_split_moved(self, _pos: int, _index: int) -> None:
        # A size the user dragged is theirs: later figures leave it alone.
        # (Our own setSizes does not emit splitterMoved.)
        self._figure_share_dragged = True

    def _ensure_figure_share(self) -> None:
        """
        Give the figure area room when a figure arrives: at least 40 % of the
        split and 240 px, unless the user has dragged the divider.
        """
        split = self._console_split
        if self._figure_share_dragged or not self._figures.isVisibleTo(split):
            return
        total = split.height()
        if total <= 0:
            total = sum(split.sizes()) or split.sizeHint().height()
        want = max(240, int(total * 0.4))
        want = min(want, max(total - 120, 0))
        current = split.sizes()
        if len(current) == 2 and current[1] < want and total > 0:
            split.setSizes([total - want, want])

    def _reveal_figures(self) -> None:
        if not self._console.console.in_model_script:
            self._stack.set_current(Workspace.CONSOLE)
        self._ensure_figure_share()
        # Again once the workspace has been laid out, if it was not yet.
        QTimer.singleShot(0, self, self._ensure_figure_share)

    # ── Side panels and Cedric ────────────────────────────────

    def _build_cedric(self) -> None:
        """
        Cedric, the assistant: one panel, the last tab of every workspace's
        side panel. It is moved into the workspace in view
        (`_place_cedric`), so the conversation is the same object wherever
        it is read.
        """
        self._cedric_panel = AssistantPanel()
        self._loop_source = LoopSource(lambda: self._arch,
                                       lambda: self._context.describe())
        self._model_source = ModelSource(
            lambda: self._sim_tab._canvas.root_model())
        for workspace, side in self._side_panels.items():
            side.add_tab("cedric", "Cedric")
            side.toggled.connect(
                lambda _on, w=workspace: self._on_side_changed(w))
            side.tab_changed.connect(
                lambda _key, w=workspace: self._on_side_changed(w))
        panel = self._cedric_panel
        panel.runner = self._console.execute
        panel.show_console.connect(
            lambda: self._stack.set_current(Workspace.CONSOLE))
        panel.paste_command.connect(self._console.recall)
        self._console.cedric_requested.connect(self._ask_cedric)
        self._place_cedric(self._stack.current)

    def _place_cedric(self, workspace) -> None:
        """Move Cedric into ``workspace``'s panel; read what it shows."""
        if getattr(self, "_cedric_panel", None) is None:
            return                                  # still being built
        if workspace not in self._side_panels:
            return                                  # Start: no side panel
        holder = self._side_panels[workspace].holder("cedric")
        if self._cedric_panel.parentWidget() is not holder:
            holder.layout().addWidget(self._cedric_panel)
        self._cedric_panel.set_source({
            Workspace.ANALYSE: self._loop_source,
            Workspace.MODEL: self._model_source,
            Workspace.CONSOLE: self._console.assistant_source,
        }[workspace])

    @property
    def side_panel(self) -> SidePanel | None:
        """The side panel of the workspace in view; None on Start."""
        return self._side_panels.get(self._stack.current)

    @property
    def current_workspace(self) -> Workspace:
        return self._stack.current

    def side_panel_of(self, workspace) -> SidePanel:
        return self._side_panels[workspace]

    def set_side_panel_open(self, on: bool) -> None:
        """Open or close the side panel of the workspace in view (Start
        has none)."""
        if self.side_panel is not None:
            self.side_panel.set_open(on)
        self._sync_side_action()

    def toggle_side_panel(self, *_ignored) -> None:
        """View ▸ Side panel (Ctrl+backslash): the current workspace's."""
        if self.side_panel is not None:
            self.set_side_panel_open(not self.side_panel.is_open)

    def show_loop_editor(self, *_ignored) -> None:
        """*Edit loop*: the Analyse panel, open on Loop."""
        side = self._side_panels[Workspace.ANALYSE]
        if self._stack.current is not Workspace.ANALYSE:
            self._stack.set_current(Workspace.ANALYSE)
        side.set_current("loop")
        side.set_open(True)
        self._sync_side_action()

    def toggle_loop_editor(self, *_ignored) -> None:
        """*Edit loop*: open the Analyse panel on Loop, or close it there."""
        side = self._side_panels[Workspace.ANALYSE]
        if side.is_open and side.current == "loop":
            side.set_open(False)
            self._sync_side_action()
        else:
            self.show_loop_editor()

    def toggle_design(self, *_ignored) -> None:
        """*Design*: open the Analyse panel on Design, or close it there."""
        side = self._side_panels[Workspace.ANALYSE]
        if side.is_open and side.current == "design":
            side.set_open(False)
            self._sync_side_action()
        else:
            self.show_design(self._design.mode)

    def _ask_cedric(self, context, source, action: str) -> None:
        """
        *Ask Cedric* on a console selection or error: his context is on the
        Console, so go there, open him and pass it on.
        """
        if self._stack.current is not Workspace.CONSOLE:
            self._stack.set_current(Workspace.CONSOLE)
        self.set_cedric_visible(True)
        self._cedric_panel.request(context, source, action)

    def set_cedric_visible(self, wanted: bool) -> None:
        """
        Open the current workspace's side panel on Cedric, or close it if
        it is showing him. Stays on the workspace in view.
        """
        if self._stack.current is Workspace.START:
            self._stack.set_current(Workspace.ANALYSE)    # he has no seat here
        side = self.side_panel
        if wanted:
            side.set_current("cedric")
            side.set_open(True)
        elif side.is_open and side.current == "cedric":
            side.set_open(False)
        self._sync_side_action()

    @property
    def cedric_showing(self) -> bool:
        """Whether Cedric is the open tab of the current side panel."""
        side = self.side_panel
        return side is not None and side.is_open and side.current == "cedric"

    def _on_side_changed(self, workspace) -> None:
        if workspace is self._stack.current:
            self._sync_side_action()

    def _sync_side_action(self) -> None:
        """The View menu's check marks follow the panel in view."""
        if getattr(self, "_side_panels", None) is None:
            return
        side = self.side_panel
        for name, checked in (("_act_side",
                               side is not None and side.is_open),
                              ("_act_cedric", self.cedric_showing)):
            action = getattr(self, name, None)
            if action is not None:
                action.blockSignals(True)
                action.setChecked(checked)
                action.blockSignals(False)
        if getattr(self, "_act_side", None) is not None:
            self._act_side.setEnabled(side is not None)

    def _console_state(self) -> dict:
        """
        What the console starts with from the app.

        ``arch`` and ``model`` are live references, so a command typed at the
        prompt and a change made in a tab act on the same objects rather than
        on copies that quietly diverge.
        """
        return {
            "arch": self._arch,
            "G": self._arch.block_tf("G"),
            "K2": self._arch.block_tf("K2"),
            "model": self._sim_tab._canvas.model,
        }

    def _loop_takes(self, system) -> bool:
        """Say why the loop cannot take ``system``, if it cannot."""
        try:
            check_continuous(system)
        except ValueError as exc:
            self._inform_project("Analyse cannot take this model", str(exc))
            return False
        return True

    def _on_console_system(self, name: str, system) -> None:
        """A system was double-clicked in the workspace: analyse it as G(s)."""
        if not self._loop_takes(system):
            return
        tf = ss_to_tf(system) if hasattr(system, "A") else system
        self.change_loop(f"Load {name} as G",
                         lambda: self._arch.set_block("G", tf))
        self._stack.set_current(Workspace.ANALYSE)
        self._status.showMessage(f"{name} loaded as G(s)", 6000)

    def _on_simulated(self, result) -> None:
        """A run on the Model tab: its output goes to the workspace as out."""
        from ..console import matlab_runtime  # noqa: F401  (imports lib_sim)
        from ..console.lib_sim import simulation_output
        self._console.interpreter.namespace["out"] = simulation_output(result)
        self._console.workspace.refresh()

    def _on_console_model(self, name: str, model) -> None:
        """A Simulink model was double-clicked: open it on the canvas."""
        replacing = model is not self._sim_tab._canvas.root_model()
        if replacing and not self._settle_model():
            return
        if replacing:
            self._sim_tab.show_model(model)
        else:
            self._sim_tab._canvas.fit_all()
        self._stack.set_current(Workspace.MODEL)
        self._status.showMessage(f"{name} opened on the canvas", 6000)

    # ── Layout ───────────────────────────────────────────────

    #: Where `QSettings` keeps this window's layout.
    SETTINGS_ORG = "Evans"
    SETTINGS_APP = "Evans"

    def _settings(self) -> QSettings:
        return persist.open_settings(self.SETTINGS_ORG, self.SETTINGS_APP)

    def save_layout(self) -> None:
        """
        Remember the arrangement.

        Nothing was persisted before: every launch put the splitter back,
        hid the console, forgot which tab you were on and dropped any dock
        you had arranged.
        """
        settings = self._settings()
        settings.setValue("geometry", self.saveGeometry())
        # Version 2 from R2 on: the docks a version-1 state names are gone,
        # and an older layout is ignored rather than half applied.
        settings.setValue("windowState", self.saveState(self.STATE_VERSION))
        settings.setValue("paneKeys", list(self._grid.keys))
        settings.setValue("paneSources",
                          [source.name for source in self._grid.sources])
        for workspace, side in self._side_panels.items():
            key = self._side_key(workspace)
            settings.setValue(f"{key}/open", side.is_open)
            settings.setValue(f"{key}/tab", side.current)
            settings.setValue(f"{key}/width", side.preferred_width)
        settings.setValue("workspace", self._stack.current.value)

    def restore_layout(self) -> bool:
        """Put it back. Returns whether anything was restored."""
        settings = self._settings()
        # Anything but the bytes Qt wrote is a damaged setting: ignored.
        geometry, state = (
            v if isinstance(v, QByteArray) else None
            for v in (settings.value("geometry"),
                      settings.value("windowState")))
        if geometry is None and state is None:
            return False
        if geometry is not None:
            self.restoreGeometry(geometry)
        if state is not None:
            self.restoreState(state, self.STATE_VERSION)
        self._restore_panes(settings.value("paneKeys"),
                            settings.value("paneSources"))
        saved = settings.value("workspace")
        if saved:
            try:
                self._stack.set_current(Workspace(saved))
            except ValueError:
                pass
        self._restore_side_panels(settings)
        self._sync_view_menu()
        return True

    #: The `saveState` version: 2 since the docks went into side panels.
    STATE_VERSION = 2

    #: Each side panel as Reset layout leaves it: (open, tab).
    SIDE_DEFAULTS = {
        Workspace.ANALYSE: (False, "loop"),
        Workspace.MODEL: (True, "properties"),
        Workspace.CONSOLE: (True, "workspace"),
    }

    @staticmethod
    def _side_key(workspace) -> str:
        return f"side/{workspace.name.lower()}"

    def _restore_side_panels(self, settings: QSettings) -> None:
        """
        Each workspace's panel: open, tab and width. Then the keys of the
        docks they replaced, once: ``modelPanel`` (the loop dock) opens
        Analyse's panel on Loop, ``cedricPanel`` Console's on Cedric.
        """
        for workspace, side in self._side_panels.items():
            key = self._side_key(workspace)
            is_open = settings.value(f"{key}/open")
            if is_open is not None:
                side.set_open(_truthy(is_open))
            tab = settings.value(f"{key}/tab")
            if isinstance(tab, str):
                side.set_current(tab)
            try:
                width = int(settings.value(f"{key}/width") or 0)
            except (TypeError, ValueError):
                width = 0
            if width > 0:
                side.set_preferred_width(width)
        for old, workspace, tab in (("modelPanel", Workspace.ANALYSE, "loop"),
                                    ("cedricPanel", Workspace.CONSOLE,
                                     "cedric")):
            if settings.contains(old):
                if _truthy(settings.value(old)):
                    side = self._side_panels[workspace]
                    side.set_current(tab)
                    side.set_open(True)
                settings.remove(old)

    def _reset_side_panels(self) -> None:
        for workspace, (is_open, tab) in self.SIDE_DEFAULTS.items():
            side = self._side_panels[workspace]
            side.set_current(tab)
            side.set_preferred_width(SidePanel.DEFAULT_WIDTH)
            side.set_open(is_open)

    def _restore_panes(self, keys, sources) -> None:
        """
        Put the pane grid back: how many, what each shows, and of which system.

        Saved settings are untrusted input (an older build, a hand-edited
        key), so anything unrecognised is dropped and the grid keeps what it
        has rather than failing the whole restore.
        """
        if isinstance(keys, str):       # QSettings collapses 1-element lists
            keys = [keys]
        if isinstance(sources, str):
            sources = [sources]
        if not isinstance(keys, (list, tuple)) or len(keys) not in LAYOUTS:
            return
        if not isinstance(sources, (list, tuple)):
            sources = []
        known = {k.key for k in PANE_KINDS}
        if any(key not in known for key in keys):
            return
        chosen = []
        for name in list(sources or [])[:len(keys)]:
            chosen.append(Source[name] if name in Source.__members__ else None)
        self._grid.set_layout_size(len(keys), tuple(keys), tuple(chosen))
        self._sync_layout_buttons()

    def reset_layout(self) -> None:
        """
        Back to the defaults, and forget what was saved.

        A restored layout can become unusable — a dock dragged off-screen, a
        saved geometry from a monitor that is no longer attached. Without
        this, the only fix is deleting a registry key.
        """
        self._settings().clear()
        self._reset_side_panels()
        self.resize(1400, 850)
        self._grid.set_layout_size(4, DEFAULT_LAYOUT, (None,) * 4)
        self._sync_layout_buttons()
        self._stack.set_current(Workspace.ANALYSE)
        self._sync_view_menu()
        self._status.showMessage("Layout reset", 4000)

    def _sync_view_menu(self) -> None:
        self._sync_side_action()

        current = self._stack.current
        for workspace, action in self._workspace_actions.items():
            action.blockSignals(True)
            action.setChecked(workspace is current)
            action.blockSignals(False)

    def confirm_quit(self) -> bool:
        """
        Settle unsaved work before Evans closes: each script tab, the live
        script and the model, one at a time, saved, discarded or cancelled.
        False means stay open. Asked once, so a restart that asks first
        does not ask again as the window closes.
        """
        if not self._quit_confirmed:
            self._quit_confirmed = self._settle_all()
        return self._quit_confirmed

    def quit_cancelled(self) -> None:
        """A restart or update that asked first did not happen: work done
        from now on is asked about again."""
        self._quit_confirmed = False

    def _settle_all(self) -> bool:
        """Every unsaved document, then the project's loop: saved,
        discarded or cancelled (False)."""
        return (self._console.editor.confirm_close_all()
                and self._settle_live()
                and self._settle_model()
                and self._settle_loop())

    def _settle_loop(self) -> bool:
        """A project's loop with changes not in loop.json. Without a
        project it is never asked about: it comes back at the next start."""
        if not self.loop_unsaved():
            return True
        self._stack.set_current(Workspace.ANALYSE)
        answer = self._ask_save_loop()
        if answer == "save":
            return self.save_project_loop()
        return answer == "discard"

    def _ask_save_loop(self) -> str:
        """'save', 'discard' or 'cancel'. A method so tests can answer it."""
        from .unsaved import ask_to_save
        return ask_to_save(
            self, "Save loop?",
            f"The loop of {self._project.name} has changes that are not "
            "saved.")

    def _settle_live(self) -> bool:
        """The live script's unsaved changes, with its tab in view."""
        live = self._console.live
        if not live.is_unsaved():
            return True
        self._stack.set_current(Workspace.CONSOLE)
        self._console.show_live()
        return live.settle_unsaved()

    def _settle_model(self) -> bool:
        """The model's unsaved changes, with the Model tab in view."""
        sim = self._sim_tab
        if not sim.running and (sim.is_starter or not sim.is_unsaved()):
            return True
        self._stack.set_current(Workspace.MODEL)
        return self._sim_tab.settle_unsaved()

    def reopen_scripts(self) -> int:
        """The scripts open when Evans last closed, in their tabs again."""
        return self._console.editor.reopen_remembered()

    # ── Crash recovery ───────────────────────────────────────

    def recovery_items(self) -> list:
        """Every document with changes not on disk."""
        return [*self._console.editor.recovery_items(),
                *self._console.live.recovery_items(),
                *self._sim_tab.recovery_items(),
                *self._loop_recovery_items()]

    def _loop_recovery_items(self) -> list:
        """The loop, when a crash would lose it: a project's that differs
        from its loop.json, or one outside a project that differs from what
        the next start would show anyway."""
        if self._project is None:
            data = self._loop_data()
            if data in (self._start_loop, persist.scratch_loop()):
                return []
            return [recovery.Item(recovery.LOOP, "loop", "Analyse loop",
                                  json.dumps(data, indent=2))]
        if not self.loop_unsaved():
            return []
        return [recovery.Item(
            recovery.LOOP, "loop", f"{self._project.name} loop",
            json.dumps(self._loop_data(), indent=2),
            str(self._project.loop_path),
            {"project": str(self._project.file),
             **recovery.based_on(self._loop_on_disk)})]

    def start_recovery(self, root=None) -> None:
        """
        At startup: offer what a crash left behind, then start keeping
        copies of this session's unsaved documents (when autosave is on).
        ``root`` is for tests; Evans uses the app data folder.
        """
        self._recovery = recovery.RecoveryController(
            self.recovery_items, root, self._autosave_interval)
        left = self._recovery.orphans()
        if self._autosave_enabled:
            self._recovery.start()
        if left:
            self.offer_recovery(left)

    def set_autosave(self, on: bool, interval: int) -> None:
        self._autosave_enabled = bool(on)
        self._autosave_interval = interval
        recovery.remember(on, interval)
        self._sync_preferences()
        controller = getattr(self, "_recovery", None)
        if controller is None:
            return
        controller.set_interval(interval)
        if on and not controller.running:
            controller.start()
            controller.snapshot()
        elif not on and controller.running:
            controller.stop()

    def offer_recovery(self, left) -> str:
        """Ask what to do with what a crash left; returns the answer."""
        items = [item for orphan in left for item in orphan.items]
        choice = self._ask_recovery(items)
        if choice == "restore":
            # A project's loop first: restoring it opens its project, which
            # replaces the open documents, so the others come back after.
            now, later = recovery.split_restorable(left)
            for item in sorted(now, key=lambda i: i.kind != recovery.LOOP):
                self._restore_item(item)
            # The restored work gets its own copy before the old ones go.
            safe = self._copy_restored()
            waiting = 0
            for orphan, kept in later:
                waiting += len(kept)
                if not safe:
                    continue
                if kept:
                    recovery.keep_only(orphan, kept)
                else:
                    recovery.discard(orphan)
            more = (f". {waiting} more kept: Evans opens one model and one "
                    "live script at a time, and offers the rest at the next "
                    "start" if waiting else "")
            self._status.showMessage(
                f"Restored {len(now)} document"
                f"{'s' if len(now) != 1 else ''}; save them to keep them"
                f"{more}", 8000 if not waiting else 20000)
        elif choice == "discard":
            for orphan in left:
                recovery.discard(orphan)
        # "later": the folders stay, and are offered again at the next start.
        return choice

    def _copy_restored(self) -> bool:
        """
        Write this session's recovery copy now, autosave on or off. False
        when it cannot be written, so the old folders must stay.
        """
        controller = getattr(self, "_recovery", None)
        if controller is None:
            return True
        try:
            controller.store.write(self.recovery_items())
        except OSError:
            return False
        return True

    def _restore_item(self, item) -> None:
        if item.kind == recovery.SCRIPT:
            document = self._console.editor.restore_text(
                item.text, item.path, item.extra.get("language", "auto"),
                str(item.extra.get("label", "")))
            document.on_disk = recovery.restored_disk(item)
            self._stack.set_current(Workspace.CONSOLE)
        elif item.kind == recovery.LIVE:
            self._console.live.restore_text(
                item.text, item.path, recovery.restored_disk(item))
        elif item.kind == recovery.MODEL:
            self._sim_tab.restore_model_text(
                item.text, trusted=item.extra.get("trusted", False) is True)
        elif item.kind == recovery.LOOP:
            self._restore_loop(item)

    def _ask_recovery(self, items) -> str:
        """'restore', 'discard' or 'later'. A method so tests can answer it."""
        names = "\n".join(
            f"  • {item.title}" + (f"  ({item.path})" if item.path else "")
            for item in items)
        box = QMessageBox(
            QMessageBox.Warning, "Recover unsaved work?",
            "Evans did not close normally last time. These had changes "
            f"that were not saved:\n\n{names}\n\nRestore them? Nothing is "
            "written to your files until you save.", parent=self)
        restore = box.addButton("Restore", QMessageBox.AcceptRole)
        discard = box.addButton("Discard", QMessageBox.DestructiveRole)
        box.addButton("Ask next time", QMessageBox.RejectRole)
        box.setDefaultButton(restore)
        box.exec()
        clicked = box.clickedButton()
        return ("restore" if clicked is restore else
                "discard" if clicked is discard else "later")

    def closeEvent(self, event) -> None:
        if not self.confirm_quit():
            event.ignore()
            return
        # A clean quit: the recovery copies are not needed.
        if getattr(self, "_recovery", None) is not None:
            self._recovery.stop()
        self._console.editor.remember_open()
        self._save_project_state()
        self._keep_scratch_loop()
        persist.set_last_project(
            self._project.file if self._project is not None else None)
        self.save_layout()
        # The help window has no parent, so it would keep Evans running.
        if (helper := help.window()) is not None:
            helper.close()
        # "Update when I close Evans": the installer takes over from here.
        self.updater.install_pending()
        super().closeEvent(event)

    # ── Design and compare (what the apps were) ──────────────

    def open_app(self, request: AppRequest):
        """
        The console's app sink: ``sisotool(G)`` at the prompt lands here.

        The three apps are gone as windows. ``sisotool`` and ``pidtuner``
        open the Analyse side panel's Design tab; ``ltiview`` puts the
        systems in a plot pane's Compare set. All three show Analyse, the
        workspace their changes land in.
        """
        opener = {
            "ltiview": self._ltiview,
            "sisotool": self._sisotool,
            "pidtuner": self._pidtuner,
        }[request.app]
        self._stack.set_current(Workspace.ANALYSE)
        return opener(request)

    def show_design(self, mode: str = "gain") -> DesignPanel:
        """The Analyse side panel, open on Design, showing ``mode``."""
        side = self._side_panels[Workspace.ANALYSE]
        if self._stack.current is not Workspace.ANALYSE:
            self._stack.set_current(Workspace.ANALYSE)
        side.set_current("design")
        side.set_open(True)
        self._design.set_mode(mode)
        self._sync_side_action()
        return self._design

    def _apply_design(self, text: str, tf, merge_key: str | None,
                      live: bool = False) -> None:
        """
        The Design tab's apply: K2 as one (merged) undo step. ``live`` while
        the slider is still held: only the panes' curves move; the release
        redraws everything.
        """
        self.change_loop(text, lambda: self._arch.set_block("K2", tf),
                         merge_key=merge_key, live=live)

    def _sisotool(self, request: AppRequest) -> DesignPanel:
        """
        ``sisotool(G)`` / ``sisotool(G, C)``: the plant (and the starting
        compensator, which the Design tab applies live like any other
        change) go into the loop as one step; then Design, Compensator.
        """
        systems = dict(request.systems)
        if "plant" in systems or "compensator" in systems:
            def mutate() -> None:
                if "plant" in systems:
                    self._arch.set_block("G", _as_tf(systems["plant"]))
                if "compensator" in systems:
                    self._arch.set_block("K2",
                                         _as_tf(systems["compensator"]))
            self.change_loop("sisotool", mutate)
        return self.show_design("compensator")

    def _pidtuner(self, request: AppRequest) -> DesignPanel:
        """``pidtuner(G, kind)``: the plant into the loop; Design, PID."""
        systems = dict(request.systems)
        if "plant" in systems:
            plant = _as_tf(systems["plant"])
            self.change_loop("pidtuner",
                             lambda: self._arch.set_block("G", plant))
        design = self.show_design("pid")
        kind = request.options.get("kind")
        if kind:
            design.tuner.set_kind(kind)
        return design

    def _ltiview(self, request: AppRequest):
        """
        ``ltiview(G1, G2, ...)``: the first plot pane compares exactly the
        named systems (they stay in every pane's Compare menu). With no
        systems, it compares the loop's G, L and T.
        """
        pane = self._first_plot_pane()
        if request.systems:
            self._grid.handed.update(request.systems)
            pane.set_compare([("system", name) for name in request.systems])
        else:
            pane.set_compare([("loop", s.name) for s in
                              (Source.PLANT, Source.OPEN_LOOP,
                               Source.CLOSED_LOOP)])
        self._status.showMessage(
            f"Comparing {len(pane.compare_keys)} systems in the "
            f"{pane._kind.label.lower()} pane", 6000)
        return pane

    def _first_plot_pane(self):
        """The first pane that draws curves; pane 1 becomes one if none do."""
        panes = self._grid.plot_panes()
        if panes:
            return panes[0]
        pane = self._grid.panes[0]
        pane.set_kind("step")
        return pane

    def _compare_snapshots(self, _collection: SystemCollection) -> None:
        """The snapshot bar's Compare: tick every snapshot in every plot pane."""
        panes = self._grid.plot_panes() or [self._first_plot_pane()]
        keys = [("snapshot", label) for label in self.snapshots.labels]
        for pane in panes:
            pane.set_compare([*pane.compare_keys,
                              *(k for k in keys if k not in pane.compare_keys)])
        self._status.showMessage(
            f"Comparing {len(keys)} snapshots in {len(panes)} "
            f"pane{'s' if len(panes) > 1 else ''}", 6000)

    def _refresh_compared(self) -> None:
        """Redraw the panes that have something ticked to compare."""
        for pane in self._grid.plot_panes():
            if pane.compare_keys:
                pane.refresh(self._arch)

    def restore_snapshot(self) -> None:
        """Restore the snapshot selected in the snapshot bar (the latest one
        taken unless another was picked), as the bar's Restore does."""
        if not len(self.snapshots):
            self._status.showMessage("No snapshots yet: take one first", 5000)
            return
        self._snapshot_bar.restore()

    def _on_snapshot_restored(self, snapshot) -> None:
        self.change_loop("Restore snapshot")
        self._status.showMessage(f"Restored “{snapshot.label}”", 5000)

    # ── Menus ────────────────────────────────────────────────

    def choose_theme(self, mode: theme.Mode) -> bool:
        """
        A theme picked in Preferences: saved, then applied by a restart.

        The theme is not switched in place any more. Restyling every live
        widget and then dragging a splitter could hang the window, so the
        choice goes through a restart, after the user has had the chance to
        save their work. Returns whether a restart was started.
        """
        if mode is theme.mode():
            return False
        if not self._ask_theme_restart(mode):
            self._sync_preferences()
            return False
        theme.save_mode(mode)
        return self._restart()

    def _ask_theme_restart(self, mode: theme.Mode) -> bool:
        """True for Restart. A method so tests can answer it."""
        t = theme.tokens()
        name = {theme.Mode.SYSTEM: "System", theme.Mode.DAY: "Day",
                theme.Mode.NIGHT: "Night"}[mode]
        box = QMessageBox(self)
        box.setWindowTitle("Change theme")
        box.setTextFormat(Qt.RichText)
        # Weight and colour set outright: the variable sign font ignored a
        # plain <b>, and this is the one phrase the dialog exists to say.
        box.setText(f"Changing to the {name} theme requires "
                    f'<span style="font-weight:800; color:{t.ink};">'
                    f"an app restart</span>.")
        box.setInformativeText(
            "Evans will close and open again. Unsaved models, scripts and "
            "figures are not kept, so save anything you need first.")
        restart = box.addButton("Restart", QMessageBox.AcceptRole)
        back = box.addButton("Go back and save work", QMessageBox.RejectRole)
        restart.setStyleSheet(
            f"QPushButton {{ background: {t.lamp_go}; color: #ffffff; "
            f"border: none; padding: 6px 16px; font-weight: 600; }}")
        back.setStyleSheet(
            f"QPushButton {{ background: {t.hold}; color: {t.on_hold}; "
            f"border: none; padding: 6px 16px; font-weight: 600; }}")
        for button in (restart, back):
            # The uppercase sign font sets "BACK AND" so tight it reads as
            # one word; a little more room between words.
            font = button.font()
            font.setWordSpacing(4)
            button.setFont(font)
        box.setDefaultButton(back)
        box.setEscapeButton(back)
        box.exec()
        return box.clickedButton() is restart

    def _restart(self) -> bool:
        """Start a new Evans with the same arguments, then close this one."""
        if not self.confirm_quit():
            return False
        if getattr(sys, "frozen", False):        # Evans.exe
            program, args = sys.executable, sys.argv[1:]
        else:                                     # python app.py / evans
            program = sys.executable
            args = [os.path.abspath(sys.argv[0]), *sys.argv[1:]]
        if not self._start_detached(program, args):
            self.quit_cancelled()
            QMessageBox.warning(
                self, "Change theme",
                "Evans could not start a new window. The theme is saved and "
                "applies the next time you open Evans.")
            return False
        self.close()
        QApplication.instance().quit()
        return True

    @staticmethod
    def _start_detached(program: str, args: list[str]) -> bool:
        """A method so tests can stop the real relaunch."""
        ok = QProcess.startDetached(program, args, os.getcwd())
        return bool(ok[0] if isinstance(ok, tuple) else ok)

    def _build_menus(self) -> None:
        """File, Edit, View and Help; the settings are in Preferences."""
        mb = self.menuBar()

        # File menu
        file_menu = mb.addMenu("&File")
        # Ctrl+N still makes what the workspace in view holds: a default loop
        # on Analyse, an untitled model on Model, a script on Console. The
        # menu names each (R7), so the key lives on the window.
        act_new  = QAction("&New",            self); act_new.setShortcut("Ctrl+N")
        self._act_file_new = act_new
        self.addAction(act_new)
        act_open = QAction("&Open…",          self); act_open.setShortcut("Ctrl+O")
        act_save = QAction("&Save",           self); act_save.setShortcut("Ctrl+S")
        act_save_as = QAction("Save &as…",    self)
        act_save_as.setShortcut("Ctrl+Shift+S")
        # One File menu, three workspaces: each item acts on the page in view
        # (file_open, file_save, file_save_as) and its status tip says which.
        self._act_file_open, self._act_file_save = act_open, act_save
        self._act_file_save_as = act_save_as
        act_quit = QAction("&Quit",           self); act_quit.setShortcut("Ctrl+Q")
        act_new.triggered.connect(self.file_new)
        act_open.triggered.connect(self.file_open)
        act_save.triggered.connect(self.file_save)
        act_save_as.triggered.connect(self.file_save_as)
        act_quit.triggered.connect(self.close)
        new_menu = file_menu.addMenu("&New")
        self._new_menu = new_menu
        act_new_project = QAction("&Project…", self)
        act_new_project.setObjectName("file.new_project")
        act_new_project.setStatusTip(
            "A folder for a loop, its models, scripts, figures and data")
        act_new_project.triggered.connect(lambda: self.new_project())
        new_menu.addAction(act_new_project)
        new_menu.addSeparator()
        for text, name, tip, workspace in (
                ("&Script", "file.new_script", "A new script on the Console",
                 Workspace.CONSOLE),
                ("&Model", "file.new_model", "A new, untitled model",
                 Workspace.MODEL),
                ("&Loop", "file.new_loop", "Start again from the default loop",
                 Workspace.ANALYSE)):
            action = QAction(text, self)
            action.setObjectName(name)
            action.setStatusTip(tip)
            action.triggered.connect(
                lambda _checked=False, w=workspace: self.new_in(w))
            new_menu.addAction(action)
        self._act_new_project = act_new_project
        file_menu.addAction(act_open)
        act_open_project = QAction("Open p&roject…", self)
        act_open_project.setObjectName("file.open_project")
        act_open_project.setStatusTip("Open a project folder (its .evproj)")
        act_open_project.triggered.connect(lambda: self.open_project_dialog())
        self._act_open_project = act_open_project
        file_menu.addAction(act_open_project)
        self._recent_menu = file_menu.addMenu("Open &recent")
        self._recent_menu.setToolTipsVisible(True)
        # The palette lists the files and the models itself.
        self._recent_menu.setProperty("searchSkip", True)
        self._recent_menu.aboutToShow.connect(self._fill_recent_menu)
        self._fill_recent_menu()
        self._examples_menu = file_menu.addMenu("E&xamples")
        self._examples_menu.setToolTipsVisible(True)
        self._examples_menu.setProperty("searchSkip", True)
        self._fill_examples_menu()
        act_close_project = QAction("&Close project", self)
        act_close_project.setObjectName("file.close_project")
        act_close_project.setStatusTip(
            "Save what the project has open and leave it")
        act_close_project.triggered.connect(lambda: self.close_project())
        act_close_project.setEnabled(False)
        self._act_close_project = act_close_project
        file_menu.addAction(act_close_project)
        file_menu.addSeparator()
        file_menu.addAction(act_save)
        file_menu.addAction(act_save_as)
        file_menu.addSeparator()
        file_menu.addMenu(self._build_export_menu(file_menu))
        file_menu.addSeparator()
        file_menu.addAction(act_quit)
        self._sync_file_tips()

        # Edit menu: one Undo and Redo for whichever workspace is in view.
        # Analyse undoes loop changes, Model the canvas; the Console's text
        # editors handle Ctrl+Z themselves (the group has no active stack).
        edit_menu = mb.addMenu("&Edit")
        self._undo_group = QUndoGroup(self)
        self._undo_group.addStack(self._loop_undo)
        self._undo_group.addStack(self._sim_tab._canvas.undo_stack)
        act_undo = self._undo_group.createUndoAction(self, "Undo")
        act_undo.setShortcut("Ctrl+Z")
        act_redo = self._undo_group.createRedoAction(self, "Redo")
        act_redo.setShortcuts(["Ctrl+Y", "Ctrl+Shift+Z"])
        # Their text changes with the stack ("Undo Add block"): the palette
        # needs an id that does not.
        act_undo.setObjectName("edit.undo")
        act_redo.setObjectName("edit.redo")
        self._act_undo, self._act_redo = act_undo, act_redo
        edit_menu.addAction(act_undo)
        edit_menu.addAction(act_redo)
        edit_menu.addSeparator()
        act_send = QAction("Send loop to the &console", self,
                           triggered=self._push_to_console)
        act_send.setStatusTip(
            "Put G, K2, L, T, arch and model in the console's workspace")
        self._act_send_loop = act_send
        act_send.setProperty("workspace", Workspace.ANALYSE.value)
        edit_menu.addAction(act_send)
        edit_menu.addSeparator()
        act_prefs = QAction("&Preferences…", self)
        act_prefs.setShortcut("Ctrl+,")
        act_prefs.setMenuRole(QAction.PreferencesRole)
        act_prefs.setStatusTip(
            "Theme, title bar, block boxes, autosave, updates and the rest")
        act_prefs.triggered.connect(self.show_preferences)
        self._act_preferences = act_prefs
        edit_menu.addAction(act_prefs)
        self._edit_menu = edit_menu
        self._undo_group.indexChanged.connect(self._on_undo_index)
        self._sync_undo_group()

        # View menu
        view_menu = mb.addMenu("&View")
        act_search = QAction("&Search…", self)
        act_search.setObjectName("view.search")
        act_search.setShortcuts(["Ctrl+K", "Ctrl+Shift+P"])
        act_search.setStatusTip(
            "Find any action, block, command or help page by typing a few "
            "of its letters")
        act_search.triggered.connect(self.toggle_search)
        self._act_search = act_search
        view_menu.addAction(act_search)
        view_menu.addSeparator()
        act_side = QAction("&Side panel", self, checkable=True)
        act_side.setShortcut("Ctrl+\\")
        act_side.setStatusTip(
            "This workspace's side panel: the loop, the block properties or "
            "the variables, and Cedric")
        act_side.triggered.connect(self.toggle_side_panel)
        self._act_side = act_side
        view_menu.addAction(act_side)

        act_cedric = QAction("&Cedric", self, checkable=True)
        act_cedric.setShortcut("Ctrl+Shift+A")
        act_cedric.setStatusTip(
            "Cedric, the assistant, in this workspace's side panel: ask a "
            "free AI model about your code")
        act_cedric.triggered.connect(self.set_cedric_visible)
        # What the console's tab-bar button says (the menu keeps "Cedric").
        act_cedric.setIconText("Ask Cedric")
        self._act_cedric = act_cedric
        view_menu.addAction(act_cedric)
        self._console.cedric_button.setDefaultAction(act_cedric)
        self._console._style_cedric_button()        # his drawing on both

        view_menu.addSeparator()

        # The workspaces. Ctrl+0 to Ctrl+3, plus Ctrl+` for the console
        # because that is the key everyone's fingers already know.
        self._workspace_actions: dict[Workspace, QAction] = {}
        for workspace in Workspace:
            action = QAction(workspace.value, self, checkable=True)
            action.setShortcut(workspace.shortcut)
            action.setStatusTip(workspace.description)
            action.triggered.connect(
                lambda _checked=False, w=workspace:
                self._stack.set_current(w))
            view_menu.addAction(action)
            self._workspace_actions[workspace] = action

        console_shortcut = QAction("Command window", self)
        # On a Mac ⌘` is the system's "next window of this app"; Control-`
        # (Qt's Meta there) is free, and is VS Code's terminal key on a Mac.
        console_shortcut.setShortcut("Meta+`" if keys.is_mac() else "Ctrl+`")
        console_shortcut.triggered.connect(
            lambda: self._stack.set_current(Workspace.CONSOLE))
        self.addAction(console_shortcut)

        view_menu.addSeparator()
        act_snapshots = QAction("Snapshot &bar", self, checkable=True)
        act_snapshots.setStatusTip(
            "The Snapshot · Restore · Compare row above the analysis panes")
        act_snapshots.setChecked(persist.snapshot_bar())
        act_snapshots.setProperty("workspace", Workspace.ANALYSE.value)
        act_snapshots.triggered.connect(self.set_snapshot_bar_visible)
        self._act_snapshot_bar = act_snapshots
        view_menu.addAction(act_snapshots)
        # The Model toolbar's Blocks button, from the menu; Ctrl+B moved here
        # from the button, and works on the Model workspace only.
        act_palette = QAction("Block &palette", self, checkable=True)
        act_palette.setShortcut("Ctrl+B")
        act_palette.setStatusTip(
            "Show or hide the block palette on the Model workspace")
        act_palette.setChecked(self._sim_tab.palette_visible)
        act_palette.setProperty("workspace", Workspace.MODEL.value)
        act_palette.triggered.connect(self._sim_tab.set_palette_visible)
        self._sim_tab.palette_changed.connect(
            lambda on: self._set_checked(act_palette, on))
        self._act_palette = act_palette
        view_menu.addAction(act_palette)
        view_menu.addSeparator()
        view_menu.addAction(QAction(
            "&Reset layout", self, triggered=self.reset_layout,
            statusTip="Restore the default window, side panels and panes"))

        help_menu = mb.addMenu("&Help")
        help_menu.addAction(QAction("Documentation", self, shortcut="F1",
                                     triggered=lambda: help.open_help()))
        act_keys = QAction("&Keyboard shortcuts", self)
        act_keys.setObjectName("help.keyboard_shortcuts")
        act_keys.setShortcut("Ctrl+/")
        act_keys.setStatusTip("Every shortcut, and what the other keys do")
        act_keys.triggered.connect(self.show_shortcuts)
        self._act_shortcuts = act_keys
        help_menu.addAction(act_keys)
        help_menu.addSeparator()
        help_menu.addAction(QAction(
            "Check for &updates…", self,
            triggered=lambda: self.updater.check(),
            statusTip="Look for a newer Evans on GitHub"))
        act_report = QAction("&Report a problem…", self)
        act_report.setObjectName("help.report_problem")
        act_report.setStatusTip("The version, the system and the last errors, "
                                "to read and send yourself")
        act_report.triggered.connect(self.show_report)
        help_menu.addAction(act_report)
        help_menu.addSeparator()
        help_menu.addAction(QAction("About", self,
                                     triggered=self._show_about))

    def _build_export_menu(self, parent: QMenu) -> QMenu:
        """File ▸ Export: the report, the analysis image and the model's."""
        menu = QMenu("&Export", parent)
        # One key for "export what is on screen", whichever workspace that is.
        act_shown = QAction("&Export what is shown…", self)
        act_shown.setShortcut("Ctrl+Shift+E")
        act_shown.setToolTip("The analysis pane, the model diagram or the "
                             "current console figure, by workspace")
        act_shown.triggered.connect(self.export_shown)
        self._act_export_shown = act_shown
        menu.addAction(act_shown)
        menu.addSeparator()
        act_copy = QAction("&Copy analysis report", self)
        act_copy.setShortcut("Ctrl+Shift+C")
        act_copy.triggered.connect(self._copy_report)
        act_report = QAction("Save analysis &report…", self)
        act_report.triggered.connect(self._save_report)
        # Ctrl+Shift+P was this item's; the search palette (R5) takes it.
        act_figure = QAction("Active pane as &figure…", self)
        act_figure.setToolTip("The pane last clicked, on a white page, as "
                              "PNG, SVG or PDF")
        act_figure.triggered.connect(self._export_active_pane)
        self._act_export_figure = act_figure
        act_png = QAction("All panes as &PNG…", self)
        act_png.triggered.connect(self._export_plot_png)
        self._act_export_png = act_png
        for a in (act_copy, act_report, act_figure, act_png):
            a.setProperty("workspace", Workspace.ANALYSE.value)
            menu.addAction(a)
        menu.addSeparator()
        act_diagram = QAction("Model &diagram…", self)
        act_diagram.setToolTip("The Model tab's block diagram as SVG, PDF "
                               "or PNG")
        act_diagram.triggered.connect(self._sim_tab.export_diagram)
        act_print = QAction("Print model diagram…", self)
        act_print.triggered.connect(self._sim_tab.print_diagram)
        act_data = QAction("Model &scope data…", self)
        act_data.setToolTip("The last run's signals as CSV or .mat")
        act_data.triggered.connect(self._sim_tab.export_data)
        for a in (act_diagram, act_print, act_data):
            a.setProperty("workspace", Workspace.MODEL.value)
            menu.addAction(a)
        return menu

    @staticmethod
    def _set_checked(action: QAction, on: bool) -> None:
        action.blockSignals(True)
        action.setChecked(on)
        action.blockSignals(False)

    # ── Search: the command palette, and the shortcut sheet ───

    def search_popup(self):
        """The palette, built on first use and not shown."""
        if self._search is None:
            from .search_popup import SearchPopup
            from .search_registry import help_matches
            self._search = SearchPopup(self)
            self._search.more = help_matches
            self._search.on_chosen = self._run_search_entry
            self._search.on_open_changed = self._search_field.set_open
            self._search.ignore_clicks_on(self._search_field)
            self._title_bar.add_client_overlay(self._search)
        return self._search

    @property
    def search_field(self) -> SearchField:
        """The one search field (it opens the command palette)."""
        return self._search_field

    def show_search(self):
        """View ▸ Search… (Ctrl+K, Ctrl+Shift+P): the palette, fresh."""
        from .search_registry import collect
        popup = self.search_popup()
        self._search_field.place()
        popup.open_with(collect(self), self._stack.current,
                        persist.search_recent(),
                        anchor=self._search_field.anchor_rect)
        return popup

    def toggle_search(self, *_ignored):
        popup = self.search_popup()
        if popup.is_open:
            popup.close_popup()
            return popup
        return self.show_search()

    def _run_search_entry(self, entry) -> None:
        """Remember the entry, then do it; a failure is a message, not a trace."""
        from .search import remember
        persist.set_search_recent(remember(persist.search_recent(), entry.id))
        try:
            entry.run()
        except Exception as exc:                          # noqa: BLE001
            self._status.showMessage(f"{entry.title}: {exc}", 8000)

    def show_pane_kind(self, key: str) -> None:
        """Set what the active pane shows (the palette's *Show Bode*)."""
        grid = self._grid
        pane = grid.active_pane
        if pane is None:
            return
        pane.set_kind(key)
        self._status.showMessage(
            f"Pane {grid.active_index + 1}: "
            f"{[k.label for k in PANE_KINDS if k.key == key][0]}", 3000)

    def show_shortcuts(self, *_ignored):
        """Help ▸ Keyboard shortcuts: non-modal, rebuilt each time."""
        from .search_registry import collect
        from .shortcuts import ShortcutsDialog
        if self._shortcuts is not None:
            self._shortcuts.close()
            self._shortcuts.deleteLater()
        self._shortcuts = ShortcutsDialog(collect(self, for_sheet=True), self)
        self._shortcuts.show()
        self._shortcuts.raise_()
        self._shortcuts.activateWindow()
        return self._shortcuts

    def show_report(self, *_ignored):
        """Help ▸ Report a problem: non-modal. One still open is kept, with
        what was typed in it; otherwise its text is read afresh."""
        from .report_dialog import ReportDialog
        if self._report is None or not self._report.isVisible():
            if self._report is not None:
                self._report.deleteLater()
            self._report = ReportDialog(self)
        self._report.show()
        self._report.raise_()
        self._report.activateWindow()
        return self._report

    # ── Preferences ───────────────────────────────────────────

    def preferences_dialog(self):
        """The Preferences dialog, built once and not shown."""
        if self._prefs is None:
            from .preferences import preferences_dialog
            self._prefs = preferences_dialog(self)
        return self._prefs

    def show_preferences(self, *_ignored):
        """Edit ▸ Preferences…: shown, not modal; its changes apply at once."""
        dialog = self.preferences_dialog()
        dialog.sync()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog

    def _sync_preferences(self) -> None:
        if self._prefs is not None:
            self._prefs.sync()

    # ── The Plant menu (the old Presets menu) ─────────────────

    #: The presets, in menu order; the `_preset_*` methods apply them.
    _PRESETS = (
        ("1st order  K/(τs+1)", "_preset_first_order"),
        ("2nd order underdamped", "_preset_so_under"),
        ("2nd order overdamped", "_preset_so_over"),
        ("Double integrator 1/s²", "_preset_double_int"),
        ("Unstable plant 1/(s-1)", "_preset_unstable"),
        ("Non-minimum phase (−s+1)/(s+1)²", "_preset_nmp"),
    )

    def _build_plant_menu(self) -> QMenu:
        """
        The context bar's *Plant* menu: the presets, then the systems in the
        console's workspace (what double-clicking one in the Workspace tab
        does).
        """
        menu = QMenu("Plant", self)
        menu.setToolTipsVisible(True)
        for label, method in self._PRESETS:
            action = QAction(label, menu)
            action.triggered.connect(
                lambda _checked=False, m=method: getattr(self, m)())
            menu.addAction(action)
        menu.addSeparator()
        self._console_systems_menu = menu.addMenu("From the console workspace…")
        self._console_systems_menu.setToolTipsVisible(True)
        self._console_systems_menu.aboutToShow.connect(
            self._fill_console_systems)
        self._fill_console_systems()
        return menu

    def _console_systems(self) -> dict:
        """The transfer functions and state-space models in the console."""
        variables = self._console.interpreter.variables()
        return {name: value for name, value in sorted(
                    variables.items(), key=lambda item: item[0].lower())
                if isinstance(value, (ctl.TransferFunction, ctl.StateSpace))}

    def _fill_console_systems(self) -> None:
        menu = self._console_systems_menu
        menu.clear()
        systems = self._console_systems()
        for name, system in systems.items():
            action = QAction(name, menu)
            action.setToolTip(f"Load {name} as G(s)")
            action.triggered.connect(
                lambda _checked=False, n=name, s=system:
                self._on_console_system(n, s))
            menu.addAction(action)
        if not systems:
            empty = QAction("No systems in the workspace", menu)
            empty.setEnabled(False)
            menu.addAction(empty)

    def _build_status_bar(self) -> None:
        self._status = QStatusBar()
        self.setStatusBar(self._status)
        # Per workspace, on the right, shown only on their own page. Permanent
        # widgets, so a transient showMessage does not hide them.
        #  - Analyse: the stability lamp and the margins (`LoopStatus`).
        #  - Model: the status line and the file name, as ever.
        #  - Console: Idle or Running.
        model_status, model_file = self._sim_tab.status_widgets()
        self._status.addWidget(self._sim_tab.status_action)
        self._status.addWidget(model_status, 1)
        # A passing message hides both; what a run ended in matters more.
        self._sim_tab.simulated.connect(
            lambda _result: self._status.clearMessage())
        self._status.addPermanentWidget(model_file)
        self._loop_status = self._context.status
        self._status.addPermanentWidget(self._loop_status)
        self._console_state_label = QLabel("Idle")
        self._console_state_label.setAccessibleName("console state")
        self._console_state_label.setToolTip(
            "Whether the command window is running something")
        self._status.addPermanentWidget(self._console_state_label)
        self._console.run_state_changed.connect(self._sync_console_state)
        self._sync_status_bar()

    def _sync_console_state(self, running: bool | None = None) -> None:
        if running is None:
            running = self._console.running
        self._console_state_label.setText("Running" if running else "Idle")

    def _sync_status_bar(self) -> None:
        """Show the status widgets of the workspace in view, hide the rest."""
        current = self._stack.current
        for widget in (*self._sim_tab.status_widgets(),
                       self._sim_tab.status_action):
            widget.setVisible(current is Workspace.MODEL)
        self._loop_status.setVisible(current is Workspace.ANALYSE)
        self._console_state_label.setVisible(current is Workspace.CONSOLE)
        self._sync_console_state()

    # ── Event handlers ────────────────────────────────────────

    def _on_block_selected(self, block_id: str) -> None:
        bd = self._arch.get_block(block_id)
        self._editor.load_block(block_id, bd.tf, bd.label)
        self._editor.sync(self._arch)
        self._status.showMessage(f"Editing {bd.label}", 3000)

    def _on_signal_selected(self, signal_id: str) -> None:
        self._status.showMessage(f"Signal tap: {signal_id}", 2000)
        self._grid.set_active_signal(signal_id)
        self._grid.refresh(self._arch)

    def _on_tf_edited(self, block_id: str, tf: ctl.TransferFunction) -> None:
        self.change_loop(f"Edit {block_id}",
                         lambda: self._diagram.update_block(block_id, tf))

    def _on_arch_changed(self) -> None:
        self._update_all_tabs()

    def _on_controller_designed(self, tf: ctl.TransferFunction) -> None:
        """Design tab applied a new K2 — sync diagram and all tabs."""
        self.change_loop("Apply controller",
                         lambda: self._diagram.update_block("K2", tf))

    def _refresh_analyse(self) -> None:
        """Refresh every pane of the Analyse page."""
        self._grid.refresh(self._arch)

    def _on_modern_model_sent(self) -> None:
        """The Modern tab pushed its state-space model back as G(s)."""
        self.change_loop("Send model to G")

    def _on_linearised(self, tf, description: str) -> None:
        """
        A model was linearised on the Simulink tab: analyse it here.

        The linearised system becomes the plant G, with the controller reset
        to unity — the loop is already baked into the linearisation, so
        leaving K₂ in place would apply it twice.
        """
        if not self._loop_takes(tf):
            return

        def mutate() -> None:
            self._arch.set_block("G", tf)
            self._arch.set_block("K2", unity())

        self.change_loop("Load linearised model", mutate)
        self._stack.set_current(Workspace.ANALYSE)
        self._status.showMessage(
            "Linearised model loaded as G(s) — " +
            description.splitlines()[0], 8000)

    # ── Loop undo ─────────────────────────────────────────────

    def change_loop(self, text: str, mutate=None, *,
                    merge_key: str | None = None, live: bool = False) -> None:
        """
        Change the loop as one undoable step named ``text``.

        ``mutate`` (if any) makes the change. The step starts from the loop
        as last seen (`_loop_baseline`), so a widget that already wrote the
        architecture before telling us is covered too. ``merge_key`` folds
        consecutive changes with the same key into one step (a slider drag).
        """
        before = self._loop_baseline
        if mutate is not None:
            mutate()
        after = session_dict(self._arch)
        if after != before:
            self._loop_undo.push(ReplaceLoop(
                self._arch, before, after, text,
                self._after_loop_change, merge_key))
        self._after_loop_change(live)

    def _after_loop_change(self, live: bool = False) -> None:
        """
        Show the loop as it now is, and remember it as the baseline. ``live``
        (a drag in progress) moves the existing curves only.
        """
        self._loop_baseline = session_dict(self._arch)
        if live:
            self._context.refresh()
            self._grid.refresh(self._arch, live=True)
            return
        self._diagram.build()
        self._editor.sync(self._arch)
        self._update_all_tabs()
        self._refresh_status()
        self._design.loop_changed()
        self._sync_title()

    def _on_console_executed(self, _result=None) -> None:
        """A console command may have changed ``arch`` behind our back."""
        after = session_dict(self._arch)
        if after == self._loop_baseline:
            return
        self._loop_undo.push(ReplaceLoop(
            self._arch, self._loop_baseline, after, "Console change",
            self._after_loop_change))
        self._loop_baseline = after
        self._diagram.build()
        self._editor.sync(self._arch)
        self._design.loop_changed()

    def _sync_undo_group(self) -> None:
        """Point Edit > Undo at the stack of the workspace in view."""
        group = getattr(self, "_undo_group", None)
        if group is None:
            return
        canvas = self._sim_tab._canvas
        # Descending into a subsystem swaps the canvas's stack; keep the group
        # to the stacks still in use.
        live = {self._loop_undo, canvas.undo_stack,
                *(entry[2] for entry in canvas._stack)}
        for stack in group.stacks():
            if stack not in live:
                group.removeStack(stack)
        for stack in live:
            if stack not in group.stacks():
                group.addStack(stack)
        current = self._stack.current
        if current is Workspace.ANALYSE:
            active = self._loop_undo
        elif current is Workspace.MODEL:
            # No active stack while a run locks the model: Edit > Undo is
            # greyed (the group would undo past the canvas's own refusal).
            active = None if canvas.locked else canvas.undo_stack
        else:
            active = None
        if active is not None:
            self._undo_seen[active] = active.index()
        group.setActiveStack(active)

    def _on_undo_index(self, index: int) -> None:
        stack = self._undo_group.activeStack()
        if stack is None:
            return
        seen = self._undo_seen.get(stack, index)
        self._undo_seen[stack] = index
        if index < seen and stack.redoText():
            self._status.showMessage(f"Undo: {stack.redoText()}", 3000)

    # ── Full refresh ──────────────────────────────────────────

    def _update_all_tabs(self) -> None:
        """Refresh what is on screen now; the rest lazily when selected."""
        self._context.refresh()
        self._refresh_analyse()

    def _on_workspace_changed(self, workspace) -> None:
        """Refresh whatever the new page shows, and tell the menu."""
        if workspace is Workspace.ANALYSE:
            self._update_all_tabs()
        elif workspace is Workspace.CONSOLE:
            self._console.focus()
        elif workspace is Workspace.START:
            self._start.refresh()
            # Typing goes to the transfer function; without this the first
            # rail button took the focus and showed its focus frame.
            self._start.numerator.setFocus(Qt.OtherFocusReason)
        # Cedric follows the workspace, and the View menu's Side panel and
        # Cedric marks follow its panel (there is no dock state to restore).
        self._place_cedric(workspace)
        self._sync_view_menu()
        self._sync_status_bar()
        self._sync_file_tips()
        self._sync_undo_group()
        self._status.showMessage(workspace.description, 4000)

    def show_workspace(self, workspace) -> None:
        self._stack.set_current(workspace)

    def _run_from_help(self, source: str):
        """A help page's Run: the example runs at the prompt, in view."""
        self._stack.set_current(Workspace.CONSOLE)
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        return self._console.execute(source)

    def _push_to_console(self) -> None:
        """Put the current plant and loop into the workspace under short names."""
        self._console.push(
            arch=self._arch,
            G=self._arch.block_tf("G"),
            K2=self._arch.block_tf("K2"),
            L=self._arch.loop_tf(),
            T=self._arch.get_closed_loop_tf("r", "y"),
            model=self._sim_tab._canvas.root_model(),
        )
        self._stack.set_current(Workspace.CONSOLE)
        self._status.showMessage(
            "G, K2, L, T, arch and model are now in the workspace", 6000)

    def _refresh_status(self) -> None:
        """
        Refresh the context bar.

        The status bar used to carry ``G=[1, 2]/[1, 3, 3, 1]`` — coefficient
        arrays, no factorisation, no verdict. That job belongs to the context
        bar now; the status bar is for transient messages.
        """
        self._context.refresh()

    # ── File I/O ──────────────────────────────────────────────

    def _new_session(self) -> None:
        # The same architecture object, loaded with the default loop: the undo
        # stack, the panes, the diagram, the snapshot bar and the console all
        # hold it, and none of them has to be handed a new one.
        fresh = session_dict(CourseArchitecture(
            G  = first_order(1.0, 1.0),
            K2 = unity(), K1 = unity(), H  = unity(),
        ))
        self.change_loop("New loop",
                         lambda: load_session_dict(self._arch, fresh))

    def _save_session(self) -> None:
        """Save on Analyse: a project's loop.json in place, without asking;
        without a project, a loop file the user picks."""
        if self._project is not None:
            self.save_project_loop()
            return
        self._export_session()

    def _export_session(self) -> None:
        """A copy of the loop, anywhere (Save as… on Analyse)."""
        start = (str(self._project.root / "loop copy.json")
                 if self._project is not None else "")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save loop", start, "Loop files (*.json)")
        if not path:
            return
        if not self._write_file("Save loop", path, json.dumps(
                session_dict(self._arch), indent=2)):
            return
        self._status.showMessage(f"Saved to {path}", 4000)

    def _write_file(self, title: str, path, text: str) -> bool:
        """Write a file the user asked for; a failure is said, not raised."""
        try:
            write_text(path, text)
        except OSError as exc:
            QMessageBox.critical(self, title,
                                 f"{path} could not be written.\n\n{exc}")
            return False
        return True

    def _open_session(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Open loop",
            str(self._project.root) if self._project is not None else "",
            "Loop files (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.change_loop("Open loop",
                             lambda: load_session_dict(self._arch, data))
            self._status.showMessage(f"Loaded {path}", 4000)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Load error", str(exc))

    # The File menu acts on the workspace in view. Tests patch the dialogs the
    # targets open (QFileDialog), never these dispatchers.

    def file_new(self) -> None:
        """Ctrl+N: a default loop, an untitled model, or a new script
        (a live script when the Live tab is showing)."""
        workspace = self._stack.current
        if workspace is Workspace.CONSOLE and self._console.live_active:
            self._console.live.new_document()
        else:
            self.new_in(workspace)

    def new_in(self, workspace) -> None:
        """File ▸ New ▸ Script, Model or Loop, in its workspace."""
        if workspace is Workspace.MODEL:
            self._stack.set_current(Workspace.MODEL)
            self._sim_tab.new_model()
        elif workspace is Workspace.CONSOLE:
            self._stack.set_current(Workspace.CONSOLE)
            self._console.show_script()
            self._console.editor.new_document()
        else:
            self._stack.set_current(Workspace.ANALYSE)
            self._new_session()

    def file_open(self) -> None:
        """File ▸ Open…: a loop session, a model or a script, by workspace."""
        workspace = self._stack.current
        if workspace is Workspace.MODEL:
            self._sim_tab.open_model()
        elif workspace is Workspace.CONSOLE and self._console.live_active:
            self._console.live.open()
        elif workspace is Workspace.CONSOLE:
            self._console.editor.open_dialog()
        else:
            self._open_session()

    def file_save(self) -> None:
        """File ▸ Save: the loop, the model or the current script."""
        workspace = self._stack.current
        if workspace is Workspace.MODEL:
            self._sim_tab.save_model()
        elif workspace is Workspace.CONSOLE and self._console.live_active:
            self._console.live.save()
        elif workspace is Workspace.CONSOLE:
            self._console.editor.save()
        else:
            self._save_session()

    def file_save_as(self) -> None:
        """File ▸ Save as…: asks for a file, whichever workspace is in view."""
        workspace = self._stack.current
        if workspace is Workspace.MODEL:
            self._sim_tab.save_model_as()
        elif workspace is Workspace.CONSOLE and self._console.live_active:
            self._console.live.save_as()
        elif workspace is Workspace.CONSOLE:
            self._console.editor.save_as()
        else:
            self._export_session()      # a copy, anywhere, project or not

    _FILE_TIPS = {
        Workspace.ANALYSE: ("Open a saved loop", "Save the loop"),
        Workspace.MODEL: ("Open a model", "Save the model"),
        Workspace.CONSOLE: ("Open a script", "Save the script"),
    }

    _NEW_TIPS = {
        Workspace.ANALYSE: "Start again from the default loop",
        Workspace.MODEL: "A new, untitled model",
        Workspace.CONSOLE: "A new script (a live script on the Live tab)",
    }

    def _sync_file_tips(self) -> None:
        current = self._stack.current
        open_tip, save_tip = self._FILE_TIPS.get(
            current, self._FILE_TIPS[Workspace.ANALYSE])
        self._act_file_new.setStatusTip(self._NEW_TIPS.get(
            current, self._NEW_TIPS[Workspace.ANALYSE]))
        self._act_file_open.setStatusTip(open_tip)
        self._act_file_save.setStatusTip(save_tip)
        self._act_file_save_as.setStatusTip(save_tip + " under a new name")

    # ── files dropped on the window ─────────────────────────────

    @staticmethod
    def _dropped_files(mime) -> list[Path]:
        if not mime.hasUrls():
            return []
        return [Path(url.toLocalFile()) for url in mime.urls()
                if url.isLocalFile()]

    def dragEnterEvent(self, event) -> None:
        if self._dropped_files(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = self._dropped_files(event.mimeData())
        if paths:
            event.acceptProposedAction()
            self.open_files(paths)

    def open_files(self, paths) -> None:
        """Open each file where it belongs (models on Model, scripts on Console)."""
        for path in paths:
            self.open_recent(path)

    def _fill_examples_menu(self) -> None:
        """One entry per example model; each opens on the Model tab."""
        from ..examples import examples
        menu = self._examples_menu
        menu.clear()
        for example in examples():
            action = QAction(example.title, menu)
            action.setToolTip(example.summary)
            action.triggered.connect(
                lambda _checked=False, e=example: self.open_example(e))
            menu.addAction(action)
        if menu.isEmpty():
            empty = QAction("No examples installed", menu)
            empty.setEnabled(False)
            menu.addAction(empty)

    def open_example(self, example) -> bool:
        """
        Open an example model on the Model tab, as a copy to change.
        False when the user kept the unsaved model on the canvas instead.
        """
        if not self._settle_model():
            return False
        # The Model page first: a canvas that is not on screen has no size to
        # fit to (SimTab.load_model also fits when it is next shown).
        self._stack.set_current(Workspace.MODEL)
        self._sim_tab.load_model(example.path, remember=False)
        self._status.showMessage(f"{example.title}: {example.summary}", 8000)
        return True

    def _fill_recent_menu(self) -> None:
        """
        List the recent scripts and models, newest first.

        Rebuilt each time the menu opens, so a file deleted since it was
        opened is simply not offered.
        """
        menu = self._recent_menu
        menu.clear()
        paths = self.recent_files.paths()
        for n, path in enumerate(paths, start=1):
            prefix = f"&{n}  " if n < 10 else f"{n}  "
            action = QAction(f"{prefix}{path.name}   —   {path.parent}", menu)
            action.setToolTip(str(path))
            action.triggered.connect(
                lambda _checked=False, p=path: self.open_recent(p))
            menu.addAction(action)
        if not paths:
            empty = QAction("No recent files", menu)
            empty.setEnabled(False)
            menu.addAction(empty)
        menu.addSeparator()
        clear = QAction("&Clear recent files", menu)
        clear.setEnabled(bool(paths))
        clear.triggered.connect(self.recent_files.clear)
        menu.addAction(clear)

    def open_recent(self, path: str | Path) -> bool:
        """
        Open a recent file where it belongs: a model on the Model canvas, a
        script in the Console's Script tab. Returns whether it opened.
        """
        path = Path(path)
        # A project: its .evproj, or the folder holding one (R7).
        if path.suffix.lower() == projects.EXTENSION or path.is_dir():
            return self.open_project(path)
        # A .fmdl since saved as .evx opens as the .evx.
        path = preferred_file(path)
        if not path.is_file():
            self.recent_files.paths()          # forgets it
            self._status.showMessage(f"{path} no longer exists", 6000)
            return False
        if is_model_file(path):
            if not self._settle_model():
                return False
            self._stack.set_current(Workspace.MODEL)
            self._sim_tab.load_model(path)
        elif path.suffix.lower() in LIVE_SUFFIXES:
            # A live script: read by the Live tab (an .mlx is a zip, which
            # the plain-text editor cannot decode).
            if not self._console.live.open(path):
                return False
            self.recent_files.add(path)
            self._stack.set_current(Workspace.CONSOLE)
            self._console.show_live()
        elif path.suffix.lower() in OS_OPENED_SUFFIXES:
            # Figures and documents: the system's own viewer.
            if not self._open_with_system(path):
                self._cannot_open(path)
                return False
        else:
            try:
                self._console.editor.load_file(path)
            except (OSError, UnicodeDecodeError):
                # Binary or unknown: say so in words, never a codec message.
                self._cannot_open(path)
                return False
            self._stack.set_current(Workspace.CONSOLE)
            self._console.show_script()
        return True

    @staticmethod
    def _open_with_system(path: Path) -> bool:
        """Hand ``path`` to the operating system's default app."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _cannot_open(self, path: Path) -> None:
        """Tell the user Evans cannot open ``path``. A method so tests can
        answer it."""
        kind = path.suffix.lower() or "such"
        QMessageBox.information(
            self, "Cannot open the file",
            f"Evans cannot open {kind} files; use Reveal in the file "
            f"manager (right-click the file in the Files tab) to open it "
            f"with another program.")

    # ── Projects (Phase 8, R7) ────────────────────────────────

    @property
    def project(self) -> projects.Project | None:
        """The open project, or None: working without one, as before."""
        return self._project

    def loop_unsaved(self) -> bool:
        """Whether a project's loop differs from its loop.json."""
        return (self._project is not None and self._loop_saved is not None
                and self._loop_data() != self._loop_saved)

    def _loop_data(self) -> dict:
        """What a project's loop.json holds: the loop's blocks and, when
        there are any, its snapshots (the only way to keep more than one
        design of a loop)."""
        data = session_dict(self._arch)
        if len(self.snapshots):
            data["snapshots"] = self.snapshots.as_list()
        return data

    def _load_snapshots(self, data: dict) -> None:
        """The snapshots a loop.json holds, in place of the store's; an
        unreadable list is dropped with a note in the status bar."""
        try:
            self.snapshots.replace(data.get("snapshots", []))
        except (ValueError, KeyError, TypeError) as exc:
            self.snapshots.clear()
            self._status.showMessage(
                f"The loop's snapshots could not be read: {exc}", 8000)
        self._snapshot_bar.refresh()
        self._snapshot_bar.changed.emit()

    def _sync_title(self) -> None:
        if self._project is None:
            self.setWindowTitle(self.APP_TITLE)
            return
        mark = " ●" if self.loop_unsaved() else ""
        self.setWindowTitle(f"{self._project.name}{mark} — Evans")

    def _inform_project(self, title: str, text: str) -> None:
        """A project that could not be opened or made. A method so tests
        can answer it."""
        QMessageBox.warning(self, title, text)

    def _ask_new_project_path(self) -> Path | None:
        """Where the new project goes: ``<folder>/<name>``, its name the
        last part. A method so tests can answer it."""
        path, _ = QFileDialog.getSaveFileName(
            self, "New project", str(Path.home() / "MyProject"),
            f"Evans projects (*{projects.EXTENSION})")
        if not path:
            return None
        path = Path(path)
        if path.suffix.lower() == projects.EXTENSION:
            path = path.with_suffix("")
        return path

    def _ask_project_file(self) -> Path | None:
        """The .evproj to open. A method so tests can answer it."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Open project", "",
            f"Evans projects (*{projects.EXTENSION});;All files (*)")
        return Path(path) if path else None

    def new_project(self, folder: str | Path | None = None) -> bool:
        """
        File ▸ New ▸ Project…: settle unsaved work, make the folder (the
        project file, the subfolders, a default loop) and open it.
        """
        if folder is None:
            folder = self._ask_new_project_path()
        if folder is None or not self._settle_all():
            return False
        folder = Path(folder)
        try:
            made = projects.create(folder, folder.name)
        except projects.ProjectError as exc:
            self._inform_project("New project", str(exc))
            return False
        return self.open_project(made.root, settled=True)

    def open_project_dialog(self) -> bool:
        path = self._ask_project_file()
        return self.open_project(path) if path is not None else False

    def open_project(self, path: str | Path, *, settled: bool = False
                     ) -> bool:
        """
        Open the project at ``path`` (its folder or its .evproj): settle
        unsaved work, load its loop (a fresh undo history), make its folder
        the console's current folder with scripts/ on the path, and reopen
        what it had open last time. Returns whether it opened.
        """
        try:
            opened = projects.load(path)
            loop = projects.load_loop(opened)
            architecture_from_session(loop)     # refuse a broken loop first
        except projects.ProjectError as exc:
            self._inform_project("Open project", str(exc))
            return False
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            # A loop.json edited by hand or damaged: any shape is possible.
            self._inform_project(
                "Open project", f"The project's loop file cannot be read: "
                f"{exc}")
            return False
        if (self._project is not None
                and persist._key(self._project.root.resolve())
                == persist._key(opened.root.resolve())):
            self._status.showMessage(f"{opened.name} is open already", 4000)
            return True
        if not settled and not self._settle_all():
            return False
        self._leave_documents()
        if self._loop_data() != self._start_loop:
            # Untouched, it says nothing: at startup a project opens before
            # the loop kept from last time is back.
            self._keep_scratch_loop()

        self._project = opened
        project_files.set_project(opened)
        self._files.set_project(opened)
        self._model_files.set_project(opened)
        fresh = projects.default_loop()

        def load() -> None:
            # The defaults first: a loop.json naming only some blocks
            # leaves the others at the default, not at the last project's.
            load_session_dict(self._arch, fresh)
            load_session_dict(self._arch, loop)
        self.change_loop("Open project", load)
        self._loop_undo.clear()
        self._load_snapshots(loop)
        self._loop_saved = self._loop_data()
        self._loop_on_disk = disk_bytes(opened.loop_path)
        scripts = opened.root / "scripts"
        self._console.interpreter.set_project(
            str(opened.root), [str(scripts)] if scripts.is_dir() else [])
        self._restore_project_state(opened)
        self.recent_files.add(opened.file)
        self._act_close_project.setEnabled(True)
        self._sync_title()
        self._status.showMessage(f"Opened the project {opened.name}", 4000)
        return True

    def close_project(self) -> bool:
        """File ▸ Close project: settle unsaved work, remember what was
        open, and go back to working without a project."""
        if self._project is None:
            return True
        if not self._settle_all():
            return False
        self._leave_documents()
        name = self._project.name
        self._project = None
        self._loop_saved = None
        self._loop_on_disk = None
        # The project's snapshots are in its loop.json; they leave with it.
        self._load_snapshots({})
        project_files.set_project(None)
        self._files.set_project(None)
        self._model_files.set_project(None)
        self._console.interpreter.set_project(None)
        self._act_close_project.setEnabled(False)
        self._sync_title()
        self._status.showMessage(f"Closed the project {name}", 4000)
        return True

    def _leave_documents(self) -> None:
        """
        After `_settle_all`: remember what the project had open, then
        clear the scripts, the live script and the model, which are
        saved or were discarded, so the next project starts with its own.
        Nothing here asks again.
        """
        self._save_project_state()
        self._console.editor.close_all_settled()
        live = self._console.live
        if live.is_unsaved() or live.path is not None:
            live.new_document(settle=False)
        if self._sim_tab.is_unsaved() or self._sim_tab.model_path is not None:
            self._sim_tab.new_model(settle=False)

    def save_project_loop(self) -> bool:
        """The loop to the project's loop.json, in place."""
        if self._project is None:
            return False
        data = self._loop_data()
        path = self._project.loop_path
        if self._loop_on_disk is not None \
                and disk_bytes(path) not in (None, self._loop_on_disk) \
                and self._ask_overwrite_loop(path) != "overwrite":
            return False
        try:
            projects.save_loop(self._project, data)
        except OSError as exc:
            self._inform_project("Save loop", str(exc))
            return False
        self._loop_saved = data
        self._loop_on_disk = disk_bytes(path)
        self._sync_title()
        self._status.showMessage(
            f"Saved the loop to {self._project.loop_path}", 4000)
        return True

    def _ask_overwrite_loop(self, path: Path) -> str:
        """'overwrite' or 'cancel'. A method so tests can answer it."""
        return ask_overwrite(self, path)

    def _save_project_state(self) -> None:
        """What the project has open, for when it is opened again."""
        if self._project is None:
            return
        model = self._sim_tab.model_path
        persist.set_project_state(self._project.root, {
            "scripts": self._console.editor.open_state(),
            "model": str(model) if model is not None else "",
            "workspace": self._stack.current.value,
            "paneKeys": list(self._grid.keys),
            "paneSources": [source.name for source in self._grid.sources],
        })

    def _restore_project_state(self, opened: projects.Project) -> None:
        state = persist.project_state(opened.root)
        if not state:
            return
        scripts = state.get("scripts")
        if isinstance(scripts, dict):
            self._console.editor.reopen(scripts)
        model = state.get("model")
        if isinstance(model, str) and model and Path(model).is_file():
            self._sim_tab.load_model(model)
        if state.get("paneKeys"):
            self._restore_panes(state.get("paneKeys"),
                                state.get("paneSources"))
        try:
            workspace = Workspace(state.get("workspace"))
        except ValueError:
            return
        if workspace is not Workspace.START:      # a project is not Start
            self._stack.set_current(workspace)

    def _keep_scratch_loop(self) -> None:
        """Remember the loop outside any project for the next start; nothing
        when it is still the one Evans opens with."""
        if self._project is None:
            data = self._loop_data()
            persist.set_scratch_loop(
                {} if data == self._start_loop else data)

    def reopen_loop(self) -> bool:
        """At startup: the Analyse loop Evans last closed with, unless a
        project brought its own. Returns whether one came back."""
        data = persist.scratch_loop()
        if self._project is not None or not data:
            return False
        try:
            self.change_loop("Open loop",
                             lambda: load_session_dict(self._arch, data))
        except (ValueError, KeyError, TypeError, AttributeError):
            return False                        # damaged: the default stays
        self._loop_undo.clear()
        if "snapshots" in data:
            self._load_snapshots(data)
        return True

    def _restore_loop(self, item) -> None:
        """A loop left by a crash. A project's: its project opened, the loop
        loaded over it and left unsaved. One outside a project never lands
        in an open one: it waits for the next start without a project."""
        try:
            data = json.loads(item.text)
        except ValueError:
            return
        if not item.path and self._project is not None:
            persist.set_scratch_loop(data)
            return
        project_file = item.extra.get("project")
        if project_file and Path(project_file).is_file() and (
                self._project is None
                or self._project.file != Path(project_file)):
            self.open_project(project_file, settled=True)
        self.change_loop("Recovered loop",
                         lambda: load_session_dict(self._arch, data))
        if "snapshots" in data:
            self._load_snapshots(data)
        if (self._project is not None
                and str(self._project.loop_path) == item.path):
            self._loop_on_disk = recovery.restored_disk(item)
        self._stack.set_current(Workspace.ANALYSE)

    # ── Export ────────────────────────────────────────────────

    def _copy_report(self) -> None:
        """Put the full text report on the clipboard."""
        report = text_report(self._arch)
        QApplication.clipboard().setText(report)
        self._status.showMessage(
            f"Analysis report copied to clipboard ({len(report)} chars)", 5000)

    def _save_report(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Save analysis report", "evans-report.txt",
            "Text files (*.txt)")
        if not path:
            return
        if not self._write_file("Save analysis report", path,
                                text_report(self._arch)):
            return
        self._status.showMessage(f"Report written to {path}", 4000)

    def export_shown(self) -> None:
        """
        Ctrl+Shift+E: export what the workspace in view shows.

        Analyse, the pane grid as PNG; Model, the diagram; Console, the
        current figure. Start shows nothing to export, and says so.
        """
        workspace = self.current_workspace
        if workspace is Workspace.ANALYSE:
            self._export_active_pane()
        elif workspace is Workspace.MODEL:
            self._sim_tab.export_diagram()
        elif workspace is Workspace.CONSOLE:
            if self._figures.current_figure() is None:
                self._status.showMessage("No figure to export yet: plot "
                                         "something first", 6000)
            else:
                self._figures.save_current()
        else:
            self._status.showMessage("Nothing to export on the Start page",
                                     6000)

    def _export_active_pane(self) -> None:
        """The pane last clicked, as a figure; one that is not a plot (step
        metrics, a whole tab) as a picture of itself."""
        pane = self._grid.active_pane
        if pane is not None and not pane.save_figure():
            self._export_plot_png(pane.content or pane)

    def _export_plot_png(self, widget: QWidget | None = None) -> None:
        """Export the analysis pane grid (or ``widget``) as a PNG."""
        if not isinstance(widget, QWidget):         # the menu passes a bool
            widget = self._grid
        path, _ = QFileDialog.getSaveFileName(
            self, "Export analysis as PNG",
            project_files.dialog_start("figures", "evans-analysis.png"),
            "PNG images (*.png)")
        if not path:
            return
        if widget.grab().save(path):
            self._status.showMessage(f"Image written to {path}", 4000)
        else:
            QMessageBox.warning(self, "Export failed",
                                f"Qt could not write {path}")

    # ── Presets ───────────────────────────────────────────────

    def _load_preset_G(self, tf: ctl.TransferFunction) -> None:
        def mutate() -> None:
            self._arch.set_block("G", tf)
            self._arch.set_block("K2", unity())

        self.change_loop("Load preset", mutate)

    def apply_preset(self, method: str) -> None:
        """A plant preset (a name from ``_PRESETS``) as G, then Analyse:
        the Start page's preset buttons."""
        getattr(self, method)()
        self._stack.set_current(Workspace.ANALYSE)

    def begin_with(self, tf: ctl.TransferFunction) -> None:
        """The Start page's *Analyse*: ``tf`` becomes G(s), as one undoable
        step, and Analyse is shown."""
        self.change_loop("Begin with a transfer function",
                         lambda: self._arch.set_block("G", tf))
        self._stack.set_current(Workspace.ANALYSE)

    def open_documentation(self, *_ignored) -> None:
        help.open_help()

    # ── What shows at launch (Phase 8, R8) ────────────────────

    def apply_startup(self, *, files_given: bool = False,
                      restored: bool = True) -> None:
        """
        After `restore_layout`: Start, or what was open last time.

        Preferences ▸ On launch decides. *Start page* (the default) shows
        Start; *Reopen what was open* reopens the last project, else the
        workspace the layout put back. Nothing open last time (``restored``
        False: a first launch) shows Start either way. Files named on the
        command line skip all of it: they open where they belong.
        """
        if files_given:
            return
        if persist.startup_show() == "reopen" and restored:
            last = persist.last_project()
            if last and Path(last).is_file() and self.open_project(last):
                if self._stack.current is Workspace.START:
                    self._stack.set_current(Workspace.ANALYSE)
                return
            if last and not Path(last).is_file():
                self._status.showMessage(
                    f"{Path(last).name} was not found, so it was not "
                    f"reopened", 8000)
            return          # the workspace the layout put back (Start too)
        self._stack.set_current(Workspace.START)

    def _preset_first_order(self):  self._load_preset_G(first_order(1.0, 1.0))
    def _preset_so_under(self):     self._load_preset_G(second_order(1.0, 0.2, 2.0))
    def _preset_so_over(self):      self._load_preset_G(second_order(1.0, 2.0, 1.0))
    def _preset_double_int(self):   self._load_preset_G(ctl.TransferFunction([1],[1,0,0]))
    def _preset_unstable(self):     self._load_preset_G(ctl.TransferFunction([1],[1,-1]))
    def _preset_nmp(self):          self._load_preset_G(ctl.TransferFunction([-1,1],[1,2,1]))

    # ── About ────────────────────────────────────────────────

    def _show_about(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("About Evans")
        box.setTextFormat(Qt.RichText)
        box.setText(about_html())
        box.setIconPixmap(self.windowIcon().pixmap(64, 64))
        for label in box.findChildren(QLabel):
            label.setOpenExternalLinks(True)
        box.exec()


# ── Helpers ───────────────────────────────────────────────────

HOME_PAGE = "https://evans.leongorecki.eu/"
EVANS_WIKIPEDIA = "https://en.wikipedia.org/wiki/Walter_R._Evans"
KOFI = "https://ko-fi.com/leongorecki"


def about_html() -> str:
    """Help ▸ About: what Evans is, what it is built on, where to find it."""
    from .. import __version__
    return (
        f"<p><b>Evans {__version__}</b><br>Classical and modern control: "
        "analysis, a MATLAB-compatible console and a block-diagram "
        "simulator.</p>"
        "<p>In development since September 2026.</p>"
        "<p>Built with Python 3.12, PySide6 (Qt), pyqtgraph, NumPy, SciPy, "
        "SymPy, python-control and Matplotlib.</p>"
        f'<p>Named after <a href="{EVANS_WIKIPEDIA}">Walter R. Evans</a>, '
        "who invented the root locus.</p>"
        f'<p><a href="{HOME_PAGE}">{HOME_PAGE}</a><br>'
        f'<a href="{HOME_PAGE.rstrip("/")}/privacy.html">Privacy and legal</a>'
        "<br>"
        f'<a href="{KOFI}">Buy me a coffee</a> (Ko-fi)</p>'
        "<p><small>MATLAB and Simulink are registered trademarks of The "
        "MathWorks, Inc. Evans is an independent project, not affiliated "
        f"with or endorsed by MathWorks.{_notices_link()}</small></p>")


def _notices_link() -> str:
    """The licences of the libraries in a packaged build, which holds them."""
    bundle = getattr(sys, "_MEIPASS", None)
    path = Path(bundle) / "THIRD-PARTY-NOTICES.txt" if bundle else None
    if path is None or not path.is_file():
        return ""
    return f' <a href="{path.as_uri()}">Third-party licences</a>'


def _truthy(value) -> bool:
    """A saved bool: QSettings hands it back as "true" on some backends."""
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes")
    return bool(value)


def _tf_short(tf: ctl.TransferFunction) -> str:
    """Very short string for status bar."""
    num = tf.num[0][0]
    den = tf.den[0][0]
    n = ", ".join(f"{c:.3g}" for c in num)
    d = ", ".join(f"{c:.3g}" for c in den)
    return f"[{n}]/[{d}]"


def _as_tf(system) -> ctl.TransferFunction:
    """A console system as a transfer function: a state space converts."""
    if isinstance(system, ctl.TransferFunction):
        return system
    if hasattr(system, "A"):
        return ss_to_tf(system)
    return ctl.tf(float(system), 1)
