"""
Graphics handles.
=================
What ``h = plot(...)``, ``gca``, ``title(...)`` and ``figure`` return, and
the functions on them: ``set``, ``get``, ``delete``, ``findobj``,
``isgraphics``, ``gobjects``, ``linkaxes``.

A handle holds no drawing. It names a part of a :class:`~.figures.FigureSpec`
— a trace, a text, an axes' title — and reads and writes that part; the
figure area draws the figure again at the end of the run, as it does after
``title``. :class:`Handles` is an array of them, indexed and joined the way
``datetime`` arrays are. An axes on its own is a
:class:`~.matlab_runtime.Graphic`, and a figure is its number
(:class:`FigureNumber`), as ``figure(n)`` and ``close(n)`` take it.

A property the drawing does not use (``Interpreter``, ``Tag``, ``UserData``)
is kept and read back.
"""

from __future__ import annotations

import copy

import numpy as np

from . import tex_text
from .figures import FigureSpec, Trace
from .lib_dates import _Vec
from .lib_plot import (
    GEM,
    _colormap,
    _colour,
    _grid_cells,
    _interpreter,
    _label_text,
    _set_prop,
)
from .matlab_runtime import (
    Cell,
    CharMatrix,
    Graphic,
    MatlabError,
    StrArray,
    Struct,
    StructArray,
    _as_text,
    _nargout,
    _normalise,
    _scalar_of,
)

_MARKER_WORDS = {"s": "square", "d": "diamond", "p": "pentagram",
                 "h": "hexagram"}

#: A trace's style → what ``get(h, 'Type')`` calls it.
_TYPES = {"line": "line", "dashed": "line", "line3": "line",
          "scatter": "line", "scatter3": "scatter", "stem": "stem",
          "bar": "bar", "errorbar": "errorbar", "area": "area",
          "fill": "patch", "fill3": "patch", "image": "image",
          "contour": "contour", "contourf": "contour", "contour3": "contour",
          "quiver": "quiver", "quiver3": "quiver", "surface": "surface",
          "mesh": "surface", "pie": "patch"}

#: The type → its MATLAB class.
_CLASSES = {
    "line": "matlab.graphics.chart.primitive.Line",
    "scatter": "matlab.graphics.chart.primitive.Scatter",
    "stem": "matlab.graphics.chart.primitive.Stem",
    "stair": "matlab.graphics.chart.primitive.Stair",
    "bar": "matlab.graphics.chart.primitive.Bar",
    "errorbar": "matlab.graphics.chart.primitive.ErrorBar",
    "area": "matlab.graphics.chart.primitive.Area",
    "histogram": "matlab.graphics.chart.primitive.Histogram",
    "contour": "matlab.graphics.chart.primitive.Contour",
    "quiver": "matlab.graphics.chart.primitive.Quiver",
    "surface": "matlab.graphics.chart.primitive.Surface",
    "patch": "matlab.graphics.primitive.Patch",
    "hggroup": "matlab.graphics.primitive.Group",
    "image": "matlab.graphics.primitive.Image",
    "text": "matlab.graphics.primitive.Text",
    "constantline": "matlab.graphics.chart.decoration.ConstantLine",
    "annotation": "matlab.graphics.shape.TextBox",
    "axes": "matlab.graphics.axis.Axes",
    "legend": "matlab.graphics.illustration.Legend",
    "colorbar": "matlab.graphics.illustration.ColorBar",
    "ruler": "matlab.graphics.axis.decorator.NumericRuler",
}

_ALL = "matlab.graphics.Graphics"


# ──────────────────────────────────────────────────────────────
#  Values in and out
# ──────────────────────────────────────────────────────────────

def _rgb(colour):
    """``#rrggbb`` as an RGB triplet; a word (``none``, ``flat``) as is."""
    if not isinstance(colour, str) or not colour.startswith("#"):
        return colour
    triplet = np.array([int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)])
    # The line colours have four decimals; their hex rounds them off.
    near = np.abs(GEM - triplet).max(axis=1) < 0.5 / 255
    return GEM[near][0].copy() if near.any() else triplet


def _on(value) -> bool:
    if isinstance(value, str):
        return value.lower() == "on"
    return bool(_scalar_of(value))


def _onoff(value) -> str:
    return "on" if value else "off"


def _numbers(value) -> np.ndarray:
    return np.asarray(value, float).reshape(-1)


def _as_typed(value):
    """A label as the script gave it: a plain text, or a cell of them."""
    if isinstance(value, tex_text.Label):
        return str(value)
    if type(value) is Cell and any(
            isinstance(v, tex_text.Label) for v in value):
        value = copy.copy(value)
        value[:] = [_as_typed(v) for v in value]
    return value


def _words(value) -> list[str]:
    """Tick labels: a cell, strings, a char matrix, numbers or one text."""
    return [tex_text.Label(w) for w in _word_list(value)]


def _word_list(value) -> list[str]:
    if isinstance(value, (Cell, StrArray, CharMatrix)):
        items = value.rows if isinstance(value, CharMatrix) and isinstance(
            value.rows, (list, tuple)) else list(value)
        return [_word(v) for v in items]
    if isinstance(value, str):
        return value.split("|") if value else []
    return [_word(v) for v in _numbers(value)]


def _word(value) -> str:
    return value if isinstance(value, str) else (
        f"{float(_scalar_of(value)):g}" if np.size(value) else "")


# ──────────────────────────────────────────────────────────────
#  One graphics object
# ──────────────────────────────────────────────────────────────

class Item:
    """One graphics object: what every kind of handle does."""

    type = ""

    def owner(self) -> FigureSpec | None:
        """The figure to draw again after a change."""
        return self.axes.figure

    @property
    def store(self) -> dict:
        """Where properties the drawing does not use are kept."""
        raise NotImplementedError

    @property
    def alive(self) -> bool:
        return True

    def same(self, other) -> bool:
        return self is other

    def ml_class(self) -> str:
        return _CLASSES.get(self.type, _ALL)

    def get(self, rt, name: str):
        """A property's value; an unknown one is an error."""
        low = name.lower()
        if low == "type":
            return self.type
        if low == "beingdeleted":
            return _onoff(not self.alive)
        found = self.read(rt, low)
        if found is not None:
            return _as_typed(found)
        kept = self.store
        if low in kept:
            return kept[low]
        if low in _COMMON:
            return _COMMON[low]()
        raise MatlabError(f"Unrecognized property '{name}' for class "
                          f"'{self.ml_class()}'.")

    def set(self, rt, name: str, value) -> None:
        if not self.alive:
            raise MatlabError("Invalid or deleted object.")
        if not self.write(rt, name.lower(), value):
            self.store[name.lower()] = value
        rt.figures.touch(self.owner())

    def read(self, rt, low: str):
        return None

    def write(self, rt, low: str, value) -> bool:
        return False

    #: What ``get(h)`` lists.
    listed: tuple = ()

    def everything(self, rt) -> Struct:
        out = Struct()
        for name in self.listed:
            try:
                out[name] = self.get(rt, name)
            except MatlabError:
                continue
        out["Type"] = self.type
        return out


_COMMON = {
    "tag": str, "userdata": lambda: np.zeros((0, 0)),
    "handlevisibility": lambda: "on", "visible": lambda: "on",
    "hittest": lambda: "on", "clipping": lambda: "on",
    "interpreter": lambda: "tex", "units": lambda: "normalized",
    "children": lambda: Handles.of([]), "displayname": str,
    "fontname": lambda: "Helvetica", "fontsize": lambda: 10.0,
    "fontweight": lambda: "normal", "fontangle": lambda: "normal",
    "buttondownfcn": str, "deletefcn": str,
}


def _auto_colour(axes: Graphic, trace: Trace) -> str:
    """The colour a trace takes from the axes' colour order."""
    spec = axes.spec
    order = spec.extra.get("colororder") or [
        "#" + "".join(f"{round(255 * v):02x}" for v in row) for row in GEM]
    n = 0
    for t in spec.traces:
        if t is trace:
            break
        n += t.props.get("color") in (None, "flat", "interp", "auto")
    return order[n % len(order)]


