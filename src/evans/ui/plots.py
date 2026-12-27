"""
Pyqtgraph helpers: consistent plot widgets for all analysis tabs.
=================================================================
All plots use a shared theme (dark or light) and expose helpers for
common annotation patterns: vertical/horizontal lines, markers,
shaded bands, arrow annotations with text labels.

Frequency axes — read this before touching a Bode plot
-------------------------------------------------------
pyqtgraph's log mode is a trap, and v1 fell into it on all 18 call sites:

* **Curve data** passed to ``PlotItem.plot`` must be in **linear** ω.
  pyqtgraph takes ``log10`` internally.  Passing ``np.log10(omega)`` makes it
  take the log *twice*, so every ω < 1 becomes ``log10`` of a negative number
  → ``NaN`` → silently dropped.  That is why the whole low-frequency half of
  v1's Bode plots did not exist.
* **Annotation positions** (``InfiniteLine``, ``TextItem``, scatter markers)
  are in *view* coordinates, which for a log axis means ``log10(ω)``.

So the two need opposite treatment, which is exactly the kind of rule nobody
remembers.  Use the ``freq_*`` helpers below — they take **raw ω** every time
and convert internally where needed.  Don't call ``plot()`` on a log axis
directly.

Tick labels — multiples of what you read, not of what is convenient
--------------------------------------------------------------------
pyqtgraph's default ticks land on 50, 100, 150 — meaningless for a phase axis,
where the values that matter are 0, ±90, ±180, ±270. :class:`PhaseAxis` and
:class:`DbAxis` recompute their ticks from the *visible* span on every paint,
so they keep working while the user pans and zooms. Ask for them with
``make_plot(x_unit="phase", y_unit="db")`` / ``make_freq_plot(y_unit=...)``.

Hover readouts
--------------
:func:`install_hover_readout` gives a plot a cursor readout: nearest point of
any registered curve, in **screen pixels** (so a log axis, or a flat plateau on
a steep axis, behaves the way the eye reads it). The lookup itself lives in
:class:`HoverModel`, which knows nothing about Qt, and is what the tests call.
The model takes **raw** data — raw ω for a log axis, converted internally — so
it obeys the same contract as the ``freq_*`` helpers.
"""

from __future__ import annotations

import html
import math
import re
import weakref
from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from pyqtgraph import InfiniteLine, PlotItem, PlotWidget, mkBrush, mkPen
from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPen
from PySide6.QtWidgets import QAbstractGraphicsShapeItem, QGraphicsRectItem

from ..core.viewer import num
from . import theme

# ──────────────────────────────────────────────────────────────
#  Axis scale factor
# ──────────────────────────────────────────────────────────────

#: Where an axis without units gets a common factor ("×0.001", "×1e+09").
#: pyqtgraph's default puts one on anything under 1, so 0.3 read as
#: "300 ×0.001". Plain numbers from 0.1 to 1000 need none; pyqtgraph's
#: ranges include both ends, so these stop just short of 0.1 and 1000.
PLAIN_AXIS_PREFIX_RANGES = ((0.0, math.nextafter(0.1, 0.0)),
                            (math.nextafter(1000.0, math.inf), math.inf))

_pg_prefix_ranges = pg.AxisItem.getSIPrefixEnableRanges


def _prefix_ranges(self):
    if self._siPrefixEnableRanges is None and self.labelUnits == "":
        return PLAIN_AXIS_PREFIX_RANGES
    return _pg_prefix_ranges(self)


# Every axis in the app, including those made by pyqtgraph itself: plots are
# built in many places, and none of them should rescale an ordinary number.
pg.AxisItem.getSIPrefixEnableRanges = _prefix_ranges

# ──────────────────────────────────────────────────────────────
#  Theme
# ──────────────────────────────────────────────────────────────

#: Thin yellow lines vanish on the Day surface (1.3:1), so on Day the
#: "highlight" series is a darker amber of the same hue. Night uses ``signal``.
_DAY_AMBER = "#a17f09"


def role_colours(t: theme.Tokens | None = None) -> dict[str, str]:
    """
    Every colour a plot may use, by role, for theme ``t`` (default: current).

    The brand's plot rule: ``data`` is ink, ``highlight`` the one series that
    matters (amber/signal), ``reference`` taxiway blue, ``danger`` red (poles,
    instability), ``ok`` the lamp green. Roles, not hexes, are what the plot
    code names, so a theme switch can re-map a drawn plot colour for colour.
    """
    t = t or theme.tokens()
    return {
        "data": t.ink,
        "highlight": t.signal if t.is_night else _DAY_AMBER,   # = theme.plot_line_highlight()
        "reference": t.edge,
        "danger": t.hold_ink if t.is_night else t.hold,
        "ok": t.lamp_go,
        "muted": t.ink_muted,
        "grid": t.rule,
        "background": t.surface,
    }


def role_colour(role: str) -> str:
    """The hex of plot ``role`` in the theme in force right now."""
    return role_colours()[role]


#: Series order: ink, highlight, ok, muted ink. Blue is reserved for reference
#: lines and red for what is unstable; neither colours a data series. Beyond four, the same
#: colours come round again with another dash (see :func:`curve_pen`) — the
#: brand has no sixth hue, and a dash survives greyscale printing.
_PALETTE_ROLES = ("data", "highlight", "ok", "muted")


def _palette(t: theme.Tokens | None = None) -> list[str]:
    roles = role_colours(t)
    return [roles[r] for r in _PALETTE_ROLES]


def set_title(plot: PlotItem, title: str, **kwargs) -> None:
    """
    Set a plot title without letting it drive the layout.

    A pyqtgraph title is a ``LabelItem`` in the ``PlotItem``'s grid layout, and
    a ``LabelItem``'s *minimum* width is the width of its text. So a title long
    enough to outgrow the panel silently lays the whole ``PlotItem`` out wider
    than the scene it sits in, and the curves end up off the right-hand edge:
    measured here, a 63-character title stretched a 434-pixel panel to 1080,
    leaving a plot that looked blank while reporting nothing wrong.

    Capping the label's maximum width lets the view box drive the layout
    instead. Titles should still be *short* — a sentence belongs in a readout,
    not on an axis — but a long one can now only be clipped, which is a
    symptom you can see, rather than a panel you cannot.
    """
    plot.setTitle(title, **kwargs)
    label = getattr(plot, "titleLabel", None)
    if label is not None:
        label.setMaximumWidth(1)
        if "<br" in title:              # room for a second line
            height = label.itemRect().height()
            label.setMaximumHeight(height)
            plot.layout.setRowFixedHeight(0, height)
    _name(plot)


def _name(plot: PlotItem) -> None:
    """Name the plot's widget for a screen reader: its title, or its axes."""
    view = plot.getViewWidget()
    if view is None:
        return
    title = plot.titleLabel.text if plot.titleLabel.isVisible() else ""
    axes = [plot.getAxis(side).labelText for side in ("left", "bottom")]
    name = title or " against ".join(a for a in axes if a)
    name = html.unescape(re.sub(r"<[^>]*>", "", name)).strip()
    view.setAccessibleName(f"Plot: {name}" if name else "Plot")


