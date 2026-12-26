"""
A plot pane as a figure for a report.

The pane draws :class:`~evans.core.viewer.ViewerData` with pyqtgraph, in the
theme of the window. A report wants the same curves on a white page, so this
turns the data into the Console's :class:`~evans.console.figures.FigureSpec`,
which :mod:`evans.console.figure_mpl` draws and writes.
"""

from __future__ import annotations

import numpy as np

from ...console.figures import FigureSpec
from ...core.viewer import ResponseKind, ViewerData
from .. import theme

_TITLES = {
    ResponseKind.STEP: "Step response",
    ResponseKind.IMPULSE: "Impulse response",
    ResponseKind.RAMP: "Ramp response",
    ResponseKind.BODE: "Bode diagram",
}
_LINES = ("-", "--", ":", "-.")


def _colours() -> list[str]:
    """The Day series colours: what the page is printed with, always."""
    from ..plots import _palette
    return _palette(theme.DAY)


def figure_title(kind: ResponseKind) -> str:
    return _TITLES.get(kind, kind.value)


def _mark_text(mark, colour: str) -> dict:
    return {"x": mark.x, "y": mark.y, "string": f" {mark.caption}",
            "valign": "bottom", "fontsize": 8, "clip": True, "color": colour}


def figure_spec(data: ViewerData) -> FigureSpec:
    """``data`` as a figure: the same curves, marks and reference lines."""
    if data.kind is ResponseKind.BODE:
        return _bode(data)
    cycle = _colours()
    kind = {ResponseKind.STEP: "time", ResponseKind.IMPULSE: "time",
            ResponseKind.RAMP: "time",
            ResponseKind.NYQUIST: "nyquist"}.get(data.kind, "xy")
    spec = FigureSpec(kind, figure_title(data.kind), data.xlabel, data.ylabel)
    plane = data.kind in (ResponseKind.PZMAP, ResponseKind.RLOCUS)
    for curve in data.curves:
        reference = curve.colour < 0
        colour = (theme.DAY.ink_muted if reference
                  else cycle[curve.colour % len(cycle)])
        if curve.style in ("poles", "zeros"):
            spec.add(curve.x, curve.y, curve.name, "scatter", color=colour,
                     marker="x" if curve.style == "poles" else "o",
                     markersize=8, linewidth=1.6)
        elif curve.style.startswith("closed"):
            if curve.style == "closed-unstable":
                colour = theme.DAY.hold
            spec.add(curve.x, curve.y, curve.name, "scatter", color=colour,
                     marker="s", markersize=7, linewidth=1.6)
        else:
            dashed = reference or curve.style == "dashed"
            spec.add(curve.x, curve.y, curve.name, color=colour,
                     linestyle="--" if dashed
                     else _LINES[curve.colour % len(_LINES)])
    texts, ylines = [], []
    for mark in data.marks:
        colour = cycle[mark.colour % len(cycle)]
        if mark.kind == "hline":
            ylines.append({"value": mark.y, "label": mark.caption,
                           "linestyle": "--", "color": colour})
            continue
        spec.add([mark.x], [mark.y], "", "scatter", color=colour, marker="o",
                 markersize=5, filled=True, markerface=colour)
        texts.append(_mark_text(mark, colour))
    muted = {"linestyle": "--", "linewidth": 0.6, "color": theme.DAY.ink_muted}
    if plane:
        spec.extra["xlines"] = [{"value": 0.0, **muted}]
        ylines.append({"value": 0.0, **muted})
    if data.kind is ResponseKind.NICHOLS:
        spec.extra["xlines"] = [{"value": -180.0, **muted}]
        ylines.append({"value": 0.0, **muted})
    # "best": a legend must not sit on a pole.
    spec.extra.update(texts=texts, ylines=ylines, legend_location="best")
    if not any(t.label for t in spec.traces):
        spec.extra["legend"] = "off"
    return spec


def _bode(data: ViewerData) -> FigureSpec:
    cycle = _colours()
    spec = FigureSpec("bode", figure_title(data.kind), "ω (rad/s)", "|G| (dB)")
    colours = []
    for curve in data.curves_on("main"):
        colours.append(cycle[curve.colour % len(cycle)])
        spec.add(curve.x, curve.y, curve.name,
                 linestyle=_LINES[curve.colour % len(_LINES)])
    spec.extra["phase"] = [(c.x, c.y, c.name) for c in data.curves_on("phase")]
    spec.extra["colororder"] = colours or cycle
    spec.extra["marks"] = [
        {"panel": panel, **_mark_text(m, cycle[m.colour % len(cycle)])}
        for panel in ("main", "phase") for m in data.marks_on(panel)]
    sketches = []
    for aset in data.asymptotes:
        for panel, segments in (("main", aset.asymptotes.magnitude),
                                ("phase", aset.asymptotes.phase)):
            if segments:
                sketches.append({
                    "panel": panel, "color": cycle[aset.colour % len(cycle)],
                    "x": np.array([w for s in segments
                                   for w in (s.omega_start, s.omega_end)]),
                    "y": np.array([v for s in segments
                                   for v in (s.value_start, s.value_end)])})
    spec.extra["asymptotes"] = sketches
    spec.extra["levels"] = True
    return spec
