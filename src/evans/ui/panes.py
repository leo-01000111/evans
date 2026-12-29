"""
The analysis pane grid: choose how many views, and what each one shows.

Six fixed tabs meant you could look at exactly one thing at a time, which is
the wrong shape for the question this application exists to answer. Tuning a
controller is watching the step response *and* the Bode plot *and* the root
locus move together; a tab bar makes that a sequence of glances and a memory
test.

A pane is a content picker plus whatever it picked. Every pane reads the same
live architecture, so one edit updates all of them at once.

**Where the content comes from.** The plot panes are
:class:`~evans.ui.apps.lti_viewer.LTIViewer` in compact mode, over a
one-system collection — the same renderer the LTI Viewer app uses, which is
what makes the viewer "the multi-system form of the analysis area" rather
than a separate application that happens to draw similar things. The panes
that are whole workflows rather than a single plot (System, Stability,
Design, Modern) host the existing tab widget.

**Several systems in one pane.** A plot pane's **Compare** menu adds curves
to its collection: the loop's other systems (G, L, T, S), every snapshot
(drawn as the pane's own system, taken from the snapshot's loop), and any
system handed over by ``ltiview(...)`` at the console. That is what is left
of the LTI Viewer as an app: the pane is the viewer.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QScrollArea,
    QSizePolicy,
    QStyleOptionComboBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..core.architecture import CourseArchitecture
from ..core.collection import SystemCollection
from ..core.viewer import ResponseKind
from . import iconset, theme
from .design import TIGHT, ElidedCombo, monospace
from .guard import GuardedPanel, guard


class Source(str, Enum):
    """Which system a plot pane draws."""

    CLOSED_LOOP = "T — closed loop r→y"
    OPEN_LOOP = "L — open loop"
    PLANT = "G — plant"
    SENSITIVITY = "S — sensitivity"

    def system(self, arch: CourseArchitecture):
        return {
            Source.CLOSED_LOOP: lambda: arch.get_closed_loop_tf("r", "y"),
            Source.OPEN_LOOP: arch.loop_tf,
            Source.PLANT: lambda: arch.block_tf("G"),
            Source.SENSITIVITY: arch.sensitivity,
        }[self]()


@dataclass(frozen=True)
class PaneKind:
    """One entry in a pane's content menu."""

    key: str
    label: str
    response: ResponseKind | None = None   # plot panes
    tab: str | None = None                 # panes that host an existing tab
    default_source: Source = Source.CLOSED_LOOP

    @property
    def is_plot(self) -> bool:
        return self.response is not None


#: Everything a pane can show. The plot kinds are the viewer's response
#: types; the rest host a whole workflow widget built by the window's tab
#: factory (System, Time, Frequency, ...) rather than one curve. To add a
#: kind, append a PaneKind here and, for a hosted widget, teach the factory
#: its ``tab`` name; nothing else in this module enumerates the kinds.
PANE_KINDS: tuple[PaneKind, ...] = (
    PaneKind("step", "Step response", ResponseKind.STEP),
    PaneKind("impulse", "Impulse response", ResponseKind.IMPULSE),
    PaneKind("ramp", "Ramp response", ResponseKind.RAMP),
    PaneKind("bode", "Bode", ResponseKind.BODE, default_source=Source.OPEN_LOOP),
    PaneKind("nyquist", "Nyquist", ResponseKind.NYQUIST,
             default_source=Source.OPEN_LOOP),
    PaneKind("nichols", "Nichols", ResponseKind.NICHOLS,
             default_source=Source.OPEN_LOOP),
    PaneKind("pzmap", "Pole-zero map", ResponseKind.PZMAP),
    PaneKind("rlocus", "Root locus", ResponseKind.RLOCUS,
             default_source=Source.OPEN_LOOP),
    PaneKind("metrics", "Step metrics"),
    # G = G_allpass · G_mp. It takes a source like a plot does,
    # and arrives on the plant, because "is the plant minimum phase?" is the
    # question to ask first.
    PaneKind("minphase", "Minimum-phase split", default_source=Source.PLANT),
    PaneKind("system", "System overview", tab="system"),
    PaneKind("time", "Time analysis (signals, sweep)", tab="time"),
    PaneKind("frequency", "Frequency analysis (templates, overlays)",
             tab="frequency"),
    PaneKind("stability", "Stability & Routh", tab="stability"),
    PaneKind("performance", "Performance", tab="performance"),
    PaneKind("design", "Design", tab="design"),
    PaneKind("modern", "Modern control", tab="modern"),
)