class Drawn(Item):
    """A curve, surface, image or patch: a :class:`~.figures.Trace`."""

    listed = ("Color", "LineStyle", "LineWidth", "Marker", "MarkerSize",
              "MarkerFaceColor", "XData", "YData", "ZData", "DisplayName",
              "Visible", "Tag", "UserData")

    def __init__(self, axes: Graphic, trace: Trace, type: str = "") -> None:
        self.axes = axes
        self.trace = trace
        self.type = type or _TYPES.get(trace.style, "line")
        if self.type == "line" and "sizes" in trace.props:
            self.type = "scatter"

    @property
    def store(self) -> dict:
        return self.trace.props.setdefault("kept", {})

    @property
    def alive(self) -> bool:
        spec = self.axes.spec
        return spec is not None and any(t is self.trace for t in spec.traces)

    def same(self, other) -> bool:
        return isinstance(other, Drawn) and other.trace is self.trace

    def remove(self) -> None:
        spec = self.axes.spec
        if spec is not None:
            spec.traces[:] = [t for t in spec.traces if t is not self.trace]

    def read(self, rt, low):
        t, p = self.trace, self.trace.props
        if low in ("xdata", "ydata", "zdata"):
            data = getattr(t, low[0])
            if data is None:
                return np.zeros((0, 0))
            if self.type == "stair":
                data = data[::2]
            return data if data.ndim > 1 else _normalise(data.copy())
        if low == "cdata":
            data = p.get("cdata")
            return data if data is not None else (
                t.z if t.z is not None else np.zeros((0, 0)))
        if low in ("udata", "vdata", "wdata"):
            return p.get(low[0])
        if low in ("color", "facecolor"):
            colour = p.get("color")
            if colour is None:
                if self.type in ("surface", "image"):
                    return "flat"
                colour = _auto_colour(self.axes, t)
            return _rgb(colour)
        if low == "edgecolor":
            return _rgb(p.get("edgecolor", "#000000"))
        if low == "markerfacecolor":
            return _rgb(p.get("markerface") or "none")
        if low == "markeredgecolor":
            return _rgb(p.get("markeredge") or "auto")
        if low == "linewidth":
            return p.get("linewidth", 0.5)
        if low == "markersize":
            return p.get("markersize", 6.0)
        if low == "sizedata":
            sizes = p.get("sizes")
            return 36.0 if sizes is None else _normalise(sizes)
        if low == "marker":
            mark = p.get("marker") or "none"
            return _MARKER_WORDS.get(mark, mark)
        if low == "linestyle":
            default = {"dashed": "--", "scatter": None,
                       "scatter3": None}.get(t.style, "-")
            return p.get("linestyle", default) or "none"
        if low in ("facealpha", "markerfacealpha"):
            return p.get("alpha", 1.0)
        if low == "levellist":
            return p.get("levels")
        if low == "displayname":
            return t.label
        if low == "vertices" and self.type == "patch":
            return np.column_stack([v for v in (t.x, t.y, t.z)
                                    if v is not None]).astype(float)
        if low == "faces" and self.type == "patch":
            return np.arange(1.0, np.size(t.x) + 1).reshape(1, -1)
        if low == "datatiptemplate":
            from . import matlab_runtime as _mr
            return self.store.get(low) or Struct(
                DataTipRows=_mr.StructArray([
                    Struct(Label=n, Value=n + "Data", Format="auto")
                    for n in ("XY" if t.z is None else "XYZ")],
                    rows=2 + (t.z is not None)),
                Interpreter="tex", FontSize=10.0)
        if low == "visible":
            return _onoff(not p.get("hidden"))
        if low == "parent":
            return self.axes
        if low == "horizontal":
            return _onoff(p.get("horizontal"))
        return None

    def write(self, rt, low, value) -> bool:
        t, p = self.trace, self.trace.props
        if low == "parent" and isinstance(value, Handles):
            group = value.one()
            if not isinstance(group, Bundle) or group.type != "hggroup":
                raise MatlabError("The parent must be an axes or an hggroup.")
            group.take([t])
            return True
        if low in ("xdata", "ydata", "zdata"):
            data = np.asarray(value, float)
            if t.style not in ("surface", "mesh", "image", "contour",
                               "contourf", "contour3"):
                data = data.reshape(-1)
                if self.type == "stair":
                    data = np.repeat(data, 2)
                    data = data[1:] if low == "xdata" else data[:-1]
            setattr(t, low[0], data)
            if low == "zdata" and t.style in ("line", "dashed", "scatter") \
                    and data.size:
                t.style = "scatter3" if t.style == "scatter" else "line3"
            return True
        if low == "vertices" and self.type == "patch":
            V = np.asarray(value, float)
            t.x, t.y = V[:, 0], V[:, 1]
            if t.z is not None:
                t.z = V[:, 2]
            return True
        if low == "cdata" and t.style == "image":
            t.z = np.asarray(value, float)
            return True
        if low == "displayname":
            t.label = _label_text(value)
            return True
        if low == "visible":
            p["hidden"] = not _on(value)
            return True
        if low == "sizedata":
            p["sizes"] = _numbers(value)
            return True
        if low == "parent":
            self.remove()
            self.axes = value
            rt.figures.select(value)
            rt.figures.ensure().traces.append(t)
            return True
        if low == "color" and not isinstance(value, str) \
                and np.size(value) == 4:
            p["alpha"] = float(_numbers(value)[3])
            value = _numbers(value)[:3]
        if low == "data" and self.type == "histogram":
            return self._recount(rt, value)
        fresh: dict = {}
        _set_prop(fresh, low, value)
        p.update(fresh)
        if fresh.get("linestyle") and self.type == "line":
            # Bare markers given a line style become a line with markers.
            t.style = {"scatter": "line", "scatter3": "line3"}.get(
                t.style, t.style)
        return bool(fresh)


    def _recount(self, rt, data) -> bool:
        """New ``Data`` for a histogram: the same bins, counted again."""
        kept, t = self.store, self.trace
        if "categories" in kept:
            from .lib_plot import _category_counts
            counts = _category_counts(rt.lib, data, kept["normalization"])
            raw = _category_counts(rt.lib, data, "count")
        else:
            raw = np.histogram(_numbers(data), bins=kept["binedges"])[0]
            counts = raw = raw.astype(float)
        t.y = np.asarray(counts, float)
        kept.update(values=t.y, bincounts=raw, data=data)
        return True


class Bundle(Drawn):
    """
    Several traces that are one object: a patch of many faces, or an
    ``hggroup``. A property set on it is set on each of them.
    """

    def __init__(self, axes: Graphic, traces: list[Trace], type: str) -> None:
        self.axes = axes
        self.type = type
        self.members: list[Trace] = []
        self.kept: dict = {}
        self.faces = None
        self.deleted = False
        self.take(traces)

    def take(self, traces: list[Trace]) -> None:
        for t in traces:
            t.props["bundle"] = self
            if self.members or self.type == "hggroup":
                # One entry in the legend, not one per trace.
                t.props["unlisted"] = True
            if self.type == "hggroup" and not self.members \
                    and self.kept.get("displayname"):
                t.label = self.kept["displayname"]
                t.props["unlisted"] = False
            self.members.append(t)

    @property
    def trace(self) -> Trace | None:
        return self.members[0] if self.members else None

    @property
    def store(self) -> dict:
        return self.kept

    @property
    def alive(self) -> bool:
        return not self.deleted

    def same(self, other) -> bool:
        return other is self

    def _each(self) -> list[Drawn]:
        return [Drawn(self.axes, t) for t in self.members]

    def remove(self) -> None:
        for item in self._each():
            item.remove()
        self.deleted = True

    def read(self, rt, low):
        if low == "children" and self.type == "hggroup":
            return Handles.of(self._each()[::-1], column=True)
        if low == "parent":
            return self.axes
        if low in ("vertices", "faces") and self.faces is not None:
            return self.faces[low].copy()
        if self.type == "hggroup" or not self.members:
            return None
        return Drawn(self.axes, self.members[0]).read(rt, low)

    def write(self, rt, low, value) -> bool:
        if low == "vertices" and self.faces is not None:
            V = np.asarray(value, float)
            self.faces["vertices"] = V
            for t, face in zip(self.members, self.faces["faces"],
                               strict=True):
                at = face[np.isfinite(face)].astype(int) - 1
                t.x, t.y = V[at, 0], V[at, 1]
                if t.z is not None:
                    t.z = V[at, 2]
            return True
        if low == "displayname" and self.members:
            self.members[0].label = _label_text(value)
            self.members[0].props["unlisted"] = False
            return False
        if low in ("tag", "userdata", "displayname", "handlevisibility"):
            return False
        return any([item.write(rt, low, value) for item in self._each()])