def _out_of_tab_order(widget: PlotWidget) -> None:
    """A plot has nothing to do with the keyboard, so Tab passes it by."""
    widget.setFocusPolicy(Qt.ClickFocus)
    widget.viewport().setFocusPolicy(Qt.NoFocus)


def _label_style(t: theme.Tokens) -> dict[str, str]:
    """Axis captions are keys: Martian Mono, small, in the muted ink."""
    return {"color": t.ink_muted, "font-size": "8.5pt",
            "font-family": f"'{theme.MONO}', Consolas, monospace"}


def _style_chrome(plot: PlotItem) -> None:
    """Background, frame, axes, grid, titles: everything but the data."""
    t = theme.tokens()
    vb = plot.getViewBox()
    _lower_grid(plot)
    vb.setBorder(mkPen(t.ink, width=theme.STROKE_BOLD))     # the DataPlate frame
    view = plot.getViewWidget()
    if view is not None:
        view.setBackground(t.surface)
    style = _label_style(t)
    for name in ("left", "bottom"):
        axis = plot.getAxis(name)
        axis.setPen(mkPen(t.ink_muted, width=theme.STROKE_HAIR))
        axis.setTextPen(mkPen(t.ink_muted))
        axis.setTickPen(mkPen(t.rule, width=theme.STROKE_HAIR))
        axis.setStyle(tickFont=theme.data_font(8))
        # An automatic SI prefix would append "(x1000)" to a log axis whose
        # ticks already show the real values, and mislabel linear axes too.
        axis.enableAutoSIPrefix(False)
        if axis.labelText:
            axis.setLabel(axis.labelText, axis.labelUnits, axis.labelUnitPrefix,
                          **style)
    label = getattr(plot, "titleLabel", None)
    if label is not None and label.text:
        # Left-aligned: the label is capped at 1 px wide (see set_title), so a
        # centred title would straddle the plot's left edge and be clipped.
        label.setText(label.text, color=t.ink, justify="left")
        label.item.setFont(theme.title_font(10))
    plot.showGrid(x=True, y=True, alpha=1.0)        # the rule colour does the fading


def _lower_grid(plot: PlotItem) -> None:
    """
    Draw the grid under the data.

    pyqtgraph draws the grid as long ticks of the axes, and stacks the axes
    above the view box, so every grid line cut the curves, markers and legends.
    Below the view box they pass under them; the view box then has no
    background of its own to hide them with (the widget's shows through, or
    the one from :func:`set_plot_background`).
    """
    vb = plot.getViewBox()
    vb.setBackgroundColor(None)
    for name in ("left", "bottom", "right", "top"):
        plot.getAxis(name).setZValue(vb.zValue() - 1)


def set_plot_background(plot: PlotItem, colour) -> None:
    """A colour behind the grid and the data, inside the axes only."""
    vb = plot.getViewBox()
    ground = getattr(plot, "_hp_ground", None)
    if ground is None:
        ground = plot._hp_ground = QGraphicsRectItem(plot)
        ground.setPen(mkPen(None))
        ground.setZValue(vb.zValue() - 2)

        def follow(*_ignored) -> None:
            ground.setRect(plot.mapRectFromItem(vb, vb.rect()))

        vb.sigResized.connect(follow)
        follow()
    ground.setBrush(mkBrush(colour))


def apply_theme(plot: PlotItem, title: str = "",
                xlabel: str = "", ylabel: str = "") -> None:
    """
    Apply the Holding Point chrome, grid and labels to a PlotItem.

    The plot is registered, so :func:`theme.notifier` ``.changed`` re-themes it
    live: chrome *and* every curve, marker, line and legend already drawn
    (see :func:`retheme_plot`). Role colours are re-mapped one for one, so a
    switch needs no redraw; an explicit custom colour is left as it is.
    """
    style = _label_style(theme.tokens())
    if title:
        set_title(plot, title, color=theme.tokens().ink)
    if xlabel:
        plot.setLabel("bottom", xlabel, **style)
    if ylabel:
        plot.setLabel("left", ylabel, **style)
    _name(plot)
    _wrap_legend(plot)
    _style_chrome(plot)
    _register(plot)


# ── live re-theming ─────────────────────────────────────────────

_PLOTS: weakref.WeakSet[PlotItem] = weakref.WeakSet()
_connected = False
_last: theme.Tokens | None = None


def _listen() -> None:
    """
    Follow theme changes from import time, not from the first plot.

    ``app.py`` applies the saved theme after this module is imported but
    before any plot exists. Connecting lazily, on the first registration,
    missed that switch: ``COLORS`` kept the Day palette, and a Night start
    drew near-black curves on the asphalt surface.
    """
    global _connected, _last
    if not _connected:
        _connected = True
        _last = theme.tokens()
        theme.notifier().changed.connect(_on_theme_changed)


def _register(plot: PlotItem) -> None:
    _listen()
    _PLOTS.add(plot)


def _colour_map(old: theme.Tokens, new: theme.Tokens) -> dict[str, str]:
    """Old theme's role colours to the new theme's, keyed by lower-case hex."""
    a, b = role_colours(old), role_colours(new)
    mapping = {a[r].lower(): b[r] for r in a}
    mapping[old.signal.lower()] = new.signal       # fills use plain signal
    mapping[old.hold.lower()] = b["danger"]
    return mapping


def _on_theme_changed(new: theme.Tokens) -> None:
    global _last
    old, _last = _last or new, new
    mapping = _colour_map(old, new)
    COLORS[:] = _palette(new)
    for plot in list(_PLOTS):
        try:
            retheme_plot(plot, mapping)
        except RuntimeError:          # the C++ side died with its widget
            _PLOTS.discard(plot)


def _remap(c: QColor, mapping: dict[str, str]) -> QColor | None:
    hexv = mapping.get(c.name().lower())
    if hexv is None or hexv.lower() == c.name().lower():
        return None
    out = QColor(hexv)
    out.setAlpha(c.alpha())
    return out


def _remap_pen(pen, mapping):
    if pen is None:
        return None
    pen = mkPen(pen)
    if pen.style() == Qt.NoPen:
        return None
    c = _remap(pen.color(), mapping)
    if c is None:
        return None
    out = QPen(pen)
    out.setColor(c)
    return out


def _remap_brush(brush, mapping):
    if brush is None:
        return None
    brush = mkBrush(brush)
    if brush.style() == Qt.NoBrush:
        return None
    c = _remap(brush.color(), mapping)
    return None if c is None else QBrush(c)


def retheme_plot(plot: PlotItem, mapping: dict[str, str] | None = None) -> None:
    """
    Re-theme ``plot`` to the current tokens: chrome, then every item on it.

    ``mapping`` (old hex to new hex) is what :func:`_colour_map` builds from the
    two themes; items whose colour is not a role colour are left alone.
    Called for every registered plot on a theme change.
    """
    _style_chrome(plot)
    _restyle_legend(plot)
    hover = getattr(plot, "_hover_readout", None)
    if hover is not None:
        hover.retheme()
    if not mapping:
        return
    for item in list(plot.items):
        _remap_item(item, mapping)