_BY_KEY = {kind.key: kind for kind in PANE_KINDS}

#: What a fresh 2×2 opens with — the four views a tuning loop actually needs
#: side by side.
DEFAULT_LAYOUT = ("step", "bode", "rlocus", "metrics")


def kind(key: str) -> PaneKind:
    return _BY_KEY[key]


# ──────────────────────────────────────────────────────────────
#  Compare
# ──────────────────────────────────────────────────────────────

#: What a Compare entry is, by group: ("loop", Source name), ("snapshot",
#: label) or ("system", name given to ltiview).
CompareKey = tuple[str, str]


@dataclass(frozen=True)
class CompareOption:
    """One checkable entry of a plot pane's Compare menu."""

    key: CompareKey
    #: The menu text, and the curve's name in the legend.
    label: str
    #: The system to draw, given the live loop and the pane's own source.
    system: Callable[[CourseArchitecture, Source], Any]

    @property
    def group(self) -> str:
        return self.key[0]


def _short(source: Source) -> str:
    """The legend name of a loop source: "T", "L", "G", "S"."""
    return source.value.split(" ")[0]


def loop_options() -> list[CompareOption]:
    """The loop's own systems, as Compare entries."""
    return [CompareOption(("loop", source.name), source.value,
                          lambda arch, _own, s=source: s.system(arch))
            for source in Source]


def snapshot_option(snapshot) -> CompareOption:
    """A snapshot, drawn as the pane's own system of the snapshot's loop."""
    return CompareOption(
        ("snapshot", snapshot.label), snapshot.label,
        lambda _arch, own, snap=snapshot: own.system(snap.architecture()))


def system_option(name: str, system) -> CompareOption:
    """A system handed over by ``ltiview``, drawn as it is."""
    return CompareOption(("system", name), name,
                         lambda _arch, _own, sys=system: sys)


#: The pairs of view and system that answer no question practice asks, and
#: why: the source menu marks these with a warning, but still draws them.
#: Every view of every system can be *computed*, so this is about meaning.
#: The tools that read stability off an open loop (Nyquist, Nichols, root
#: locus) need L, or G when the controller is a plain gain; time responses
#: and their metrics need a real signal path, which L, the loop cut open, is
#: not. Bode and the pole-zero map are fine for all four: |S| and |T| peaks
#: and S's zeros (L's poles) are standard reading.
_OPEN_LOOP_ONLY = ("{view} reads closed-loop stability off the open loop: "
                   "the −1 point and the encirclement count assume the curve "
                   "is L. Drawn for {name}, they describe closing a loop "
                   "around a loop that is already closed.")
_NO_SIGNAL = ("L is the loop cut open, not a path any signal takes, so its "
              "{view} is not something the system ever does. Use T for "
              "r → y or S for the error.")
POOR_FITS: dict[tuple[str, Source], str] = {
    ("step", Source.OPEN_LOOP): _NO_SIGNAL.format(view="step response"),
    ("impulse", Source.OPEN_LOOP): _NO_SIGNAL.format(view="impulse response"),
    ("ramp", Source.OPEN_LOOP): _NO_SIGNAL.format(view="ramp response"),
    ("metrics", Source.OPEN_LOOP): _NO_SIGNAL.format(view="step metrics"),
    ("impulse", Source.SENSITIVITY): (
        "S = 1/(1+L) passes a reference straight through (S → 1 at high "
        "frequency), so its impulse response is mostly an impulse. The "
        "error after a reference step, step of S, is the useful one."),
    ("metrics", Source.SENSITIVITY): (
        "S's step response is the tracking error: it starts at 1 and should "
        "decay to 0, so rise time, overshoot and settling, which assume a "
        "rise to a final value, mean nothing. Its final value is the "
        "steady-state error."),
    ("ramp", Source.PLANT): (
        "Ramp tracking is a closed-loop question, answered by the system "
        "type of L: T for the output, S for the error. A plant on its own "
        "is hardly ever driven by a ramp."),
    **{(view, source): _OPEN_LOOP_ONLY.format(view=label, name=name)
       for view, label in (("nyquist", "The Nyquist plot"),
                           ("nichols", "The Nichols chart"))
       for source, name in ((Source.CLOSED_LOOP, "T"),
                            (Source.SENSITIVITY, "S"))},
    **{("rlocus", source): (
        "The root locus draws the roots of 1 + K·sys(s) = 0, so sys must be "
        f"the open loop L (or G, under a gain controller). On {name} it "
        "traces the poles of a loop nobody closes.")
       for source, name in ((Source.CLOSED_LOOP, "T"),
                            (Source.SENSITIVITY, "S"))},
}


