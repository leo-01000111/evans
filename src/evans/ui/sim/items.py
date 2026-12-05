"""
Canvas graphics: blocks, ports and wires.
=========================================
The items hold no model state of their own — each one points at a block id or
a :class:`~evans.sim.model.Connection` and reads through to the
:class:`~evans.sim.model.SimModel`. The model is the single source of
truth; the canvas is a view of it. That is what keeps undo/redo honest: a
command changes the model and the canvas is rebuilt from it, so the two cannot
drift apart.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFontMetricsF,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QGraphicsItem,
    QGraphicsObject,
    QGraphicsSimpleTextItem,
    QStyle,
)

from .. import theme

BLOCK_W, BLOCK_H = 110.0, 60.0
PORT_R = 5.0
#: Extra radius that counts as a click on the port but is not
#: drawn. Wiring is the canvas's most-used gesture and a 5 px
#: circle is a hard target.
PORT_HIT_MARGIN = 7.0
GRID = 10.0


def _c(name: str) -> QColor:
    return QColor(getattr(theme.tokens(), name))


# Read at paint time, so a theme switch only needs the scene to repaint.
def block_bg():      return _c("surface")
def block_border():  return _c("ink")
def block_text():    return _c("ink")
def wire_colour():   return _c("ink")
def sel_colour():    return _c("signal")      # selection: the sign-yellow ring
def hover_colour():  return _c("edge")       # hovered wire / port
def error_colour():  return _c("hold_ink")


def snap(value: float, grid: float = GRID) -> float:
    return round(value / grid) * grid


# ──────────────────────────────────────────────────────────────
#  Alignment snapping
# ──────────────────────────────────────────────────────────────

#: How close (scene px) a dragged block's line must come to another block's
#: before it jumps onto it. Small enough not to fight a deliberate placement,
#: large enough to catch a hand that is "about level".
ALIGN_THRESHOLD = 8.0


@dataclass
class Guide:
    """One dashed alignment line: ``"h"`` at y = ``coord``, or ``"v"`` at x."""
    orientation: str
    coord: float
    lo: float                # extent along the line, so it can be drawn short
    hi: float


@dataclass
class SnapResult:
    x: float
    y: float
    aligned_x: bool = False
    aligned_y: bool = False
    guides: list[Guide] = field(default_factory=list)


def align_snap(x: float, y: float, half_w: float, half_h: float,
               others: list[tuple[float, float, float, float]],
               threshold: float = ALIGN_THRESHOLD) -> SnapResult:
    """
    Pull a block's position onto the lines of the blocks around it.

    ``(x, y)`` is the dragged block's centre and ``others`` holds
    ``(cx, cy, half_w, half_h)`` for every block that stays put. The centre
    line is the one that matters — a single-port block's ports sit on it, so
    matching centres is what makes a wire come out straight — but top and
    bottom edges (and left and right) are offered too, for blocks of different
    heights whose *edges* are what the eye lines up.

    Each axis is decided independently and takes the nearest line within
    ``threshold``; on a tie the centre wins, because it is listed first.
    Returns the snapped position plus a :class:`Guide` for every line the block
    now lies on, so the canvas can show *why* it jumped.
    """
    def best(pos: float, half: float, axis: int):
        """``(correction, which line)`` for the nearest match, or ``None``."""
        chosen = None
        for other in others:
            centre, other_half = other[axis], other[2 + axis]
            for kind, (mine, theirs) in enumerate(
                    ((0.0, 0.0), (-half, -other_half), (half, other_half))):
                delta = (centre + theirs) - (pos + mine)
                if abs(delta) <= threshold and (
                        chosen is None or abs(delta) < abs(chosen[0]) - 1e-9):
                    chosen = (delta, kind)
        return chosen

    hit_x = best(x, half_w, 0)
    hit_y = best(y, half_h, 1)
    nx = x + (hit_x[0] if hit_x else 0.0)
    ny = y + (hit_y[0] if hit_y else 0.0)

    guides: dict[tuple[str, float], Guide] = {}

    def add(orientation: str, coord: float, lo: float, hi: float) -> None:
        key = (orientation, round(coord, 3))
        if key in guides:
            guides[key].lo = min(guides[key].lo, lo)
            guides[key].hi = max(guides[key].hi, hi)
        else:
            guides[key] = Guide(orientation, coord, lo, hi)

    # Only the *kind* of line that snapped is drawn (centre, or top/bottom):
    # two blocks of equal height also share their edges, and three dashed
    # lines where one explains the jump is clutter.
    for cx, cy, ohw, ohh in others:
        if hit_y:
            mine, theirs = ((0.0, 0.0), (-half_h, -ohh),
                            (half_h, ohh))[hit_y[1]]
            if abs((ny + mine) - (cy + theirs)) < 0.5:
                add("h", cy + theirs,
                    min(nx - half_w, cx - ohw), max(nx + half_w, cx + ohw))
        if hit_x:
            mine, theirs = ((0.0, 0.0), (-half_w, -ohw),
                            (half_w, ohw))[hit_x[1]]
            if abs((nx + mine) - (cx + theirs)) < 0.5:
                add("v", cx + theirs,
                    min(ny - half_h, cy - ohh), max(ny + half_h, cy + ohh))
    return SnapResult(nx, ny, hit_x is not None, hit_y is not None,
                      list(guides.values()))


#: Tiers for :class:`PortCandidate`: lower is preferred.
TIER_WIRED, TIER_CONNECTED, TIER_OTHER = 0, 1, 2


@dataclass
class PortCandidate:
    """
    One pairing of a dragged block's port with a port it could be wired to.

    ``(dx, dy)`` is the dragged port's offset from its block's centre and
    ``(tx, ty)`` the other port's scene position. ``horizontal`` says the wire
    leaves sideways, so what must match is the y coordinate (otherwise x).
    ``tier`` ranks the pairing: an existing wire first, then any port of a
    block already wired to this one, then the rest.
    """
    dx: float
    dy: float
    tx: float
    ty: float
    horizontal: bool = True
    tier: int = TIER_OTHER


def port_snap(x: float, y: float, candidates: list[PortCandidate],
              threshold: float = ALIGN_THRESHOLD) -> SnapResult:
    """
    Pull a block so one of its ports lines up with the port it connects to.

    ``(x, y)`` is the dragged block's centre. Each axis is decided on its own:
    among the candidates within ``threshold`` the best tier wins, then the
    nearest. The result reuses :class:`SnapResult`, with a guide through the
    two ports for each axis that snapped.
    """
    def best(horizontal: bool):
        chosen = None
        for c in candidates:
            if c.horizontal != horizontal:
                continue
            delta = ((c.ty - (y + c.dy)) if horizontal
                     else (c.tx - (x + c.dx)))
            if abs(delta) > threshold:
                continue
            key = (c.tier, abs(delta))
            if chosen is None or key < chosen[0]:
                chosen = (key, delta, c)
        return chosen

    hit_y, hit_x = best(True), best(False)
    nx = x + (hit_x[1] if hit_x else 0.0)
    ny = y + (hit_y[1] if hit_y else 0.0)
    guides: list[Guide] = []
    if hit_y:
        c = hit_y[2]
        a, b = nx + c.dx, c.tx
        guides.append(Guide("h", c.ty, min(a, b), max(a, b)))
    if hit_x:
        c = hit_x[2]
        a, b = ny + c.dy, c.ty
        guides.append(Guide("v", c.tx, min(a, b), max(a, b)))
    return SnapResult(nx, ny, hit_x is not None, hit_y is not None, guides)


def merge_snaps(edge: SnapResult, port: SnapResult) -> SnapResult:
    """Port alignment overrides edge/centre alignment on the axes it took."""
    guides = [g for g in edge.guides
              if not (g.orientation == "h" and port.aligned_y)
              and not (g.orientation == "v" and port.aligned_x)]
    return SnapResult(port.x if port.aligned_x else edge.x,
                      port.y if port.aligned_y else edge.y,
                      edge.aligned_x or port.aligned_x,
                      edge.aligned_y or port.aligned_y,
                      guides + port.guides)


# ──────────────────────────────────────────────────────────────
#  Port
# ──────────────────────────────────────────────────────────────

class PortItem(QGraphicsObject):
    """
    A connection point on a block.

    Clicking one starts a wire; releasing on another finishes it. Inputs are
    hollow squares on the left, outputs solid ones on the right, so the
    direction of a half-drawn wire is never ambiguous.
    """

    def __init__(self, block_id: str, port: str, is_input: bool,
                 parent: QGraphicsItem) -> None:
        super().__init__(parent)
        self.block_id = block_id
        self.port = port
        self.is_input = is_input
        #: Unit vector pointing out of the block, in scene axes: which way a
        #: wire leaves (an output) or arrives from (an input).
        self.direction = QPointF(-1.0 if is_input else 1.0, 0.0)
        self._hover = False
        self._highlight = False
        self.setAcceptHoverEvents(True)
        self.setZValue(3)
        self.setToolTip(f"{block_id}.{port} ({'input' if is_input else 'output'})")

    def boundingRect(self) -> QRectF:
        r = PORT_R + PORT_HIT_MARGIN
        return QRectF(-r, -r, 2 * r, 2 * r)

    def shape(self):
        """
        The clickable area, which is deliberately larger than the dot.

        A 5-pixel circle is a 10-pixel target, and half of it overlaps the
        block body. Widening the *hit* area without widening the mark is the
        difference between "click the port" and "click near the port".
        """
        from PySide6.QtGui import QPainterPath

        path = QPainterPath()
        r = PORT_R + PORT_HIT_MARGIN
        path.addEllipse(QPointF(0, 0), r, r)
        return path

    def scene_pos(self) -> QPointF:
        return self.mapToScene(QPointF(0, 0))

    def set_highlight(self, on: bool) -> None:
        if self._highlight != on:
            self._highlight = on
            self.update()

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.Antialiasing, False)
        active = self._hover or self._highlight
        ink = hover_colour() if active else block_border()
        painter.setPen(QPen(ink, 2.0, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
        painter.setBrush(QBrush(block_bg() if self.is_input else ink))
        r = PORT_R - 0.5 + (1.5 if active else 0)
        painter.drawRect(QRectF(-r, -r, 2 * r, 2 * r))

    def hoverEnterEvent(self, event) -> None:
        self._hover = True
        self.update()

    def hoverLeaveEvent(self, event) -> None:
        self._hover = False
        self.update()


# ──────────────────────────────────────────────────────────────
#  Block
# ──────────────────────────────────────────────────────────────

class BlockItem(QGraphicsObject):
    """A block on the canvas."""

    moved = Signal(str, float, float)      # block_id, x, y
    double_clicked = Signal(str)
    #: The alignment guides to show while this block is dragged; an empty list
    #: when the drag ends or nothing is aligned.
    guides_changed = Signal(list)

    def __init__(self, block, x: float, y: float, rotation: int = 0,
                 flip: bool = False) -> None:
        super().__init__()
        self.block_id = block.block_id
        self.block = block
        #: Quarter turns clockwise, and a left-right mirror applied first.
        self.rotation = int(rotation) % 360
        self.flip = bool(flip)
        self._error: str = ""
        self.setPos(x, y)
        self.setFlags(QGraphicsItem.ItemIsMovable |
                      QGraphicsItem.ItemIsSelectable |
                      QGraphicsItem.ItemSendsGeometryChanges)
        self.setAcceptHoverEvents(True)
        self.setZValue(1)
        self._press_pos = QPointF(x, y)
        #: True between press and release, so programmatic ``setPos`` calls
        #: (rebuilds, undo) are never "helpfully" snapped.
        self._dragging = False
        self._snap_on = True
        self._aligned = (False, False)

        self.ports: dict[tuple[str, bool], PortItem] = {}
        self._build_ports()
        self.setToolTip(f"{block.type_name} — {block.description}")

    # ── geometry ────────────────────────────────────────────────

    def height(self) -> float:
        """The height of the block as drawn unturned, ports down its sides."""
        n = max(len(self.block.inputs), len(self.block.outputs), 1)
        return max(BLOCK_H, 24.0 + 22.0 * n)

    def size(self) -> tuple[float, float]:
        """Width and height on the canvas, after any quarter turn."""
        h = self.height()
        return (h, BLOCK_W) if self.rotation in (90, 270) else (BLOCK_W, h)

    def boundingRect(self) -> QRectF:
        # Room round the body for the selection shadow, and below and beside
        # it for the block id that a shaped block writes under itself.
        w, h = self.size()
        return QRectF(-w / 2 - 30, -h / 2 - 8, w + 60, h + 30)

    def body_rect(self) -> QRectF:
        w, h = self.size()
        return QRectF(-w / 2, -h / 2, w, h)

    def _turn(self, x: float, y: float) -> QPointF:
        """A point of the unturned block, mirrored and turned as this one is."""
        if self.flip:
            x = -x
        for _ in range(self.rotation // 90):
            x, y = -y, x                    # a quarter turn clockwise
        return QPointF(x, y)

    def _build_ports(self) -> None:
        for item in list(self.ports.values()):
            item.setParentItem(None)
        self.ports.clear()
        h = self.height()
        for names, is_input, side in ((self.block.inputs, True, -1.0),
                                      (self.block.outputs, False, 1.0)):
            for i, name in enumerate(names):
                p = PortItem(self.block_id, name, is_input, self)
                p.setPos(self._turn(side * BLOCK_W / 2,
                                    self._port_y(i, len(names), h)))
                p.direction = self._turn(side, 0.0)
                self.ports[(name, is_input)] = p

    @staticmethod
    def _port_y(index: int, count: int, height: float) -> float:
        if count <= 1:
            return 0.0
        span = height - 20.0
        return -span / 2 + span * index / (count - 1)

    def refresh(self) -> None:
        """Rebuild after a parameter change altered the port list or label."""
        self.prepareGeometryChange()
        self._build_ports()
        self.update()

    def set_error(self, message: str) -> None:
        self._error = message
        self.setToolTip(message or
                        f"{self.block.type_name} — {self.block.description}")
        self.update()

    # ── painting ────────────────────────────────────────────────

    def paint(self, painter: QPainter, option, widget=None) -> None:
        # The body is the shape's business (``shapes.py``); the item keeps
        # the geometry, so a shape never moves a port.
        from . import shapes
        selected = bool(option.state & QStyle.State_Selected)
        shapes.shape_for(self.block).paint(painter, self, selected)

    def shape(self) -> QPainterPath:
        """The clickable body: the drawn shape, not the whole box."""
        from . import shapes
        return shapes.shape_for(self.block).hit_area(self)

    def _draw_label(self, painter: QPainter, area: QRectF) -> None:
        """
        The block's title in the sign font, its parameters in the data font.

        A label that is just the type name is a title; anything else
        (``Kp=2 Ki=1``, a transfer function) is data and must keep its case,
        so only the first line of a multi-line label is set as a sign.
        """
        label = self.block.display_label()
        head, _, rest = label.partition(chr(10))
        if not rest and label != self.block.type_name:
            head, rest = "", label
        flags = Qt.AlignHCenter | Qt.TextWordWrap
        sign, data = theme.sign_font(9), theme.data_font(7)
        h_head = QFontMetricsF(sign).height() if head else 0.0
        h_rest = QFontMetricsF(data).boundingRect(
            QRectF(0, 0, area.width(), 1000), flags, rest).height() if rest else 0.0
        top = area.top() + max(0.0, (area.height() - h_head - h_rest) / 2)
        if head:
            painter.setFont(sign)
            painter.drawText(QRectF(area.left(), top, area.width(), h_head),
                             flags, head)
        if rest:
            painter.setFont(data)
            painter.drawText(QRectF(area.left(), top + h_head, area.width(),
                                    h_rest), flags, rest)

    # ── interaction ─────────────────────────────────────────────

    def mousePressEvent(self, event) -> None:
        self._press_pos = self.pos()
        self._dragging = True
        self._snap_on = not (event.modifiers() & Qt.AltModifier)
        self._aligned = (False, False)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        # Alt is read from the event so that holding it *mid-drag* lets go of
        # the alignment, and releasing it snaps back on.
        self._snap_on = not (event.modifiers() & Qt.AltModifier)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        self._dragging = False
        self.guides_changed.emit([])
        # Alignment takes precedence over the grid: snapping an aligned axis
        # to the grid afterwards would throw away exactly the coordinate the
        # guide promised. Only the axes that did not align fall back to it.
        ax, ay = self._aligned
        self._aligned = (False, False)
        new = QPointF(self.pos().x() if ax else snap(self.pos().x()),
                      self.pos().y() if ay else snap(self.pos().y()))
        self.setPos(new)
        if (abs(new.x() - self._press_pos.x()) > 0.01 or
                abs(new.y() - self._press_pos.y()) > 0.01):
            self.moved.emit(self.block_id, new.x(), new.y())

    def mouseDoubleClickEvent(self, event) -> None:
        self.double_clicked.emit(self.block_id)
        event.accept()

    def _port_candidates(self, blocks: list[BlockItem]) -> list[PortCandidate]:
        """Every port of this block paired with each port it could be wired to."""
        wired: set[tuple[str, str, str, str]] = set()
        neighbours: set[str] = set()
        for item in self.scene().items():
            if isinstance(item, WireItem) and item.touches(self.block_id):
                s, d = item.src_port, item.dst_port
                wired.add((s.block_id, s.port, d.block_id, d.port))
                neighbours.update((s.block_id, d.block_id))
        out: list[PortCandidate] = []
        for mine in self.ports.values():
            horizontal = abs(mine.direction.x()) > 0.5
            for other in blocks:
                for theirs in other.ports.values():
                    if theirs.is_input == mine.is_input:
                        continue
                    src, dst = (theirs, mine) if mine.is_input else (mine, theirs)
                    if (src.block_id, src.port, dst.block_id, dst.port) in wired:
                        tier = TIER_WIRED
                    elif other.block_id in neighbours:
                        tier = TIER_CONNECTED
                    else:
                        tier = TIER_OTHER
                    t = theirs.scene_pos()
                    out.append(PortCandidate(mine.pos().x(), mine.pos().y(),
                                             t.x(), t.y(), horizontal, tier))
        return out

    def _aligned_position(self, wanted: QPointF) -> QPointF:
        """Snap the drag's next position onto other blocks' lines."""
        if not self._snap_on:
            self._aligned = (False, False)
            self.guides_changed.emit([])
            return wanted
        # Selected blocks travel with this one, so they are not landmarks:
        # aligning to something that is moving is noise.
        blocks = [o for o in self.scene().items()
                  if isinstance(o, BlockItem) and o is not self
                  and not o.isSelected()]
        others = [(o.pos().x(), o.pos().y(), o.size()[0] / 2,
                   o.size()[1] / 2) for o in blocks]
        w, h = self.size()
        result = align_snap(wanted.x(), wanted.y(), w / 2, h / 2, others)
        result = merge_snaps(result, port_snap(
            wanted.x(), wanted.y(), self._port_candidates(blocks)))
        self._aligned = (result.aligned_x, result.aligned_y)
        self.guides_changed.emit(result.guides)
        return QPointF(result.x, result.y)

    def itemChange(self, change, value):
        if (change == QGraphicsItem.ItemPositionChange and self._dragging
                and self.scene() is not None):
            return self._aligned_position(value)
        if change == QGraphicsItem.ItemPositionHasChanged and self.scene():
            for item in self.scene().items():
                if isinstance(item, WireItem) and item.touches(self.block_id):
                    item.reroute()
        return super().itemChange(change, value)


# ──────────────────────────────────────────────────────────────
#  Wire
# ──────────────────────────────────────────────────────────────

class WireItem(QGraphicsObject):
    """
    An orthogonal wire between two ports.

    Routed with a three-segment Manhattan path when the destination is to the
    right of the source, and a five-segment path that goes *around* the blocks
    when it is to the left — which is every feedback path, so it is worth
    getting right rather than drawing a diagonal through the plant.
    """

    clicked = Signal(object)               # the Connection
    #: The bend was dragged: the connection and its new coordinate.
    bend_moved = Signal(object, float)

    def __init__(self, connection, src_port: PortItem,
                 dst_port: PortItem, bend: float | None = None,
                 label: str = "") -> None:
        super().__init__()
        self.connection = connection
        self.src_port = src_port
        self.dst_port = dst_port
        #: The dragged x of a forward wire's vertical run, or y of a
        #: feedback wire's return run; None to route automatically.
        self.bend = bend
        self.label = label
        self._path = QPainterPath()
        self._axis: str | None = None
        self._hover = False
        self._dragging = False
        self.setAcceptHoverEvents(True)
        self.setFlag(QGraphicsItem.ItemIsSelectable, True)
        self.setZValue(0)
        self.setToolTip(str(connection) + (f"  ({label})" if label else "")
                        + "\nDrag the wire's middle run to move its bend.")
        self.reroute()

    def touches(self, block_id: str) -> bool:
        return block_id in (self.connection.src.block, self.connection.dst.block)

    def reroute(self) -> None:
        self.prepareGeometryChange()
        a = self.src_port.scene_pos()
        b = self.dst_port.scene_pos()
        self._path, self._axis = route(a, self.src_port.direction, b,
                                       self.dst_port.direction, self.bend)
        self.update()
        # The others' dots and breaks depend on where this wire runs.
        for other in self._other_wires():
            other.update()

    def _other_wires(self) -> list[WireItem]:
        scene = self.scene()
        if scene is None:
            return []
        return [i for i in scene.items()
                if isinstance(i, WireItem) and i is not self]

    def points(self) -> list[tuple[float, float]]:
        return polyline(self._path)

    def junctions(self) -> list[tuple[float, float]]:
        """Where this wire parts from the others that leave its port."""
        mine = self.points()
        found = []
        for other in self._other_wires():
            if other.connection.src != self.connection.src:
                continue
            point = split_point(mine, other.points())
            if point is not None and point not in found:
                found.append(point)
        return found

    def gaps(self) -> list[tuple[float, float]]:
        """Where this wire's vertical runs cross other signals."""
        mine = self.points()
        found = []
        for other in self._other_wires():
            if other.connection.src == self.connection.src:
                continue
            found += crossings(mine, other.points())
        return found

    def boundingRect(self) -> QRectF:
        rect = self._path.boundingRect().adjusted(-8, -8, 8, 8)
        if self.label:
            rect = rect.united(self._label_rect().adjusted(-2, -2, 2, 2))
        return rect

    def _label_rect(self) -> QRectF:
        """Where the signal name sits: just above the wire's first run."""
        start = self.src_port.scene_pos()
        width = QFontMetricsF(theme.data_font(7.5)).horizontalAdvance(
            self.label) + 4
        d = self.src_port.direction
        x = start.x() + 8 if d.x() >= 0 else start.x() - 8 - width
        return QRectF(x, start.y() - 16, width, 14)

    def shape(self) -> QPainterPath:
        stroker = QPainterPath()
        stroker.addPath(self._path)
        from PySide6.QtGui import QPainterPathStroker
        s = QPainterPathStroker()
        s.setWidth(10.0)
        return s.createStroke(self._path)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        painter.setRenderHint(QPainter.Antialiasing)
        selected = bool(option.state & QStyle.State_Selected)
        # Hovered wire = edge blue; selected = 3px signal; otherwise 2px ink.
        colour = (hover_colour() if self._hover
                  else wire_colour())
        if selected:
            painter.setPen(QPen(sel_colour(), 6.0, Qt.SolidLine,
                                Qt.FlatCap, Qt.MiterJoin))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(self._path)
        painter.setPen(QPen(colour, 2.0, Qt.SolidLine,
                            Qt.FlatCap, Qt.MiterJoin))
        painter.setBrush(Qt.NoBrush)
        gaps = self.gaps()
        painter.drawPath(_with_gaps(self.points(), gaps) if gaps
                         else self._path)
        _arrow(painter, self._path, colour)
        junctions = self.junctions()
        if junctions:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(colour))
            for x, y in junctions:
                painter.drawEllipse(QPointF(x, y), JUNCTION_RADIUS,
                                    JUNCTION_RADIUS)
        if self.label:
            painter.setFont(theme.data_font(7.5))
            painter.setPen(QPen(block_text()))
            painter.drawText(self._label_rect(), Qt.AlignLeft | Qt.AlignBottom,
                             self.label)

    def hoverEnterEvent(self, event) -> None:
        self._hover = True
        self.update()

    def hoverLeaveEvent(self, event) -> None:
        self._hover = False
        self.update()

    def mousePressEvent(self, event) -> None:
        self.clicked.emit(self.connection)
        super().mousePressEvent(event)
        if event.button() == Qt.LeftButton and self._axis is not None \
                and self._on_bend(event.scenePos()):
            self._dragging = True
            event.accept()

    def _on_bend(self, point: QPointF) -> bool:
        """Whether a click is on the run that the bend moves."""
        n = self._path.elementCount()
        for i in range(1, n):
            p, q = self._path.elementAt(i - 1), self._path.elementAt(i)
            vertical = abs(p.x - q.x) < 0.5
            if (self._axis == "x") != vertical:
                continue
            lo_x, hi_x = sorted((p.x, q.x))
            lo_y, hi_y = sorted((p.y, q.y))
            if lo_x - 6 <= point.x() <= hi_x + 6 and \
                    lo_y - 6 <= point.y() <= hi_y + 6:
                return True
        return False

    def mouseMoveEvent(self, event) -> None:
        if not self._dragging:
            super().mouseMoveEvent(event)
            return
        pos = event.scenePos()
        self.bend = snap(pos.x() if self._axis == "x" else pos.y())
        self.reroute()
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging:
            self._dragging = False
            # A click on the run without a drag leaves the bend unset (the
            # default midpoint); only a real move is an edit.
            if self.bend is not None:
                self.bend_moved.emit(self.connection, float(self.bend))
            event.accept()
            return
        super().mouseReleaseEvent(event)