def _remap_item(item, mapping) -> None:
    if isinstance(item, pg.PlotDataItem):
        for key, setter in (("pen", item.setPen),
                            ("symbolPen", item.setSymbolPen),
                            ("shadowPen", item.setShadowPen)):
            pen = _remap_pen(item.opts.get(key), mapping)
            if pen is not None:
                setter(pen)
        for key, setter in (("symbolBrush", item.setSymbolBrush),
                            ("fillBrush", item.setFillBrush)):
            brush = _remap_brush(item.opts.get(key), mapping)
            if brush is not None:
                setter(brush)
    elif isinstance(item, pg.ScatterPlotItem):
        pen = _remap_pen(item.opts.get("pen"), mapping)
        if pen is not None:
            item.setPen(pen)
        brush = _remap_brush(item.opts.get("brush"), mapping)
        if brush is not None:
            item.setBrush(brush)
    elif isinstance(item, InfiniteLine):
        pen = _remap_pen(item.pen, mapping)
        if pen is not None:
            item.setPen(pen)
        label = getattr(item, "label", None)
        if label is not None:
            _restyle_line_label(label, mapping)
    elif isinstance(item, pg.LinearRegionItem):
        brush = _remap_brush(item.brush, mapping)
        if brush is not None:
            item.setBrush(brush)
        for line in item.lines:
            pen = _remap_pen(line.pen, mapping)
            if pen is not None:
                line.setPen(pen)
    elif isinstance(item, pg.TextItem):
        c = _remap(item.color, mapping)
        if c is not None:
            item.setColor(c)
    elif isinstance(item, QAbstractGraphicsShapeItem):
        pen = _remap_pen(item.pen(), mapping)
        if pen is not None:
            item.setPen(pen)
        brush = _remap_brush(item.brush(), mapping)
        if brush is not None:
            item.setBrush(brush)


def _restyle_line_label(label, mapping) -> None:
    c = _remap(label.color, mapping)
    if c is not None:
        label.setColor(c)
    label.fill = _surface_fill()
    label.update()


def _surface_fill() -> QBrush:
    c = QColor(theme.tokens().surface)
    c.setAlpha(225)
    return mkBrush(c)


# ── legends ─────────────────────────────────────────────────────

def _style_legend(legend) -> None:
    t = theme.tokens()
    legend.setBrush(_surface_fill())
    legend.setPen(mkPen(t.rule, width=theme.STROKE_HAIR))
    legend.setLabelTextColor(t.ink)
    for _sample, label in legend.items:
        label.setText(label.text)          # setAttr alone does not re-render
        label.item.setFont(theme.data_font(8))
        label.updateMin()
    legend.updateSize()


def _restyle_legend(plot: PlotItem) -> None:
    legend = getattr(plot, "legend", None)
    if legend is not None:
        _style_legend(legend)


def _wrap_legend(plot: PlotItem) -> None:
    """
    Make ``plot.addLegend`` (and ``legend.addItem``) hand back a themed legend.

    Dozens of call sites create legends after ``apply_theme``; patching the
    plot instance here themes all of them without each one having to ask.
    """
    if getattr(plot, "_hp_legend_wrapped", False):
        return
    plot._hp_legend_wrapped = True
    add_legend = plot.addLegend

    def themed_add_legend(*args, **kwargs):
        legend = add_legend(*args, **kwargs)
        add_item = legend.addItem

        def themed_add_item(*a, **k):
            result = add_item(*a, **k)
            _style_legend(legend)
            return result

        legend.addItem = themed_add_item
        _style_legend(legend)
        return legend

    plot.addLegend = themed_add_legend


def make_plot(title: str = "", xlabel: str = "",
              ylabel: str = "", log_x: bool = False,
              x_unit: str | None = None,
              y_unit: str | None = None) -> PlotWidget:
    """
    Create a styled PlotWidget.

    For a frequency axis prefer :func:`make_freq_plot`, which also installs
    decade ticks and documents the raw-ω contract. ``x_unit`` / ``y_unit`` may
    be ``"phase"`` or ``"db"`` to get ticks at meaningful multiples.
    """
    axes = {}
    if x_unit in _UNIT_AXES:
        axes["bottom"] = _UNIT_AXES[x_unit](orientation="bottom")
    if y_unit in _UNIT_AXES:
        axes["left"] = _UNIT_AXES[y_unit](orientation="left")
    pw = PlotWidget(axisItems=axes) if axes else PlotWidget()
    _out_of_tab_order(pw)
    pw.setBackground(theme.tokens().surface)
    pi = pw.getPlotItem()
    apply_theme(pi, title, xlabel, ylabel)
    if log_x:
        pi.setLogMode(x=True, y=False)
    return pw


# ──────────────────────────────────────────────────────────────
#  Frequency axis
# ──────────────────────────────────────────────────────────────

class LogFreqAxis(pg.AxisItem):
    """
    Log frequency axis with proper decade majors and 2…9 minors.

    pyqtgraph's stock log axis drops the minor ticks as soon as the span grows
    past a couple of decades, which leaves a Bode plot with nothing between
    10⁻² and 10⁻¹ — precisely where you read a corner frequency off.
    """

    #: Above this many decades the 2…9 minors become visual noise.
    MAX_DECADES_FOR_MINORS = 6

    def logTickValues(self, minVal, maxVal, size, stdTicks):
        decades = [float(v) for v in range(int(np.floor(minVal)),
                                           int(np.ceil(maxVal)) + 1)]
        ticks = [(1.0, decades)]
        if (maxVal - minVal) <= self.MAX_DECADES_FOR_MINORS:
            minors = [
                d + np.log10(m)
                for d in decades
                for m in range(2, 10)
                if minVal <= d + np.log10(m) <= maxVal
            ]
            if minors:
                ticks.append((None, minors))
        return ticks

    def logTickStrings(self, values, scale, spacing):
        out = []
        for v in values:
            exp = int(round(v))
            if abs(v - exp) < 1e-9:                 # a decade
                out.append(f"10{_superscript(exp)}")
            else:                                   # a minor tick, unlabelled
                out.append("")
        return out


# ──────────────────────────────────────────────────────────────
#  Phase and dB axes
# ──────────────────────────────────────────────────────────────

def _ladder(base: list[float], value: float) -> float:
    """Smallest entry of ``base`` (extended upward by doubling) ≥ ``value``."""
    for step in base:
        if step >= value:
            return step
    step = base[-1]
    while step < value:
        step *= 2
    return step


def _nice(value: float) -> float:
    """Round up to 1, 2 or 5 × 10ⁿ — for spans too small for a fixed rule."""
    if value <= 0:
        return 1.0
    exp = np.floor(np.log10(value))
    for m in (1, 2, 5, 10):
        if m * 10 ** exp >= value * (1 - 1e-9):
            return float(m * 10 ** exp)
    return float(10 ** (exp + 1))