def poor_fit(key: str, source: Source) -> str | None:
    """Why ``source`` makes no practical sense in view ``key``, or None."""
    return POOR_FITS.get((key, source))


# ──────────────────────────────────────────────────────────────
#  Metrics pane
# ──────────────────────────────────────────────────────────────

_SPOKEN = {Source.CLOSED_LOOP: "closed loop", Source.OPEN_LOOP: "open loop",
           Source.PLANT: "plant", Source.SENSITIVITY: "sensitivity"}


class MetricsPane(QWidget, GuardedPanel):
    """The step-response numbers, as text rather than a plot."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(TIGHT, TIGHT, TIGHT, TIGHT)
        self.install_error_banner(layout)
        self._body = QLabel("—")
        self._body.setFont(monospace())
        self._body.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self._body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._body.setWordWrap(True)
        layout.addWidget(self._body, stretch=1)

    @guard("step metrics")
    def refresh(self, arch: CourseArchitecture, source: Source) -> None:
        import numpy as np

        from ..core.tf_utils import stability
        from ..core.timeresp import compute_step_metrics, step_response

        system = source.system(arch)
        metrics = compute_step_metrics(step_response(system))
        verdict = stability(system)
        if verdict != "stable" and not np.any(
                np.isfinite(list(metrics.as_dict().values()))):
            # One line that says why, instead of ten dashes.
            self._body.setText(f"The {_SPOKEN[source]} is {verdict}, so its "
                               f"step response has no metrics.")
            return
        rows = []
        for name, value in metrics.as_dict().items():
            shown = "—" if not np.isfinite(value) else f"{value:.5g}"
            rows.append(f"{name:<24s} {shown:>12s}")
        self._body.setText("\n".join(rows))


# ──────────────────────────────────────────────────────────────
#  One pane
# ──────────────────────────────────────────────────────────────

class _FitCombo(ElidedCombo):
    """
    A combo as wide as what it currently shows, and no wider.

    `AdjustToMinimumContentsLength` pins the hint at N characters, so long
    names clipped with room to spare beside them. The hint here follows the
    selected text; the minimum stays at N characters, so a short pane still
    elides rather than forcing the window wider.
    """

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setSizeAdjustPolicy(
            QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(12)
        self.currentIndexChanged.connect(lambda _i: self.updateGeometry())
        self.currentIndexChanged.connect(
            lambda _i: self.setToolTip(self.currentText()))

    def sizeHint(self):
        hint = super().sizeHint()
        fm = self.fontMetrics()
        text_w = fm.horizontalAdvance(self.currentText())
        base = fm.horizontalAdvance("0") * 12
        extra = max(0, text_w - base)
        hint.setWidth(hint.width() + extra + 4)
        # What the arrow, the borders and the icon leave of that must hold
        # the text, or it elides with room to spare beside it.
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        option.rect = QRect(QPoint(0, 0), hint)
        short = text_w + 2 - self._text_room(option)
        if short > 0:
            hint.setWidth(hint.width() + short)
        return hint


class _Remark(QLabel):
    """The plot's note, in what room the header has left; the tooltip has it
    all."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setAccessibleName("note")

    def setText(self, text: str) -> None:                 # noqa: N802 (Qt API)
        if text != self.text():
            super().setText(text)
            self.setToolTip(text)

    def minimumSizeHint(self) -> QSize:                   # noqa: N802
        return QSize(0, 0)

    def paintEvent(self, _event) -> None:                 # noqa: N802
        painter = QPainter(self)
        painter.setPen(QColor(theme.tokens().ink_muted))
        room = self.rect().adjusted(TIGHT, 0, -TIGHT, 0)
        text = self.fontMetrics().elidedText(self.text(), Qt.ElideRight,
                                             room.width())
        if len(text) > 8 or text == self.text():      # not a stray "cr…"
            painter.drawText(room, Qt.AlignRight | Qt.AlignVCenter, text)