# ── where wires meet ──
#
# Wires from one output share their first runs and then part: the parting
# point gets a junction dot, as on a printed block diagram. Where two
# *different* signals cross, the vertical run is broken around the
# horizontal one, so a crossing never reads as a connection.

#: The junction dot's radius.
JUNCTION_RADIUS = 3.5
#: Half the break in a vertical run where another signal crosses it.
CROSSING_GAP = 4.0


def polyline(path: QPainterPath) -> list[tuple[float, float]]:
    """A wire's path as its corner points, repeated points dropped."""
    points: list[tuple[float, float]] = []
    for i in range(path.elementCount()):
        e = path.elementAt(i)
        point = (round(e.x, 3), round(e.y, 3))
        if not points or points[-1] != point:
            points.append(point)
    return points


def _unit(p, q) -> tuple[float, float]:
    dx, dy = q[0] - p[0], q[1] - p[1]
    length = (dx * dx + dy * dy) ** 0.5
    return (dx / length, dy / length) if length else (0.0, 0.0)


def split_point(p: list, q: list) -> tuple[float, float] | None:
    """
    Where two wires that leave the same port part, or None when they part
    at the port itself (or one is a stretch of the other).
    """
    if not p or not q or p[0] != q[0]:
        return None
    here = p[0]
    i = j = 0
    while i + 1 < len(p) and j + 1 < len(q):
        du, dv = _unit(here, p[i + 1]), _unit(here, q[j + 1])
        if du == (0.0, 0.0):
            i += 1
            continue
        if dv == (0.0, 0.0):
            j += 1
            continue
        if abs(du[0] - dv[0]) > 1e-6 or abs(du[1] - dv[1]) > 1e-6:
            break
        rest_p = abs(p[i + 1][0] - here[0]) + abs(p[i + 1][1] - here[1])
        rest_q = abs(q[j + 1][0] - here[0]) + abs(q[j + 1][1] - here[1])
        step = min(rest_p, rest_q)
        here = (round(here[0] + du[0] * step, 3),
                round(here[1] + du[1] * step, 3))
        if here == p[i + 1]:
            i += 1
        if here == q[j + 1]:
            j += 1
    else:
        return None                 # one ran out: no parting to mark
    return None if here == p[0] else here