class Entry(Item):
    """
    A ``text``, an ``xline``/``yline`` or an ``annotation``: a dict in one
    of the lists of the axes' ``extra``.
    """

    listed = ("String", "Position", "Color", "FontSize", "Label", "Value",
              "LineStyle", "LineWidth", "Visible", "Tag", "UserData")

    def __init__(self, axes: Graphic, key: str, entry: dict) -> None:
        self.axes, self.key, self.entry = axes, key, entry
        self.type = {"texts": "text", "annotations": "annotation"}.get(
            key, "constantline")

    def _spec(self) -> FigureSpec | None:
        return self.axes.figure if self.key == "annotations" \
            else self.axes.spec

    def _extent(self, rt) -> np.ndarray:
        """
        About where the text is, ``[left bottom width height]`` in data
        units: how wide it is drawn depends on the window.
        """
        e = self.entry
        lines = str(e.get("string", "")).split("\n")
        size = float(e.get("fontsize", 10.0))
        wide = 0.55 * size * max(map(len, lines)) / 434.0
        high = 1.5 * size * len(lines) / 342.0
        xlim, ylim = (np.asarray(axes_get(rt, self.axes, n), float)
                      for n in ("XLim", "YLim"))
        w, h = wide * (xlim[1] - xlim[0]), high * (ylim[1] - ylim[0])
        left = {"center": 0.5, "right": 1.0}.get(e.get("halign"), 0.0)
        low = {"top": 1.0, "cap": 1.0, "bottom": 0.0, "baseline": 0.0}.get(
            e.get("valign"), 0.5)
        return np.array([e["x"] - left * w, e["y"] - low * h, w, h])

    def _list(self) -> list:
        spec = self._spec()
        return spec.extra.get(self.key, []) if spec is not None else []

    @property
    def store(self) -> dict:
        return self.entry.setdefault("kept", {})

    @property
    def alive(self) -> bool:
        return any(e is self.entry for e in self._list())

    def same(self, other) -> bool:
        return isinstance(other, Entry) and other.entry is self.entry

    def remove(self) -> None:
        items = self._list()
        items[:] = [e for e in items if e is not self.entry]

    def read(self, rt, low):
        e = self.entry
        if low == "position":
            if "x" in e and self.key == "texts":
                return np.array([e["x"], e["y"], e.get("z", 0.0)])
            return np.asarray(e.get("position", [0.0] * 4), float)
        if low in ("x", "y") and low in e:
            return np.asarray(e[low], float)
        if low == "extent" and self.key == "texts":
            return self._extent(rt)
        if low == "string":
            return e.get("string", "")
        if low in ("value", "label", "linestyle", "linewidth", "fontsize",
                   "fontweight", "rotation") and low in e:
            return e[low]
        if low == "horizontalalignment":
            return e.get("halign", "left")
        if low == "verticalalignment":
            return e.get("valign", "middle")
        if low == "color":
            return _rgb(e.get("color", "#000000"))
        if low == "visible":
            return _onoff(not e.get("hidden"))
        if low == "parent":
            return self.axes
        return None

    def write(self, rt, low, value) -> bool:
        e = self.entry
        if low == "position" and self.key == "texts":
            at = _numbers(value)
            e["x"], e["y"] = float(at[0]), float(at[1])
            if at.size > 2 and ("z" in e or at[2]):
                e["z"] = float(at[2])
            return True
        if low == "string":
            e["string"] = _label_text(value)
            return True
        if low == "interpreter":            # kept too, for get
            for key in ("string", "label"):
                if key in e:
                    e[key] = tex_text.relabel(e[key], _interpreter(value))
            return False
        if low == "value":
            e["value"] = float(_scalar_of(value))
            return True
        if low == "visible":
            e["hidden"] = not _on(value)
            return True
        if low in ("x", "y"):
            e[low] = list(_numbers(value))
            return True
        fresh: dict = {}
        _set_prop(fresh, low, value)
        e.update(fresh)
        return bool(fresh)


class Label(Item):
    """An axes' title or axis label (and the title over a layout)."""

    type = "text"
    listed = ("String", "Color", "FontSize", "FontWeight", "Visible")

    def __init__(self, axes: Graphic, which: str) -> None:
        self.axes, self.which = axes, which

    def _spec(self) -> FigureSpec:
        return self.axes.spec or self.axes.figure

    @property
    def style(self) -> dict:
        return self._spec().extra.setdefault("label_style", {}).setdefault(
            self.which, {})

    @property
    def store(self) -> dict:
        return self.style.setdefault("kept", {})

    def same(self, other) -> bool:
        return isinstance(other, Label) and other.which == self.which \
            and other._spec() is self._spec()

    def remove(self) -> None:
        self.text = ""

    @property
    def text(self) -> str:
        spec = self._spec()
        if self.which in ("title", "xlabel", "ylabel"):
            if spec.kind == "subplot" and self.which != "title":
                return spec.extra.get(self.which, "")
            return getattr(spec, self.which)
        if self.which == "colorbar":
            return spec.extra.get("colorbar", {}).get("label", "")
        if self.which == "rightlabel":
            return spec.extra.get("right", {}).get("ylabel", "")
        return spec.extra.get(self.which, "")

    @text.setter
    def text(self, value: str) -> None:
        spec = self._spec()
        if self.which in ("title", "xlabel", "ylabel") and not (
                spec.kind == "subplot" and self.which != "title"):
            setattr(spec, self.which, value)
        elif self.which == "colorbar":
            spec.extra.setdefault("colorbar", {
                "location": "eastoutside"})["label"] = value
        elif self.which == "rightlabel":
            spec.extra.setdefault("right", {})["ylabel"] = value
        else:
            spec.extra[self.which] = value

    def read(self, rt, low):
        if low == "string":
            return self.text
        if low == "parent":
            return self.axes
        if low == "color":
            return _rgb(self.style.get("color", "#000000"))
        if low in ("fontsize", "fontweight"):
            return self.style.get(low)
        return None

    def write(self, rt, low, value) -> bool:
        if low == "string":
            self.text = _label_text(value)
            return True
        if low == "visible":
            self.store["visible"] = value
            if not _on(value):
                self.text = ""
            return True
        if low in ("color", "fontsize", "fontweight"):
            _set_prop(self.style, low, value)
            return True
        if low == "interpreter":            # kept too, for get
            self.text = tex_text.relabel(self.text, _interpreter(value))
        return False


class Legend(Item):
    type = "legend"
    listed = ("String", "Location", "Visible", "Tag")

    def __init__(self, axes: Graphic) -> None:
        self.axes = axes

    @property
    def store(self) -> dict:
        return self.axes.spec.extra.setdefault("legend_kept", {})

    def same(self, other) -> bool:
        return isinstance(other, Legend) and other.axes.spec is self.axes.spec

    def remove(self) -> None:
        self.axes.spec.extra["legend"] = "off"

    def read(self, rt, low):
        spec = self.axes.spec
        if low == "string":
            return Cell([t.label for t in spec.traces if t.label])
        if low == "location":
            return spec.extra.get("legend_location", "northeast")
        if low == "visible":
            return _onoff(spec.extra.get("legend") != "off")
        if low == "title":
            return Handles.of([Label(self.axes, "legend_title")])
        if low == "parent":
            return FigureNumber.of(rt, self.axes.figure)
        return None

    def write(self, rt, low, value) -> bool:
        spec = self.axes.spec
        if low == "string":
            named = [t for t in spec.traces if t.label] or spec.traces
            for trace, word in zip(named, _words(value), strict=False):
                trace.label = word
            return True
        if low == "location":
            spec.extra["legend_location"] = _as_text(value).lower()
            return True
        if low == "visible":
            if _on(value):
                spec.extra.pop("legend", None)
            else:
                spec.extra["legend"] = "off"
            return True
        if low == "title":
            spec.extra["legend_title"] = _label_text(value)
            return True
        if low == "interpreter":            # kept too, for get
            for trace in spec.traces:
                if trace.label:
                    trace.label = tex_text.relabel(trace.label,
                                                   _interpreter(value))
        return False


class Colorbar(Item):
    type = "colorbar"
    listed = ("Location", "Ticks", "TickLabels", "Limits", "Visible")

    def __init__(self, axes: Graphic) -> None:
        self.axes = axes

    @property
    def options(self) -> dict:
        return self.axes.spec.extra.setdefault(
            "colorbar", {"location": "eastoutside", "label": ""})

    @property
    def store(self) -> dict:
        return self.options.setdefault("kept", {})

    @property
    def alive(self) -> bool:
        return "colorbar" in self.axes.spec.extra

    def same(self, other) -> bool:
        return isinstance(other, Colorbar) \
            and other.axes.spec is self.axes.spec

    def remove(self) -> None:
        self.axes.spec.extra.pop("colorbar", None)

    def read(self, rt, low):
        if low in ("label", "title", "ylabel", "xlabel"):
            return Handles.of([Label(self.axes, "colorbar")])
        if low == "location":
            return self.options.get("location", "eastoutside")
        if low == "ticks":
            return _normalise(np.asarray(self.options.get("ticks", []),
                                         float))
        if low == "ticklabels":
            return Cell(self.options.get("ticklabels", []))
        if low == "limits":
            return rt.lib.f_caxis(self.axes, nargout=1)
        return None

    def write(self, rt, low, value) -> bool:
        if low in ("ticks", "ytick", "xtick"):
            self.options["ticks"] = _numbers(value)
        elif low in ("ticklabels", "yticklabel", "xticklabel"):
            self.options["ticklabels"] = _words(value)
        elif low == "location":
            self.options["location"] = _as_text(value).lower()
        elif low == "limits":
            rt.lib.f_caxis(self.axes, value)
        else:
            return False
        return True