_PHASE_LADDER = [0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 45, 90, 180, 360, 720]
_DB_LADDER = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 40, 60, 100, 200]


def phase_tick_step(span: float, size: float = 600.0) -> float:
    """
    Major tick spacing for a phase axis showing ``span`` degrees.

    Multiples of 90° normally, 45° once the view is under ~270°, then 15° and
    finer as the user zooms in — and a coarser rung only when the ticks would
    crowd (``size`` is the axis length in pixels). Never 50, 100, 150.
    """
    span = abs(span)
    if span >= 270:
        step = 90.0
    elif span >= 90:
        step = 45.0
    elif span >= 45:
        step = 15.0
    else:
        step = _nice(span / 6.0)
    limit = max(4.0, size / 40.0)
    while span / step > limit:
        step = _ladder(_PHASE_LADDER, step * 1.0001 + 1e-9)
    return step


def db_tick_step(span: float, size: float = 600.0) -> float:
    """Major tick spacing for a dB axis: multiples of 20, 10 for small spans."""
    span = abs(span)
    if span >= 60:
        step = 20.0
    elif span >= 30:
        step = 10.0
    elif span >= 15:
        step = 5.0
    else:
        step = _nice(span / 6.0)
    limit = max(4.0, size / 40.0)
    while span / step > limit:
        step = _ladder(_DB_LADDER, step * 1.0001 + 1e-9)
    return step


_MINOR = {0.5: 0.1, 1: 0.5, 2: 1, 5: 1, 10: 5, 15: 5, 20: 10, 30: 10,
          45: 15, 40: 20, 60: 20, 90: 30, 100: 20, 180: 90, 360: 90}


class _StepAxis(pg.AxisItem):
    """
    An axis whose major ticks come from a rule on the visible span.

    Overriding :meth:`tickSpacing` (rather than ``tickValues``) keeps
    pyqtgraph's own de-duplication and axis scaling; the rule is re-evaluated
    every time the view range changes, so zooming re-picks the step.
    """

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.enableAutoSIPrefix(False)      # a "×10³" on a degree axis is noise
        self._major = 0.0

    def major_step(self, span: float, size: float) -> float:
        raise NotImplementedError

    def tickSpacing(self, minVal, maxVal, size):
        span = abs(maxVal - minVal)
        if span <= 0 or not np.isfinite(span):
            return super().tickSpacing(minVal, maxVal, size)
        major = self.major_step(span, max(float(size), 1.0))
        self._major = major
        minor = _MINOR.get(major, major / 2.0)
        return [(major, 0), (minor, 0)]

    def tickStrings(self, values, scale, spacing):
        if self._major and spacing < self._major * 0.999:
            return [""] * len(values)          # minors are unlabelled
        return [f"{v * scale:g}" for v in values]


class PhaseAxis(_StepAxis):
    """Phase in degrees: labelled at 0, ±90, ±180, ±270 …"""

    def major_step(self, span, size):
        return phase_tick_step(span, size)


class DbAxis(_StepAxis):
    """Magnitude in dB: labelled at multiples of 20 (10 when zoomed in)."""

    def major_step(self, span, size):
        return db_tick_step(span, size)


_UNIT_AXES = {"phase": PhaseAxis, "db": DbAxis}


def _superscript(n: int) -> str:
    digits = {"0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
              "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹", "-": "⁻"}
    return "".join(digits.get(ch, ch) for ch in str(n))


def make_freq_plot(title: str = "", ylabel: str = "",
                   xlabel: str = "ω (rad/s)",
                   y_unit: str | None = None) -> PlotWidget:
    """
    A Bode-style plot: logarithmic ω axis with decade ticks.

    Feed it through :func:`plot_freq` / :func:`freq_vline` / :func:`freq_marker`
    / :func:`freq_text`, all of which take **raw ω in rad/s**. ``y_unit`` is
    ``"phase"`` or ``"db"`` for ticks at multiples of 90° / 20 dB.
    """
    axes = {"bottom": LogFreqAxis(orientation="bottom")}
    if y_unit in _UNIT_AXES:
        axes["left"] = _UNIT_AXES[y_unit](orientation="left")
    pw = PlotWidget(axisItems=axes)
    _out_of_tab_order(pw)
    pw.setBackground(theme.tokens().surface)
    pi = pw.getPlotItem()
    apply_theme(pi, title, xlabel, ylabel)
    pi.setLogMode(x=True, y=False)
    return pw


def to_freq_coord(omega):
    """Raw ω → the view coordinate of a log frequency axis."""
    return np.log10(np.maximum(np.asarray(omega, dtype=float), 1e-300))


