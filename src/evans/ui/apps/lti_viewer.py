"""
The LTI Viewer — every loaded system, any response, side by side.

The window is a renderer for :class:`~evans.core.viewer.ViewerData` and
almost nothing else. Which systems, which response and which characteristics
are the only state it owns; every number on screen came out of the core
module, which is where they are checked.
"""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QImage
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QGraphicsRectItem,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from ...console.figures import FigureSpec
from ...core.collection import SystemCollection
from ...core.freqresp import nyquist_radius
from ...core.viewer import (
    CHARACTERISTICS,
    Characteristic,
    ResponseKind,
    ViewerData,
    compute,
)
from .. import theme
from ..design import TIGHT, EmptyState
from ..guard import GuardedPanel, guard
from ..plots import (
    COLORS,
    HoverReadout,
    add_hline,
    add_marker,
    add_text_annotation,
    add_vline,
    curve_pen,
    draw_asymptotes,
    emptiest_corner,
    freq_marker,
    freq_text,
    install_hover_readout,
    make_freq_plot,
    make_plot,
    place_legend,
    plot_freq,
    separate_labels,
    widen_degenerate_range,
)
from ..tabs.modern.widgets import frame_poles

#: The width of both left axes of a Bode pair: room for "−1080".
PHASE_AXIS_WIDTH = 58
#: What the lower plot of the pair has under its frame: the frequency axis.
_SHARED_AXIS = 38


