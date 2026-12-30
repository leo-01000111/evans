"""
The Simulink tab: palette · canvas · scope, plus a run toolbar.

The run happens on a worker thread. A stiff model or a long run can take
seconds, and a frozen window during a simulation is indistinguishable from a
crashed one — so the UI stays live, shows progress, and can be cancelled.
"""

from __future__ import annotations

import gc
import json
import sys
from pathlib import Path

import shiboken6
from PySide6.QtCore import (
    QEvent,
    QObject,
    QSize,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ...sim.compile import CompileError, compile_model
from ...sim.linearize import LinearizationError, linearize, steady_state
from ...sim.model import LEGACY_SUFFIX, SUFFIX, ModelError, PortRef, SimModel
from ...sim.scripts import (
    BEFORE_RUN,
    ON_OPEN,
    WHEN_TEXT,
    ScriptError,
    due,
    needs_trust,
    path_key,
    run_scripts,
)
from ...sim.scripts import resolve as resolve_script
from ...sim.solver import SimulationError, resolve_solver, simulate
from ...sim.workspace import (
    WorkspaceError,
    has_code,
    is_plain,
    resolve_model,
    stop_time,
)
from .. import collector, iconset, keys, persist, theme
from ..design import NORMAL, TIGHT
from ..guard import GuardedPanel, guard
from ..number_box import NumberBox
from ..side_panel import SidePanel
from ..unsaved import ask_overwrite, ask_to_save, disk_bytes, marked
from .arrange import (
    ArrangePanel,
    OverflowStyle,
    PropertiesTab,
    hidden_actions,
)
from .canvas import SimCanvas
from .inspector import BlockInspector
from .palette import STRIP_WIDTH, PaletteDock
from .scope import ScopeWidget
from .scope_window import ScopeView, ScopeWindow

#: The solver combo, group by group with a separator between: Simulink's
#: variable-step names, the fixed-step ones, then the scipy names they map to.
SOLVER_MENU = (
    ["ode45", "ode23", "ode15s", "ode23s", "ode23t", "ode113"],
    ["ode1", "ode2", "ode3", "ode4", "ode5"],
    ["RK45", "RK23", "DOP853", "LSODA", "Radau", "BDF"],
)


#: Seconds between the interpreter's offers to switch threads while a run is
#: going. The solver is pure Python, so at the default 5 ms the UI thread
#: could wait seconds for the GIL and the window froze (R6d diagnosis,
#: 2026-11-23: longest UI stall 2.6 s at 5 ms, 80 ms at 0.5 ms).
RUN_SWITCH_INTERVAL = 0.0005


class _Worker(QObject):
    """Runs one simulation off the GUI thread."""

    finished = Signal(object)
    failed = Signal(str)
    progress = Signal(float)

    def __init__(self, model: SimModel, options: dict) -> None:
        super().__init__()
        self.model = model
        self.options = options
        self.cancelled = False

    def run(self) -> None:
        def tick(fraction: float) -> None:
            self.progress.emit(fraction)
            if self.cancelled:
                raise SimulationError("cancelled")

        try:
            self.finished.emit(simulate(self.model, progress=tick,
                                        **self.options))
        except (SimulationError, CompileError, ModelError, ValueError) as exc:
            self.failed.emit(str(exc))
        except Exception as exc:                       # noqa: BLE001
            self.failed.emit(f"{type(exc).__name__}: {exc}")


_OverflowStyle = OverflowStyle

#: Stands for the path of a recovered model, in the session's allowed set.
RECOVERED = "<recovered>"


#: Past the text in a narrowed Stop or Step box, for the field's margins
#: and its cursor: this much text in the box's own font. A fixed few pixels
#: still clipped the last character on some displays.
SPIN_TEXT_SLACK = "000"


def _labelled(text: str, control: QWidget) -> QWidget:
    """A toolbar-sized ``label [control]`` pair that can be hidden as a unit."""
    holder = QWidget()
    row = QHBoxLayout(holder)
    row.setContentsMargins(TIGHT, 0, 0, 0)
    row.setSpacing(TIGHT)
    caption = QLabel(text)
    caption.setStyleSheet("color: palette(mid);")
    row.addWidget(caption)
    row.addWidget(control)
    return holder



class _StatusLine(QLabel):
    """A one-line status that keeps its whole text as its tooltip."""

    def setText(self, text: str) -> None:  # noqa: N802 (Qt's name)
        super().setText(text)
        self.setToolTip(text)

#: Solver threads that may still be running, each with its worker. A
#: QThread destroyed while it runs takes the whole process down (an abort,
#: or heap corruption on Windows), so a run's thread is never a child of
#: the tab: it lives here until it has finished, however long a slow solver
#: step makes it outlast its tab, and is let go on the GUI thread.
_LIVE: set = set()


def _reap() -> None:
    """Let go of the solver threads that have finished."""
    for pair in [p for p in _LIVE if p[0].isFinished()]:
        _LIVE.discard(pair)


#: Whether automatic garbage collection was on before the current run.
_GC_STATE: dict = {"paused": False}


def _pause_gc() -> None:
    """
    Collect now, on the GUI thread, and pause automatic collection for a run.

    A collection runs on whichever thread happens to allocate, so during a
    run it would mostly run on the solver thread, and there it could free
    the Python side of Qt objects that belong to the GUI thread: heap
    corruption on Windows (CI, 2026-11-30). Reference counting still frees
    almost everything; cycles wait for the collection at the end of the run.

    In the app automatic collection is already off (``ui/collector.py``
    collects from the event loop), and there is nothing to pause.
    """
    if _GC_STATE["paused"] or collector.managed():
        return
    gc.collect()
    if gc.isenabled():
        gc.disable()
        _GC_STATE["paused"] = True


def _resume_gc() -> None:
    """Back to automatic collection once no run is going, collecting here."""
    if _GC_STATE["paused"] and not any(t.isRunning() for t, _ in _LIVE):
        _GC_STATE["paused"] = False
        # A run's thread can end after the collector took over (a test that
        # switched it off, then on): it decides then, so never turn
        # automatic collection back on under it.
        if not collector.managed():
            gc.enable()
        gc.collect()


class _Reaper(QObject):
    """Lives on the GUI thread; a finished run's thread is let go here."""

    def reap(self) -> None:
        _reap()
        _resume_gc()


_REAPER: list = []


def _reaper() -> _Reaper:
    """The one reaper, made on first use (on the GUI thread, by a run)."""
    if not _REAPER:
        _REAPER.append(_Reaper())
    return _REAPER[0]


def _stop_all(timeout_ms: int = 5000) -> None:
    """Cancel every run still going and wait for its thread (at quit)."""
    for thread, worker in list(_LIVE):
        worker.cancelled = True
        thread.quit()
        thread.wait(timeout_ms)
    _reap()
    _resume_gc()


class SimTab(QWidget, GuardedPanel):
    """Model, run, inspect."""

    #: Emitted when the user linearises a model — the analysis tabs pick it up.
    linearised = Signal(object, str)       # TransferFunction, description
    #: A model file was opened or saved — the recent-files list listens.
    file_used = Signal(object)             # Path
    files_dropped = Signal(list)           # local files dropped on the canvas
    #: The block palette was shown (True) or folded away (False); View ▸
    #: Block palette follows it.
    palette_changed = Signal(bool)
    #: A run finished; the console writes it to the workspace as ``out``.
    simulated = Signal(object)             # SimResult
    running_changed = Signal(bool)         # a run began (True) or ended

    #: Where the palette's folded/unfolded state is remembered.
    SETTINGS_ORG = "Evans"
    SETTINGS_APP = "Evans"

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._thread: QThread | None = None
        self._worker: _Worker | None = None
        self._result = None
        self._build_ui()
        # Quitting mid-simulation must stop the solver thread first: Qt
        # aborts the whole process if a QThread is destroyed while running.
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self.shutdown)
        self._load_default_model()

    # ── UI ──────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(2)
        self.install_error_banner(root)
        root.addWidget(self._build_toolbar())

        splitter = QSplitter(Qt.Horizontal)

        # The dock owns the width rules (a preferred width, not a floor — a
        # 180 px minimum here was one of the constraints that stopped the
        # window being narrowed) and folds away to a strip on request.
        self._palette_dock = PaletteDock()
        self._palette = self._palette_dock.palette
        self._splitter = splitter
        self._palette_width = 200
        splitter.addWidget(self._palette_dock)

        centre = QSplitter(Qt.Vertical)
        self._canvas = SimCanvas()
        self._canvas.files_dropped.connect(self.files_dropped)
        self._fit_pending = False
        centre.addWidget(self._canvas)
        self._arrange = ArrangePanel(self._canvas, self._align,
                                     self._distribute)
        #: The vertical tab that brings the closed side panel back.
        self._properties_tab = PropertiesTab(self._canvas, self._arrange)
        # The global scope: every logged signal, folded away behind a button
        # until asked for. A Scope block's own window (double-click it) is
        # the usual way to look at a run.
        self._centre = centre
        self._scope = ScopeWidget()
        # Its toggle sits under the inspector, not in a bar of its own under
        # the canvas, so a folded-away scope costs the diagram no height.
        self._global = self._scope
        self._global_button = QToolButton()
        self._global_button.setCheckable(True)
        self._global_button.setAutoRaise(True)
        self._global_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self._global_button.setToolTip(
            "Every signal the run logged, in one plot. Double-click a Scope "
            "block for its own window.")
        self._global_button.toggled.connect(self.set_global_scope_visible)
        centre.addWidget(self._global)
        centre.setCollapsible(1, False)
        centre.setStretchFactor(0, 3)
        centre.setStretchFactor(1, 2)
        splitter.addWidget(centre)
        #: Each open Scope block window, by the block's path.
        self._scope_windows: dict[str, ScopeWindow] = {}
        #: Each docked Scope block, in a tab of the side panel, by path.
        self._scope_docked: dict[str, ScopeView] = {}
        #: Scope blocks marked "Open at simulation start" in the run on screen.
        self._autoopen: list[str] = []

        # The inspector, so parameters can be edited with the diagram still
        # visible. They used to be a modal dialog on double-click: you could
        # not see the block you were editing, or compare two of them.
        # It is the Model workspace's side panel's *Properties* tab; the
        # main window adds Cedric as the last tab.
        self._inspector = BlockInspector()
        self._inspector.setMinimumWidth(0)
        #: The Model workspace's side panel: Properties, then Cedric.
        self.side_panel = SidePanel("model")
        properties = self.side_panel.add_tab("properties", "Properties")
        properties.layout().addWidget(self._inspector, stretch=1)
        properties.layout().addWidget(self._global_button,
                                      alignment=Qt.AlignLeft)
        splitter.addWidget(self.side_panel)
        self._properties_tab.clicked.connect(self.show_properties)
        self.side_panel.toggled.connect(self._sync_properties_tab)
        self._sync_properties_tab()
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setCollapsible(2, False)

        root.addWidget(splitter, stretch=1)

        # The status line and the model's file (marked when the diagram
        # differs from it, as the Live tab shows its script's). They live in
        # the main window's status bar while this page shows
        # (``status_widgets``), not in a row of their own under the canvas.
        self._status = _StatusLine()
        # One line that never widens the window; the full text is the tip.
        self._status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._file_label = QLabel("")
        # What a run leads to when no scope is open to show it. In a holder
        # of its own, so the window can hide it with the Model page.
        self._signals_btn = QToolButton()
        self._signals_btn.setText("Show signals")
        # As low as the status line, or the bar would grow when it appears.
        self._signals_btn.setStyleSheet(
            "QToolButton { padding: 0 6px; margin: 0; min-height: 0;"
            " border: 1px solid palette(text); }")
        self._signals_btn.setFixedHeight(
            self._status.fontMetrics().height() + 2)
        self._signals_btn.clicked.connect(
            lambda: self.set_global_scope_visible(True))
        self._signals_btn.hide()
        self._status_action = QWidget()
        action_row = QHBoxLayout(self._status_action)
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.addWidget(self._signals_btn)
        self._file_label.setStyleSheet("color: palette(mid);")

        self._palette.block_chosen.connect(self._canvas.add_block)
        self._canvas.status.connect(self._status.setText)
        self._canvas.model_changed.connect(self._on_model_changed)
        self._canvas.model_replaced.connect(self._settings_from_model)
        self._canvas.path_changed.connect(self._on_path_changed)
        self._canvas.selection_changed.connect(self._on_block_selected)
        self._canvas.about_to_click.connect(self._keep_typed)
        self._inspector.apply_requested.connect(self._apply_params)
        self._inspector.tune_requested.connect(
            lambda block_id: self._canvas.tune_pid(block_id))
        self._palette_dock.toggled.connect(self._on_palette_toggled)
        self._canvas.scope_requested.connect(self.show_scope)
        self._canvas.model_replaced.connect(self.close_scope_windows)
        self._show_global_scope(persist.global_scope_open())
        self._restoring_palette = False
        self._restore_palette_state()
        #: The model as its file holds it (None: unsaved whatever it is).
        self._saved_state: str | None = None
        self.mark_saved()
        #: The file the model on the canvas came from or was last saved to;
        #: None for the starter, an example, or one the console put there.
        self._path: Path | None = None
        #: Whether the model is the one Evans opened with; see `is_starter`.
        self._starter = False
        #: Whether this .fmdl's first Save has offered the new format.
        self._format_asked = False
        # Any other model on the canvas is not that file's.
        self._canvas.model_replaced.connect(self._forget_path)
        #: The console that runs model scripts (None: scripts cannot run),
        #: and where it looks for a script named without a folder.
        self._script_console = None
        self._script_search = list
        #: Untrusted models whose scripts the user let run this session.
        self._allowed_once: set[str] = set()
        self._canvas.code_pasted.connect(self._forget_answer)
        self._canvas.may_compile = (
            lambda ask: self.code_allowed(ask=ask))
        self._canvas.trusts_model = lambda: self.code_trusted(
            self._canvas.root_model())
        self._canvas.before_compile = lambda: self.run_model_scripts(
            self._canvas.root_model(), BEFORE_RUN)
        #: Projects whose scripts the user refused this session.
        self._project_refused: set[str] = set()
        #: Projects the user was told this session about their refusal.
        self._project_told: set[str] = set()
        self._show_unsaved()

    def _build_toolbar(self) -> QWidget:
        """
        A real ``QToolBar``, which is the whole point.

        This used to be one ``QHBoxLayout`` holding Run, Stop, stop time,
        solver, step, undo, redo, fit, up, a breadcrumb, Linearise, a progress
        bar and two file buttons — in a row that could not wrap. It demanded
        **1602 px**, and because a tab bar is as wide as its widest tab, that
        one row set the minimum width of the entire application at 2038 px:
        wider than a 1920 monitor, for someone who only wanted a Bode plot.

        A toolbar with ``setMovable(False)`` and overflow puts whatever does
        not fit behind a ``»`` button instead of pushing the window wider.
        Groups are separated the way the plan describes: run, settings,
        history, navigation, bridge, file.
        """
        bar = QToolBar()
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setIconSize(QSize(16, 16))
        bar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        bar.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)

        # ── the block palette ──
        # First, and checkable, so the state it shows is the state of the
        # palette: unchecked means folded away, and one click brings it back.
        self._palette_action = bar.addAction("Blocks")
        iconset.bind(self._palette_action, "blocks")
        self._palette_action.setCheckable(True)
        self._palette_action.setChecked(True)
        # Ctrl+B belongs to View ▸ Block palette (two actions with one
        # shortcut are ambiguous in Qt, and neither fires).
        self._palette_action.setToolTip(
            keys.label("Show or hide the block palette (Ctrl+B)"))
        self._palette_action.triggered.connect(
            lambda checked: self.set_palette_visible(checked))
        bar.addSeparator()

        # ── file ──
        # Near the start: a toolbar that runs out of room hides its *last*
        # entries, and at the end these were the ones a narrow window lost.
        for label, icon, slot, tip in (
            ("Open…", "open", self.open_model, "Open a model, .evx or .fmdl (Ctrl+O)"),
            ("Save", "save", self.save_model, "Save this model to its file (Ctrl+S)"),
        ):
            action = bar.addAction(label)
            iconset.bind(action, icon)
            action.setToolTip(keys.label(tip))
            action.triggered.connect(slot)
        # Save As is behind a small arrow beside Save: two buttons, so the
        # hover frame says which one a click will hit.
        save_menu = QMenu(bar)
        self._save_as_action = save_menu.addAction("Save As…")
        iconset.bind(self._save_as_action, "save")
        self._save_as_action.setToolTip(keys.label(
            "Save this model to a new file: .evx, or .fmdl for an older "
            "Evans (Ctrl+Shift+S)"))
        self._save_as_action.triggered.connect(self.save_model_as)
        self._save_more = QToolButton()
        self._save_more.setObjectName("SaveMore")
        self._save_more.setMenu(save_menu)
        self._save_more.setPopupMode(QToolButton.InstantPopup)
        self._save_more.setAutoRaise(True)
        self._save_more.setFocusPolicy(Qt.NoFocus)    # like the bar's own
        self._save_more.setToolTip(keys.label("Save As… (Ctrl+Shift+S)"))
        self._save_more.setAccessibleName("Save As")
        self._save_more_action = bar.addWidget(self._save_more)
        self._scripts_action = bar.addAction("Scripts…")
        iconset.bind(self._scripts_action, "edit")
        self._scripts_action.setToolTip(
            "Model scripts: .m files this model runs when it opens and "
            "before every run, to set the variables its blocks use")
        self._scripts_action.triggered.connect(self.edit_model_scripts)
        bar.addSeparator()

        # ── run ──
        self._run_btn = QPushButton("Run")
        iconset.bind(self._run_btn, "run")
        self._run_btn.setShortcut("Ctrl+R")
        self._run_btn.setToolTip(keys.label("Run the simulation (Ctrl+R)"))
        self._run_btn.clicked.connect(self.run_simulation)
        bar.addWidget(self._run_btn)

        self._stop_btn = QPushButton("Stop")
        iconset.bind(self._stop_btn, "stop", "hold_ink")
        self._stop_btn.setEnabled(False)
        self._stop_btn.setToolTip("Cancel the running simulation")
        self._stop_btn.clicked.connect(self._cancel)
        bar.addWidget(self._stop_btn)
        bar.addSeparator()

        # ── simulation settings ──
        self._t_end = NumberBox()
        self._t_end.setRange(1e-3, 1e6)
        self._t_end.setValue(10.0)
        self._t_end.setDecimals(3)
        self._t_end.setAccessibleName("stop time")
        self._t_end.setToolTip("Stop time (s)")
        self._t_end.valueChanged.connect(
            lambda v: self._store_setting("StopTime", float(v)))
        bar.addWidget(_labelled("Stop", self._t_end))

        # Simulink's names first, since that is what people type; the scipy
        # names stay below a separator, so an old habit (or a script that
        # sets "RK45") still finds its entry.
        self._solver = QComboBox()
        self._solver.addItems(SOLVER_MENU[0])
        for group in SOLVER_MENU[1:]:
            self._solver.insertSeparator(self._solver.count())
            self._solver.addItems(group)
        self._solver.setAccessibleName("solver")
        self._solver.currentTextChanged.connect(
            lambda text: self._store_setting("Solver", text))
        self._solver.setToolTip(
            "ode45 is a good default. ode15s or ode23s for stiff models "
            "(widely separated time constants); ode113 for tight tolerances. "
            "ode1–ode5 are fixed-step (Euler to Dormand–Prince), for matching "
            "what an embedded controller will do — they need a Step. "
            "Below the second line are the same methods by their scipy names.")
        bar.addWidget(_labelled("Solver", self._solver))

        self._step = NumberBox()
        self._step.setRange(0.0, 1e3)
        self._step.setDecimals(5)
        self._step.setValue(0.0)
        self._step.setSpecialValueText("auto")
        self._step.setAccessibleName("maximum step")
        self._step.setToolTip(
            "Maximum step; required for the fixed-step solvers.")
        self._step.valueChanged.connect(
            lambda v: self._store_setting("MaxStep", float(v)))
        bar.addWidget(_labelled("Step", self._step))
        bar.addSeparator()

        # ── history ──
        # Fit, Align and Space are not here: they are the arrange panel over
        # the canvas's corner (see arrange.py).
        undo = self._undo_action = bar.addAction("Undo")
        iconset.bind(undo, "undo")
        undo.setToolTip(keys.label("Undo (Ctrl+Z)"))
        undo.triggered.connect(lambda: self._canvas.undo_stack.undo())
        redo = self._redo_action = bar.addAction("Redo")
        iconset.bind(redo, "redo")
        redo.setToolTip(keys.label("Redo (Ctrl+Y)"))
        redo.triggered.connect(lambda: self._canvas.undo_stack.redo())
        bar.addSeparator()

        # ── subsystem navigation ──
        self._up_action = bar.addAction("Up")
        iconset.bind(self._up_action, "ascend")
        self._up_action.setToolTip("Leave this subsystem (Esc)")
        self._up_action.triggered.connect(lambda: self._canvas.ascend())
        self._up_action.setVisible(False)

        self._crumb = QLabel("")
        self._crumb.setStyleSheet("color: palette(mid);")
        bar.addWidget(self._crumb)
        bar.addSeparator()

        # ── the bridge to the analysis tabs ──
        lin = self._lin_action = bar.addAction("Linearise")
        iconset.bind(lin, "linearise")
        lin.setToolTip("Linearise the model and send it to the analysis tabs")
        lin.triggered.connect(self.linearise)

        # The progress bar lives outside the toolbar: it appears and vanishes,
        # and a toolbar that reflows every time a simulation starts is worse
        # than one that does not.
        self._progress = QProgressBar()
        self._progress.setMaximumWidth(160)
        self._progress.setVisible(False)

        wrapper = QWidget()
        row = QHBoxLayout(wrapper)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(NORMAL)
        row.addWidget(bar, stretch=1)
        row.addWidget(self._progress)
        self._toolbar = bar
        self._compact_level = 0
        self._fitting = False
        for box in (self._t_end, self._step):
            box.valueChanged.connect(lambda _v, b=box: self._refit_spin(b))
        self._style_overflow(bar)
        return wrapper

    # ── a narrow window ──
    #
    # As the window narrows the toolbar gives up room in this order, and only
    # then hides entries behind More: the Stop and Step boxes shrink to the
    # text they hold, Undo and Redo lose their words (the tooltip keeps
    # them), then Linearise does.

    #: What each compact level adds, in order.
    COMPACT_STEPS = ("fit the Stop and Step boxes", "Undo and Redo as icons",
                     "Linearise as an icon")

    def _set_compact(self, level: int) -> None:
        self._compact_level = level
        for box in (self._t_end, self._step):
            self._refit_spin(box)
        bar = self._toolbar
        for action, at in ((self._undo_action, 2), (self._redo_action, 2),
                           (self._lin_action, 3)):
            button = bar.widgetForAction(action)
            if isinstance(button, QToolButton):
                button.setToolButtonStyle(
                    Qt.ToolButtonIconOnly if level >= at
                    else Qt.ToolButtonTextBesideIcon)

    def _refit_spin(self, box: NumberBox) -> None:
        """At compact level 1 and over, ``box`` is as wide as its text."""
        if self._compact_level < 1:
            box.setMinimumWidth(0)
            box.setMaximumWidth(16777215)
            return
        # Around the text field: the border, the padding and the arrows. It
        # depends on the platform's style (52 px on Windows, 50 offscreen),
        # so it is measured once the box is laid out; it does not change
        # with the box's width.
        edit = box.lineEdit()
        if box.isVisible() and 0 < edit.width() < box.width():
            frame = box.width() - edit.width()
        else:
            frame = 2 * 2 + 6 + 22 + 20
        shown = (box.specialValueText()
                 if box.specialValueText() and box.value() == box.minimum()
                 else box.textFromValue(box.value()))
        text = box.prefix() + shown + box.suffix()
        # The field's own margins and the cursor: a few pixels past the text.
        fm = box.fontMetrics()
        box.setMinimumWidth(0)
        box.setMaximumWidth(16777215)
        full = box.sizeHint().width()           # never wider than unnarrowed
        box.setFixedWidth(min(full, frame + fm.horizontalAdvance(text)
                              + fm.horizontalAdvance(SPIN_TEXT_SLACK)))

    def _toolbar_room_needed(self) -> int:
        """The width the toolbar wants for every entry at its current level."""
        bar = self._toolbar
        layout = bar.layout()
        margins = layout.contentsMargins()
        width = margins.left() + margins.right() + 2 * TIGHT
        shown = 0
        for action in bar.actions():
            if not action.isVisible():
                continue
            widget = bar.widgetForAction(action)
            if widget is None:
                continue
            width += widget.sizeHint().width()
            shown += 1
        return width + layout.spacing() * max(shown - 1, 0)

    def _fit_toolbar(self) -> None:
        """Pick the least compact level at which every entry fits."""
        bar = getattr(self, "_toolbar", None)
        if bar is None or self._fitting or not shiboken6.isValid(bar):
            return
        self._fitting = True
        try:
            for level in range(len(self.COMPACT_STEPS) + 1):
                self._set_compact(level)
                if self._toolbar_room_needed() <= bar.width():
                    break
        finally:
            self._fitting = False

    def _style_overflow(self, bar: QToolBar) -> None:
        """
        Make the toolbar's overflow button impossible to miss.

        Qt shows a 10-pixel "»" when entries do not fit, which read as
        decoration: Open and Save went missing on a narrow window with no
        sign they existed. It becomes a labelled "More" button in the
        highlight colour, and its tooltip names what is hidden.
        """
        # Qt lays the overflow button out in a slot as wide as the style's
        # PM_ToolBarExtensionExtent, about 12 px; a labelled button in that
        # slot is cut off. The toolbar gets a style that asks for more.
        # Its base is a Fusion of its own: QProxyStyle takes ownership of a
        # base it is given, and handed the application's own style it freed
        # that style a second time at exit (an access violation after every
        # clean run).
        self._toolbar_style = _OverflowStyle()
        self._toolbar_style.setParent(bar)
        bar.setStyle(self._toolbar_style)
        self._overflow = bar.findChild(QToolButton, "qt_toolbar_ext_button")
        if self._overflow is None:
            return
        t = theme.tokens()
        self._overflow.setText("More")
        self._overflow.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self._overflow.setStyleSheet(
            f"QToolButton {{ background: {t.signal}; color: {t.on_signal}; "
            f"font-weight: 700; padding: 2px 8px; border: none; }}")
        bar.installEventFilter(self)
        self._update_overflow_hint()

    def _update_overflow_hint(self) -> None:
        if getattr(self, "_overflow", None) is None:
            return
        # Queued by a resize, this can run after the window (and with it the
        # toolbar) is gone: the Python object outlives its C++ side.
        if not (shiboken6.isValid(self._toolbar)
                and shiboken6.isValid(self._overflow)):
            return
        hidden = hidden_actions(self._toolbar)
        self._overflow.setToolTip(
            "Not enough room for: " + ", ".join(hidden)
            + ". Click to reach them, or widen the window." if hidden
            else "")

    def eventFilter(self, obj, event) -> bool:     # noqa: N802 (Qt API)
        if obj is getattr(self, "_toolbar", None) and \
                event.type() in (QEvent.Resize, QEvent.Show,
                                 QEvent.LayoutRequest):
            if event.type() != QEvent.LayoutRequest:
                self._fit_toolbar()
            QTimer.singleShot(0, self, self._update_overflow_hint)
        return super().eventFilter(obj, event)

    # ── the palette ─────────────────────────────────────────────

    @property
    def palette_visible(self) -> bool:
        return not self._palette_dock.collapsed

    def set_palette_visible(self, visible: bool) -> None:
        self._palette_dock.set_collapsed(not visible)

    def _on_palette_toggled(self, collapsed: bool) -> None:
        """
        Hand the freed width to the canvas, and take it back on unfold.

        Capping the dock's maximum width is enough to *allow* the canvas to
        grow, but a splitter only reflows on the next resize; setting the sizes
        explicitly makes the change immediate. The width the palette had is
        remembered so unfolding restores it rather than guessing.
        """
        sizes = self._splitter.sizes()
        if len(sizes) == 3 and sum(sizes) > 0:
            if collapsed:
                if sizes[0] > STRIP_WIDTH:
                    self._palette_width = sizes[0]
                give = sizes[0] - STRIP_WIDTH
                self._splitter.setSizes(
                    [STRIP_WIDTH, sizes[1] + give, sizes[2]])
            else:
                # A hidden palette reports 0; it gets back its old width.
                take = max(self._palette_width - sizes[0], 0)
                self._splitter.setSizes(
                    [sizes[0] + take, max(sizes[1] - take, 0), sizes[2]])
        self._palette_action.blockSignals(True)
        self._palette_action.setChecked(not collapsed)
        self._palette_action.blockSignals(False)
        self.palette_changed.emit(not collapsed)
        if not self._restoring_palette:
            persist.open_settings(self.SETTINGS_ORG, self.SETTINGS_APP).setValue(
                "sim/palette_collapsed", collapsed)

    def _restore_palette_state(self) -> None:
        stored = persist.open_settings(self.SETTINGS_ORG, self.SETTINGS_APP).value(
            "sim/palette_collapsed", False, type=bool)
        self._restoring_palette = True
        try:
            self._palette_dock.set_collapsed(bool(stored))
        finally:
            self._restoring_palette = False

    # ── scopes ──────────────────────────────────────────────────

    def global_scope_visible(self) -> bool:
        return self._global_button.isChecked()

    def set_global_scope_visible(self, visible: bool) -> None:
        """Show or fold away the global scope, and remember which."""
        self._show_global_scope(visible)
        persist.set_global_scope_open(visible)

    def _show_global_scope(self, visible: bool) -> None:
        self._global_button.blockSignals(True)
        self._global_button.setChecked(visible)
        self._global_button.blockSignals(False)
        self._global_button.setArrowType(
            Qt.DownArrow if visible else Qt.RightArrow)
        self._global_button.setText(
            "Hide global scope" if visible else "Show global scope")
        self._scope.setVisible(visible)
        if visible:
            self._signals_btn.hide()
            total = sum(self._centre.sizes())
            if total > 0:
                self._centre.setSizes([total * 3 // 5, total - total * 3 // 5])

    def status_widgets(self) -> tuple[QLabel, QLabel]:
        """The status line and the file name, for the window's status bar."""
        return self._status, self._file_label

    @property
    def status_action(self) -> QWidget:
        """Beside the status line: the button a run with no scope offers."""
        return self._status_action

    def _result_in_view(self) -> bool:
        """Whether some scope, of a block or the global one, is on show."""
        return (self.global_scope_visible()
                or any(w.isVisible() and not w.isMinimized()
                       for w in self._scope_windows.values())
                or (bool(self._scope_docked) and self.side_panel.is_open))

    def scope_windows(self) -> dict[str, ScopeWindow]:
        """The open Scope block windows, by block path."""
        return dict(self._scope_windows)

    def docked_scopes(self) -> dict[str, ScopeView]:
        """The Scope blocks docked in the side panel, by block path."""
        return dict(self._scope_docked)

    def show_scope(self, key: str) -> None:
        """
        What a double-click on a Scope block does: raise it where it already
        is, else open it where the preference ``model/scopeOpensIn`` says
        (its own window by default, or a tab of the Model side panel).
        """
        if key in self._scope_docked:
            self._show_docked(key)
        elif key in self._scope_windows or persist.scope_opens_in() != "panel":
            self.open_scope_window(key)
        else:
            self.dock_scope(key)
        self._signals_btn.hide()

    def open_start_scopes(self) -> None:
        """
        Open (or raise) the Scope blocks marked *Open at simulation start*,
        where ``model/scopeOpensIn`` says. Called when a run starts and again
        when it ends, so a student pressing Run sees the result.
        """
        for key in self._autoopen:
            self.show_scope(key)

    def open_scope_window(self, key: str) -> ScopeWindow:
        """
        Open (or raise) the window of the Scope block at path ``key``. One
        that is docked comes out of the side panel into its window.
        """
        if key in self._scope_docked:
            return self.undock_scope(key)
        window = self._scope_windows.get(key)
        if window is None:
            model_name = self._canvas.root_model().name
            window = ScopeWindow(key, self._scope_title(key), model_name,
                                 self)
            self._register_window(window)
            window.show_result(self._result, model_name,
                               history=self._scope.history)
        window.show()
        window.raise_()
        window.activateWindow()
        return window

    def _register_window(self, window: ScopeWindow) -> None:
        window.closed.connect(self._forget_scope_window)
        window.view.dock_toggled.connect(self.dock_scope)
        self._scope_windows[window.key] = window

    def dock_scope(self, key: str) -> ScopeView:
        """
        Move the Scope block ``key`` into the side panel as a tab. It is the
        same widget the window held, so curves and ticks survive.
        """
        if key in self._scope_docked:
            self._show_docked(key)
            return self._scope_docked[key]
        window = self._scope_windows.pop(key, None)
        if window is None:
            model_name = self._canvas.root_model().name
            view = ScopeView(key, self._scope_title(key), model_name)
            view.show_result(self._result, model_name,
                             history=self._scope.history)
        else:
            view = window.release_view()
            view.dock_toggled.disconnect(self.dock_scope)
        view.dock_toggled.connect(self.undock_scope)
        view.retitled.connect(lambda k=key: self._retitle_docked(k))
        view.set_docked(True)
        self._scope_docked[key] = view
        self.side_panel.add_tab(self._dock_key(key), self._dock_title(view),
                                view, before="cedric")
        self._show_docked(key)
        return view

    def undock_scope(self, key: str) -> ScopeWindow:
        """Move a docked Scope block back into a window of its own."""
        view = self._scope_docked.pop(key, None)
        if view is None:
            return self.open_scope_window(key)
        view.dock_toggled.disconnect(self.undock_scope)
        view.retitled.disconnect()
        view.setParent(None)                    # out of the tab, alive
        self.side_panel.remove_tab(self._dock_key(key))
        window = ScopeWindow(key, view.title, view.model_name, self,
                             view=view)
        self._register_window(window)
        window.show()
        window.raise_()
        window.activateWindow()
        return window

    @staticmethod
    def _dock_key(key: str) -> str:
        return f"scope:{key}"

    @staticmethod
    def _dock_title(view: ScopeView) -> str:
        return f"Scope: {view.title}"

    #: What a docked scope asks of the panel at least (px).
    DOCKED_SCOPE_WIDTH = 420

    def _show_docked(self, key: str) -> None:
        self.side_panel.set_open(True)
        view = self._scope_docked.get(key)
        if view is not None:
            # The panel's own width is for the inspector; a plot needs more.
            # Its page scrolls sideways when it has less, so clipped is the
            # fallback, not the first thing the student sees.
            margin = 2 * TIGHT + 24
            self.side_panel.ensure_width(max(
                self.DOCKED_SCOPE_WIDTH,
                view.minimumSizeHint().width() + margin))
        self.side_panel.set_current(self._dock_key(key))

    def _retitle_docked(self, key: str) -> None:
        view = self._scope_docked.get(key)
        if view is not None:
            self.side_panel.set_title(self._dock_key(key),
                                      self._dock_title(view))

    def _scope_title(self, key: str) -> str:
        """A Scope block's title, read off the level on screen if it is there."""
        block_id = key.rsplit("/", 1)[-1]
        try:
            block = self._canvas.model.block(block_id)
        except ModelError:
            return block_id
        return str(block.params.get("title") or block_id)

    def _forget_scope_window(self, key: str) -> None:
        window = self.sender()
        if self._scope_windows.get(key) is window:
            del self._scope_windows[key]

    def close_scope_windows(self) -> None:
        """Close every Scope block window and docked tab: another model."""
        self._signals_btn.hide()
        windows, self._scope_windows = self._scope_windows, {}
        for window in windows.values():
            window.close()
        docked, self._scope_docked = self._scope_docked, {}
        for key, view in docked.items():
            view.hide()
            view.setParent(None)
            self.side_panel.remove_tab(self._dock_key(key))
            view.deleteLater()

    # ── the workspace ───────────────────────────────────────────

    @property
    def evaluate(self):
        """What reads ``Kp`` in a block parameter: the console, in the app."""
        return self._canvas.evaluate

    def set_evaluator(self, evaluate) -> None:
        self._canvas.evaluate = evaluate
        self._canvas.validate()

    def bridge(self, show) -> CanvasBridge:
        """The tab as the console's Simulink commands see it."""
        return CanvasBridge(self, show)

    def model_will_change(self, model: SimModel) -> None:
        """The console is about to edit ``model``'s diagram."""
        if model is self._canvas.top_model():
            self._canvas.will_be_edited()

    def model_edited(self, model: SimModel) -> None:
        """The console changed ``model``; redraw it if it is the one shown.
        A change of the diagram becomes an undo step."""
        if model is not self._canvas.top_model():
            return
        if not self._canvas.inside_subsystem:
            self._canvas.adopt_edit()
        self._settings_from_model()
        self._show_unsaved()

    def block_renamed(self, model: SimModel, old: str, new: str) -> None:
        """An open Scope at or under block path ``old`` moves to ``new``."""
        if model is not self._canvas.top_model():
            return

        def target(key: str) -> str | None:
            if key == old or key.startswith(old + "/"):
                return new + key[len(old):]
            return None

        for key in list(self._scope_docked):
            if target(key) is not None:
                self.undock_scope(key).close()
                self.dock_scope(target(key))
        for key, window in list(self._scope_windows.items()):
            if target(key) is not None:
                window.close()
                self._scope_windows.pop(key, None)
                self.open_scope_window(target(key))

    # ── run settings ────────────────────────────────────────────
    #
    # The stop time, solver and step belong to the model, as in Simulink:
    # they are saved in the .fmdl, and get_param/set_param read and write
    # them. The toolbar shows the model's and writes back to it.

    def _settings_from_model(self) -> None:
        settings = self._canvas.root_model().settings
        self._syncing = True
        try:
            stop = settings.get("StopTime", 10.0)
            # An expression is shown by its value when that runs nothing.
            self._t_end.setToolTip(
                f"Stop time: {stop}" if isinstance(stop, str)
                else "Stop time (s)")
            if not isinstance(stop, str) or is_plain(stop):
                try:
                    self._t_end.setValue(stop_time(stop))
                except WorkspaceError:
                    pass
            index = self._solver.findText(str(settings.get("Solver", "ode45")))
            if index >= 0:
                self._solver.setCurrentIndex(index)
            self._step.setValue(float(settings.get("MaxStep", 0.0) or 0.0))
        finally:
            self._syncing = False

    def _store_setting(self, name: str, value) -> None:
        if getattr(self, "_syncing", False) or not hasattr(self, "_canvas"):
            return
        self._canvas.root_model().settings[name] = value
        # The run settings are saved with the model, but are not on the
        # undo stack, so the canvas does not report them.
        self._show_unsaved()

    # ── inspector ───────────────────────────────────────────────

    def _on_block_selected(self, item) -> None:
        self._inspector.show_block(item.block if item is not None else None)
        # One block picked: bring its properties back if the panel was
        # closed. Not for several, and not while a rubber band is being
        # dragged (the selection passes through one block on the way).
        if (item is not None and not self.side_panel.is_open
                and self._canvas.rubberBandRect().isNull()):
            self.show_properties()

    @property
    def properties_tab(self):
        """The vertical tab shown while the side panel is closed."""
        return self._properties_tab

    def show_properties(self) -> None:
        """Open the side panel on Properties."""
        self.side_panel.set_current("properties")
        self.side_panel.set_open(True)

    def _sync_properties_tab(self, *_ignored) -> None:
        self._properties_tab.setVisible(not self.side_panel.is_open)
        self._properties_tab.place()

    def _apply_params(self, block_id: str, changes: dict) -> None:
        """Route the inspector's edit through the canvas's undo stack."""
        from . import commands as cmd

        self._canvas.undo_stack.push(
            cmd.SetParams(self._canvas, block_id, changes))

    def _keep_typed(self) -> None:
        """
        A click on the diagram may pick another block: apply what was typed
        for this one first, or say that it was not.
        """
        problem = self._inspector.commit_edits()
        if problem:
            self._status.setText(f"Not applied. {problem}")

    def _apply_typed(self) -> None:
        """
        Apply the values typed in Properties and not applied yet, so what
        runs, or is saved, is what the panel shows; one the block refuses
        stops here.
        """
        problem = self._inspector.commit_edits()
        if problem:
            self.show_properties()
            raise SimulationError(
                f"{problem}. Correct it in Properties, then try again.")

    # ── arranging ───────────────────────────────────────────────

    def _align(self, axis: str) -> None:
        self._canvas.align_selection(axis)

    def _distribute(self, axis: str) -> None:
        self._canvas.distribute_selection(axis)

    # ── default model ───────────────────────────────────────────

    def _load_default_model(self) -> None:
        """Start on a working loop rather than a blank sheet."""
        self._canvas.set_model(course_loop())
        self._canvas.fit_all()
        self._settings_from_model()
        # The starter is not the user's work: nothing to recover yet.
        self.mark_saved()
        self._starter = True

    # ── running ─────────────────────────────────────────────────

    @guard("Simulation")
    def run_simulation(self) -> None:
        if self._thread is not None:
            return
        self._apply_typed()
        # Before anything reads the workspace: they define what it reads.
        self.run_model_scripts(self._canvas.root_model(), BEFORE_RUN)
        # After them: a yes to a model's scripts covers its code as well.
        self._require_trust("run")
        problem = self._canvas.validate()
        if problem and "Algebraic loop" not in problem:
            raise CompileError(problem)

        solver = self._solver.currentText()
        step = self._step.value()
        _, is_fixed = resolve_solver(solver)
        if is_fixed and step <= 0:
            raise SimulationError(
                f"{solver} is a fixed-step solver, so it needs an explicit "
                f"step size — set 'Step' to something below your fastest time "
                f"constant.")

        settings = self._canvas.root_model().settings
        t_end = self._t_end.value()
        if isinstance(settings.get("StopTime"), str):
            try:
                t_end = stop_time(settings["StopTime"],
                                  self._canvas.evaluator())
            except WorkspaceError as exc:
                raise SimulationError(str(exc)) from None
        options = {
            "t_end": t_end,
            "solver": solver,
            "max_step": step if step > 0 else None,
            "rtol": float(settings.get("RelTol", 1e-6)),
            "atol": float(settings.get("AbsTol", 1e-9)),
            "n_points": 2000,
        }

        # The workspace is read here, on the thread that owns it: expressions
        # evaluated, code blocks given their variables. The solver thread
        # gets the compiled copy and never touches the workspace.
        compiled = compile_model(self._canvas.root_model().copy(),
                                 self._canvas.evaluator())
        self._autoopen = [
            str(bid) for bid, plan in compiled.plans.items()
            if plan.block.type_name == "Scope"
            and plan.block.params.get("open_at_start")]
        self._worker = _Worker(compiled, options)
        _reap()
        _pause_gc()
        self._thread = QThread()                 # not the tab's child: _LIVE
        _LIVE.add((self._thread, self._worker))
        # Even if the tab is gone by then, the end of the run lets go of the
        # thread and turns collection back on (queued to the GUI thread).
        self._thread.finished.connect(_reaper().reap)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        # The thread ends with its run, whether or not the tab is still
        # there to tear it down (``quit`` is safe from any thread).
        for done in (self._worker.finished, self._worker.failed):
            done.connect(self._thread.quit, Qt.DirectConnection)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.progress.connect(self._on_progress)

        self._run_btn.setEnabled(False)
        self._stop_btn.setEnabled(True)
        self._progress.setVisible(True)
        self._progress.setValue(0)
        self._status.setText("Running…")
        self._signals_btn.hide()
        self._lock_model(True)
        self.open_start_scopes()
        self._saved_switch = sys.getswitchinterval()
        sys.setswitchinterval(RUN_SWITCH_INTERVAL)
        self._thread.start()

    def _on_progress(self, fraction: float) -> None:
        self._progress.setValue(int(fraction * 100))

    def _on_finished(self, result) -> None:
        self._teardown_thread()
        self._result = result
        self._scope.show_result(result)
        model_name = self._canvas.root_model().name
        for window in self._scope_windows.values():
            window.show_result(result, model_name)
        for view in self._scope_docked.values():
            view.show_result(result, model_name)
        self.simulated.emit(result)
        self.open_start_scopes()
        note = f"Done: {len(result.t)} samples, {result.solver}"
        if result.warnings:
            note += "   ⚠ " + result.warnings[0].splitlines()[0]
        self._status.setText(note)
        self._signals_btn.setVisible(not self._result_in_view())

    def _on_failed(self, message: str) -> None:
        self._teardown_thread()
        if message == "cancelled":
            self._status.setText("Cancelled.")
            return
        self.report_error("Simulation", SimulationError(message))
        self._status.setText("")

    def _cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancelled = True

    def shutdown(self) -> None:
        """Cancel a running simulation and wait for its thread to end."""
        self._abandon_run()
        _stop_all()

    @property
    def running(self) -> bool:
        """Whether a simulation is running: the model is locked meanwhile."""
        return self._thread is not None

    def _lock_model(self, locked: bool) -> None:
        """
        Make the model read-only while a run is on, or editable again.

        The run works on a compiled copy, but what the scopes then show would
        no longer be the diagram on screen if it could change under the run.
        The canvas refuses moves, wiring, deletes, pastes, quick insert and
        undo/redo; the inspector and the run settings go read-only.
        """
        self._canvas.set_locked(locked)
        self._inspector.set_read_only(locked)
        for control in (self._t_end, self._solver, self._step):
            control.setEnabled(not locked)
        self.running_changed.emit(locked)

    def _ask_stop_run(self) -> bool:
        """Whether to stop the run in progress. A method so tests can answer."""
        box = QMessageBox(
            QMessageBox.Question, "Simulation running",
            "A simulation is running. Stop it and continue?",
            QMessageBox.Yes | QMessageBox.No, self)
        box.setDefaultButton(QMessageBox.No)
        return box.exec() == QMessageBox.Yes

    def settle_run(self) -> bool:
        """
        Before the model is replaced or closed: stop the run, if the user
        agrees. True when nothing is running any more.
        """
        if self._thread is None:
            return True
        if not self._ask_stop_run():
            return False
        self._abandon_run()
        self._status.setText("Simulation stopped.")
        return True

    def _abandon_run(self) -> None:
        """Cancel the run and drop its results: they belong to a model that
        is about to be gone."""
        worker = self._worker
        if worker is not None:
            for signal, slot in ((worker.finished, self._on_finished),
                                 (worker.failed, self._on_failed),
                                 (worker.progress, self._on_progress)):
                try:
                    signal.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
        self._cancel()
        self._teardown_thread()

    def _teardown_thread(self) -> None:
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(2000)     # a slow step may outlast this: _LIVE
            self._thread = None
        self._worker = None
        _reap()
        _resume_gc()
        saved = getattr(self, "_saved_switch", None)
        if saved is not None:
            sys.setswitchinterval(saved)
            self._saved_switch = None
        self._run_btn.setEnabled(True)
        self._stop_btn.setEnabled(False)
        self._progress.setVisible(False)
        self._lock_model(False)

    # ── linearise ───────────────────────────────────────────────

    @guard("Linearisation")
    def linearise(self) -> None:
        """
        Linearise the model and hand the result to the analysis tabs.

        Input and output are taken from the selected blocks when two are
        selected, and guessed from the model otherwise.
        """
        self._apply_typed()
        # As before a run: InitFcn defines what the blocks read.
        self.run_model_scripts(self._canvas.root_model(), BEFORE_RUN)
        self._require_trust("linearised")
        evaluate = self._canvas.evaluator()
        model = resolve_model(self._canvas.root_model(), evaluate)
        in_port, out_port = self._linearisation_ports(model)
        compiled = compile_model(model, evaluate)

        point, unsettled = None, ""
        self._status.setText("Running the model until it settles…")
        self._status.repaint()
        try:
            point = steady_state(compiled)
        except LinearizationError:
            unsettled = ("The model did not settle in the time allowed, so "
                         "this is about its state at t = 0")

        # The model, not the compiled one: a Transport Delay or a Quantizer
        # is taken as a gain of 1 there, and would give 0 as it is.
        result = linearize(model, in_port, out_port, operating_point=point,
                           evaluate=evaluate)
        if unsettled:
            result.notes.insert(0, unsettled)
        self.linearised.emit(result.transfer_function(), result.summary())
        self._status.setText(result.summary().replace("\n", "   "))

    def _linearisation_ports(self, model: SimModel) -> tuple[str, str]:
        """
        Decide what to perturb and what to measure.

        If exactly two blocks are selected, the earlier one's input port and
        the later one's output port are used — an explicit choice always wins.
        Otherwise: perturb wherever the first source block drives (so the
        source's own value stays the operating point rather than becoming the
        perturbation), and measure the last block that is neither a source nor
        a sink, which for a control loop is the plant.
        """
        selected = self._canvas.selected_in_order()
        if len(selected) == 2:
            first, second = selected
            in_block, out_block = model.block(first), model.block(second)
            if in_block.inputs and out_block.outputs:
                return (f"{first}.{in_block.inputs[0]}",
                        f"{second}.{out_block.outputs[0]}")

        driven = None
        for block in model:
            if block.category != "Sources" or not block.outputs:
                continue
            wires = model.connections_from(PortRef(block.block_id,
                                                   block.outputs[0]))
            if wires:
                driven = str(wires[0].dst)
                break
        if driven is None:
            raise LinearizationError(
                "could not find an input to perturb. Connect a source block, "
                "or select the input block and the output block (in that "
                "order) and try again.")

        target = None
        for block in model:
            if block.outputs and block.category not in ("Sources", "Sinks"):
                target = f"{block.block_id}.{block.outputs[0]}"
        if target is None:
            raise LinearizationError("could not find an output to measure")
        return driven, target

    # ── files ───────────────────────────────────────────────────

    @guard("Open model")
    def open_model(self) -> None:
        from ..project_files import dialog_folder
        path, _ = QFileDialog.getOpenFileName(
            self, "Open model", dialog_folder("models", self._path),
            "Evans models (*.evx *.fmdl);;All files (*)")
        if path and self.settle_unsaved():
            self.load_model(path)

    def new_model(self, settle: bool = True) -> None:
        """An empty, untitled model, once the current one is settled
        (``settle=False``: the caller has settled it already)."""
        if settle and not self.settle_unsaved():
            return
        self._canvas.set_model(SimModel("untitled"))
        self._scope.clear()
        self._result = None
        self._forget_path()
        self.mark_saved()
        self._status.setText("New model")

    @guard("Open model")
    def load_model(self, path: str | Path, remember: bool = True) -> None:
        """
        Open a model file onto the canvas.

        ``remember`` puts it on the recent-files list; an example opened
        from the menu is not a file of the user's, so it stays off.
        """
        if not self.settle_run():
            return
        model = SimModel.load(path)
        # As PreLoadFcn does: before the canvas checks the parameters.
        self.run_model_scripts(model, ON_OPEN)
        self._canvas.set_model(model)
        self._fit_when_shown()
        self._scope.clear()
        self._result = None
        self._status.setText(f"Loaded {path}")
        if model.load_warnings:
            self._status.setText(
                f"Loaded {path}   ⚠ {model.load_warnings[0]}")
        if remember:
            # An example's file is inside Evans: Save asks where instead.
            self._path = Path(path)
        self.mark_saved()
        if remember:
            self.file_used.emit(Path(path))

    def _fit_when_shown(self) -> None:
        """Fit the model to the view; a view not on screen has no size, so wait."""
        self._canvas.fit_all()
        self._fit_pending = not self._canvas.isVisible()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._fit_pending:
            self._fit_pending = False
            # After this show has laid the canvas out.
            QTimer.singleShot(0, self, self._canvas.fit_all)

    # ── model scripts ───────────────────────────────────────────
    #
    # A model's .m files, run in the console's workspace on open and before
    # each run (see sim/scripts.py). The console is the one runner, so their
    # output and errors land where everything else's do.

    def set_script_console(self, console, search=list) -> None:
        """``console`` runs scripts (``run_model_script``, ``note``);
        ``search()`` lists the folders a bare script name is looked for in."""
        self._script_console = console
        self._script_search = search

    @staticmethod
    def _is_trusted(model: SimModel) -> bool:
        """A model built here, an example, or a file on the trusted list
        whose content is still the one that was trusted."""
        path = model.path
        if path is None:
            return True
        from ...examples import FOLDER
        if Path(path).resolve().parent == FOLDER:
            return True
        return persist.trust_of(path, model.file_digest) == persist.TRUSTED

    @staticmethod
    def _answer_key(model: SimModel) -> str:
        """What a "run this time" is remembered for: this file with this
        content."""
        if model.path is None:
            return RECOVERED
        return f"{path_key(model.path)}|{model.file_digest}"

    def scripts_allowed(self, model: SimModel, when: str) -> bool:
        """
        Whether ``model``'s scripts due ``when`` may run.

        Scripts inside the open project's folder are trusted once per
        project (`_project_allows`); any other script follows its model: a
        trusted model runs, else whatever the user answers (asked once a
        session).
        """
        scripts = due(model.scripts, when)
        inside = [s for s in scripts if self._in_project(model, s)]
        outside = [s for s in scripts if s not in inside]
        if inside and not self._project_allows():
            return False
        vouched = (model is not self._canvas.root_model()
                   or self._canvas.vouched)
        if vouched and (self._is_trusted(model) or not needs_trust(
                outside, when, model.path, [])):
            return True
        key = self._answer_key(model)
        if key in self._allowed_once or not outside:
            return True
        answer = self._ask_trust(model, when)
        if answer == "trust" and model.path is None:
            self._allowed_once.add(key)
        elif answer == "trust":
            persist.trust_model(model.path, model.file_digest)
        elif answer == "run":
            self._allowed_once.add(key)
        return answer in ("trust", "run")

    def code_allowed(self, model: SimModel | None = None,
                     ask: bool = True) -> bool:
        """
        Whether the MATLAB code inside ``model`` (the one on the canvas by
        default) may run: its expressions and code blocks, which compiling
        evaluates. Yes for the user's own and trusted models, those of a
        trusted project, and those with no code. Otherwise ``ask`` puts the
        question; without it the answer is no.
        """
        shown = self._canvas.root_model()
        model = shown if model is None else model
        if self.code_trusted(model) or not has_code(model):
            return True
        if not ask:
            return False
        answer = self._ask_code_trust(model)
        if answer == "trust" and model.path is not None:
            persist.trust_model(model.path, model.file_digest)
            if model is shown:
                self._canvas.vouched = True
        elif answer in ("trust", "run"):
            self._allowed_once.add(self._answer_key(model))
        return answer in ("trust", "run")

    def code_trusted(self, model: SimModel) -> bool:
        """
        Whether ``model`` is the user's own or one they said yes to, so its
        expressions may use the workspace and the user's functions. One that
        is not, but is allowed to run because it holds only numbers, is read
        with built-in names alone (``plain_evaluate``).
        """
        vouched = (model is not self._canvas.root_model()
                   or self._canvas.vouched)
        return ((vouched and self._is_trusted(model))
                or self._answer_key(model) in self._allowed_once
                or (model.path is not None
                    and self._in_trusted_project(model.path)))

    def _forget_answer(self) -> None:
        """Code was pasted in: an earlier yes did not cover it."""
        self._allowed_once.discard(
            self._answer_key(self._canvas.root_model()))

    @staticmethod
    def _changed_note(model: SimModel) -> str:
        """Said first in a trust question about a file trusted before."""
        if model.path is None or persist.trust_of(
                model.path, model.file_digest) != persist.CHANGED:
            return ""
        return ("You trusted this file before, but it has changed outside "
                "Evans since. ")

    def _require_trust(self, what: str) -> None:
        """Ask if need be; a No stops what was about to happen."""
        if not self.code_allowed():
            raise SimulationError(
                f"The model was not {what}: it contains MATLAB code and is "
                "not trusted.")

    @staticmethod
    def _in_trusted_project(path) -> bool:
        """A file of the open project, once its scripts are trusted."""
        from ..project_files import current
        project = current()
        return (project is not None
                and Path(path).resolve().is_relative_to(project.root.resolve())
                and persist.project_scripts_trusted(project.root))

    def _ask_code_trust(self, model: SimModel) -> str:
        """``"run"`` (this session), ``"trust"`` (from now on) or ``"skip"``."""
        name = Path(model.path).name if model.path is not None else model.name
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Run the model's code?")
        box.setText(f"{name} contains MATLAB code: parameters written as "
                    "expressions, or blocks of code.")
        box.setInformativeText(
            self._changed_note(model) + "That code can do anything your account can: read and write "
            "files, run programs. Run it only if you trust where this model "
            "came from.")
        run = box.addButton("Run this time", QMessageBox.AcceptRole)
        trust = box.addButton("Trust this model", QMessageBox.YesRole)
        skip = box.addButton("Don't run", QMessageBox.RejectRole)
        box.setDefaultButton(skip)
        box.setEscapeButton(skip)
        box.exec()
        clicked = box.clickedButton()
        if clicked is run:
            return "run"
        return "trust" if clicked is trust else "skip"

    def _in_project(self, model: SimModel, script) -> bool:
        """Whether ``script`` is a file inside the open project's folder."""
        from ..project_files import current
        project = current()
        if project is None or model.path is None:
            return False
        found = resolve_script(script, model.path, self._script_search())
        if found is None:
            return False
        try:
            found.resolve().relative_to(project.root.resolve())
        except ValueError:
            return False
        return True

    def _project_allows(self) -> bool:
        """
        The project's scripts may run: remembered in the settings for this
        folder (so a project shared to another machine asks there), else
        asked once. A No lasts the session.
        """
        from ..project_files import current
        project = current()
        if project is None:
            return False
        if persist.project_scripts_trusted(project.root):
            return True
        key = persist.project_key(project.root)
        if key in self._project_refused:
            return False
        if self._ask_project_trust(project):
            persist.trust_project_scripts(project.root)
            return True
        self._project_refused.add(key)
        return False

    def _ask_project_trust(self, project) -> bool:
        """Trust the scripts in ``project``? A method so tests can answer."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Trust the project's scripts?")
        box.setText(f"Trust the scripts in {project.name}?")
        box.setInformativeText(
            "The project's models run their scripts when they open and "
            "before each run. A script can do anything your account can: "
            "read and write files, run programs. Trust them only if you "
            "know where this project came from. Evans asks once per "
            "project on this computer.")
        yes = box.addButton("Trust the scripts", QMessageBox.YesRole)
        no = box.addButton("Don't run them", QMessageBox.RejectRole)
        box.setDefaultButton(no)
        box.setEscapeButton(no)
        box.exec()
        return box.clickedButton() is yes

    def _ask_trust(self, model: SimModel, when: str) -> str:
        """``"run"`` (this session), ``"trust"`` (from now on) or ``"skip"``."""
        names = ", ".join(s.name for s in due(model.scripts, when))
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Run the model's scripts?")
        name = Path(model.path).name if model.path is not None else model.name
        box.setText(f"{name} runs MATLAB code "
                    f"{WHEN_TEXT[when]}: {names}.")
        box.setInformativeText(
            self._changed_note(model) +
            "A script can do anything your account can: read and write "
            "files, run programs. Run it only if you trust where this model "
            "came from.")
        run = box.addButton("Run this time", QMessageBox.AcceptRole)
        trust = box.addButton("Trust this model", QMessageBox.YesRole)
        skip = box.addButton("Don't run", QMessageBox.RejectRole)
        box.setDefaultButton(skip)
        box.setEscapeButton(skip)
        box.exec()
        clicked = box.clickedButton()
        if clicked is run:
            return "run"
        return "trust" if clicked is trust else "skip"

    def run_model_scripts(self, model: SimModel, when: str) -> int:
        """
        Run ``model``'s scripts due ``when``; returns how many ran.

        Before a run, a missing, failing or refused script raises
        :class:`ScriptError`, which stops the run. On open, the model opens
        whatever happens and the console says what did.
        """
        scripts = due(model.scripts, when)
        if not scripts:
            return 0
        console = self._script_console
        if console is None:
            if when == BEFORE_RUN:
                raise ScriptError(scripts[0].name,
                                  "there is no console to run it in")
            return 0
        if not self.scripts_allowed(model, when):
            if when == BEFORE_RUN:
                raise ScriptError(
                    scripts[0].name,
                    "not run, since its scripts are not trusted, so the run "
                    "stopped; Scripts… runs them, or trust them to")
            # Said once a session, not at every open.
            told = path_key(model.path)
            if told not in self._project_told:
                self._project_told.add(told)
                console.note(f"{model.name}: its scripts on open did not run "
                             f"(not trusted). Scripts… runs them.")
            return 0

        def warn(text: str) -> None:
            console.note(text)
            self._status.setText(text)

        return run_scripts(
            model.scripts, when,
            lambda path, _script: console.run_model_script(
                path, WHEN_TEXT[when]),
            model_path=model.path, search=self._script_search(), warn=warn)

    @guard("Model scripts")
    def edit_model_scripts(self) -> None:
        """The Model scripts dialog, for the model on the canvas."""
        from .scripts_dialog import ModelScriptsDialog

        model = self._canvas.root_model()
        dialog = ModelScriptsDialog(model, self, run_now=self.run_scripts_now,
                                    search=self._script_search)
        if dialog.exec():
            model.scripts = dialog.scripts()
            self._show_unsaved()

    @guard("Model scripts")
    def run_scripts_now(self, scripts) -> int:
        """
        The dialog's Run now: the scripts given, in order, whatever they are
        ticked for. Asked for by name, so there is no trust prompt; a failing
        one stops the rest.
        """
        from ...sim.scripts import ModelScript

        if not scripts:
            return 0
        console = self._script_console
        if console is None:
            raise ScriptError(scripts[0].name,
                              "there is no console to run it in")
        model = self._canvas.root_model()
        chosen = [ModelScript(s.path, before_run=True) for s in scripts]
        count = run_scripts(
            chosen, BEFORE_RUN,
            lambda path, _s: console.run_model_script(path, "run now"),
            model_path=model.path, search=self._script_search())
        self._canvas.validate()
        return count

    # ── export ──────────────────────────────────────────────────

    @guard("Export diagram")
    def export_diagram(self, path: str | Path | None = None) -> None:
        """The diagram on screen as SVG, PDF or PNG."""
        if path is None:
            from ..project_files import dialog_start
            path, _ = QFileDialog.getSaveFileName(
                self, "Export diagram",
                dialog_start("figures",
                             f"{self._canvas.root_model().name}.svg"),
                "SVG (*.svg);;PDF (*.pdf);;PNG (*.png)")
            if not path:
                return
        self._canvas.export_image(path)
        self._status.setText(f"Exported the diagram to {path}")

    @guard("Print diagram")
    def print_diagram(self) -> None:
        self._canvas.print_diagram()

    @guard("Export data")
    def export_data(self, path: str | Path | None = None) -> None:
        """The last run's signals as CSV or .mat."""
        if self._result is None:
            raise SimulationError("Run the model first: there is no data "
                                  "to export yet.")
        if path is None:
            from ..project_files import dialog_start
            path, _ = QFileDialog.getSaveFileName(
                self, "Export signals",
                dialog_start("data", f"{self._canvas.root_model().name}.csv"),
                "CSV (*.csv);;MATLAB data (*.mat)")
            if not path:
                return
        self._scope.export(path)
        self._status.setText(f"Exported the signals to {path}")

    @property
    def model_path(self) -> Path | None:
        """The file the model on the canvas is saved to, if it has one."""
        return self._path

    def _forget_path(self) -> None:
        self._path = None
        self._starter = False
        self._format_asked = False
        self._show_unsaved()

    def follow_rename(self, old: Path, new: Path) -> None:
        """The model's file was renamed: it takes the new name, and Save
        writes it."""
        from ..project_files import moved
        model = self._canvas.root_model()
        here = moved(model.path, old, new)
        if here is not None:
            key = path_key(model.path)
            model.path = here
            if key in self._allowed_once:
                self._allowed_once.add(path_key(here))
        target = moved(self._path, old, new)
        if target is None:
            return
        saved = not self.is_unsaved()
        if model.name == self._path.stem and target.stem != model.name:
            model.name = target.stem
            if saved:
                self.mark_saved()
        self._path = target
        self._show_unsaved()

    def follow_delete(self, path: Path) -> None:
        from ..project_files import moved
        if moved(self._path, path, path) is not None:
            self._saved_state = None
            self._on_disk = None
            self._show_unsaved()

    @guard("Save model")
    def save_model(self) -> None:
        """
        Save to the model's own file, or ask where when it has none.

        The first Save of a ``.fmdl`` offers the new ``.evx`` once. Yes
        writes ``name.evx`` beside it and carries on from there; the old
        file is left exactly as it was. An ``.evx`` is never asked about.
        """
        self._apply_typed()
        path = self._path
        if path is None:
            self.save_model_as()
            return
        if path.suffix.lower() == LEGACY_SUFFIX and not self._format_asked:
            self._format_asked = True
            if self.ask_new_format():
                path = path.with_suffix(SUFFIX)
                if path.exists():
                    # Someone's .evx is already there: let them choose.
                    self.save_model_as(path)
                    return
        self._write_model(path)

    @guard("Save model")
    def save_model_as(self, start: Path | None = None) -> None:
        """Save to a file the user picks: ``.evx``, or ``.fmdl`` for an
        older Evans."""
        self._apply_typed()
        if not isinstance(start, Path):            # a toolbar click's bool
            from ..project_files import dialog_folder
            folder = dialog_folder("models", self._path)
            name = f"{self._canvas.root_model().name}{SUFFIX}"
            start = Path(folder) / name if folder else Path(name)
        new_filter = f"Evans model (*{SUFFIX})"
        old_filter = f"Older Evans model (*{LEGACY_SUFFIX})"
        path, chosen = QFileDialog.getSaveFileName(
            self, "Save model", str(start), f"{new_filter};;{old_filter}")
        if not path:
            return
        path = Path(path)
        if path.suffix.lower() not in (SUFFIX, LEGACY_SUFFIX):
            path = path.with_name(path.name + (
                LEGACY_SUFFIX if chosen == old_filter else SUFFIX))
        if path.suffix.lower() == LEGACY_SUFFIX:
            # Chosen on purpose, for an older Evans: Save does not ask again.
            self._format_asked = True
        self._write_model(path)

    def ask_new_format(self) -> bool:
        """The one-time question on a ``.fmdl``: True to save as ``.evx``."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Save model")
        box.setText("Evans is moving to a new model file, .evx. "
                    "Save this one in the new format?")
        box.setInformativeText(
            f"Evans writes {self._path.with_suffix(SUFFIX).name} beside "
            f"{self._path.name} and leaves the old file as it is. Older "
            "versions of Evans cannot open .evx files.")
        new = box.addButton(f"Save as {SUFFIX}", QMessageBox.AcceptRole)
        keep = box.addButton(f"Keep {LEGACY_SUFFIX} this time",
                             QMessageBox.RejectRole)
        box.setDefaultButton(new)
        box.setEscapeButton(keep)
        box.exec()
        return box.clickedButton() is new

    def _write_model(self, path: Path) -> None:
        model = self._canvas.root_model()
        # The user's own model stays trusted under its new name; one opened
        # from someone else's file does not become trusted by a Save.
        own = self._canvas.vouched and self._is_trusted(model)
        allowed = self._answer_key(model) in self._allowed_once
        if self._path is not None and Path(path) == self._path \
                and self._on_disk is not None \
                and disk_bytes(path) not in (None, self._on_disk) \
                and self._ask_overwrite(path) != "overwrite":
            return
        # Written in full before the canvas takes the new file as its own.
        model.save(path)
        if own:
            persist.trust_model(path, model.file_digest)
        elif allowed:                    # the session's yes follows the save
            self._allowed_once.add(self._answer_key(model))
        self._path = path
        self._status.setText(f"Saved {path}")
        self.mark_saved()
        self.file_used.emit(path)

    def _ask_overwrite(self, path: Path) -> str:
        """'overwrite' or 'cancel'. A method so tests can answer it."""
        return ask_overwrite(self, path)

    # ── a model from the console ────────────────────────────────

    def show_model(self, model: SimModel) -> None:
        """
        ``open_system``: put ``model`` on the canvas, with the file it came
        from as the one Save writes, unsaved if it differs from that file.
        """
        self._canvas.set_model(model)
        self._canvas.fit_all()
        path = model.path
        if path is not None:
            from ...examples import FOLDER
            if Path(path).resolve().parent == FOLDER:
                path = None              # inside Evans: Save asks where
        self._forget_path()
        saved = None
        if path is not None:
            try:
                saved = SimModel.load(path)
            except (OSError, ValueError, ModelError):
                pass
        self._path = Path(path) if path is not None else None
        self.mark_saved()
        if saved is None or saved.to_dict() != model.to_dict():
            self._saved_state = None
        self._show_unsaved()

    def written(self, model: SimModel, target: str) -> None:
        """``save_system`` wrote ``model``: if it is the one shown, ``target``
        is its file from now on."""
        if model is not self._canvas.root_model():
            return
        self._path = Path(target)
        self._format_asked = self._path.suffix.lower() == LEGACY_SUFFIX
        self.mark_saved()
        self.file_used.emit(self._path)

    # ── crash recovery ──────────────────────────────────────────

    def _model_text(self) -> str:
        return json.dumps(self._canvas.root_model().to_dict(), indent=1,
                          sort_keys=True)

    def mark_saved(self) -> None:
        """The diagram on screen is the one its file holds."""
        self._saved_state = self._model_text()
        path = getattr(self, "_path", None)
        #: The file's bytes as last read or written here (None: unknown).
        self._on_disk = disk_bytes(path) if path is not None else None
        self._show_unsaved()

    # ── unsaved changes ─────────────────────────────────────────
    #
    # Unsaved means the diagram differs from its baseline (`mark_saved`):
    # the starter and an example opened unchanged are not. A run does not
    # touch the model (the solver gets a compiled copy, the result lives
    # on the tab), so running never makes it unsaved.

    def is_unsaved(self) -> bool:
        """Whether the diagram differs from its file (or has none to match)."""
        return self._model_text() != self._saved_state

    def _show_unsaved(self) -> None:
        """The file label: the model's file name, marked when unsaved."""
        if not hasattr(self, "_format_asked"):     # still building
            return
        path = self._path
        if path is not None:
            name = path.name
        else:
            name = self._canvas.root_model().name or "untitled"
        self._file_label.setText(marked(name, self.is_unsaved()))
        self._file_label.setToolTip(
            str(path) if path is not None else "Not saved to a file yet")

    @property
    def is_starter(self) -> bool:
        """
        Whether the canvas still holds the model Evans opened with, edited or
        not, and it was never saved. Its changes are never asked about.
        """
        return self._starter and self._path is None

    def _ask_to_save(self) -> str:
        """'save', 'discard' or 'cancel'. A method so tests can answer it."""
        return ask_to_save(
            self, "Save model?",
            f"The model {self._canvas.root_model().name} has changes "
            "that are not saved.")

    def settle_unsaved(self) -> bool:
        """
        Before the diagram is replaced or Evans quits: save, discard or
        cancel its changes. True unless the user cancelled, which includes
        cancelling Save's file dialog. Nothing unsaved asks nothing, and
        neither does the starter model.
        """
        if not self.settle_run():
            return False
        if self.is_starter or not self.is_unsaved():
            return True
        choice = self._ask_to_save()
        if choice == "cancel":
            return False
        if choice == "save":
            self.save_model()
            return not self.is_unsaved()
        return True

    def recovery_items(self) -> list:
        """The diagram, when it differs from its file, for recovery."""
        from ..recovery import MODEL, Item
        text = self._model_text()
        if text == self._saved_state:
            return []
        model = self._canvas.root_model()
        own = self._canvas.vouched and self._is_trusted(model)
        return [Item(MODEL, "model", model.name, text,
                     extra={"trusted": own})]

    def restore_model_text(self, text: str, trusted: bool = True) -> None:
        """A recovered diagram on the canvas, unsaved. ``trusted``: whether
        it was the user's own, or trusted, when it was written."""
        self._allowed_once.discard(RECOVERED)
        self._canvas.set_model(SimModel.from_dict(json.loads(text)),
                               vouched=trusted)
        self._canvas.fit_all()
        self._scope.clear()
        self._result = None
        self._saved_state = None
        self._show_unsaved()
        self._status.setText("Restored a recovered model; save it to keep it.")

    # ── misc ────────────────────────────────────────────────────

    def _on_path_changed(self, crumbs: list) -> None:
        inside = len(crumbs) > 1
        self._inspector.clear()          # the same names mean other blocks
        self._up_action.setVisible(inside)
        self._crumb.setText(" ▸ ".join(crumbs) if inside else "")

    def _on_model_changed(self) -> None:
        self._inspector.sync(self._canvas.model)
        self._show_unsaved()
        problem = self._canvas.validate()
        if problem:
            self._status.setText(problem.splitlines()[0])

    def refresh(self, arch=None) -> None:
        """Called when the tab is shown; nothing to recompute."""


class CanvasBridge:
    """
    The Model tab, as ``open_system``, ``set_param`` and ``sim`` see it.

    The console's Simulink commands look a model name up here first, so the
    model on screen is the one they read and edit; ``show`` puts a model on
    the canvas, and ``changed`` redraws after the console has edited it.
    """

    def __init__(self, tab: SimTab, show) -> None:
        self._tab = tab
        self._show = show
        self._held = 0
        self._waiting: SimModel | None = None
        # An event loop inside a run (a pause at a breakpoint) draws it too.
        self._timer = QTimer(tab)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.draw)

    def hold(self) -> None:
        """A command starts: its edits are drawn together, by ``settle``."""
        self._held += 1

    def settle(self) -> None:
        self._held -= 1
        if not self._held:
            self.draw()

    def draw(self) -> None:
        """Draw what the running command has changed so far."""
        model, self._waiting = self._waiting, None
        self._timer.stop()
        if model is not None:
            self._tab.model_edited(model)

    def model(self) -> SimModel:
        return self._tab._canvas.root_model()

    @property
    def running(self) -> bool:
        """Whether a run is in progress: the model on the tab is locked."""
        return self._tab.running

    def show(self, model: SimModel) -> None:
        self.draw()
        self._show(model)

    def will_change(self, model: SimModel) -> None:
        self._tab.model_will_change(model)

    def changed(self, model: SimModel) -> None:
        if model is self._tab._canvas.top_model():
            self._waiting = model
        if not self._held:
            self.draw()
        elif not self._timer.isActive():
            self._timer.start(0)

    def renamed(self, model: SimModel, old: str, new: str) -> None:
        self.draw()
        self._tab.block_renamed(model, old, new)

    def scripts_allowed(self, model: SimModel, when: str) -> bool:
        """The Model tab's trust check, so the console asks the same way."""
        return self._tab.scripts_allowed(model, when)

    def code_allowed(self, model: SimModel) -> bool:
        """The same for the code inside a model: ``sim``, ``linearize``."""
        return self._tab.code_allowed(model)

    def is_trusted(self, model: SimModel) -> bool:
        """Whether its expressions may use the workspace and own functions."""
        return self._tab.code_trusted(model)

    def is_own(self, model: SimModel) -> bool:
        """Whether ``save_system`` leaves ``model`` trusted: it was before."""
        shown = model is self._tab._canvas.root_model()
        return (self._tab._is_trusted(model)
                and (not shown or self._tab._canvas.vouched))

    def written(self, model: SimModel, target: str) -> None:
        self._tab.written(model, target)

    def saved(self, model: SimModel) -> None:
        """``save_system`` wrote a model of the user's own."""
        persist.trust_model(model.path, model.file_digest)


# ──────────────────────────────────────────────────────────────
#  Starter model
# ──────────────────────────────────────────────────────────────

def course_loop() -> SimModel:
    """
    The 2-DOF loop, laid out left to right.

    Opening on a working loop rather than an empty canvas means the first
    thing anyone does is press Run and see a step response.

    The Scope opens with the run: without one, Run changed nothing on screen
    but a line in the status bar.
    """
    m = SimModel("course loop")
    # 220 px between centres: a block is 110 wide, so every wire has 110 px
    # of its own and the feedback path a clear run underneath.
    m.add("Step", "r", x=-330, y=0, step_time=0.0)
    m.add("Sum", "e", x=-110, y=0, signs="+-")
    m.add("PID", "K2", x=110, y=0, Kp=2.0, Ki=1.0)
    m.add("TransferFcn", "G", x=330, y=0, num="1", den="1, 1, 0")

    m.add("Scope", "scope", x=550, y=0, title="Output", open_at_start=True)

    m.connect("r", "e.in1")
    m.connect("e", "K2")
    m.connect("K2", "G")
    m.connect("G", "e.in2")
    m.connect("G", "scope")
    return m