class Ruler(Item):
    """``ax.XAxis``: an axis' limits, ticks and label."""

    type = "ruler"
    _NAMES = {"limits": "lim", "tickvalues": "tick",
              "ticklabels": "ticklabel", "ticklabelrotation":
              "ticklabelrotation", "scale": "scale", "direction": "dir",
              "color": "color", "label": "label"}

    def __init__(self, axes: Graphic, axis: str) -> None:
        self.axes, self.axis = axes, axis

    @property
    def store(self) -> dict:
        return self.axes.spec.extra.setdefault(self.axis + "ruler", {})

    def read(self, rt, low):
        name = self._NAMES.get(low)
        return None if name is None else axes_get(rt, self.axes,
                                                  self.axis + name)

    def write(self, rt, low, value) -> bool:
        if low == "fontsize":
            return axes_write(rt, self.axes, "fontsize", value)
        name = self._NAMES.get(low)
        return name is not None and axes_write(rt, self.axes,
                                               self.axis + name, value)


# ──────────────────────────────────────────────────────────────
#  Axes and layouts
# ──────────────────────────────────────────────────────────────

_AXES_LISTED = ("XLim", "YLim", "ZLim", "XScale", "YScale", "XTick", "YTick",
                "XTickLabel", "YTickLabel", "XDir", "YDir", "XGrid", "YGrid",
                "Color", "FontSize", "Position", "Box", "Visible", "Tag",
                "UserData", "NextPlot", "View")

_AXES_DEFAULTS = {
    "box": lambda: "on", "position": lambda: np.array(
        [0.13, 0.11, 0.775, 0.815]),
    "outerposition": lambda: np.array([0.0, 0.0, 1.0, 1.0]),
    "innerposition": lambda: np.array([0.13, 0.11, 0.775, 0.815]),
    "xcolor": lambda: np.array([0.15] * 3),
    "ycolor": lambda: np.array([0.15] * 3),
    "zcolor": lambda: np.array([0.15] * 3),
    "linewidth": lambda: 0.5, "ticklabelinterpreter": lambda: "tex",
    "dataaspectratio": lambda: np.ones(3), "tickdir": lambda: "in",
    "plotboxaspectratio": lambda: np.ones(3),
    "xminorgrid": lambda: "off", "yminorgrid": lambda: "off",
    "xminortick": lambda: "off", "yminortick": lambda: "off",
    "gridlinestyle": lambda: "-", "gridalpha": lambda: 0.15,
    "layer": lambda: "bottom", "xaxislocation": lambda: "bottom",
    "yaxislocation": lambda: "left", "ticklength":
    lambda: np.array([0.01, 0.025]),
}


def _axes_spec(rt, ax: Graphic) -> FigureSpec:
    """The axes' spec, made (and its axes selected) when it has none yet."""
    spec = ax.spec
    if spec is None:
        rt.figures.select(ax)
        spec = rt.figures.ensure()
    return spec


def _auto_ticks(lo: float, hi: float) -> np.ndarray:
    if not np.isfinite([lo, hi]).all() or hi <= lo:
        return np.array([lo])
    raw = (hi - lo) / 6
    step = 10.0 ** np.floor(np.log10(raw))
    step *= next(f for f in (1, 2, 5, 10) if step * f >= raw)
    first = np.ceil(lo / step - 1e-9)
    return step * np.arange(first, np.floor(hi / step + 1e-9) + 1)


def axes_get(rt, ax: Graphic, name: str):
    low = name.lower()
    if low == "type":
        return "axes" if ax.kind == "axes" else "tiledlayout"
    spec = _axes_spec(rt, ax)
    extra = spec.extra
    axis, rest = low[:1], low[1:]
    if low in ("title", "subtitle", "xlabel", "ylabel", "zlabel"):
        if low == "ylabel" and extra.get("side") == "right":
            low = "rightlabel"
        return Handles.of([Label(ax, low)])
    if axis in "xyz" and rest in ("lim", "tick", "ticklabel", "ticklabels",
                                  "scale", "dir", "grid", "axis",
                                  "limmode", "tickmode",
                                  "ticklabelrotation"):
        def lim(ax, nargout):
            return rt.lib._lim(axis, (ax,), nargout)
        if rest == "lim":
            return lim(ax, nargout=1)
        if rest == "limmode":
            return "manual" if extra.get(axis + "lim") is not None else "auto"
        if rest == "tickmode":
            return "manual" if axis + "tick" in extra else "auto"
        if rest == "tick":
            if axis + "tick" in extra:
                return _normalise(np.asarray(extra[axis + "tick"], float))
            ends = np.asarray(lim(ax, nargout=1)).reshape(-1)
            if axis + "time" in extra:
                return _normalise(np.array(extra[axis + "time"].ticks(*ends)))
            return _auto_ticks(*ends)
        if rest in ("ticklabel", "ticklabels"):
            words = extra.get(axis + "ticklabels")
            if words is None and axis + "time" in extra:
                words = extra[axis + "time"].labels(np.atleast_1d(
                    axes_get(rt, ax, axis + "tick")))
            elif words is None:
                words = [_word(v) for v in np.atleast_1d(
                    axes_get(rt, ax, axis + "tick"))]
            return Cell([str(w) for w in words], rows=max(len(words), 1))
        if rest == "ticklabelrotation":
            return float(extra.get(axis + "tickangle", 0.0))
        if rest == "scale":
            return "log" if extra.get("log" + axis) else "linear"
        if rest == "dir":
            return extra.get(axis + "dir", "normal")
        if rest == "grid":
            return _onoff(extra.get("grid", "off") != "off")
        return Handles.of([Ruler(ax, axis)])
    if low == "clim":
        return rt.lib.f_caxis(ax, nargout=1)
    if low == "colormap":
        cmap = extra.get("colormap")
        return cmap if cmap is not None else _colormap("parula")
    if low == "colororder":
        order = extra.get("colororder")
        return GEM.copy() if not order else np.array([_rgb(c) for c in order])
    if low == "color":
        return _rgb(extra.get("background", "#ffffff"))
    if low == "fontsize":
        return float(extra.get("fontsize", 10.0))
    if low == "view":
        return rt.lib.f_view(ax, nargout=1)
    if low == "visible":
        return _onoff(not extra.get("axis_off"))
    if low == "nextplot":
        holding = rt.figures.hold if spec is rt.figures._current else (
            bool(ax.pane and ax.pane["hold"]))
        return "add" if holding else "replace"
    if low == "children":
        return children_of(ax)
    if low == "parent":
        return FigureNumber.of(rt, ax.figure)
    if low == "legend":
        return Handles.of([Legend(ax)])
    if low == "colorbar":
        return Handles.of([Colorbar(ax)])
    kept = extra.get("kept", {})
    if low in kept:
        return kept[low]
    default = _AXES_DEFAULTS.get(low) or _COMMON.get(low)
    if default is None:
        raise MatlabError(f"Unrecognized property '{name}' for class "
                          f"'matlab.graphics.axis.Axes'.")
    return default()


def axes_write(rt, ax: Graphic, low: str, value) -> bool:
    """Set a property the drawing uses; False for one it does not."""
    spec = _axes_spec(rt, ax)
    extra = spec.extra
    axis, rest = low[:1], low[1:]
    if low in ("title", "subtitle", "xlabel", "ylabel", "zlabel"):
        if isinstance(value, Handles):
            value = value.a.flat[0].get(rt, "String")
        Label(ax, low).text = _label_text(value)
        return True
    if axis in "xyz" and axis:
        if rest == "lim":
            getattr(rt.lib, f"f_{axis}lim")(ax, value)
            return True
        if rest in ("limmode", "tickmode", "ticklabelmode"):
            if _as_text(value).lower() == "auto":
                extra.pop(axis + {"limmode": "lim", "tickmode": "tick"}.get(
                    rest, "ticklabels"), None)
            return True
        if rest == "tick":
            ticks = _numbers(value)
            if np.any(np.diff(ticks) <= 0):
                raise MatlabError("Value must be a vector of increasing "
                                  "values.")
            extra[axis + "tick"] = ticks
            return True
        if rest in ("ticklabel", "ticklabels"):
            extra[axis + "ticklabels"] = _words(value)
            return True
        if rest == "ticklabelrotation":
            extra[axis + "tickangle"] = float(_scalar_of(value))
            return True
        if rest == "scale":
            word = _as_text(value).lower()
            if word not in ("log", "linear"):
                raise MatlabError(f"'{word}' is not a valid value. Use one "
                                  f"of these values: 'linear' | 'log'.")
            extra["log" + axis] = word == "log"
            return True
        if rest == "dir":
            if _as_text(value).lower() == "reverse":
                extra[axis + "dir"] = "reverse"
            else:
                extra.pop(axis + "dir", None)
            return True
        if rest == "grid":
            extra["grid"] = _onoff(_on(value))
            return True
    if low == "clim":
        rt.lib.f_caxis(ax, value)
    elif low == "colormap":
        rt.lib.f_colormap(ax, value)
    elif low == "colororder":
        extra["colororder"] = [_colour(row, "ColorOrder") for row in
                               np.atleast_2d(np.asarray(value, float))]
    elif low == "color":
        colour = _colour(value, "Color")
        if colour == "none":
            extra.pop("background", None)
        else:
            extra["background"] = colour
    elif low == "fontsize":
        extra["fontsize"] = float(_scalar_of(value))
    elif low == "view":
        rt.lib.f_view(ax, value)
    elif low == "visible":
        if _on(value):
            extra.pop("axis_off", None)
        else:
            extra["axis_off"] = True
    elif low == "nextplot":
        rt.lib.f_hold(ax, "on" if _as_text(value).lower().startswith("add")
                      else "off")
    elif low == "dataaspectratio":
        extra["aspect"] = "equal"
        return False
    else:
        return False
    return True