class _SharedAxisSplitter(QSplitter):
    """Two plots over one axis: the frames get equal heights until the user
    drags the handle."""

    def __init__(self, orientation) -> None:
        super().__init__(orientation)
        self._dragged = False
        self.splitterMoved.connect(self._on_moved)

    def _on_moved(self, *_ignored) -> None:
        self._dragged = True

    def resizeEvent(self, event) -> None:                # noqa: N802 (Qt API)
        super().resizeEvent(event)
        if not self._dragged and self.count() == 2:
            room = self.height() - self.handleWidth()
            upper = max((room - _SHARED_AXIS) // 2, 0)
            self.setSizes([upper, room - upper])


class _LiveCurves:
    """What a drawn viewer holds: each curve's identity, and its plot item."""

    def __init__(self, signature: list, items: list) -> None:
        self.signature = signature
        self.items = list(items)


class LTIViewer(QWidget, GuardedPanel):
    """A collection of systems, drawn as whichever response is selected."""

    #: A system was double-clicked: analyse it in the main tabs.
    open_requested = Signal(str, object)
    #: What was just copied or saved, for the status bar.
    exported = Signal(str)

    def __init__(self, collection: SystemCollection | None = None,
                 compact: bool = False, parent=None) -> None:
        """
        ``compact`` hides the system list and the response picker, leaving
        just the plot.

        That is what lets an analysis pane *be* an LTI Viewer rather than a
        second implementation of the same plots — the viewer becomes the
        multi-system form of the analysis area, and the pane the one-system
        form, off one renderer.
        """
        super().__init__(parent)
        self.setWindowTitle("LTI Viewer")
        self.compact = compact
        if not compact:
            self.resize(1080, 680)
        self.collection = collection or SystemCollection()
        self._kind = ResponseKind.STEP
        # A pane is the one-glance form of the analysis area, so it starts with
        # every characteristic that applies switched on (``compute`` ignores
        # the ones that mean nothing for the response). The full viewer starts
        # clean: with several systems loaded, that many labels is clutter.
        self._characteristics: set[Characteristic] = (
            set(Characteristic) if compact else set())
        self._hovers: list[HoverReadout] = []
        #: The curve items on screen, for an in-place update (see
        #: ``set_collection``); None when what is drawn is not that.
        self._live: _LiveCurves | None = None
        self._data: ViewerData | None = None
        self._live_items: list = []
        self._legends: list = []
        #: Step-response limits to shade (see `core.pidlimits.limit_zones`);
        #: drawn only on the step plot.
        self.zones: list = []
        self._build_ui()
        self.refresh()

    # ── UI ──────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        self.install_error_banner(outer)

        split = QSplitter(Qt.Horizontal)
        outer.addWidget(split, stretch=1)

        # ── left: the systems ──
        left = QWidget()
        left.setMaximumWidth(260)
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.addWidget(QLabel("Systems"))

        self._list = QListWidget()
        self._list.itemChanged.connect(self._on_item_changed)
        self._list.itemDoubleClicked.connect(self._on_double_click)
        left_lay.addWidget(self._list, stretch=1)

        buttons = QHBoxLayout()
        for label, slot in (("Rename…", self._rename),
                            ("Remove", self._remove),
                            ("Clear", self._clear)):
            button = QPushButton(label)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        left_lay.addLayout(buttons)
        split.addWidget(left)

        # ── right: the plot ──
        right = QWidget()
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)

        self._top = QWidget()
        top = QHBoxLayout(self._top)
        top.setContentsMargins(0, 0, 0, 0)
        self._kind_label = QLabel("Response:")
        top.addWidget(self._kind_label)
        self._kind_combo = QComboBox()
        for kind in ResponseKind:
            self._kind_combo.addItem(kind.value)
        self._kind_combo.currentIndexChanged.connect(self._on_kind_changed)
        top.addWidget(self._kind_combo)

        self._char_btn = QPushButton("Characteristics ▾")
        self._char_btn.setToolTip(
            "Add markers to every curve at once — the same menu the plot's "
            "right-click gives you.")
        self._char_btn.clicked.connect(self._show_characteristics_menu)
        top.addWidget(self._char_btn)
        top.addStretch()
        self._note = QLabel("")
        self._note.setStyleSheet("color: palette(mid);")
        top.addWidget(self._note)
        right_lay.addWidget(self._top)

        self._plot_host = QWidget()
        self._plot_lay = QVBoxLayout(self._plot_host)
        self._plot_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.addWidget(self._plot_host, stretch=1)

        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)

        if self.compact:
            # The pane's own header already says what is shown and which
            # signal it is shown for; repeating it inside would be noise.
            left.hide()
            self._kind_combo.hide()
            self._kind_label.hide()
            outer.setContentsMargins(0, 0, 0, 0)

    def hide_top_row(self) -> None:
        """For a pane, whose own header holds the menu and the note: the row
        of buttons over the plot is height the plot can use."""
        self._top.hide()

    @property
    def note(self) -> str:
        """The remark that goes with what is drawn."""
        return self._note.text()

    # ── collection management ───────────────────────────────────

    def add_system(self, name: str, system) -> None:
        self.collection.add(name, system)
        self.refresh()

    def set_collection(self, collection: SystemCollection, *,
                       live: bool = False) -> None:
        """
        Show ``collection``. ``live`` (a slider being dragged): when the plots
        on screen have the same curves, move those curves in place rather
        than rebuilding every widget; the markers and asymptote sketches wait
        for the full redraw on release.
        """
        self.collection = collection
        if live and self._update_in_place():
            return
        self.refresh()

    def _update_in_place(self) -> bool:
        """Move the drawn curves to the collection's data; False if they differ."""
        live = self._live
        if live is None or self.zones:
            return False
        try:
            data = compute(self.collection, self._kind, self._characteristics)
        except Exception:                           # noqa: BLE001
            return False
        if not data.curves:
            return False
        order = [(panel, c) for panel in data.panels
                 for c in data.curves_on(panel)]
        if [(p, c.name, c.style) for p, c in order] != live.signature:
            return False
        if len(order) != len(live.items):
            return False
        for (_panel, curve), item in zip(order, live.items, strict=True):
            x = np.asarray(curve.x, dtype=float)
            y = np.asarray(curve.y, dtype=float)
            if data.log_x and curve.style not in ("poles", "zeros"):
                ok = np.isfinite(x) & np.isfinite(y) & (x > 0)
                x, y = x[ok], y[ok]
            item.setData(x, y)
        self._note.setText(data.note)
        return True

    def set_response(self, kind: ResponseKind) -> None:
        """Choose the response type from outside — what a pane does."""
        self._kind_combo.setCurrentText(kind.value)
        self._kind = kind
        self._draw()

    def _selected_name(self) -> str | None:
        item = self._list.currentItem()
        return item.text() if item is not None else None

    def _rename(self) -> None:
        name = self._selected_name()
        if name is None:
            return
        new, ok = QInputDialog.getText(self, "Rename", "Name:", text=name)
        if ok and new:
            self.collection.rename(name, new)
            self.refresh()

    def _remove(self) -> None:
        name = self._selected_name()
        if name is not None:
            self.collection.remove(name)
            self.refresh()

    def _clear(self) -> None:
        self.collection.clear()
        self.refresh()

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        self.collection.set_visible(item.text(),
                                    item.checkState() == Qt.Checked)
        self._draw()

    def _on_double_click(self, item: QListWidgetItem) -> None:
        entry = self.collection.get(item.text())
        self.open_requested.emit(entry.name, entry.system)

    # ── response kind and characteristics ───────────────────────

    def _on_kind_changed(self, index: int) -> None:
        # Rebuilt from the text rather than taken from `itemData`. Qt stores
        # item data in a QVariant, and a `str`-mixin enum goes in as an enum
        # member and comes back out as a plain `str` — which compares and
        # hashes equal to the member, so every dict lookup still works and the
        # only symptom is `.value` raising several calls later.
        self._kind = ResponseKind(self._kind_combo.itemText(index))
        # Drop the ones that do not apply to the new response, rather than
        # keeping them checked-but-ignored where they cannot be drawn.
        # (A compact pane keeps them all: its kind is set from outside and the
        # set is filtered per response when computing.)
        if not self.compact:
            self._characteristics &= set(CHARACTERISTICS[self._kind])
        self._draw()

    def set_characteristic(self, characteristic: Characteristic,
                           on: bool) -> None:
        if on:
            self._characteristics.add(characteristic)
        else:
            self._characteristics.discard(characteristic)
        self._draw()

    def _show_characteristics_menu(self) -> None:
        menu = self._characteristics_menu()
        menu.exec(self._char_btn.mapToGlobal(
            self._char_btn.rect().bottomLeft()))

    def _characteristics_menu(self) -> QMenu:
        menu = QMenu(self)
        self.fill_menu(menu)
        return menu

    def fill_menu(self, menu: QMenu) -> None:
        """The plot's menu: its characteristics, then the figure to export."""
        menu.addSection("Characteristics")
        available = CHARACTERISTICS[self._kind]
        if not available:
            menu.addAction(QAction(
                f"{self._kind.value} has no characteristics", menu,
                enabled=False))
        for characteristic in available:
            action = QAction(characteristic.value, menu, checkable=True)
            action.setChecked(characteristic in self._characteristics)
            action.toggled.connect(
                lambda on, c=characteristic: self.set_characteristic(c, on))
            menu.addAction(action)
        menu.addSection("Figure")
        drawn = self._data is not None and bool(self._data.curves)
        for text, slot in (("Copy figure", self.copy_figure),
                           ("Save figure…", self.save_figure)):
            action = menu.addAction(text)
            action.setEnabled(drawn)
            action.triggered.connect(lambda _checked=False, s=slot: s())

    # ── the figure, for a report ────────────────────────────────

    def figure_spec(self) -> FigureSpec | None:
        """The curves on screen as a figure, or None when there are none."""
        if self._data is None or not self._data.curves:
            return None
        from .viewer_figure import figure_spec
        # Not self._data: a drag moves the curves without redrawing the marks.
        spec = figure_spec(compute(self.collection, self._kind,
                                   self._characteristics))
        plots = self.findChildren(pg.PlotWidget)
        if len(plots) == 1:             # as far zoomed in as it is on screen
            (left, right), (low, high) = plots[0].getPlotItem().viewRange()
            spec.extra.update(xlim=(left, right), ylim=(low, high))
        return spec

    @guard("copy figure")
    def copy_figure(self) -> None:
        """Put the figure on the clipboard, on a white page."""
        spec = self.figure_spec()
        if spec is None:
            return
        from ...console import figure_mpl
        image = QImage.fromData(figure_mpl.png(spec, dpi=200))
        QApplication.clipboard().setImage(image)
        self.exported.emit(f"{spec.title} copied")

    @guard("save figure")
    def save_figure(self) -> None:
        """Ask for a file, then write the figure as PNG, SVG, PDF…"""
        spec = self.figure_spec()
        if spec is None:
            return
        from ..console.figure_view import save_spec_dialog
        name = self._kind.value.lower().replace(" ", "-")
        path = save_spec_dialog(self, spec, name)
        if path is not None:
            self.exported.emit(f"Figure written to {path}")

    # ── drawing ─────────────────────────────────────────────────

    def refresh(self, *_ignored) -> None:
        """Rebuild the system list and redraw."""
        self._list.blockSignals(True)
        self._list.clear()
        for entry in self.collection:
            item = QListWidgetItem(entry.name)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked if entry.visible else Qt.Unchecked)
            item.setForeground(pg.mkColor(COLORS[entry.colour % len(COLORS)]))
            if entry.note:
                item.setToolTip(entry.note)
            self._list.addItem(item)
        self._list.blockSignals(False)
        self._draw()

    @guard("LTI Viewer")
    def _draw(self) -> None:
        data = compute(self.collection, self._kind, self._characteristics)
        self._note.setText(data.note)
        self._data = data
        self._clear_plots()
        self._live = None
        self._live_items: list = []
        if not data.curves:
            # An empty plot is indistinguishable from a broken one. Say why
            # there is nothing rather than drawing empty axes.
            self._plot_lay.addWidget(EmptyState(
                f"Nothing to show as {self._kind.value.lower()}",
                data.note or "Add a system, or tick one in the list."))
            return
        if len(data.panels) == 2:
            self._draw_two_panels(data)
        else:
            self._draw_one_panel(data)
        self._live = _LiveCurves(
            [(p, c.name, c.style) for p in data.panels
             for c in data.curves_on(p)], self._live_items)

    def hover_readouts(self) -> list[HoverReadout]:
        """The hover readout of every plot currently shown, top to bottom."""
        return list(self._hovers)

    def _clear_plots(self) -> None:
        self._hovers = []
        self._legends = []
        while self._plot_lay.count():
            item = self._plot_lay.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Hidden first: unparented while shown, it is a window with a
                # show still queued, and it came up as a stray top-level plot
                # until the deferred delete ran (never, in the test suite).
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()

    def _draw_one_panel(self, data: ViewerData) -> None:
        nichols = data.kind is ResponseKind.NICHOLS
        # A pane's header says what it shows; a title inside would say it twice.
        title = "" if self.compact else data.kind.value
        widget = (make_freq_plot(title, data.ylabel) if data.log_x
                  else make_plot(title, data.xlabel, data.ylabel,
                                 x_unit="phase" if nichols else None,
                                 y_unit="db" if nichols else None))
        plot = widget.getPlotItem()
        legend = plot.addLegend(offset=(-10, 10))
        if data.aspect_locked:
            plot.setAspectLocked(True)
        hover = self._new_hover(plot, data)
        self._paint(plot, data, "main", hover)
        if data.kind is ResponseKind.STEP and self.zones:
            self._draw_zones(plot, data)
        self._place_legend(legend, data, "main")
        self._fit_degenerate(plot, data)
        if data.kind is ResponseKind.NYQUIST:
            self._nyquist_furniture(plot, hover)
            radius = nyquist_radius([(c.x, c.y) for c in data.curves_on("main")])
            if radius is not None:
                plot.setRange(xRange=(-radius, radius),
                              yRange=(-radius, radius), padding=0)
        if nichols:
            self._nichols_furniture(plot, hover)
        if data.kind is ResponseKind.PZMAP:
            add_vline(plot, 0.0, theme.plot_colour("muted"), width=0.6)
            add_hline(plot, 0.0, theme.plot_colour("muted"), width=0.6)
        self._install_context_menu(widget)
        self._plot_lay.addWidget(widget)

    def _draw_zones(self, plot, data: ViewerData) -> None:
        """Shade the rectangles the response must stay out of."""
        xs = [float(np.max(c.x)) for c in data.curves_on("main")
              if len(c.x)]
        if not xs:
            return
        t_end = max(xs)
        colour = pg.mkColor(theme.plot_colour("danger"))
        fill = pg.mkBrush(colour.red(), colour.green(), colour.blue(), 55)
        edge = pg.mkPen(colour, width=1.2)
        reach = []                      # the finite edges, to keep in view
        for zone in self.zones:
            x0 = 0.97 * t_end if zone.at_end else zone.t0
            x1 = max(zone.t1, x0 + 1e-9)
            rect = QGraphicsRectItem(x0, zone.y0, x1 - x0, zone.y1 - zone.y0)
            rect.setBrush(fill)
            rect.setPen(edge)
            rect.setZValue(-5)
            plot.addItem(rect, ignoreBounds=True)
            for y in (zone.y0, zone.y1):
                if abs(y) < 1e5:
                    reach.append(y)
            if zone.label:
                label = pg.TextItem(zone.label, color=colour, anchor=(1, 0)
                                    if zone.y0 > 0 else (1, 1))
                label.setPos(min(t_end, x1), zone.y0 if zone.y0 > 0
                             else zone.y1)
                plot.addItem(label, ignoreBounds=True)
        if reach:
            # An invisible pair of points keeps the zones' edges in view.
            plot.plot([0.0, 0.0], [min(reach), max(reach)], pen=None)

    def _draw_two_panels(self, data: ViewerData) -> None:
        # One frequency axis for the two: the upper plot keeps its grid but
        # not the numbers, and the captions on the left say which is which.
        splitter = _SharedAxisSplitter(Qt.Vertical)
        top = make_freq_plot("" if self.compact else data.kind.value,
                             data.ylabel, xlabel="", y_unit="db")
        bottom = make_freq_plot("", data.phase_label, y_unit="phase")
        top.setXLink(bottom)
        hidden = top.getPlotItem().getAxis("bottom")
        hidden.setStyle(showValues=False, tickLength=0)
        hidden.setHeight(TIGHT)
        for widget in (top, bottom):        # the two frames line up
            widget.getPlotItem().getAxis("left").setWidth(PHASE_AXIS_WIDTH)
            widget.setMinimumHeight(0)
        splitter.addWidget(top)
        splitter.addWidget(bottom)

        top_plot = top.getPlotItem()
        top_legend = top_plot.addLegend(offset=(-10, 10))
        top_hover = self._new_hover(top_plot, data)
        self._paint(top_plot, data, "main", top_hover)
        self._place_legend(top_legend, data, "main")
        add_hline(top_plot, 0.0, theme.plot_colour("muted"), width=0.8)

        bottom_plot = bottom.getPlotItem()
        bottom_hover = self._new_hover(bottom_plot, data)
        self._paint(bottom_plot, data, "phase", bottom_hover)
        add_hline(bottom_plot, -180.0, theme.plot_colour("reference"), width=0.8)

        for widget in (top, bottom):
            self._install_context_menu(widget)
        self._plot_lay.addWidget(splitter)

    def _place_legend(self, legend, data: ViewerData, panel: str) -> None:
        """Put the legend in the emptiest corner; hide it when it adds nothing."""
        curves = data.curves_on(panel)
        if curves:
            xs = np.concatenate([np.asarray(c.x, dtype=float) for c in curves])
            ys = np.concatenate([np.asarray(c.y, dtype=float) for c in curves])
            if data.log_x:
                with np.errstate(divide="ignore", invalid="ignore"):
                    xs = np.where(xs > 0, np.log10(np.where(xs > 0, xs, 1.0)), np.nan)
            place_legend(legend, *emptiest_corner(xs, ys))
        self._legends.append(legend)
        self._update_legends()

    #: Below this width a pane's header already names the system, and a legend
    #: with one entry would only cover the curve.
    NARROW_PANE = 360

    #: With more curves than this, only the first curve's marks get text.
    MANY_CURVES = 4

    def _update_legends(self) -> None:
        narrow = self.width() < self.NARROW_PANE
        for legend in self._legends:
            legend.setVisible(not (narrow and len(legend.items) <= 1))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_legends()

    @staticmethod
    def _fit_degenerate(plot, data: ViewerData) -> None:
        """Give a plot whose data is a line (or a point) a usable range."""
        if data.log_x or not data.curves:
            return
        xs = np.concatenate([np.asarray(c.x, dtype=float) for c in data.curves])
        ys = np.concatenate([np.asarray(c.y, dtype=float) for c in data.curves])
        ok = np.isfinite(xs) & np.isfinite(ys)
        if not ok.any():
            return
        xs, ys = xs[ok], ys[ok]
        x_lo, x_hi, y_lo, y_hi = xs.min(), xs.max(), ys.min(), ys.max()
        if data.kind is ResponseKind.PZMAP:
            # Poles and zeros at the extreme must not sit on the frame; the
            # origin stays in view so the imaginary axis is visible.
            frame_poles(plot, [complex(x, y) for x, y in zip(xs, ys, strict=False)])
            return
        (nx_lo, nx_hi), (ny_lo, ny_hi) = widen_degenerate_range(
            x_lo, x_hi, y_lo, y_hi)
        if (nx_lo, nx_hi) != (x_lo, x_hi):
            pad = 0.1 * (nx_hi - nx_lo)
            plot.setXRange(nx_lo - pad, nx_hi + pad, padding=0)
        if (ny_lo, ny_hi) != (y_lo, y_hi):
            pad = 0.1 * (ny_hi - ny_lo)
            plot.setYRange(ny_lo - pad, ny_hi + pad, padding=0)

    def _new_hover(self, plot, data: ViewerData) -> HoverReadout:
        hover = install_hover_readout(plot, log_x=data.log_x)
        self._hovers.append(hover)
        return hover

    def _paint(self, plot, data: ViewerData, panel: str,
               hover: HoverReadout | None = None) -> None:
        if panel in ("main", "phase") and data.asymptotes:
            self._draw_asymptotes(plot, data, panel, hover)

        for curve in data.curves_on(panel):
            pen = _pen(curve.colour, curve.style)
            # A nameless curve (a root locus's second branch on) gets no
            # legend row: pyqtgraph lists every name that is not None.
            legend_name = curve.name or None
            if curve.style in ("poles", "zeros"):
                item = plot.plot(curve.x, curve.y, pen=None,
                          symbol="x" if curve.style == "poles" else "o",
                          symbolSize=13,
                          symbolPen=curve_pen(curve.colour, 2.2),
                          symbolBrush=None, name=legend_name)
            elif curve.style.startswith("closed"):
                # Where the loop is: red only for the poles that make it
                # unstable.
                colour = (theme.plot_colour("danger")
                          if curve.style == "closed-unstable"
                          else _hex(curve.colour))
                # One legend row for the two: a red square needs no key, and
                # in a low pane a fourth row would cover the plot.
                if curve.style == "closed-unstable" and any(
                        c.style == "closed" and c.colour == curve.colour
                        for c in data.curves):
                    legend_name = None
                fill = pg.mkColor(colour)
                fill.setAlpha(90)
                item = plot.plot(curve.x, curve.y, pen=None, symbol="s",
                                 symbolSize=11,
                                 symbolPen=pg.mkPen(colour, width=2.0),
                                 symbolBrush=fill, name=legend_name)
            elif data.log_x:
                item = plot_freq(plot, curve.x, curve.y, pen=pen,
                                 name=legend_name if panel == "main" else None)
            else:
                item = plot.plot(curve.x, curve.y, pen=pen,
                                 name=legend_name if panel == "main" else None)
            self._live_items.append(item)
            if hover is not None:
                hover.model.add_curve(
                    curve.x, curve.y, quantity=curve.quantity,
                    name=curve.name, param=curve.param,
                    colour=_hex(curve.colour))

        labels = []
        marks = list(data.marks_on(panel))
        # Past MANY_CURVES the dots stay for every curve but only the first
        # curve's captions are drawn: seven curves' tr/ts/Mp text piles up
        # unreadably, and the rest stay readable on hover.
        colours = {mark.colour for mark in marks}
        caption_only = (min(colours) if len(colours) > self.MANY_CURVES
                        else None)
        for mark in marks:
            colour = COLORS[mark.colour % len(COLORS)]
            # Full sentence when there is room for it (the standalone viewer),
            # the short caption in a pane; the hover always has the full one.
            text = mark.caption if self.compact else mark.label
            captioned = caption_only is None or mark.colour == caption_only
            if mark.kind == "hline":
                add_hline(plot, mark.y, colour,
                          label=(text if captioned else ""),
                          width=1.0)
            elif data.log_x:
                freq_marker(plot, mark.x, mark.y, color=colour)
                if captioned:
                    label = freq_text(plot, mark.x, mark.y, text, color=colour)
                    if label is not None:
                        labels.append(label)
            else:
                add_marker(plot, mark.x, mark.y, color=colour)
                if captioned:
                    labels.append(add_text_annotation(
                        plot, mark.x, mark.y, text, color=colour))
            if hover is not None:
                hover.model.add_mark(mark.x, mark.y, mark.label,
                                     kind=mark.kind, colour=colour)
        separate_labels(plot, labels)

    def _draw_asymptotes(self, plot, data: ViewerData, panel: str,
                         hover: HoverReadout | None) -> None:
        """Each system's classical sketch, in that system's colour."""
        for aset in data.asymptotes:
            asym = aset.asymptotes
            draw_asymptotes(
                plot,
                asym.magnitude if panel == "main" else asym.phase,
                COLORS[aset.colour % len(COLORS)], hover=hover,
                corners=asym.breaks if panel == "main" else ())

    def _nyquist_furniture(self, plot, hover: HoverReadout | None = None) -> None:
        theta = np.linspace(0, 2 * np.pi, 200)
        plot.plot(np.cos(theta), np.sin(theta), pen=_pen(-1, "dashed"))
        add_marker(plot, -1.0, 0.0, symbol="x", color=theme.plot_colour("danger"), size=14)
        add_text_annotation(plot, -1.0, 0.06, "−1", theme.plot_colour("danger"))
        add_vline(plot, 0.0, theme.plot_colour("muted"), width=0.6)
        add_hline(plot, 0.0, theme.plot_colour("muted"), width=0.6)
        if hover is not None:
            hover.model.add_mark(-1.0, 0.0, "critical point −1 + j0",
                                 colour=theme.plot_colour("danger"))

    def _nichols_furniture(self, plot, hover: HoverReadout | None = None) -> None:
        """The 0 dB line, the −180° line and the critical point they cross at."""
        add_vline(plot, -180.0, theme.plot_colour("reference"), width=0.8)
        add_hline(plot, 0.0, theme.plot_colour("muted"), width=0.8)
        add_marker(plot, -180.0, 0.0, symbol="x", color=theme.plot_colour("danger"), size=14)
        if hover is not None:
            hover.model.add_mark(-180.0, 0.0,
                                 "critical point (−180°, 0 dB)",
                                 colour=theme.plot_colour("danger"))

    def _install_context_menu(self, widget) -> None:
        """
        Right-click on the plot opens the characteristics menu.

        This is the gesture the MATLAB viewer trains into you, and it is the
        reason the button exists too: discoverability for anyone who has not
        been trained into it.
        """
        widget.setContextMenuPolicy(Qt.CustomContextMenu)
        widget.customContextMenuRequested.connect(
            lambda pos, w=widget: self._characteristics_menu().exec(
                w.mapToGlobal(pos)))


def _hex(index: int) -> str:
    """Palette colour of a curve; the reference curves (−1) are grey."""
    return theme.plot_colour("muted") if index < 0 else COLORS[index % len(COLORS)]


def _pen(index: int, style: str):
    if index < 0:
        pen = pg.mkPen(theme.plot_colour("muted"), width=1.4)
        pen.setStyle(Qt.DashLine)
        return pen
    pen = curve_pen(index, 2.0 if style == "line" else 1.4)
    if style == "dashed":
        pen.setStyle(Qt.DashLine)
    return pen
