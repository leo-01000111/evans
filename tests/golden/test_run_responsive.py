"""
A running simulation must not freeze the window (R6d).

The solver is pure Python on a worker thread, so it competes with the UI
thread for the GIL. At the interpreter's default 5 ms switch interval the UI
thread was starved for seconds at a time; the Model tab shortens the interval
for the length of a run and puts it back after.

Only the setting is tested. A test of the stall itself was tried and removed
(2026-11-23): it did not fail without the fix on a 300 s run, and inside the
full suite the first heartbeat swallowed 13 to 18 s of work that earlier tests'
windows had left queued.
"""

from __future__ import annotations

import sys
import time

import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

import evans.ui.sim.sim_tab as sim_tab
from evans.ui.sim.sim_tab import RUN_SWITCH_INTERVAL, SimTab


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def tab(app):
    widget = SimTab()
    yield widget
    widget.shutdown()
    widget.deleteLater()


@pytest.fixture
def automatic_gc(monkeypatch):
    """
    Automatic collection on, as without ``evans.ui.collector`` (the suite
    and the app run with it off): the case the run's own pause is for.
    """
    import gc

    from evans.ui import collector
    monkeypatch.setitem(collector._STATE, "managed", False)
    was = gc.isenabled()
    gc.enable()
    yield
    if not was:
        gc.disable()


def _busy_solver(seconds: float):
    """A stand-in for ``simulate``: pure-Python work for a while."""
    def run(model, progress=None, **options):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            sum(i * i for i in range(200))
        return object()
    return run


def test_the_switch_interval_is_shortened_for_a_run_and_restored(tab, monkeypatch):
    before = sys.getswitchinterval()
    seen = []
    solver = _busy_solver(0.3)

    def spy(model, progress=None, **options):
        seen.append(sys.getswitchinterval())
        return solver(model, progress, **options)

    monkeypatch.setattr(sim_tab, "simulate", spy)
    monkeypatch.setattr(tab, "_on_finished", lambda result: tab._teardown_thread())
    loop = QEventLoop()
    done = QTimer()
    done.timeout.connect(lambda: loop.quit() if tab._thread is None else None)
    done.start(5)
    tab.run_simulation()
    loop.exec()
    done.stop()
    assert seen == [RUN_SWITCH_INTERVAL]
    assert sys.getswitchinterval() == before


def test_a_tab_deleted_mid_run_does_not_destroy_the_running_thread(
        app, monkeypatch, automatic_gc):
    """
    The solver thread used to be the tab's child, and the teardown gave up on
    it after 2 s. A tab deleted while a slow step ran destroyed a running
    QThread: Qt aborts then (heap corruption on Windows CI, 2026-11-30). The
    thread now lives in ``_LIVE`` until it has finished.
    """
    from PySide6.QtCore import QCoreApplication, QEvent

    monkeypatch.setattr(sim_tab, "simulate", _busy_solver(5.0))
    widget = SimTab()
    widget.run_simulation()
    thread = widget._thread
    assert (thread, widget._worker) in sim_tab._LIVE
    assert thread.parent() is None
    widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert thread.isRunning()                 # deleted tab, thread untouched
    thread.wait(30_000)
    app.processEvents()                       # the queued reap, as in the app
    assert not any(t is thread for t, _ in sim_tab._LIVE)
    import gc
    assert gc.isenabled()                     # back on, with no tab to do it


def test_automatic_collection_pauses_for_a_run(tab, monkeypatch, automatic_gc):
    """No collection on the solver thread: it could free GUI-thread Qt objects."""
    import gc

    seen = []
    solver = _busy_solver(0.2)

    def spy(model, progress=None, **options):
        seen.append(gc.isenabled())
        return solver(model, progress, **options)

    monkeypatch.setattr(sim_tab, "simulate", spy)
    monkeypatch.setattr(tab, "_on_finished", lambda result: tab._teardown_thread())
    assert gc.isenabled()
    loop = QEventLoop()
    done = QTimer()
    done.timeout.connect(lambda: loop.quit() if tab._thread is None else None)
    done.start(5)
    tab.run_simulation()
    loop.exec()
    done.stop()
    assert seen == [False]
    # Collection resumes when the last run anywhere has ended. On a slow
    # machine an earlier file's run can still be finishing (Linux CI,
    # 2026-11-30): wait for every live run, then let the reaper act.
    for thread, _ in list(sim_tab._LIVE):
        thread.wait(30_000)
    QApplication.processEvents()
    assert gc.isenabled()


def test_a_run_leaves_managed_collection_alone(tab, monkeypatch):
    """
    With ``evans.ui.collector`` in charge (the app, the suite), automatic
    collection is already off: a run neither collects at its start (inside
    the click that started it) nor switches automatic collection back on.
    """
    import gc

    from evans.ui import collector
    assert collector.managed() and not gc.isenabled()
    collections = []
    monkeypatch.setattr(sim_tab.gc, "collect",
                        lambda *a: collections.append(a) or 0)
    seen = []
    solver = _busy_solver(0.2)

    def spy(model, progress=None, **options):
        seen.append(gc.isenabled())
        return solver(model, progress, **options)

    monkeypatch.setattr(sim_tab, "simulate", spy)
    monkeypatch.setattr(tab, "_on_finished", lambda result: tab._teardown_thread())
    loop = QEventLoop()
    done = QTimer()
    done.timeout.connect(lambda: loop.quit() if tab._thread is None else None)
    done.start(5)
    tab.run_simulation()
    loop.exec()
    done.stop()
    assert seen == [False]
    assert not gc.isenabled()
    assert collections == []