def axes_set(rt, ax: Graphic, name: str, value) -> None:
    if ax.kind == "layout" and name.lower() not in (
            "title", "xlabel", "ylabel", "subtitle"):
        return                       # TileSpacing, Padding: fixed here
    if not axes_write(rt, ax, name.lower(), value):
        _axes_spec(rt, ax).extra.setdefault("kept", {})[name.lower()] = value
    rt.figures.touch(ax.figure)


def children_of(ax: Graphic) -> Handles:
    """What is drawn in an axes, the newest first."""
    spec = ax.spec
    if spec is None:
        return Handles.of([])
    items: list = []
    for t in spec.traces:
        bundle = t.props.get("bundle")
        if bundle is None:
            items.append(Drawn(ax, t))
        elif not any(i is bundle for i in items):
            items.append(bundle)
    items += [Entry(ax, key, e) for key in ("xlines", "ylines", "texts")
              for e in spec.extra.get(key, [])]
    return Handles.of(items[::-1], column=True)


# ──────────────────────────────────────────────────────────────
#  Figures
# ──────────────────────────────────────────────────────────────

class FigureNumber(int):
    """A figure: its number, with properties."""

    _ml_graphic = True

    @classmethod
    def of(cls, rt, spec: FigureSpec | None) -> FigureNumber:
        return cls(rt.figures.number_of(spec))

    def _ml_field(self, rt, name: str):
        return figure_get(rt, int(self), name)

    def _ml_assign(self, rt, kind, key, rest, value, owned=False):
        if kind == "()" and not rest and key and all(
                _scalar_of(k) == 1 for k in key if np.size(k) == 1):
            return value
        if kind != ".":
            return rt.assign(np.array([float(self)]), [(kind, key), *rest],
                             value)
        if rest:
            value = rt.assign(self._ml_field(rt, key), rest, value)
        figure_set(rt, int(self), key, value)
        return self


_FIGURE_DEFAULTS = {
    "position": lambda: np.array([100.0, 100.0, 560.0, 420.0]),
    "innerposition": lambda: np.array([100.0, 100.0, 560.0, 420.0]),
    "outerposition": lambda: np.array([92.0, 92.0, 576.0, 513.0]),
    "color": lambda: np.array([0.94] * 3), "units": lambda: "pixels",
    "name": str, "numbertitle": lambda: "on", "visible": lambda: "on",
    "paperposition": lambda: np.array([1.33, 3.31, 5.83, 4.37]),
    "paperunits": lambda: "inches", "windowstyle": lambda: "normal",
    "papersize": lambda: np.array([8.5, 11.0]),
    "papertype": lambda: "usletter", "currentpoint": lambda: np.zeros(2),
    "currentcharacter": str, "renderer": lambda: "opengl",
    "windowstate": lambda: "normal",
    "screensize": lambda: np.array([1.0, 1.0, 1920.0, 1080.0]),
    "screenpixelsperinch": lambda: 96.0,
    "defaultaxesfontsize": lambda: 10.0,
    "defaultaxescolororder": GEM.copy,
}


def figure_get(rt, number: int, name: str):
    low = name.lower()
    figs = rt.figures
    if number == 0:                                    # groot
        if low == "children":
            return _figure_numbers(rt)
        if low == "currentfigure":
            return FigureNumber.of(rt, figs.figure())
        if low == "type":
            return "root"
        if low == "units":
            return figs.properties.get(0, {}).get(low, "pixels")
    else:
        if low == "number":
            return float(number)
        if low == "type":
            return "figure"
        spec = figs.find(number)
        if low == "children":
            return Handles.of(axes_of(spec)[::-1], column=True)
        if low in ("currentaxes", "currentobject"):
            axes = axes_of(spec)
            return axes[-1] if axes else np.zeros((0, 0))
        if low == "colormap":
            return figs.colormap if figs.colormap is not None \
                else _colormap("parula")
        if low == "parent":
            return FigureNumber(0)
    kept = figs.properties.get(number, {})
    if low in kept:
        return kept[low]
    default = _FIGURE_DEFAULTS.get(low) or _COMMON.get(low)
    if default is None:
        raise MatlabError(f"Unrecognized property '{name}' for class "
                          f"'matlab.ui.{'Root' if not number else 'Figure'}'.")
    return default()


def figure_set(rt, number: int, name: str, value) -> None:
    low = name.lower()
    if low == "currentaxes" and isinstance(value, Graphic):
        rt.figures.select(value)
    elif low == "currentfigure" and number == 0 and not np.size(value):
        rt.figures.new()                      # the next plot opens a figure
    elif low == "currentfigure" and number == 0:
        rt.figures.go_to(int(_scalar_of(value)))
    elif low == "colormap":
        rt.lib.f_colormap(value)
    else:
        rt.figures.properties.setdefault(number, {})[low] = value


def _figure_numbers(rt):
    return _normalise(np.array([[float(s.number)]
                                for s in rt.figures.specs[::-1]]))


def axes_of(spec: FigureSpec | None) -> list[Graphic]:
    if spec is None:
        return []
    if spec.kind == "subplot":
        return [Graphic("axes", spec, p) for p in spec.extra["panes"]]
    return [Graphic("axes", spec)]


# ──────────────────────────────────────────────────────────────
#  Arrays of handles
# ──────────────────────────────────────────────────────────────

class Handles(_Vec):
    """
    An array of graphics objects: an object array of :class:`Item`,
    :class:`~.matlab_runtime.Graphic` or None (a ``gobjects`` placeholder).
    """

    _ml_graphic = True

    @staticmethod
    def of(items, column: bool = False) -> Handles:
        a = np.empty((len(items), 1), dtype=object)
        a[:, 0] = items
        return Handles(a if column else a.T if items else a.reshape(0, 0))

    def _new(self, a, fmt="same"):
        if a.size == 1 and isinstance(a.flat[0], Graphic):
            return a.flat[0]                  # one axes is a Graphic
        return Handles(a)

    @property
    def ml_class(self) -> str:
        kinds = {"matlab.graphics.axis.Axes" if isinstance(i, Graphic)
                 else i.ml_class() if i is not None
                 else "matlab.graphics.GraphicsPlaceholder"
                 for i in self.a.flat}
        return kinds.pop() if len(kinds) == 1 else _ALL

    @staticmethod
    def _missing():
        return None

    def _coerce_value(self, value):
        return as_handles(value)

    # ── properties ──────────────────────────────────────────────

    def one(self):
        if self.a.size != 1:
            raise MatlabError("Expected one graphics object, found "
                              f"{self.a.size}.")
        return self.a.flat[0]

    def _ml_field(self, rt, name: str):
        values = [item_get(rt, i, name) for i in self.flat()]
        return values[0] if len(values) == 1 else tuple(values)

    def _ml_assign(self, rt, kind, key, rest, value, owned=False):
        if kind == "()" and rest:
            picked = self(*key)
            if picked is self or not isinstance(picked, (Handles, Graphic)):
                raise MatlabError("Index exceeds the number of array "
                                  "elements.")
            rt.assign(picked, rest, value)
            return self
        if kind == ".":
            item = self.one()
            if rest:
                value = rt.assign(item_get(rt, item, key), rest, value)
                if isinstance(value, (Handles, Graphic)):
                    return self               # ax.Title.String = ...
            item_set(rt, item, key, value)
            return self
        return super()._ml_assign(rt, kind, key, rest, value, owned)

    def ml_isequal(self, lib, *others):
        return all(isinstance(o, (Handles, Graphic))
                   and as_handles(o).a.shape == self.a.shape
                   and bool(np.all(same_items(self, o))) for o in others)

    # ── display ─────────────────────────────────────────────────

    def __repr__(self) -> str:
        r, c = self.a.shape
        short = self.ml_class.rsplit(".", 1)[-1]
        if self.a.size != 1:
            empty = "empty " if not self.a.size else ""
            return f"  {r}×{c} {empty}{short} array"
        item = self.a.flat[0]
        if item is None:
            return "  GraphicsPlaceholder with no properties"
        name = getattr(getattr(item, "trace", None), "label", "") or (
            item.text if isinstance(item, Label) else
            item.entry.get("string", "") if isinstance(item, Entry) else "")
        return f"  {short}" + (f" ({name})" if name else "")


