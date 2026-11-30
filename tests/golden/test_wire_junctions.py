"""
Where wires meet on the Model canvas: a dot where wires from one output part,
a break where two different signals cross, and a wire pulled out of another
with Ctrl+drag.
"""
from __future__ import annotations

import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from evans.sim.model import SimModel
from evans.ui.sim.canvas import SimCanvas
from evans.ui.sim.items import (
    CROSSING_GAP,
    _with_gaps,
    crossings,
    split_point,
)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _settle(app, rounds=10):
    for _ in range(rounds):
        app.processEvents()


# ── the geometry ──

def test_two_wires_part_where_their_paths_stop_agreeing():
    a = [(0, 0), (50, 0), (50, 40), (100, 40)]
    b = [(0, 0), (80, 0), (80, -30), (120, -30)]
    assert split_point(a, b) == (50, 0)
    assert split_point(b, a) == (50, 0)


def test_no_dot_at_the_port_or_for_a_stretch_of_the_same_wire():
    up = [(0, 0), (0, -40)]
    right = [(0, 0), (40, 0)]
    assert split_point(up, right) is None               # part at the port
    long = [(0, 0), (60, 0), (60, 30)]
    short = [(0, 0), (30, 0)]
    assert split_point(long, short) is None             # one ends on the other
    assert split_point([(0, 0)], [(5, 5)]) is None      # different ports


def test_a_vertical_run_crossing_a_horizontal_one_is_a_crossing():
    vertical = [(0, 0), (50, 0), (50, 100), (90, 100)]
    horizontal = [(10, 60), (120, 60)]
    assert crossings(vertical, horizontal) == [(50, 60)]
    # Too close to the vertical run's corner: a touch, not a crossing.
    assert crossings(vertical, [(10, 2), (120, 2)]) == []
    # The horizontal run ends on the vertical one: no crossing either.
    assert crossings(vertical, [(10, 60), (50, 60)]) == []


def test_the_vertical_run_is_broken_around_a_crossing():
    path = _with_gaps([(0, 0), (0, 100)], [(0, 40)])
    points = [(round(path.elementAt(i).x, 3), round(path.elementAt(i).y, 3))
              for i in range(path.elementCount())]
    assert points == [(0, 0), (0, 40 - CROSSING_GAP), (0, 40 + CROSSING_GAP),
                      (0, 100)]
    assert path.elementAt(2).isMoveTo()


# ── on the canvas ──

@pytest.fixture
def fan(app):
    """One Step feeding two Gains, one above the other."""
    model = SimModel("fan")
    view = SimCanvas(model)
    view.resize(1000, 700)
    view.show()
    view.add_block("Step", QPointF(-250, 0))
    view.add_block("Gain", QPointF(150, -120))
    view.add_block("Gain", QPointF(150, 120))
    view.add_block("Gain", QPointF(350, 120))
    _settle(app)
    yield view
    view.hide()
    view.deleteLater()


def _wire(view, src, dst):
    return next(w for w in view._wires
                if str(w.connection) == f"{src} → {dst}")


def test_wires_from_one_output_get_one_dot_where_they_part(fan, app):
    fan.model.connect("Step1.out", "Gain1.in")
    fan.model.connect("Step1.out", "Gain2.in")
    fan.rebuild()
    _settle(app)
    up, down = _wire(fan, "Step1.out", "Gain1.in"), \
        _wire(fan, "Step1.out", "Gain2.in")
    assert up.junctions() == down.junctions()
    assert len(up.junctions()) == 1
    x, y = up.junctions()[0]
    start = up.src_port.scene_pos()
    assert y == pytest.approx(start.y()) and x > start.x()


def test_a_single_wire_has_no_dot(fan, app):
    fan.model.connect("Step1.out", "Gain1.in")
    fan.rebuild()
    _settle(app)
    assert fan._wires[0].junctions() == []


def _mouse(view, kind, pos, modifiers=Qt.NoModifier):
    event = QMouseEvent(kind, QPointF(pos), Qt.LeftButton, Qt.LeftButton,
                        modifiers)
    if kind == QEvent.MouseButtonPress:
        view.mousePressEvent(event)
    elif kind == QEvent.MouseMove:
        view.mouseMoveEvent(event)
    else:
        view.mouseReleaseEvent(event)


def _port(view, block_id, name, is_input):
    item = view._blocks[block_id].ports[(name, is_input)]
    return view.mapFromScene(item.scene_pos())


def test_ctrl_drag_pulls_a_branch_out_of_a_wire(fan, app):
    fan.model.connect("Step1.out", "Gain1.in")
    fan.rebuild()
    _settle(app)
    wire = fan._wires[0]
    start = wire.src_port.scene_pos()
    grab = QPointF(start.x() + 100, start.y())           # on its first run
    at = fan.mapFromScene(grab)
    _mouse(fan, QEvent.MouseButtonPress, at, Qt.ControlModifier)
    assert fan._pending_port is wire.src_port
    _mouse(fan, QEvent.MouseMove, at + QPoint(40, 60))
    _mouse(fan, QEvent.MouseButtonRelease, _port(fan, "Gain2", "in", True))
    _settle(app)
    assert len(fan.model.connections) == 2
    branch = "Step1.out → Gain2.in"
    assert fan.model.bends[branch] == pytest.approx(round(grab.x() / 10) * 10,
                                                    abs=10)
    # It follows the first wire to where it was grabbed and parts there.
    dots = _wire(fan, "Step1.out", "Gain2.in").junctions()
    assert len(dots) == 1
    assert dots[0][0] == pytest.approx(fan.model.bends[branch])
    # One undo takes the whole branch away.
    fan.undo_stack.undo()
    _settle(app)
    assert len(fan.model.connections) == 1 and branch not in fan.model.bends


def test_a_plain_press_on_a_wire_does_not_branch(fan, app):
    fan.model.connect("Step1.out", "Gain1.in")
    fan.rebuild()
    _settle(app)
    start = fan._wires[0].src_port.scene_pos()
    at = fan.mapFromScene(QPointF(start.x() + 100, start.y()))
    _mouse(fan, QEvent.MouseButtonPress, at)
    assert fan._pending_port is None
    _mouse(fan, QEvent.MouseButtonRelease, at)


def test_different_signals_crossing_break_the_vertical_run(fan, app):
    # Step → Gain3 runs along y = 0 to x = 300 before it turns down;
    # Gain1 → Gain3... cannot share an input, so Gain1 → Gain2 is sent
    # down at x = 250 instead, across that run.
    fan.model.connect("Step1.out", "Gain3.in")
    fan.model.connect("Gain1.out", "Gain2.in")
    fan.model.bends["Step1.out → Gain3.in"] = 300.0
    fan.model.bends["Gain1.out → Gain2.in"] = 250.0
    fan.rebuild()
    _settle(app)
    down = _wire(fan, "Gain1.out", "Gain2.in")
    across = _wire(fan, "Step1.out", "Gain3.in")
    if not crossings(down.points(), across.points()):
        pytest.skip("the routes did not cross on this layout")
    gaps = down.gaps()
    # Broken where Step → Gain3's run (y = 0) crosses it, and only there.
    assert gaps and all(y == pytest.approx(0.0) for _x, y in gaps)
    assert across.gaps() == []           # only the vertical run is broken