def crossings(mine: list, other: list) -> list[tuple[float, float]]:
    """
    Where a horizontal run of ``other`` crosses a vertical run of ``mine``,
    away from both runs' ends (a corner on the other's line is a touch, not
    a crossing).
    """
    found = []
    margin = CROSSING_GAP + 2.0
    for a, b in zip(mine, mine[1:], strict=False):
        if abs(a[0] - b[0]) > 1e-6:
            continue                                    # not vertical
        x = a[0]
        lo_y, hi_y = sorted((a[1], b[1]))
        for c, d in zip(other, other[1:], strict=False):
            if abs(c[1] - d[1]) > 1e-6:
                continue                                # not horizontal
            y = c[1]
            lo_x, hi_x = sorted((c[0], d[0]))
            if lo_x + 1.0 < x < hi_x - 1.0 and \
                    lo_y + margin < y < hi_y - margin:
                found.append((x, y))
    return found


def _with_gaps(points: list, gaps: list) -> QPainterPath:
    """``points`` as a path, each vertical run broken around ``gaps``."""
    path = QPainterPath()
    if not points:
        return path
    path.moveTo(*points[0])
    for a, b in zip(points, points[1:], strict=False):
        cuts = sorted((g for g in gaps if abs(g[0] - a[0]) < 1e-6
                       and abs(a[0] - b[0]) < 1e-6
                       and min(a[1], b[1]) < g[1] < max(a[1], b[1])),
                      key=lambda g: g[1], reverse=b[1] < a[1])
        down = 1.0 if b[1] >= a[1] else -1.0
        for g in cuts:
            path.lineTo(a[0], g[1] - down * CROSSING_GAP)
            path.moveTo(a[0], g[1] + down * CROSSING_GAP)
        path.lineTo(*b)
    return path


