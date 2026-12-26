"""
Where a plot command's output goes.

``step(G)`` in a console has to draw somewhere. Rather than let the API import
Qt — which would make the whole namespace untestable headless and drag a GUI
into every script — a plot command builds a :class:`FigureSpec` describing
what to draw and hands it to the installed **sink**.

The UI installs a sink that opens a docked figure window. The default sink
just remembers the last few specs, so the API can be tested, scripted and run
headless with no display at all.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class Trace:
    """
    One curve on a figure — or one surface, image, patch or field of arrows.

    ``style`` names what it is. The 2-D styles are ``line``, ``dashed``,
    ``scatter``, ``stem``, ``bar``, ``errorbar``, ``area``, ``fill`` (a
    polygon), ``image``, ``contour``, ``contourf`` and ``quiver``; the 3-D
    ones, which have a ``z``, are ``line3``, ``scatter3``, ``surface``,
    ``mesh`` and ``quiver3``. A surface, image or contour keeps its grid
    as given: ``x`` and ``y`` the axes' vectors or matrices, ``z`` the
    matrix.

    ``props`` holds what the script asked for beyond the data, in renderer-
    neutral terms: ``color`` and ``edgecolor`` (hex), ``marker`` (MATLAB's
    letter), ``linewidth``, ``markersize``, ``alpha``, ``side`` (``"right"``
    for ``yyaxis right``), and each style's own (``yneg``/``ypos`` for error
    bars, ``u``/``v`` for arrows, ``levels`` for contours, …).
    """
    x:     np.ndarray
    y:     np.ndarray
    label: str = ""
    style: str = "line"
    z:     np.ndarray | None = None
    props: dict[str, Any] = field(default_factory=dict)


@dataclass
class FigureSpec:
    """
    A plot request, described rather than drawn.

    ``kind`` tells the sink which axes to build — ``"time"``, ``"bode"``,
    ``"nyquist"``, ``"pzmap"``, ``"rlocus"``, ``"xy"``, ``"pie"`` or
    ``"subplot"`` (a grid of other specs) — so the renderer can apply the
    right scales and annotations without the API knowing anything about
    widgets. An ``"xy"`` figure with a 3-D trace is drawn on 3-D axes.

    Axes-wide settings live in ``extra``: ``xlim``/``ylim``/``zlim``,
    ``logx``/``logy``, ``grid``, ``zlabel``, ``texts`` (``text`` calls),
    ``xlines``/``ylines``, ``colormap`` (an n×3 array), ``colorbar``,
    ``clim``, ``view`` (azimuth, elevation), ``colororder``, ``aspect``
    (``"equal"``), ``xdir``/``ydir`` (``"reverse"``), ``axis_off``,
    ``background`` (hex), ``fontsize``, ``xtick``/``xticklabels``/
    ``xtickangle`` (and y, z), ``label_style`` (the look of the ``title``,
    ``xlabel``, …), ``legend_title``, ``right`` (the
    ``yyaxis right`` labels and limits) and ``annotations`` (``annotation``
    shapes in figure-normalised units).
    """
    kind:    str
    title:   str = ""
    xlabel:  str = ""
    ylabel:  str = ""
    traces:  list[Trace] = field(default_factory=list)
    extra:   dict[str, Any] = field(default_factory=dict)
    #: The figure's number, as ``figure(n)``, ``gcf`` and ``close(n)`` name
    #: it. Given when the figure is first drawn; 0 until then.
    number:  int = 0

    def add(self, x, y, label: str = "", style: str = "line", z=None,
            **props) -> FigureSpec:
        self.traces.append(Trace(
            np.asarray(x, dtype=float), np.asarray(y, dtype=float), label,
            style, None if z is None else np.asarray(z, dtype=float),
            dict(props)))
        return self

    def shown(self) -> list[Trace]:
        """
        The traces to draw: not those a script hid, nor a curve whose
        ``XData`` and ``YData`` were left with different lengths.
        """
        return [t for t in self.traces if not t.props.get("hidden") and (
            t.style not in _CURVES or t.x.size == t.y.size)]

    @property
    def is_3d(self) -> bool:
        """Whether this figure needs 3-D axes."""
        return any(t.style in STYLES_3D for t in self.traces)


_CURVES = frozenset({"line", "dashed", "scatter", "stem", "bar", "area"})

#: The trace styles drawn on 3-D axes.
STYLES_3D = frozenset({"line3", "scatter3", "surface", "mesh", "quiver3",
                       "fill3", "contour3"})


class _RecordingSink:
    """Default sink: remember what was asked for, draw nothing."""

    def __init__(self, limit: int = 32) -> None:
        self.figures: list[FigureSpec] = []
        self._limit = limit

    def __call__(self, spec: FigureSpec) -> FigureSpec:
        self.figures.append(spec)
        del self.figures[:-self._limit]
        return spec

    @property
    def last(self) -> FigureSpec | None:
        return self.figures[-1] if self.figures else None

    def clear(self) -> None:
        self.figures.clear()


_sink: Callable[[FigureSpec], Any] = _RecordingSink()

_refusal = threading.local()


@contextmanager
def no_windows(where: str) -> Iterator[None]:
    """
    Refuse plot commands and dialogs on this thread meanwhile. The code of a
    block runs on the solver's thread, where no window may be made, and once
    or more per step.
    """
    previous = getattr(_refusal, "where", "")
    _refusal.where = where
    try:
        yield
    finally:
        _refusal.where = previous


def check_windows() -> None:
    """Raise inside :func:`no_windows`; anything opening a window asks."""
    where = getattr(_refusal, "where", "")
    if where:
        raise RuntimeError(
            f"plot commands and dialogs do not work in {where}, whose code "
            "runs at every step; log the signal with a Scope or a "
            "ToWorkspace block and plot it after the run")


def set_figure_sink(sink: Callable[[FigureSpec], Any]) -> Callable:
    """Install the renderer. Returns the previous one, so it can be restored."""
    global _sink
    previous, _sink = _sink, sink
    return previous


def release_figure_sink(sink: Callable[[FigureSpec], Any]) -> None:
    """
    Put the recording sink back if ``sink`` is still the one installed.

    A console calls this as it is destroyed, so that plot commands run
    after it is gone record their figures instead of drawing into a
    deleted figure area.
    """
    global _sink
    if _sink is sink:
        _sink = _RecordingSink()


def figure_sink() -> Callable[[FigureSpec], Any]:
    """The sink currently installed."""
    return _sink


def emit(spec: FigureSpec) -> FigureSpec:
    """Send a figure to the installed sink."""
    check_windows()
    _sink(spec)
    return spec


def recording_sink() -> _RecordingSink:
    """A fresh recording sink, for tests and headless scripts."""
    return _RecordingSink()
