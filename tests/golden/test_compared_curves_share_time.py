"""
Curves compared in one analysis pane end at the same time.

A hand check saw T on G = 1/(s+1) with G compared end at 5 s while T ran to
5.5 s. Every time-domain response kind draws on one shared grid, from the
longest auto horizon among the plotted systems.
"""

from __future__ import annotations

import control as ctl
import numpy as np
import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtWidgets import QApplication

from evans.core.architecture import CourseArchitecture
from evans.core.collection import SystemCollection
from evans.core.timeresp import _auto_tspan
from evans.core.viewer import Characteristic, ResponseKind, compute
from evans.ui.panes import PaneGrid

TIME_KINDS = (ResponseKind.STEP, ResponseKind.IMPULSE, ResponseKind.RAMP)
SYSTEMS = [
    ctl.tf([1], [1, 1]),
    ctl.tf([1], [1, 2]),
    ctl.tf([1], [1, 1, 0]),
    ctl.tf([1], [1, -1]),
]


@pytest.mark.parametrize("kind", TIME_KINDS)
def test_compared_curves_share_one_time_grid(kind):
    collection = SystemCollection()
    for index, tf in enumerate(SYSTEMS[:2]):
        collection.add(f"s{index}", tf)
    data = compute(collection, kind, set(Characteristic))
    ends = {round(float(c.x[-1]), 9) for c in data.curves}
    assert len(ends) == 1
    longest = max(float(_auto_tspan(tf)[-1]) for tf in SYSTEMS[:2])
    assert next(iter(ends)) == pytest.approx(longest)


def test_step_characteristics_stay_each_curves_own():
    collection = SystemCollection()
    collection.add("fast", ctl.tf([1], [1, 10]))
    collection.add("slow", ctl.tf([1], [1, 1]))
    data = compute(collection, ResponseKind.STEP, set(Characteristic))
    ts = {m.name: m.x for m in data.marks if "settling" in m.label.lower()
          or m.label.lower().startswith("ts")}
    assert set(ts) == {"fast", "slow"}, [m.label for m in data.marks]
    # Settling times of 1/(s+a) are about 4/a: 0.4 s and 4 s, not equal.
    assert ts["fast"] == pytest.approx(0.4, rel=0.2)
    assert ts["slow"] == pytest.approx(4.0, rel=0.2)


@pytest.mark.parametrize("key", ["step", "impulse", "ramp"])
def test_pane_compare_ends_together(key):
    QApplication.instance() or QApplication([])
    arch = CourseArchitecture(G=ctl.tf([1], [1, 1]))
    grid = PaneGrid(arch)
    grid.set_layout_size(1, keys=(key,))
    pane = grid.panes[0]
    pane.set_compare([("loop", "PLANT")])
    ends = [float(np.asarray(item.getData()[0])[-1])
            for item in pane._content._live.items]
    assert len(ends) >= 2
    assert max(ends) == pytest.approx(min(ends))