def _manhattan(a: QPointF, b: QPointF) -> QPainterPath:
    """Orthogonal route from a right-facing output to a left-facing input."""
    return route(a, QPointF(1, 0), b, QPointF(-1, 0))[0]


def route(a: QPointF, a_dir: QPointF, b: QPointF, b_dir: QPointF,
          bend: float | None = None) -> tuple[QPainterPath, str | None]:
    """
    An orthogonal route from an output port to an input port, and the axis
    its movable run moves along (``"x"``, ``"y"``, or None for an L-shape).

    ``a_dir`` points out of the source block, ``b_dir`` out of the
    destination; for unturned blocks they are right and left. A wire whose
    destination lies ahead takes the three-run route, its vertical run at
    ``bend`` (the midpoint by default). One that has to turn back — every
    feedback path — leaves, drops below both blocks (to ``bend``) and comes
    round: a straight diagonal would cut through whatever sits between the
    two, which for a control loop is the plant. A port facing up or down
    gets an L-shape.
    """
    path = QPainterPath(a)
    stub = 18.0
    p1 = QPointF(a.x() + a_dir.x() * stub, a.y() + a_dir.y() * stub)
    p2 = QPointF(b.x() + b_dir.x() * stub, b.y() + b_dir.y() * stub)
    horizontal = abs(a_dir.y()) < 0.5 and abs(b_dir.y()) < 0.5
    opposed = horizontal and a_dir.x() * b_dir.x() < 0
    ahead = (b.x() - a.x()) * a_dir.x()
    if opposed and ahead > 4.0:
        # Any wire that goes forward takes the direct route, however short:
        # blocks 30 px apart used to get the feedback detour, which drew a
        # loop between two neighbours on the demo model.
        mid = bend if bend is not None else (a.x() + b.x()) / 2
        path.lineTo(mid, a.y())
        path.lineTo(mid, b.y())
        path.lineTo(b)
        return path, "x"
    if horizontal:
        drop = bend if bend is not None else max(a.y(), b.y()) + 55.0
        path.lineTo(p1)
        path.lineTo(p1.x(), drop)
        path.lineTo(p2.x(), drop)
        path.lineTo(p2)
        path.lineTo(b)
        return path, "y"
    path.lineTo(p1)
    if abs(a_dir.y()) < 0.5:
        path.lineTo(p2.x(), p1.y())
    else:
        path.lineTo(p1.x(), p2.y())
    path.lineTo(p2)
    path.lineTo(b)
    return path, None