class AnalysisPane(QFrame):
    """A content picker, a source picker, and whatever they selected."""

    changed = Signal()
    #: What was just copied or saved, for the status bar.
    exported = Signal(str)

    def __init__(self, arch: CourseArchitecture, key: str = "step",
                 tab_factory=None, parent=None,
                 source: Source | None = None,
                 options: Callable[[], list[CompareOption]] | None = None,
                 compare: tuple[CompareKey, ...] = ()) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setProperty("hp", "plain")
        self._arch = arch
        self._tab_factory = tab_factory or (lambda name, arch: None)
        self._content: QWidget | None = None
        self._kind = kind(key)
        #: Where the Compare menu's entries come from (the grid's list), and
        #: which of them are ticked, in the order they were ticked. Per pane,
        #: not saved.
        self._options = options or loop_options
        self._compare: list[CompareKey] = list(compare)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(TIGHT, TIGHT, TIGHT, TIGHT)
        outer.setSpacing(TIGHT)

        header = QHBoxLayout()
        header.setSpacing(TIGHT)
        self._picker = _FitCombo()
        for entry in PANE_KINDS:
            self._picker.addItem(entry.label, entry.key)
        self._picker_icons()
        iconset.on_theme_change(self, AnalysisPane._picker_icons)
        self._picker.setCurrentIndex(
            [k.key for k in PANE_KINDS].index(self._kind.key))
        self._picker.setAccessibleName("pane content")
        self._picker.currentIndexChanged.connect(self._on_kind_picked)
        header.addWidget(self._picker)

        self._source = _FitCombo()
        for entry in Source:
            self._source.addItem(entry.value)
        # An explicit source wins; otherwise the kind's own default. That is
        # the *only* time the default applies: after this the user owns the
        # choice, and changing the kind does not touch it.
        self._source.setCurrentIndex(list(Source).index(
            source if source is not None else self._kind.default_source))
        self._source.setEnabled(self._uses_source)
        # Both combos may elide rather than set the pane's minimum width: the
        # header also carries the layout buttons in the top-right pane. Seven
        # characters, not twelve: the Compare button shares the header, and
        # the pane's minimum (so the window's) must stay where it was.
        for combo in (self._picker, self._source):
            combo.setSizeAdjustPolicy(
                QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(7)
        self._source.setAccessibleName("signal shown")
        self._source.currentIndexChanged.connect(self._on_source_picked)
        header.addWidget(self._source)
        self._mark_sources()
        iconset.on_theme_change(self, AnalysisPane._mark_sources)

        # Compare: more systems on the same axes (plot panes only).
        # Parented at once: setVisible() on a parentless widget opens it as
        # its own little window until the layout adopts it (a stray 85x37
        # window beside the splash on start-up).
        self._compare_btn = QToolButton(self)
        self._compare_btn.setText("Compare")
        self._compare_btn.setAutoRaise(True)
        self._compare_btn.setPopupMode(QToolButton.InstantPopup)
        self._compare_btn.setAccessibleName("Compare systems")
        self._compare_btn.setToolTip(
            "Draw more systems on these axes: the loop's others, snapshots, "
            "systems from ltiview")
        self._compare_menu = QMenu(self._compare_btn)
        self._compare_menu.aboutToShow.connect(self._fill_compare_menu)
        self._compare_btn.setMenu(self._compare_menu)
        self._compare_btn.setVisible(self._kind.is_plot)
        header.addWidget(self._compare_btn)

        # Plot: what is marked on the curves, and the figure for a report.
        self._plot_btn = QToolButton(self)
        self._plot_btn.setText("Plot")
        self._plot_btn.setAutoRaise(True)
        self._plot_btn.setPopupMode(QToolButton.InstantPopup)
        self._plot_btn.setAccessibleName("Plot options")
        self._plot_btn.setToolTip(
            "Mark characteristics on the curves; copy or save the figure")
        self._plot_menu = QMenu(self._plot_btn)
        self._plot_menu.aboutToShow.connect(self._fill_plot_menu)
        self._plot_btn.setMenu(self._plot_menu)
        self._plot_btn.setVisible(self._kind.is_plot)
        header.addWidget(self._plot_btn)

        # Both in one, for a pane too narrow for the two of them (_fold).
        self._more_btn = QToolButton(self)
        self._more_btn.setText("More")
        self._more_btn.setAutoRaise(True)
        self._more_btn.setPopupMode(QToolButton.InstantPopup)
        self._more_btn.setAccessibleName("Compare and plot options")
        self._more_btn.setToolTip(
            "Compare systems, mark characteristics, copy or save the figure")
        self._compare_menu.setTitle("Compare")
        self._plot_menu.setTitle("Plot")
        more = QMenu(self._more_btn)
        more.addMenu(self._compare_menu)
        more.addMenu(self._plot_menu)
        self._more_btn.setMenu(more)
        self._more_btn.setVisible(False)
        header.addWidget(self._more_btn)
        self._folded = False

        self._remark = _Remark()
        header.addWidget(self._remark, stretch=1)
        self._header = header
        outer.addLayout(header)

        self._host = QVBoxLayout()
        self._host.setContentsMargins(0, 0, 0, 0)
        outer.addLayout(self._host, stretch=1)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        self._rebuild()

    def sizeHint(self):
        """
        The same for every pane, whatever it hosts.

        A grid short of room shares it out between each row's minimum and
        its *hint* before stretch gets a say, so one pane with a tall hint
        (the minimum-phase view wants 1124 px) takes its row's height from
        the other row. Equal hints leave the equal stretch factors in charge.
        """
        return QSize(480, 320)

    # ── the header in a narrow pane ─────────────────────────────

    def _fold_saving(self) -> int:
        """What one More button saves over Compare and Plot, in pixels."""
        two = (self._compare_btn.sizeHint().width()
               + self._plot_btn.sizeHint().width() + self._header.spacing())
        return max(two - self._more_btn.sizeHint().width(), 0)

    def _fold(self) -> None:
        """Compare and Plot as one button when the header cannot hold both."""
        needs = self._header.minimumSize().width() + (
            self._fold_saving() if self._folded else 0)
        plot = self._kind.is_plot
        self._folded = plot and needs > self._header.geometry().width()
        self._compare_btn.setVisible(plot and not self._folded)
        self._plot_btn.setVisible(plot and not self._folded)
        self._more_btn.setVisible(self._folded)

    def resizeEvent(self, event) -> None:                 # noqa: N802
        super().resizeEvent(event)
        self._fold()

    def minimumSizeHint(self) -> QSize:                   # noqa: N802
        """
        With Compare and Plot folded, whether they are now or not: two panes
        beside an open side panel must fit a 1280 px screen.
        """
        hint = super().minimumSizeHint()
        if self._folded or not self._kind.is_plot:
            return hint
        header = self._header.minimumSize().width()
        content = self._host.minimumSize().width()
        around = hint.width() - max(header, content)
        hint.setWidth(around + max(header - self._fold_saving(), content))
        return hint

    # ── state ───────────────────────────────────────────────────

    @property
    def key(self) -> str:
        return self._kind.key

    @property
    def content(self) -> QWidget | None:
        """The widget the pane currently hosts."""
        return self._content

    @property
    def source(self) -> Source:
        """
        Rebuilt from the combo's *text*, not from ``currentData``.

        Qt stores item data in a ``QVariant``, and a ``str``-mixin enum goes
        in as a member and comes back out as a plain ``str`` — which compares
        and hashes equal to the member, so lookups still work and the only
        symptom is ``.value`` raising somewhere else entirely. The LTI
        Viewer's response picker had exactly this bug.
        """
        return Source(self._source.currentText())

    def set_kind(self, key: str) -> None:
        index = [k.key for k in PANE_KINDS].index(key)
        self._picker.setCurrentIndex(index)

    def _picker_icons(self) -> None:
        """Each content kind's pictogram, in the current theme's ink."""
        try:
            for index, entry in enumerate(PANE_KINDS):
                self._picker.setItemIcon(index,
                                         iconset.icon(f"pane-{entry.key}"))
        except RuntimeError:            # the pane is gone; Qt deleted it
            pass

    def _on_kind_picked(self, index: int) -> None:
        """
        Change what is shown, but not which system it is shown *of*.

        Looking at the plant's Bode plot and then flipping to its step
        response means "the same plant, another view"; resetting the source
        to the kind's default threw that away. A kind that ignores the source
        only disables the combo, so the remembered choice is still there when
        you come back to one that uses it.
        """
        self._kind = kind(self._picker.itemData(index))
        self._source.setEnabled(self._uses_source)
        self._fold()
        self._mark_sources()
        self._rebuild()
        self.changed.emit()

    @property
    def _uses_source(self) -> bool:
        return self._kind.is_plot or self._kind.key in ("metrics", "minphase")

    def set_source(self, source: Source) -> None:
        self._source.setCurrentIndex(list(Source).index(source))

    def _on_source_picked(self, _index: int) -> None:
        self._mark_sources()
        self.refresh()

    def _mark_sources(self) -> None:
        """
        A warning beside each system this view makes no practical sense
        for, with the reason as its tooltip; the combo shows the chosen
        one's. Marked, not removed: drawing it is still allowed, and seeing
        why it is meaningless is part of learning what each view is for.
        The others get a blank icon of the same size, so the names line up.
        """
        from PySide6.QtGui import QIcon, QPixmap

        try:
            blank = QPixmap(iconset.size())
            blank.fill(Qt.transparent)
            warning = iconset.icon("warning")
            reasons = [poor_fit(self._kind.key, source)
                       if self._uses_source else None for source in Source]
            for index, reason in enumerate(reasons):
                self._source.setItemIcon(
                    index, warning if reason else QIcon(blank))
                self._source.setItemData(index, reason, Qt.ToolTipRole)
            current = reasons[self._source.currentIndex()]
            # The full name first: the combo may show it elided.
            name = self._source.currentText()
            self._source.setToolTip(
                f"{name}\nNot a practical combination. {current}" if current
                else name)
        except RuntimeError:            # the pane is gone; Qt deleted it
            pass

    # ── compare ─────────────────────────────────────────────────

    @property
    def compare_keys(self) -> tuple[CompareKey, ...]:
        """The Compare entries ticked, in the order they were ticked."""
        return tuple(self._compare)

    def compare_options(self) -> list[CompareOption]:
        """What this pane's Compare menu offers: not its own source."""
        own = ("loop", self.source.name)
        return [option for option in self._options() if option.key != own]

    def set_compare(self, keys) -> None:
        """Tick exactly ``keys`` (unknown ones are dropped at refresh)."""
        self._compare = list(dict.fromkeys(tuple(k) for k in keys))
        self.refresh()

    def tick_compare(self, key: CompareKey, on: bool = True) -> None:
        key = tuple(key)
        if on and key not in self._compare:
            self._compare.append(key)
        elif not on and key in self._compare:
            self._compare.remove(key)
        else:
            return
        self.refresh()

    def _fill_compare_menu(self) -> None:
        menu = self._compare_menu
        menu.clear()
        options = self.compare_options()
        for group, title, empty in (
                ("loop", "Loop", None),
                ("snapshot", "Snapshots", "No snapshots yet"),
                ("system", "From ltiview", None)):
            entries = [o for o in options if o.group == group]
            if not entries and empty is None:
                continue
            menu.addSection(title)
            if not entries:
                placeholder = menu.addAction(empty)
                placeholder.setEnabled(False)
            for option in entries:
                action = menu.addAction(option.label)
                action.setCheckable(True)
                action.setChecked(option.key in self._compare)
                action.toggled.connect(
                    lambda on, k=option.key: self.tick_compare(k, on))

    def _fill_plot_menu(self) -> None:
        self._plot_menu.clear()
        if self._kind.is_plot and self._content is not None:
            self._content.fill_menu(self._plot_menu)

    def _compared(self) -> list[tuple[str, Any]]:
        """``(name, system)`` of each ticked entry still on offer."""
        source = self.source
        offered = {o.key: o for o in self.compare_options()}
        everything = {o.key for o in self._options()}
        # A deleted snapshot is gone for good; a loop source ticked earlier
        # only steps aside while it is the pane's own.
        self._compare = [k for k in self._compare if k in everything]
        out = []
        for key in self._compare:
            option = offered.get(key)
            if option is None:
                continue
            try:
                system = option.system(self._arch, source)
            except Exception:                       # noqa: BLE001
                continue                            # the pane draws the rest
            name = (_short(Source[key[1]]) if option.group == "loop"
                    else option.label)
            out.append((name, system))
        return out

    def set_corner(self, widget: QWidget | None) -> None:
        """Put ``widget`` at the right-hand end of this pane's header."""
        if widget is not None:
            self._header.addWidget(widget)

    # ── content ─────────────────────────────────────────────────

    def _rebuild(self) -> None:
        while self._host.count():
            item = self._host.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
        self._content = self._make_content()
        if self._content is not None:
            # Scrolled, and not only for small panes. A word-wrapped label
            # anywhere inside makes the content height-for-width, and a grid
            # honours that above stretch *and* size hints: the minimum-phase
            # view's status line asked for 1158 px at 760 wide, its row took
            # 653 of 844, and the Bode pane above was left with zero-height
            # plots. A scroll area does not pass height-for-width up, so the
            # grid's equal stretch decides; the classic Tabs view was scrolled
            # for the same reason.
            #
            # Not the frequency tab: it scrolls its own control column, so
            # its plots take the pane's height rather than the pane scrolling.
            if self._kind.key == "frequency":
                self._host.addWidget(self._content)
            else:
                scroll = QScrollArea()
                scroll.setWidgetResizable(True)
                scroll.setFrameShape(QFrame.NoFrame)
                scroll.setFocusPolicy(Qt.NoFocus)
                scroll.setWidget(self._content)
                self._host.addWidget(scroll)
        self.refresh()

    def _make_content(self) -> QWidget | None:
        if self._kind.key == "metrics":
            return MetricsPane()
        if self._kind.key == "minphase":
            from .minphase_view import MinPhaseView

            return MinPhaseView()
        if self._kind.is_plot:
            from .apps.lti_viewer import LTIViewer

            viewer = LTIViewer(SystemCollection(), compact=True)
            viewer.hide_top_row()
            viewer.exported.connect(self.exported)
            viewer.set_response(self._kind.response)
            return viewer
        return self._tab_factory(self._kind.tab, self._arch)

    # ── refresh ─────────────────────────────────────────────────

    def save_figure(self) -> bool:
        """Save what the pane plots as a figure; False if it plots nothing."""
        if not self._kind.is_plot or self._content is None or \
                self._content.figure_spec() is None:
            return False
        self._content.save_figure()
        return True

    def refresh(self, arch: CourseArchitecture | None = None, *,
                live: bool = False) -> None:
        """
        Redraw. ``live`` (a slider being dragged): plot panes move their
        curves in place and the heavy ones (tabs, minimum phase) wait for the
        release.
        """
        if arch is not None:
            self._arch = arch
        self._remark.setText("")
        if self._content is None:
            return
        if live and not self._kind.is_plot and self._kind.key != "metrics":
            return

        if self._kind.key == "metrics":
            self._content.refresh(self._arch, self.source)
            return

        if self._kind.key == "minphase":
            source = self.source
            self._content.show_system(source.system(self._arch),
                                      source.value.split(" ")[0])
            return

        if self._kind.is_plot:
            # The pane's own system first, so it keeps the first colour; the
            # compared ones after it, named in the legend.
            collection = SystemCollection()
            source = self.source
            collection.add(_short(source), source.system(self._arch))
            for name, system in self._compared():
                collection.add(name, system)
            self._content.set_collection(collection, live=live)
            self._remark.setText(self._content.note)
            return

        refresh = getattr(self._content, "refresh", None)
        if callable(refresh):
            refresh(self._arch)


# ──────────────────────────────────────────────────────────────
#  The grid
# ──────────────────────────────────────────────────────────────

#: Pane counts and how they are arranged.
LAYOUTS = {1: (1, 1), 2: (1, 2), 4: (2, 2)}


class PaneGrid(QWidget):
    """One, two or four panes over the same architecture."""

    #: A pane copied or saved its figure: what to say about it.
    exported = Signal(str)

    def __init__(self, arch: CourseArchitecture, tab_factory=None,
                 parent=None) -> None:
        super().__init__(parent)
        self._arch = arch
        self._tab_factory = tab_factory
        self.panes: list[AnalysisPane] = []
        #: What the panes' Compare menus offer beyond the loop: the window's
        #: snapshot store, and the systems handed over by ``ltiview``.
        self.snapshots = None
        self.handed: dict[str, Any] = {}
        #: What sits at the right of the top-right pane's header: the layout
        #: buttons, which used to cost a row of their own above the grid.
        self._corner: QWidget | None = None

        #: The pane the last click (or the palette) was in: the one that
        #: "Show Bode" in the command palette changes.
        self._active = 0

        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(TIGHT)
        self.set_layout_size(1)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    # ── layout ──────────────────────────────────────────────────

    def set_layout_size(self, count: int,
                        keys: tuple[str, ...] | None = None,
                        sources: tuple[Source | None, ...] | None = None
                        ) -> None:
        """Re-lay the grid to ``count`` panes, keeping what was chosen."""
        if count not in LAYOUTS:
            raise ValueError(f"layout must be one of {sorted(LAYOUTS)}, "
                             f"got {count}")
        existing = keys or tuple(p.key for p in self.panes)
        wanted = list(existing[:count])
        # Sources ride along with the panes that survive a re-layout; an
        # explicit ``sources`` (restoring a saved layout) overrides them, and
        # new panes get None, i.e. their kind's default.
        carried = sources if sources is not None else (
            tuple(p.source for p in self.panes) if keys is None else ())
        chosen: list[Source | None] = list(carried[:count])
        # Compare ticks ride along too, unless a saved layout is restored.
        compared = ([p.compare_keys for p in self.panes][:count]
                    if keys is None else [])
        compared += [()] * (count - len(compared))
        while len(wanted) < count:
            wanted.append(DEFAULT_LAYOUT[len(wanted) % len(DEFAULT_LAYOUT)])
        chosen += [None] * (count - len(chosen))

        if self._corner is not None:
            self._corner.setParent(self)        # out of the pane it dies with
        for pane in self.panes:
            self._grid.removeWidget(pane)
            pane.hide()
            pane.setParent(None)
            pane.deleteLater()
        self.panes = []

        rows, columns = LAYOUTS[count]
        # Equal shares, whatever the panes hold. Left to size hints, a pane
        # with a tall hint (a Nichols chart, the minimum-phase view) took
        # most of the height and crushed its neighbour's Bode plot to a
        # strip; and a 4 → 2 relayout would keep the old rows' stretch.
        for index in range(max(LAYOUTS[4])):
            self._grid.setRowStretch(index, 1 if index < rows else 0)
            self._grid.setColumnStretch(index, 1 if index < columns else 0)
        for index, key in enumerate(wanted):
            pane = AnalysisPane(self._arch, key, self._tab_factory,
                                source=chosen[index],
                                options=self.compare_options,
                                compare=compared[index])
            pane.exported.connect(self.exported)
            self.panes.append(pane)
            self._grid.addWidget(pane, index // columns, index % columns)
        self._place_corner()
        self.refresh()

    # ── the active pane ─────────────────────────────────────────

    @property
    def active_index(self) -> int:
        """Which pane was clicked last (0 until one is), within the grid."""
        return min(self._active, max(len(self.panes) - 1, 0))

    @property
    def active_pane(self) -> AnalysisPane | None:
        return self.panes[self.active_index] if self.panes else None

    def set_active_index(self, index: int) -> None:
        if self.panes:
            self._active = max(0, min(index, len(self.panes) - 1))

    def eventFilter(self, obj, event) -> bool:         # noqa: N802 (Qt API)
        """A press anywhere inside a pane makes it the active one."""
        if event.type() == QEvent.MouseButtonPress and                 isinstance(obj, QWidget) and self.isVisible():
            widget = obj
            while widget is not None and widget is not self:
                if isinstance(widget, AnalysisPane):
                    if widget in self.panes:
                        self._active = self.panes.index(widget)
                    break
                widget = widget.parentWidget()
        return False

    def compare_options(self) -> list[CompareOption]:
        """Every Compare entry: the loop, the snapshots, ltiview's systems."""
        options = loop_options()
        if self.snapshots is not None:
            options += [snapshot_option(s) for s in self.snapshots]
        options += [system_option(name, system)
                    for name, system in self.handed.items()]
        return options

    def plot_panes(self) -> list[AnalysisPane]:
        """The panes that draw curves, and so have a Compare menu."""
        return [pane for pane in self.panes if pane._kind.is_plot]

    def set_corner(self, widget: QWidget) -> None:
        """Show ``widget`` at the top right of the grid, whatever its size."""
        self._corner = widget
        self._place_corner()

    def _place_corner(self) -> None:
        if self._corner is None or not self.panes:
            return
        _rows, columns = LAYOUTS[len(self.panes)]
        self.panes[columns - 1].set_corner(self._corner)
        self._corner.show()

    @property
    def count(self) -> int:
        return len(self.panes)

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(pane.key for pane in self.panes)

    @property
    def sources(self) -> tuple[Source, ...]:
        return tuple(pane.source for pane in self.panes)

    def set_active_signal(self, signal_id: str) -> None:
        """A diagram signal was clicked: tell every pane that can use it."""
        for pane in self.panes:
            setter = getattr(pane.content, "set_active_signal", None)
            if callable(setter):
                setter(signal_id)

    # ── refresh ─────────────────────────────────────────────────

    def refresh(self, arch: CourseArchitecture | None = None, *,
                live: bool = False) -> None:
        """One architecture edit, every visible pane."""
        if arch is not None:
            self._arch = arch
        for pane in self.panes:
            pane.refresh(self._arch, live=live)