def as_handles(value) -> Handles:
    if isinstance(value, Handles):
        return value
    if isinstance(value, Graphic):
        return Handles.of([value])
    if isinstance(value, (np.ndarray, float, int)) and not np.any(value):
        # h = zeros(1, 3); h(1) = plot(...), from when handles were numbers.
        shape = np.shape(value)
        a = np.empty(shape if len(shape) == 2 else (1, max(shape, default=1)),
                     dtype=object)
        return Handles(a)
    raise MatlabError("Unable to convert the value to a graphics object.")


def join(rows: list[list]):
    """``[h1 h2; h3 h4]``: an array of handles; an ``[]`` adds nothing."""
    blocks = []
    for row in rows:
        parts = [as_handles(x).a for x in row
                 if hasattr(x, "_ml_graphic") or np.size(x)]
        if parts:
            blocks.append(np.hstack(parts))
    try:
        return Handles(np.empty((0, 0), object))._new(np.vstack(blocks))
    except ValueError:
        raise MatlabError("Dimensions of arrays being concatenated are not "
                          "consistent.") from None


def equal(a, b):
    """``h1 == h2``: whether two handles name one object, element by
    element."""
    if isinstance(a, FigureNumber) or isinstance(b, FigureNumber):
        if hasattr(a, "a") or hasattr(b, "a") or isinstance(
                a, Graphic) or isinstance(b, Graphic):
            return False
        return bool(np.all(np.equal(int(a) if isinstance(a, int) else a,
                                    int(b) if isinstance(b, int) else b))) \
            if np.size(a) == np.size(b) == 1 else np.equal(a, b)
    if not (hasattr(a, "_ml_graphic") and hasattr(b, "_ml_graphic")):
        size = as_handles(a if hasattr(a, "_ml_graphic") else b).a.shape
        return _normalise(np.zeros(size, bool)) if size != (1, 1) else False
    out = same_items(a, b)
    return bool(out.flat[0]) if out.size == 1 else _normalise(out)


def shown(rt, value) -> str:
    """A handle as MATLAB shows it: its class, then a few properties."""
    from .matlab_runtime import _brief
    text = repr(value)
    if isinstance(value, Handles):
        if value.a.size != 1 or value.a.flat[0] is None:
            return text
        item, names = value.a.flat[0], value.a.flat[0].listed
    else:
        item, names = value, _AXES_LISTED
        if value.kind == "layout":
            return text
    lines = []
    for name in names:
        try:
            found = item_get(rt, item, name)
        except MatlabError:
            continue
        lines.append((name, _brief(np.atleast_2d(found) if isinstance(
            found, np.ndarray) else found)))
    width = max(len(n) for n, _ in lines) + 4 if lines else 0
    return f"{text} with properties:\n\n" + "\n".join(
        f"{n:>{width}}: {v}" for n, v in lines)


def same_items(a, b) -> np.ndarray:
    x, y = np.broadcast_arrays(as_handles(a).a, as_handles(b).a)
    out = np.zeros(x.shape, bool)
    for k in np.ndindex(x.shape):
        i, j = x[k], y[k]
        if isinstance(i, Graphic) and isinstance(j, Graphic):
            out[k] = (i.pane is j.pane) and i.figure is j.figure
        elif isinstance(i, Item):
            out[k] = i.same(j)
        else:
            out[k] = i is j
    return out


def _time_numbers(rt, item, name: str, value):
    """``ax.XLim = [t1 t2]``, ``h.XData = t``: the times as positions."""
    low = name.lower()
    scale = time_scale(rt, item, low)
    if scale is None:
        ax = item if isinstance(item, Graphic) else getattr(item, "axes",
                                                            None)
        if low[:1] not in ("x", "y") or low[1:] not in (
                "data", "lim", "tick") or ax is None or ax.spec is None:
            raise MatlabError(f"'{name}' cannot be a {value.ml_class} here.")
        from .time_axis import TimeScale
        scale = ax.spec.extra[low[0] + "time"] = TimeScale(value)
    return scale.numbers(value)


def item_get(rt, item, name: str):
    if item is None:
        raise MatlabError(f"Unrecognized property '{name}' for class "
                          f"'matlab.graphics.GraphicsPlaceholder'.")
    if isinstance(item, Graphic):
        value = axes_get(rt, item, name)
    elif not item.alive:
        raise MatlabError("Invalid or deleted object.")
    else:
        value = item.get(rt, name)
    scale = time_scale(rt, item, name.lower())
    return value if scale is None else scale.values(value)


def item_set(rt, item, name: str, value) -> None:
    if getattr(value, "ml_class", "") in ("datetime", "duration"):
        value = _time_numbers(rt, item, name, value)
    if isinstance(item, Graphic):
        axes_set(rt, item, name, value)
    elif item is None:
        raise MatlabError("Invalid or deleted object.")
    else:
        item.set(rt, name, value)


def graphic_assign(ax: Graphic, rt, kind, key, rest, value):
    """``ax.XLim = ...``, ``ax(2) = subplot(...)`` of a lone axes."""
    if kind == ".":
        if rest:
            value = rt.assign(item_get(rt, ax, key), rest, value)
            if isinstance(value, (Handles, Graphic)):
                return ax
        item_set(rt, ax, key, value)
        return ax
    out = Handles.of([ax])._ml_assign(rt, kind, key, rest, value)
    return out._new(out.a) if isinstance(out, Handles) else out


def assign_into(obj, key: tuple, value, rt):
    """``h(k) = plot(...)`` into a variable that holds no handles yet."""
    n = 0 if obj is None else int(np.size(obj))
    start = np.empty((1, n), dtype=object)
    out = Handles(start)._ml_assign(rt, "()", key, [], value)
    return out


def is_graphics(value) -> bool:
    return getattr(value, "_ml_graphic", False)


# ──────────────────────────────────────────────────────────────
#  The functions
# ──────────────────────────────────────────────────────────────

def _items(rt, handle, who: str) -> list:
    """The objects a ``set``/``get`` handle names; a figure as its number."""
    if isinstance(handle, Handles):
        return list(handle.flat())
    if isinstance(handle, (Graphic, FigureNumber)):
        return [handle]
    if isinstance(handle, Cell) and handle and all(
            is_graphics(h) for h in handle):
        return [i for h in handle for i in _items(rt, h, who)]
    a = np.asarray(handle)
    if a.dtype.kind in "fiu" and all(
            v == 0 or rt.figures.find(int(v)) is not None
            or v == rt.figures.next_number() for v in a.flat):
        return [FigureNumber(int(v)) for v in a.flat]
    raise MatlabError(f"{who}: invalid handle.")


def _get(rt, item, name: str):
    return figure_get(rt, int(item), name) if isinstance(
        item, FigureNumber) else item_get(rt, item, name)


def _set(rt, item, name: str, value) -> None:
    if isinstance(item, FigureNumber):
        figure_set(rt, int(item), name, value)
    else:
        item_set(rt, item, name, value)


def get_property(rt, handle, name=None):
    """``get(h)``, ``get(h, 'Name')`` and ``get(h, {'A', 'B'})``."""
    items = _items(rt, handle, "get")
    if name is None:
        out = []
        for item in items:
            if isinstance(item, Item):
                out.append(item.everything(rt))
            else:
                names = _AXES_LISTED if isinstance(item, Graphic) else (
                    "Name", "Number", "Position", "Color", "Units",
                    "Visible", "Tag", "UserData")
                fields = Struct()
                for n in names:
                    fields[n] = _get(rt, item, n)
                out.append(fields)
        return out[0] if len(out) == 1 else StructArray(out, rows=len(out))
    if isinstance(name, Cell):
        cells = [_get(rt, i, _as_text(n)) for n in name for i in items]
        return Cell(cells, rows=len(items))
    values = [_get(rt, i, _as_text(name)) for i in items]
    if len(values) == 1:
        return values[0]
    return Cell(values, rows=len(values))


def set_properties(rt, handle, args) -> None:
    """``set(h, name, value, …)``, with a struct or with cells of names."""
    items = _items(rt, handle, "set")
    args = list(args)
    while args:
        first = args.pop(0)
        if isinstance(first, Struct):
            for name, value in first.items():
                for item in items:
                    _set(rt, item, name, value)
            continue
        if not args:
            raise MatlabError("set: properties come in name-value pairs.")
        value = args.pop(0)
        if isinstance(first, Cell):
            names = [_as_text(n) for n in first]
            table = value if isinstance(value, Cell) else Cell([value])
            if len(table) == len(names) and len(items) != len(table):
                rows = [list(table)] * len(items)
            else:
                rows = table.grid()
                if len(rows) == 1:
                    rows = rows * len(items)
            if len(rows) != len(items) or any(
                    len(r) != len(names) for r in rows):
                raise MatlabError("set: the cell of values must have one "
                                  "row per object and one column per "
                                  "property.")
            for item, row in zip(items, rows, strict=True):
                for name, v in zip(names, row, strict=True):
                    _set(rt, item, name, v)
        else:
            if not isinstance(first, str):
                raise MatlabError("set: a property name must be text.")
            for item in items:
                _set(rt, item, str(first), value)