# ──────────────────────────────────────────────────────────────
#  Annotation
# ──────────────────────────────────────────────────────────────

class AnnotationItem(QGraphicsObject):
    """
    A text note on the diagram: moved by dragging, edited by double-click.

    Like the other items it holds only an index into the model's
    ``annotations``; every change goes back through an undoable command.
    """

    moved = Signal(int, float, float)
    double_clicked = Signal(int)

    def __init__(self, index: int, text: str, x: float, y: float) -> None:
        super().__init__()
        self.index = index
        self._text = QGraphicsSimpleTextItem(text, self)
        self._text.setFont(theme.data_font(9))
        self._text.setBrush(QBrush(block_text()))
        self.setPos(x, y)
        self._press = QPointF(x, y)
        self.setFlags(QGraphicsItem.ItemIsMovable |
                      QGraphicsItem.ItemIsSelectable)
        self.setZValue(2)
        self.setToolTip("A note. Double-click to edit it, drag to move it.")

    @property
    def text(self) -> str:
        return self._text.text()

    def boundingRect(self) -> QRectF:
        return self._text.boundingRect().adjusted(-4, -2, 4, 2)

    def paint(self, painter: QPainter, option, widget=None) -> None:
        if option.state & QStyle.State_Selected:
            painter.setPen(QPen(sel_colour(), 2.0, Qt.DashLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self.boundingRect())

    def mousePressEvent(self, event) -> None:
        self._press = self.pos()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        new = QPointF(snap(self.pos().x()), snap(self.pos().y()))
        self.setPos(new)
        if (new - self._press).manhattanLength() > 0.01:
            self.moved.emit(self.index, new.x(), new.y())

    def mouseDoubleClickEvent(self, event) -> None:
        self.double_clicked.emit(self.index)
        event.accept()


def _arrow(painter: QPainter, path: QPainterPath, colour: QColor,
           size: float = 8.0) -> None:
    """Arrowhead at the end of the path, aimed along its last segment."""
    n = path.elementCount()
    if n < 2:
        return
    end = path.elementAt(n - 1)
    prev = path.elementAt(n - 2)
    dx, dy = end.x - prev.x, end.y - prev.y
    length = math.hypot(dx, dy)
    if length < 1e-6:
        return
    ux, uy = dx / length, dy / length
    tip = QPointF(end.x, end.y)
    base = QPointF(tip.x() - ux * size, tip.y() - uy * size)
    left = QPointF(base.x() - uy * size * 0.45, base.y() + ux * size * 0.45)
    right = QPointF(base.x() + uy * size * 0.45, base.y() - ux * size * 0.45)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(colour))
    painter.drawPolygon(QPolygonF([tip, left, right]))


def add_diagram(scene, model) -> tuple[dict[str, BlockItem], list[WireItem]]:
    """
    Put ``model``'s blocks and wires into ``scene``; its notes are left out.

    The canvas adds the notes itself and connects every item's signals; a
    picture of the diagram (the Start page's example cards) needs neither,
    so it calls this on a scene of its own, with no view.
    """
    blocks: dict[str, BlockItem] = {}
    wires: list[WireItem] = []
    for block in model:
        place = model.placement(block.block_id)
        item = BlockItem(block, place.x, place.y, place.rotation, place.flip)
        scene.addItem(item)
        blocks[block.block_id] = item
    for conn in model.connections:
        src_block = blocks.get(conn.src.block)
        dst_block = blocks.get(conn.dst.block)
        src = src_block.ports.get((conn.src.port, False)) if src_block else None
        dst = dst_block.ports.get((conn.dst.port, True)) if dst_block else None
        if src is None or dst is None:
            continue
        wire = WireItem(conn, src, dst, bend=model.bends.get(str(conn)),
                        label=model.signal_names.get(str(conn.src), ""))
        scene.addItem(wire)
        wires.append(wire)
    return blocks, wires
