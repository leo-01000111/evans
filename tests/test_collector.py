"""
Garbage collection only from the GUI thread's event loop (``evans.ui.collector``).

An automatic collection could start anywhere, delete a widget that Python
owned while Qt or PySide still used it, and corrupt the heap (it did, inside
PySide's conversion of ``QApplication.topLevelWidgets()``, 2026-11-30).
"""

from __future__ import annotations

import gc
import weakref

import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from evans.ui import collector


class _Cycle:
    def __init__(self) -> None:
        self.me = self


@pytest.fixture
def thresholds():
    """Set the collector's thresholds for one test, then put them back."""
    saved = gc.get_threshold()
    yield gc.set_threshold
    gc.set_threshold(*saved)


def test_the_suite_runs_with_automatic_collection_off():
    assert collector.managed()
    assert not gc.isenabled()


def test_garbage_that_is_due_is_collected(thresholds):
    thresholds(1, 10, 10)
    cycle = _Cycle()
    alive = weakref.ref(cycle)
    del cycle
    _ = [[] for _ in range(10)]               # past the first threshold
    assert alive() is not None                # nothing collected it yet
    assert collector.collect_if_due() > 0
    assert alive() is None


def test_nothing_is_collected_before_it_is_due(thresholds):
    gc.collect()
    thresholds(1_000_000, 10, 10)
    cycle = _Cycle()
    alive = weakref.ref(cycle)
    del cycle
    assert collector.collect_if_due() == 0
    assert alive() is not None
    gc.collect()


def test_the_app_collects_from_its_event_loop(thresholds, monkeypatch):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setitem(collector._STATE, "timer", None)
    collector.install(app)
    clock = collector._STATE["timer"]
    try:
        assert clock is not None and clock.isActive()
        assert clock.interval() == collector.INTERVAL_MS
        assert not gc.isenabled()
        thresholds(1, 10, 10)
        cycle = _Cycle()
        alive = weakref.ref(cycle)
        del cycle
        _ = [[] for _ in range(10)]
        QTest.qWait(collector.INTERVAL_MS * 3)
        assert alive() is None
    finally:
        clock.stop()
        clock.deleteLater()