def delete_items(rt, handles) -> None:
    for handle in handles:
        for item in _items(rt, handle, "delete"):
            if isinstance(item, FigureNumber):
                spec = rt.figures.find(int(item))
                if spec is not None:
                    rt.figures.close_spec(spec)
            elif isinstance(item, Graphic):
                if item.pane is not None:
                    panes = item.figure.extra["panes"]
                    panes[:] = [p for p in panes if p is not item.pane]
                elif item.spec is not None:
                    item.spec.traces.clear()
                    item.spec.extra.clear()
                rt.figures.touch(item.figure)
            elif item is not None and item.alive:
                item.remove()
                rt.figures.touch(item.owner())


def is_alive(rt, value) -> np.ndarray:
    """Which elements name an object that is still there."""
    if isinstance(value, Handles):
        return np.array([[isinstance(i, Graphic) or (
            i is not None and i.alive) for i in row] for row in value.a],
            bool).reshape(value.a.shape)
    if isinstance(value, Graphic):
        return np.array([[True]])
    a = np.atleast_2d(np.asarray(value))
    if a.dtype.kind not in "fiu":
        return np.zeros(a.shape, bool)
    return np.array([[rt.figures.find(int(v)) is not None or v == rt.figures.pending
                      if np.isfinite(v) and v == int(v) else False
                      for v in row] for row in a], bool).reshape(a.shape)


#: Plot function → what its handles are.
RETURNING = {
    "plot": "line", "plot3": "line", "semilogx": "line", "semilogy": "line",
    "loglog": "line", "stem": "stem", "stairs": "stair",
    "scatter": "scatter", "scatter3": "scatter", "errorbar": "errorbar",
    "bar": "bar", "barh": "bar", "area": "area", "fill": "patch",
    "fill3": "patch", "patch": "patch", "quiver": "quiver",
    "quiver3": "quiver", "surf": "surface", "mesh": "surface",
    "surfc": "surface", "surface": "surface", "meshc": "surface", "imagesc": "image",
    "image": "image", "imshow": "image", "line": "line", "spy": "line",
    "fplot": "line", "fsurf": "surface", "fmesh": "surface",
    "fcontour": "contour", "fimplicit": "line", "pie": "patch",
    "text": "text", "xline": "constantline", "yline": "constantline",
    "annotation": "annotation", "pcolor": "surface", "fplot3": "line",
    "trisurf": "patch", "trimesh": "patch", "triplot": "line",
    "stem3": "line", "waterfall": "line", "rectangle": "patch",
    "viscircles": "line", "streamline": "line", "streamslice": "line",
}

#: Label function → which label its handle names.
LABELS = {"title": "title", "subtitle": "subtitle", "xlabel": "xlabel",
          "ylabel": "ylabel", "zlabel": "zlabel", "sgtitle": "title"}


def drawn_handles(rt, type: str) -> Handles:
    """Handles to what the last plot call added."""
    figs = rt.figures
    ax = figs.handle()
    items: list = []
    if type == "patch" and len(figs.drawn) > 1 and isinstance(
            figs.drawn[0].props.get("bundle") if isinstance(
                figs.drawn[0], Trace) else None, Bundle):
        return Handles.of([figs.drawn[0].props["bundle"]])
    for what in figs.drawn:
        if isinstance(what, Trace):
            items.append(Drawn(ax, what, type if type in _CLASSES else ""))
        else:
            key, entry = what
            items.append(Entry(ax if key != "annotations" else Graphic(
                "axes", figs.figure()), key, entry))
    return Handles.of(items, column=type not in ("bar", "area"))


def _parent_group(args) -> tuple[tuple, Bundle | None]:
    """``args`` without ``'Parent', group``, and the hggroup."""
    for k, a in enumerate(args[:-1]):
        if isinstance(a, str) and a.lower() == "parent" \
                and isinstance(args[k + 1], Handles):
            group = args[k + 1].one()
            if isinstance(group, Bundle) and group.type == "hggroup":
                return (*args[:k], *args[k + 2:]), group
    if args and isinstance(args[0], Handles) and args[0].a.size == 1 \
            and isinstance(args[0].a.flat[0], Bundle) \
            and args[0].a.flat[0].type == "hggroup":
        return tuple(args[1:]), args[0].a.flat[0]
    return tuple(args), None