def plot_freq(plot: PlotItem, omega, y, **kwargs):
    """
    Plot ``y`` against **raw ω** on a log frequency axis.

    Non-finite samples are dropped rather than breaking the curve — an
    unstable system's phase can legitimately contain them.
    """
    omega = np.asarray(omega, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(omega) & np.isfinite(y) & (omega > 0)
    return plot.plot(omega[ok], y[ok], **kwargs)


def freq_vline(plot: PlotItem, omega: float, color: str | None = None,
               label: str = "", width: float = 1.5, **kwargs):
    """Vertical marker at a frequency, given in **raw ω** (default: reference blue)."""
    if omega is None or not np.isfinite(omega) or omega <= 0:
        return None
    return add_vline(plot, float(to_freq_coord(omega)),
                     color=color, label=label, width=width, **kwargs)


def freq_marker(plot: PlotItem, omega: float, y: float,
                symbol: str = "o", color: str | None = None, size: int = 10):
    """Point marker at (**raw ω**, y) (default: highlight)."""
    if not (np.isfinite(omega) and np.isfinite(y)) or omega <= 0:
        return None
    return add_marker(plot, float(to_freq_coord(omega)), float(y),
                      symbol=symbol, color=color, size=size)


def freq_text(plot: PlotItem, omega: float, y: float, text: str,
              color: str | None = None, anchor=(0, 1)):
    """Text annotation anchored at (**raw ω**, y) (default: ink)."""
    if not (np.isfinite(omega) and np.isfinite(y)) or omega <= 0:
        return None
    return add_text_annotation(plot, float(to_freq_coord(omega)), float(y),
                               text, color=color, anchor=anchor)


def freq_region(plot: PlotItem, omega_lo: float, omega_hi: float,
                color: str | None = None, alpha: int = 30):
    """Shaded frequency band between two **raw ω** limits (default: hold red)."""
    if not (np.isfinite(omega_lo) and np.isfinite(omega_hi)):
        return None
    color = color or role_colour("danger")
    brush = QColor(color)
    brush.setAlpha(alpha)
    region = pg.LinearRegionItem(
        values=[float(to_freq_coord(omega_lo)), float(to_freq_coord(omega_hi))],
        orientation="vertical", movable=False,
        brush=mkBrush(brush), pen=mkPen(color, width=0.5),
    )
    region.setZValue(-20)
    plot.addItem(region)
    return region


# ──────────────────────────────────────────────────────────────
#  Line styles
# ──────────────────────────────────────────────────────────────

#: The series palette of the current theme, as hex. A *live* list: it is
#: rewritten in place when the theme changes, so ``COLORS[i]`` read at draw
#: time is always current (modules that did ``from .plots import COLORS``
#: keep working, because the list object never changes).
COLORS: list[str] = _palette()
_listen()

#: One dash pattern per series, so a curve is told apart by more than its
#: colour (WCAG 1.4.1; decided 2026-11-29, assumptions.md): curve 1 solid,
#: every later one its own pattern. Six patterns against four colours would meet
#: again at the thirteenth curve, so each dozen starts one pattern later
#: (see :func:`curve_pen`): no pair repeats before the twenty-fifth.
STYLES = [Qt.SolidLine, Qt.DashLine, Qt.DotLine, Qt.DashDotLine,
          Qt.DashDotDotLine, Qt.CustomDashLine]

#: The sixth pattern, in units of the pen width: a long dash and a short gap.
CUSTOM_DASH = [8.0, 3.0]


def curve_pen(idx: int, width: float = 2.0) -> pg.mkPen:
    """Pen for series ``idx``: palette colour ``idx`` and dash pattern ``idx``."""
    color = COLORS[idx % len(COLORS)]
    style = STYLES[(idx + idx // 12) % len(STYLES)]
    pen = mkPen(color=color, width=width, style=style)
    if style == Qt.CustomDashLine:
        pen.setDashPattern(CUSTOM_DASH)
    return pen


# ──────────────────────────────────────────────────────────────
#  Annotation helpers
# ──────────────────────────────────────────────────────────────

def _line_label_opts(color: str, position: float = 0.92) -> dict:
    """A line's caption: its own colour as text, on a surface plate."""
    return {"position": position, "color": color, "fill": _surface_fill(),
            "movable": False}


def add_vline(plot: PlotItem, x: float, color: str | None = None,
              label: str = "", width: float = 1.5,
              label_position: float = 0.92) -> InfiniteLine:
    """Add a vertical dashed line annotation (default: reference blue).

    ``label_position`` (0 bottom, 1 top) is where its caption sits along it.
    """
    color = color or role_colour("reference")
    # Pass label through constructor — pyqtgraph 0.14 has no setLabel method.
    line = InfiniteLine(pos=x, angle=90, movable=False,
                        pen=mkPen(color=color, width=width, style=Qt.DashLine),
                        label=label or None,
                        labelOpts=(_line_label_opts(color, label_position)
                                   if label else None))
    _style_line_label(line)
    plot.addItem(line)
    return line


def add_hline(plot: PlotItem, y: float, color: str | None = None,
              label: str = "", width: float = 1.5) -> InfiniteLine:
    """Add a horizontal dashed line annotation (default: reference blue)."""
    color = color or role_colour("reference")
    line = InfiniteLine(pos=y, angle=0, movable=False,
                        pen=mkPen(color=color, width=width, style=Qt.DashLine),
                        label=label or None,
                        labelOpts=_line_label_opts(color) if label else None)
    _style_line_label(line)
    plot.addItem(line)
    return line


def _style_line_label(line: InfiniteLine) -> None:
    label = getattr(line, "label", None)
    if label is not None:
        label.setFont(theme.data_font(8))


def add_marker(plot: PlotItem, x: float, y: float,
               symbol: str = "o", color: str | None = None,
               size: int = 10) -> pg.ScatterPlotItem:
    """Place a single marker at (x, y) (default: highlight)."""
    color = color or role_colour("highlight")
    scatter = pg.ScatterPlotItem(
        x=[x], y=[y],
        symbol=symbol, size=size,
        pen=mkPen(color, width=1.5),
        brush=mkBrush(color),
    )
    plot.addItem(scatter)
    return scatter


def add_band(plot: PlotItem, y_center: float, half_width: float,
             color: str | None = None, alpha: int = 40) -> pg.LinearRegionItem:
    """Add a horizontal shaded band (default: the lamp green of "settled")."""
    color = color or role_colour("ok")
    brush_color = QColor(color)
    brush_color.setAlpha(alpha)
    region = pg.LinearRegionItem(
        values=[y_center - half_width, y_center + half_width],
        orientation="horizontal", movable=False,
        brush=mkBrush(brush_color),
        pen=mkPen(color, width=0.5),
    )
    plot.addItem(region)
    return region


class _InsideText(pg.TextItem):
    """
    A text item that stays inside its plot from top to bottom.

    A peak is the highest thing drawn, so its label, which sits above it, was
    cut by the top of the plot. It slides down just as far as it has to.
    """

    def updateTextPos(self) -> None:              # noqa: N802 (pyqtgraph API)
        super().updateTextPos()
        view = self.getViewBox()
        if view is None or self.scene() is None:
            return
        frame = view.sceneBoundingRect()
        drawn = self.textItem.sceneBoundingRect()
        anchor = self.mapToScene(QPointF(0, 0))
        if drawn.height() >= frame.height() or not (
                frame.top() - 1 <= anchor.y() <= frame.bottom() + 1):
            return                   # no room, or its point is out of view
        shift = (max(frame.top() + 2 - drawn.top(), 0.0)
                 or min(frame.bottom() - 2 - drawn.bottom(), 0.0))
        if shift:
            here = self.mapFromScene(anchor)
            there = self.mapFromScene(anchor + QPointF(0, shift))
            self.textItem.setPos(self.textItem.pos() + there - here)


def add_text_annotation(plot: PlotItem, x: float, y: float,
                         text: str, color: str | None = None,
                         anchor=(0, 1)) -> pg.TextItem:
    """Add a floating text annotation (default: ink, in the data font)."""
    item = _InsideText(text=text, color=color or role_colour("data"), anchor=anchor)
    item.setFont(theme.data_font(8.5))
    item.setPos(x, y)
    plot.addItem(item)
    return item


def leave_headroom(plot: PlotItem, x: float, top: float, bottom: float) -> None:
    """
    Make the automatic range leave room above a peak for its label.

    ``x`` is a plot coordinate (``to_freq_coord`` for a frequency); ``top``
    and ``bottom`` are the values the curves span.
    """
    if not (np.isfinite(x) and np.isfinite(top) and np.isfinite(bottom)):
        return
    room = QGraphicsRectItem(x, top, 0.0, 0.16 * max(top - bottom, 0.0))
    room.setPen(QPen(Qt.NoPen))
    plot.addItem(room)


def widen_degenerate_range(x_lo: float, x_hi: float, y_lo: float, y_hi: float):
    """
    Keep a view range from collapsing onto a line.

    A root locus whose branches all lie on Re = -1 has an x span of round-off
    (1e-15), and the axis then prints ticks like ``-1.0000000000000002``. When
    one span is under 1e-6 of the other (or under 1e-9 absolute) it is widened to
    the other axis's span, centred. Returns ``((x_lo, x_hi), (y_lo, y_hi))``.
    """
    sx, sy = x_hi - x_lo, y_hi - y_lo

    def widen(lo: float, hi: float, span: float, other: float):
        if span >= 1e-9 and span >= 1e-6 * other:
            return lo, hi
        target = other if other >= 1e-9 else 1.0
        mid = 0.5 * (lo + hi)
        return mid - 0.5 * target, mid + 0.5 * target

    return widen(x_lo, x_hi, sx, sy), widen(y_lo, y_hi, sy, sx)


def emptiest_corner(xs, ys) -> tuple[bool, bool]:
    """
    ``(right, top)`` of the corner of the data box holding the fewest points.

    The box is split at its middle into four quadrants; ties go to top right,
    then top left, bottom right, bottom left.
    """
    x = np.asarray(xs, dtype=float)
    y = np.asarray(ys, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if not len(x):
        return True, True
    xm, ym = 0.5 * (x.min() + x.max()), 0.5 * (y.min() + y.max())
    best, best_n = (True, True), None
    for right, top in ((True, True), (False, True), (True, False), (False, False)):
        n = int(np.count_nonzero(((x >= xm) == right) & ((y >= ym) == top)))
        if best_n is None or n < best_n:
            best, best_n = (right, top), n
    return best


def place_legend(legend, right: bool, top: bool, gap: int = 10) -> None:
    """Anchor ``legend`` to the given corner of its view box."""
    corner = (1 if right else 0, 0 if top else 1)
    offset = (-gap if right else gap, gap if top else -gap)
    legend.anchor(itemPos=corner, parentPos=corner, offset=offset)


def _free(placed, x: float, y: float, w: float, h: float) -> bool:
    """Whether the box at (x, y), w by h, clears every box in ``placed``."""
    return not any(x < px2 and px1 < x + w and y < py2 and py1 < y + h
                   for px1, py1, px2, py2 in placed)


def separate_labels(plot: PlotItem, labels: list):
    """
    Stop text ``labels`` (bottom-left anchored) from overlapping, across
    every label in ``labels`` (give it all the plot's, not one curve's).

    Sorted by x, each label takes the first of the offsets 0, +h, -h, +2h,
    -2h, ... (h: its height) that clears every label already placed and stays
    inside the view; if none stays inside, the first that clears. Text size is
    in pixels and positions in data units, so the layout is redone whenever the
    view is resized or re-ranged (not only on resize: the range is fitted after
    the plot is first shown). Returns that relayout function.
    """
    base = sorted(((lab, lab.pos().x(), lab.pos().y()) for lab in labels),
                  key=lambda t: t[1])
    vb = plot.getViewBox()
    busy = [False]
    last: list = [None]

    def relayout(*_ignored) -> None:
        if busy[0] or len(base) < 2:
            return
        px, py = vb.viewPixelSize()
        if not (px > 0 and py > 0):
            return
        (x_lo, x_hi), (y_lo, y_hi) = vb.viewRange()
        key = (round(px, 9), round(py, 9), round(x_lo, 6), round(x_hi, 6),
               round(y_lo, 6), round(y_hi, 6))
        if key == last[0]:
            return
        last[0] = key
        busy[0] = True
        try:
            placed: list[tuple[float, float, float, float]] = []
            for item, x0, y0 in base:
                rect = item.boundingRect()
                w, h = rect.width() * px, rect.height() * py
                # Keep the label inside the view horizontally too: a marker
                # near the right edge gets its text pulled left.
                x = max(x_lo, min(x0, x_hi - w))

                steps = [0]
                for k in range(1, len(base) + 1):
                    steps += [k, -k]
                candidates = [y0 + k * h for k in steps]
                inside = [y for y in candidates
                          if y_lo <= y and y + h <= y_hi]
                y = next((c for c in inside if _free(placed, x, c, w, h)),
                         next((c for c in candidates
                               if _free(placed, x, c, w, h)), y0))
                placed.append((x, y, x + w, y + h))
                cur = item.pos()
                if (abs(cur.y() - y) > 1e-12 * max(1.0, abs(y))
                        or abs(cur.x() - x) > 1e-12 * max(1.0, abs(x))):
                    item.setPos(x, y)
        finally:
            busy[0] = False

    vb.sigResized.connect(relayout)
    vb.sigRangeChanged.connect(relayout)
    relayout()
    return relayout


# ──────────────────────────────────────────────────────────────
#  Bode asymptotes
# ──────────────────────────────────────────────────────────────

def draw_asymptotes(plot: PlotItem, segments, colour: str, *,
                    hover: HoverReadout | None = None,
                    corners=()) -> None:
    """
    Draw classical asymptote ``segments`` (raw ω) on a log-frequency plot.

    Dashed, semi-transparent and *under* the exact curve, with a small square
    at each join between segments. With a ``hover`` readout, every segment is
    registered so the cursor reports its slope and end points, and each of
    ``corners`` (:class:`~evans.core.asymptotes.AsymptoteBreak`) gets a
    corner-frequency label.
    """
    if not segments:
        return
    faint = QColor(colour)
    faint.setAlpha(150)
    pen = mkPen(faint, width=1.3, style=Qt.DashLine)
    xs, ys = [], []
    for seg in segments:
        xs += [seg.omega_start, seg.omega_end]
        ys += [seg.value_start, seg.value_end]
    item = plot_freq(plot, xs, ys, pen=pen)
    item.setZValue(-5)
    for seg in segments[1:]:
        freq_marker(plot, seg.omega_start, seg.value_start,
                    symbol="s", color=colour, size=6)
    if hover is None:
        return
    for seg in segments:
        hover.model.add_segment(seg.omega_start, seg.value_start,
                                seg.omega_end, seg.value_end,
                                seg.describe(), colour)
    for corner in corners:
        hover.model.add_mark(
            corner.omega, corner.mag_dB,
            (f"corner ω = {corner.omega:.4g} rad/s ({corner.description}): "
             f"{corner.slope_change:+.0f} dB/dec").replace("-", "−"),
            colour=colour)


# ──────────────────────────────────────────────────────────────
#  Pole-zero map helper
# ──────────────────────────────────────────────────────────────

def draw_pz_map(plot: PlotItem,
                poles: list[complex], zeros: list[complex],
                pole_color: str | None = None,
                zero_color: str | None = None,
                label_prefix: str = "") -> None:
    """Draw poles (hold-red ×) and zeros (ink ○) on a complex-plane plot."""
    pole_color = pole_color or role_colour("danger")
    zero_color = zero_color or role_colour("data")
    # Imaginary axis
    add_vline(plot, 0.0, color=role_colour("muted"), width=0.8)
    add_hline(plot, 0.0, color=role_colour("muted"), width=0.8)

    if poles:
        pr = [p.real for p in poles]
        pi = [p.imag for p in poles]
        scatter_p = pg.ScatterPlotItem(
            x=pr, y=pi, symbol="x", size=14,
            pen=mkPen(pole_color, width=2.5),
            brush=mkBrush(None),
        )
        plot.addItem(scatter_p)

    if zeros:
        zr = [z.real for z in zeros]
        zi = [z.imag for z in zeros]
        scatter_z = pg.ScatterPlotItem(
            x=zr, y=zi, symbol="o", size=12,
            pen=mkPen(zero_color, width=2.0),
            brush=mkBrush(None),
        )
        plot.addItem(scatter_z)


# ──────────────────────────────────────────────────────────────
#  Hover readout
# ──────────────────────────────────────────────────────────────

def _num(v: float, digits: int = 4) -> str:
    """Compact number with a typographic minus, no trailing noise."""
    if abs(v) < 10 ** (-digits - 1):
        v = 0.0
    return num(v, f".{digits}g").replace("-", "−")


def _cplx(re: float, im: float) -> str:
    """``−0.5 ± j1.3`` for a conjugate pair, ``−2`` for a real point."""
    if abs(im) < 1e-9 * max(1.0, abs(re)):
        return _num(re)
    return f"{_num(re)} ± j{_num(abs(im))}"


def format_curve_point(quantity: str, x: float, y: float,
                       param: float | None = None) -> str:
    """
    The readout text for one data point, worded for what the curve *is*.

    ``x``/``y`` are raw data values (ω in rad/s on Bode, never log₁₀).
    """
    if quantity == "bode_mag":
        return f"ω = {_num(x)} rad/s, |L| = {num(y, '.2f')} dB".replace("-", "−")
    if quantity == "bode_phase":
        return f"ω = {_num(x)} rad/s, phase = {num(y, '.1f')}°".replace("-", "−")
    if quantity == "time":
        return f"t = {_num(x)} s, y = {_num(y)}"
    if quantity == "nyquist":
        head = f"ω = {_num(param)} rad/s, " if param is not None else ""
        return f"{head}Re = {_num(x)}, Im = {_num(y)}"
    if quantity == "nichols":
        head = f"ω = {_num(param)} rad/s, " if param is not None else ""
        return f"{head}phase = {x:.1f}°, |L| = {num(y, '.2f')} dB".replace("-", "−")
    if quantity == "rlocus":
        head = f"K = {_num(param)}, " if param is not None else ""
        return f"{head}s = {_cplx(x, y)}"
    if quantity == "pole":
        return f"pole at {_cplx(x, y)}"
    if quantity == "zero":
        return f"zero at {_cplx(x, y)}"
    return f"x = {_num(x)}, y = {_num(y)}"


@dataclass
class HoverHit:
    """What the cursor is over: the text, and where to put the marker."""

    text: str
    x: float               # marker position, in *view* coordinates
    y: float
    kind: str              # "mark" | "curve" | "segment" | "line"
    colour: str | None = None


@dataclass
class _HoverCurve:
    vx: np.ndarray          # view coordinates (log10 ω on a log axis)
    vy: np.ndarray
    x: np.ndarray           # raw data
    y: np.ndarray
    param: np.ndarray | None
    quantity: str
    name: str
    colour: str | None
    connected: bool


@dataclass
class _HoverMark:
    vx: float
    vy: float
    text: str
    kind: str
    colour: str | None


@dataclass
class _HoverSegment:
    vx: np.ndarray          # the two end points, view coordinates
    vy: np.ndarray
    text: str
    colour: str | None


def _nearest_on_polyline(px: float, py: float, cx: np.ndarray,
                         cy: np.ndarray, connected: bool):
    """
    ``(distance, index, (qx, qy))`` of the point of a pixel-space polyline
    closest to ``(px, py)``. ``index`` is the nearer *sample* of the segment
    the closest point lies on — hover snaps to real data, not to interpolation.
    Segments with a non-finite end are skipped (a NaN gap breaks a curve).
    """
    n = len(cx)
    if n == 0:
        return np.inf, -1, (np.nan, np.nan)
    if n == 1 or not connected:
        with np.errstate(invalid="ignore"):
            d = np.hypot(cx - px, cy - py)
        d = np.where(np.isfinite(d), d, np.inf)
        i = int(np.argmin(d))
        return float(d[i]), i, (float(cx[i]), float(cy[i]))
    ax, ay, bx, by = cx[:-1], cy[:-1], cx[1:], cy[1:]
    dx, dy = bx - ax, by - ay
    len2 = dx * dx + dy * dy
    with np.errstate(invalid="ignore", divide="ignore"):
        t = np.where(len2 > 0, ((px - ax) * dx + (py - ay) * dy) / len2, 0.0)
        t = np.clip(t, 0.0, 1.0)
        qx, qy = ax + t * dx, ay + t * dy
        d = np.hypot(px - qx, py - qy)
    d = np.where(np.isfinite(d), d, np.inf)
    i = int(np.argmin(d))
    idx = i + (1 if t[i] >= 0.5 else 0)
    return float(d[i]), idx, (float(qx[i]), float(qy[i]))


class HoverModel:
    """
    Everything a hover can land on, and the pixel-distance search over it.

    Qt-free on purpose: ``hit`` takes the cursor in view coordinates and the
    axis scales in pixels per view unit, so a test can stand in for the mouse.
    Everything added is **raw data** — ω in rad/s on a log-x plot — and is
    converted here, once, so the per-move work is a few vectorised numpy ops.
    """

    def __init__(self, log_x: bool = False) -> None:
        self.log_x = log_x
        #: What writes a position along an axis of dates or durations.
        self.words: dict = {}
        self.curves: list[_HoverCurve] = []
        self.marks: list[_HoverMark] = []
        self.segments: list[_HoverSegment] = []

    def clear(self) -> None:
        self.curves.clear()
        self.marks.clear()
        self.segments.clear()

    def _view_x(self, x):
        x = np.asarray(x, dtype=float)
        if not self.log_x:
            return x
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(x > 0, np.log10(np.where(x > 0, x, 1.0)), np.nan)

    def add_curve(self, x, y, *, quantity: str = "xy", name: str = "",
                  param=None, colour: str | None = None,
                  connected: bool | None = None) -> None:
        x = np.atleast_1d(np.asarray(x, dtype=float))
        y = np.atleast_1d(np.asarray(y, dtype=float))
        if connected is None:
            connected = quantity not in ("pole", "zero")
        self.curves.append(_HoverCurve(
            self._view_x(x), y.copy(), x, y,
            None if param is None else np.atleast_1d(
                np.asarray(param, dtype=float)),
            quantity, name, colour, connected))

    def add_mark(self, x: float, y: float, text: str, *,
                 kind: str = "point", colour: str | None = None) -> None:
        vx = float(self._view_x(x))
        self.marks.append(_HoverMark(vx, float(y), text, kind, colour))

    def add_segment(self, x0: float, y0: float, x1: float, y1: float,
                    text: str, colour: str | None = None) -> None:
        vx = self._view_x([x0, x1])
        self.segments.append(_HoverSegment(vx, np.array([y0, y1], float),
                                           text, colour))

    # ── the lookup ──────────────────────────────────────────────

    def hit(self, vx: float, vy: float, sx: float, sy: float, *,
            mark_px: float = 12.0, curve_px: float = 14.0,
            segment_px: float = 5.0, line_px: float = 6.0) -> HoverHit | None:
        """
        What is under the cursor ``(vx, vy)`` (view coordinates), given
        ``sx``/``sy`` pixels per view unit, or ``None``.

        Priority: a point marker (its full label), then the nearest curve
        point, with any asymptote segment the cursor is also on appended as a
        second line, then a bare reference line such as ``y∞``. Distances are
        in *pixels*, so "nearest" is what the eye sees on a log axis.
        """
        best_mark, best_d = None, mark_px
        for m in self.marks:
            if m.kind != "point" or not np.isfinite(m.vx):
                continue
            d = np.hypot((m.vx - vx) * sx, (m.vy - vy) * sy)
            if d <= best_d:
                best_mark, best_d = m, d
        if best_mark is not None:
            return HoverHit(best_mark.text, best_mark.vx, best_mark.vy,
                            "mark", best_mark.colour)

        names = {c.name for c in self.curves if c.name}
        show_names = len(names) > 1
        hit: HoverHit | None = None
        best_d = curve_px
        for c in self.curves:
            d, i, _q = _nearest_on_polyline(vx * sx, vy * sy, c.vx * sx,
                                            c.vy * sy, c.connected)
            if i >= 0 and d <= best_d:
                p = None if c.param is None or i >= len(c.param) else c.param[i]
                text = format_curve_point(c.quantity, c.x[i], c.y[i], p)
                if self.words:
                    text = ", ".join(
                        f"{a} = {self.words.get(a, _num)(v)}"
                        for a, v in (("x", c.x[i]), ("y", c.y[i])))
                if show_names and c.name:
                    text = f"{c.name}\n{text}"
                hit = HoverHit(text, float(c.vx[i]), float(c.vy[i]),
                               "curve", c.colour)
                best_d = d

        lines: list[str] = []
        seg_pos = None
        for sgm in self.segments:
            d, _i, q = _nearest_on_polyline(vx * sx, vy * sy, sgm.vx * sx,
                                            sgm.vy * sy, True)
            if d <= segment_px:
                lines.append(sgm.text)
                if seg_pos is None:
                    seg_pos = (q[0] / sx, q[1] / sy, sgm.colour)
        if lines:
            if hit is None:
                return HoverHit("\n".join(lines), seg_pos[0], seg_pos[1],
                                "segment", seg_pos[2])
            hit.text += "\n" + "\n".join(lines)
        if hit is not None:
            return hit

        for m in self.marks:
            if m.kind == "point":
                continue
            if m.kind == "hline":
                d = abs(m.vy - vy) * sy
                pos = (vx, m.vy)
            else:
                d = abs(m.vx - vx) * sx
                pos = (m.vx, vy)
            if d <= line_px:
                return HoverHit(m.text, pos[0], pos[1], "line", m.colour)
        return None


class _LeaveFilter(QObject):
    """Hides the readout when the cursor leaves the plot's widget."""

    def __init__(self, readout: HoverReadout) -> None:
        super().__init__(readout)
        self._readout = readout

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Leave:
            self._readout.hide()
        return False


class HoverReadout(QObject):
    """A marker and a text label that follow the cursor over a ``PlotItem``."""

    def __init__(self, plot_item: PlotItem, log_x: bool = False) -> None:
        super().__init__()
        self.plot = plot_item
        self.model = HoverModel(log_x)
        t = theme.tokens()
        self._fg = t.ink
        self._marker = pg.ScatterPlotItem(size=10, symbol="o",
                                          brush=mkBrush(None))
        self._label = pg.TextItem(color=self._fg, anchor=(0, 1),
                                  fill=_surface_fill(),
                                  border=mkPen(t.ink_muted, width=1))
        self._label.setFont(theme.data_font(8.5))
        for item in (self._marker, self._label):
            item.setZValue(1000)
        self.attach()
        self.hide()

        scene = plot_item.scene()
        if scene is not None:
            scene.sigMouseMoved.connect(self._on_moved)
        view = plot_item.getViewWidget()
        if view is not None:
            self._filter = _LeaveFilter(self)
            view.viewport().installEventFilter(self._filter)

    def retheme(self) -> None:
        """Pick up the current tokens (the readout paints its own colours)."""
        t = theme.tokens()
        self._fg = t.ink
        self._label.fill = _surface_fill()
        self._label.border = mkPen(t.ink_muted, width=1)
        self._label.setColor(t.ink)

    def attach(self) -> None:
        """(Re-)add the marker and label — ``PlotItem.clear()`` removes them."""
        for item in (self._marker, self._label):
            if item not in self.plot.items:
                self.plot.addItem(item, ignoreBounds=True)

    def reset(self, log_x: bool = False) -> None:
        """Forget everything registered and start over on a cleared plot."""
        self.model.clear()
        self.model.log_x = log_x
        self.attach()
        self.hide()

    def hide(self) -> None:
        self._marker.setVisible(False)
        self._label.setVisible(False)

    def show_hit(self, hit: HoverHit | None) -> None:
        if hit is None:
            self.hide()
            return
        hit_colour = hit.colour or role_colour("highlight")
        self._marker.setData([hit.x], [hit.y], pen=mkPen(hit_colour, width=2))
        self._marker.setVisible(True)
        vb = self.plot.getViewBox()
        (x0, x1), (y0, y1) = vb.viewRange()
        self._label.setAnchor((1 if hit.x > (x0 + x1) / 2 else 0,
                               0 if hit.y > (y0 + y1) / 2 else 1))
        self._label.setText(hit.text, color=self._fg)
        self._label.setPos(hit.x, hit.y)
        self._label.setVisible(True)

    def update_at_view(self, vx: float, vy: float) -> HoverHit | None:
        """Look up and show the readout for a cursor at view coordinates."""
        vb = self.plot.getViewBox()
        dx, dy = vb.viewPixelSize()
        if dx <= 0 or dy <= 0:
            self.hide()
            return None
        hit = self.model.hit(vx, vy, 1.0 / dx, 1.0 / dy)
        self.show_hit(hit)
        return hit

    def _on_moved(self, pos) -> None:
        vb = self.plot.getViewBox()
        if not vb.sceneBoundingRect().contains(pos):
            self.hide()
            return
        point = vb.mapSceneToView(pos)
        self.update_at_view(point.x(), point.y())


def install_hover_readout(plot_item: PlotItem,
                          log_x: bool = False) -> HoverReadout:
    """
    Give ``plot_item`` a hover readout and return it for registering data.

    Idempotent: calling it again on the same plot (after ``plot_item.clear()``
    and a redraw, say) empties the model and re-attaches the marker rather
    than stacking another readout on top. Register what was drawn with
    ``readout.model.add_curve / add_mark / add_segment`` — **raw** data.
    """
    existing = getattr(plot_item, "_hover_readout", None)
    if existing is not None:
        existing.reset(log_x)
        return existing
    readout = HoverReadout(plot_item, log_x)
    plot_item._hover_readout = readout
    return readout