class HandleLibrary:
    """Functions on graphics handles: see the module's docstring."""

    @_nargout
    def f_gobjects(self, *dims, nargout=1):
        """``gobjects(m, n)``: an array to fill with handles."""
        size = [int(v) for d in dims for v in _numbers(d)] or [1, 1]
        size = size * 2 if len(size) == 1 else size[:2]
        return Handles(np.empty(size, dtype=object))

    def f_isgraphics(self, h, type=None):
        out = is_alive(self.rt, h)
        if type is not None and out.any():
            word = _as_text(type).lower()
            kinds = [_get(self.rt, i, "Type") if ok else ""
                     for i, ok in zip(_items(self.rt, h, "isgraphics"),
                                      out.reshape(-1, order="F"),
                                      strict=True)]
            out = np.array([k == word for k in kinds]).reshape(
                out.shape, order="F")
        return _normalise(out) if out.size != 1 else bool(out.flat[0])

    f_ishandle = f_ishghandle = f_isgraphics

    def f_hggroup(self, *args):
        """``g = hggroup``, ``hggroup(ax)``: objects set and deleted as one."""
        args = list(args)
        ax = args.pop(0) if args and isinstance(args[0], Graphic) else None
        for k in range(0, len(args) - 1, 2):
            if str(args[k]).lower() == "parent" and isinstance(
                    args[k + 1], Graphic):
                ax = args[k + 1]
                del args[k:k + 2]
                break
        if ax is None:
            self.rt.figures.ensure()
            ax = self.rt.figures.handle()
        group = Bundle(ax, [], "hggroup")
        for name, value in zip(args[::2], args[1::2], strict=False):
            group.set(self.rt, _as_text(name), value)
        return Handles.of([group])

    def f_groot(self):
        return FigureNumber(0)

    def _search(self, args, everything: bool):
        rt = self.rt
        args = list(args)
        if args and not isinstance(args[0], str):
            roots = _items(rt, args.pop(0), "findobj")
        else:
            roots = [FigureNumber(0)]
        if args and _as_text(args[0]).lower() == "-depth":
            args = args[2:]
        found: list = []

        def visit(item) -> None:
            if isinstance(item, FigureNumber):
                specs = rt.figures.specs[::-1] if not item else [
                    rt.figures.find(int(item))]
                for spec in specs:
                    for ax in axes_of(spec)[::-1]:
                        visit(ax)
                return
            found.append(item)
            if isinstance(item, Graphic) and item.spec is not None:
                found.extend(children_of(item).flat())
                if everything:
                    found.extend(Label(item, w) for w in
                                 ("title", "xlabel", "ylabel")
                                 if Label(item, w).text)
        for root in roots:
            visit(root)
        conditions = [(_as_text(n), v) for n, v in
                      zip(args[::2], args[1::2], strict=False)
                      if not _as_text(n).startswith("-")]

        def fits(item) -> bool:
            for name, wanted in conditions:
                try:
                    have = item_get(rt, item, name)
                except MatlabError:
                    return False
                if isinstance(wanted, str):
                    if not isinstance(have, str) \
                            or have.lower() != wanted.lower():
                        if name.lower() == "color" and not isinstance(
                                have, str) and np.allclose(
                                    have, _rgb(_colour(wanted))):
                            continue
                        return False
                elif not (np.shape(have) == np.shape(wanted)
                          and np.all(np.asarray(have) == np.asarray(
                              wanted))):
                    return False
            return True
        hits = [i for i in found if fits(i)]
        out = Handles.of(hits, column=True)
        return out._new(out.a)

    def f_findobj(self, *args):
        """``findobj('Type', 'line')``, ``findobj(ax, 'Tag', 'x')``."""
        return self._search(args, False)

    def f_findall(self, *args):
        return self._search(args, True)

    def f_allchild(self, h):
        return get_property(self.rt, h, "Children")

    def f_ancestor(self, h, type, *_):
        """The axes or the figure an object is in."""
        item = _items(self.rt, h, "ancestor")[0]
        axes = item if isinstance(item, Graphic) else getattr(
            item, "axes", None)
        if _as_text(type).lower() == "axes" and axes is not None:
            return axes
        if axes is not None:
            return FigureNumber.of(self.rt, axes.figure)
        return item if isinstance(item, FigureNumber) else np.zeros((0, 0))

    def f_linkaxes(self, axes, option="xy"):
        """``linkaxes(ax, 'x')``: the axes take the same limits."""
        items = [i for i in _items(self.rt, axes, "linkaxes")
                 if isinstance(i, Graphic) and i.spec is not None]
        word = _as_text(option).lower()
        if word == "off" or len(items) < 2:
            return
        for axis in ("x", "y"):
            if axis not in word:
                continue
            lims = np.array([axes_get(self.rt, i, axis + "lim")
                             for i in items], float)
            for item in items:
                axes_set(self.rt, item, axis + "lim", np.array(
                    [lims[:, 0].min(), lims[:, 1].max()]))

    # ── ticks ───────────────────────────────────────────────────

    def _ticks(self, axis: str, args, nargout: int):
        args, _spec = self._axes(args)
        ax = self.rt.figures.handle()
        if args:
            if isinstance(args[0], str):
                axes_set(self.rt, ax, axis + "tickmode", args[0])
            else:
                item_set(self.rt, ax, axis + "tick", args[0])
        return item_get(self.rt, ax, axis + "tick") \
            if nargout or not args else None

    def _tick_labels(self, axis: str, args, nargout: int):
        args, _spec = self._axes(args)
        ax = self.rt.figures.handle()
        if args:
            if isinstance(args[0], str) and args[0].lower() == "auto":
                axes_set(self.rt, ax, axis + "ticklabelmode", "auto")
            else:
                axes_set(self.rt, ax, axis + "ticklabel", args[0])
        return axes_get(self.rt, ax, axis + "ticklabel") \
            if nargout or not args else None

    def _tick_angle(self, axis: str, args, nargout: int):
        args, _spec = self._axes(args)
        ax = self.rt.figures.handle()
        if args:
            axes_set(self.rt, ax, axis + "ticklabelrotation", args[0])
        return axes_get(self.rt, ax, axis + "ticklabelrotation") \
            if nargout or not args else None

    # ── axes ────────────────────────────────────────────────────

    @_nargout
    def f_axes(self, *args, nargout=0):
        """``axes`` adds an axes, ``axes('Position', p)`` at ``p``;
        ``axes(ax)`` makes ``ax`` current."""
        figs = self.rt.figures
        if args and isinstance(args[0], Graphic):
            figs.select(args[0])
            return args[0] if nargout else None
        if len(args) % 2 and args:
            args = args[1:]                      # axes(fig, ...)
        pairs = {_as_text(n).lower(): (n, v) for n, v in
                 zip(args[::2], args[1::2], strict=False)}
        pairs.pop("parent", None)
        place = pairs.pop("position", pairs.pop("outerposition", None))
        if place is None and figs.figure() is None:
            figs.ensure()
        else:
            figs.place(_grid_cells(_numbers(place[1]) if place else
                                   np.array([0.0, 0.0, 1.0, 1.0])))
        ax = figs.handle()
        for name, value in pairs.values():
            axes_set(self.rt, ax, _as_text(name), value)
        return ax if nargout else None

    @_nargout
    def f_line(self, *args, nargout=0):
        """``line(x, y)``, ``line(x, y, z)``: lines added to the axes, never
        replacing what is there."""
        if args and isinstance(args[0], str):
            given = {str(n).lower(): v for n, v in
                     zip(args[::2], args[1::2], strict=False)}
            data = [given.pop(k) for k in ("xdata", "ydata", "zdata")
                    if k in given]
            args = data + [a for pair in given.items() for a in pair]
        figs = self.rt.figures
        args, _handle = self._target(args)
        numbers = 0
        while numbers < len(args) and not isinstance(args[numbers], str):
            numbers += 1
        if not numbers:
            args, numbers = ([0.0, 1.0], [0.0, 1.0], *args), 2
        held, figs.hold = figs.hold, True
        try:
            if numbers == 3:
                self.f_plot3(*args)
            else:
                self.f_plot(*args)
        finally:
            figs.hold = held
            if figs.pane is not None:
                figs.pane["hold"] = held


def _ticks_function(axis: str, what: str):
    method = {"ticks": "_ticks", "ticklabels": "_tick_labels",
              "tickangle": "_tick_angle"}[what]

    @_nargout
    def f(self, *args, nargout=0):
        return getattr(self, method)(axis, args, nargout)
    f.__name__ = f"f_{axis}{what}"
    return f


for _axis in "xyz":
    for _what in ("ticks", "ticklabels", "tickangle"):
        setattr(HandleLibrary, f"f_{_axis}{_what}",
                _ticks_function(_axis, _what))


def _plain_times(rt, name: str, args: tuple) -> tuple[tuple, dict]:
    """Datetimes and durations as numbers: see :mod:`.time_axis`."""
    if not any(getattr(a, "ml_class", "") in ("datetime", "duration")
               for a in args):
        return args, {}
    from .time_axis import plain_arguments
    ax = args[0] if args and isinstance(args[0], Graphic) else None
    keeps = rt.figures.hold or name in ("text", "xline", "yline", "line")
    if ax is None and keeps:
        ax = rt.figures.handle()
    extra = ax.spec.extra if ax is not None and ax.spec is not None \
        and keeps else {}
    return plain_arguments(name, args, {
        a: extra[a + "time"] for a in "xy" if a + "time" in extra})


def _keep_scales(rt, scales: dict) -> None:
    ax = rt.figures.handle()
    for axis, scale in scales.items():
        ax.spec.extra[axis + "time"] = scale


def time_scale(rt, item, low: str):
    """The scale of the axis a property such as ``XData`` or ``XLim`` is
    about, when its axes show times."""
    if low[:1] not in ("x", "y") or low[1:] not in ("data", "lim", "tick"):
        return None
    ax = item if isinstance(item, Graphic) else getattr(item, "axes", None)
    spec = ax.spec if ax is not None else None
    return spec.extra.get(low[0] + "time") if spec is not None else None


def wrap_plots(library: type) -> None:
    """
    Make each plot function of ``library`` return handles when asked for an
    output, and each label function its label.
    """
    import functools

    def returning(fn, type):
        @functools.wraps(fn)
        def f(self, *args, nargout=0):
            if getattr(self, "_plotting", False):
                return fn(self, *args)       # a plot made of other plots
            args, scales = _plain_times(self.rt, fn.__name__[2:], args)
            self._plotting = True
            self.rt.figures.drawn = []
            args, group = _parent_group(args)
            held = self.rt.figures.hold
            if group is not None:                 # always added to the group
                self.rt.figures.select(group.axes)
                held, self.rt.figures.hold = self.rt.figures.hold, True
            try:
                fn(self, *args)
            finally:
                self._plotting = False
                if group is not None:
                    self.rt.figures.hold = held
            if scales:
                _keep_scales(self.rt, scales)
            if group is not None:
                group.take([t for t in self.rt.figures.drawn
                            if isinstance(t, Trace)])
                if nargout:
                    return Handles.of([Drawn(group.axes, t, type)
                                       for t in self.rt.figures.drawn])
                return None
            return drawn_handles(self.rt, type) if nargout else None
        return _nargout(f)

    def labelling(fn, which):
        @functools.wraps(fn)
        def f(self, *args, nargout=0):
            handle = args[0] if args else None
            if isinstance(handle, Handles):       # title(lgd, ...), a bar
                item = handle.one()
                if len(args) < 2 or not isinstance(item, (Legend, Colorbar)):
                    raise MatlabError(f"{fn.__name__[2:]}: this object has "
                                      f"no such label.")
                label = Label(item.axes, "legend_title" if isinstance(
                    item, Legend) else "colorbar")
                label.set(self.rt, "String", args[1])
                rest = args[2:]
            else:
                fn(self, *args)
                on_axes = isinstance(handle, Graphic)
                rest = args[2:] if on_axes else args[1:]
                if on_axes and handle.kind == "layout":
                    ax = handle
                elif fn.__name__ == "f_sgtitle":
                    ax = Graphic("layout", self.rt.figures.figure())
                else:
                    ax = self.rt.figures.handle()
                right = which == "ylabel" and ax.spec is not None \
                    and ax.spec.extra.get("side") == "right"
                label = Label(ax, "rightlabel" if right else which)
            for name, value in zip(rest[::2], rest[1::2], strict=False):
                if isinstance(name, str):
                    label.set(self.rt, name, value)
            return Handles.of([label]) if nargout else None
        return _nargout(f)

    for name, type in RETURNING.items():
        fn = getattr(library, "f_" + name, None)
        if fn is not None:
            setattr(library, "f_" + name, returning(fn, type))
    for name, which in LABELS.items():
        fn = getattr(library, "f_" + name)
        setattr(library, "f_" + name, labelling(fn, which))


