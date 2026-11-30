"""
Python's cyclic garbage collection, run only where Qt is not in the middle
of anything: from the GUI thread's event loop.

Left automatic, a collection starts whenever enough objects have been
allocated, on whichever thread allocates, at any point of that thread's
work. A cycle it frees can hold the last reference to a widget that Python
owns: a pyqtgraph plot's context menu (a parentless top-level ``QMenu``
owned by its Python object), a pane taken out of its grid with
``setParent(None)``. The collector deletes such a widget there and then,
while Qt or PySide may still hold a pointer to it: mid-paint, mid-event, or
while PySide turns ``QApplication.topLevelWidgets()`` into a Python list.
That last one was caught in the act (2026-11-30, a parallel test run): a
generation-1 collection started inside the conversion and freed 1471
objects, and the conversion then died with heap corruption (0xc0000374)
in ``PySide::getWrapperForQObject``, freeing a property copy of a listed
widget. With collection off for that call, the same run passed. On a worker thread the
same deletion happens off the GUI thread altogether (the solver thread did,
before :func:`evans.ui.sim.sim_tab._pause_gc`).

So :func:`install` switches automatic collection off and a timer collects on
the GUI thread when the allocation counts say a collection is due, exactly
as the automatic collector would have, only at a moment when no Qt call is
under way. Reference counting still frees almost everything at once; only
cycles wait for the timer.
"""

from __future__ import annotations

import gc

#: How often the GUI thread checks whether a collection is due.
INTERVAL_MS = 500

_STATE: dict = {"timer": None, "managed": False}


def install(app=None, *, timer: bool = True) -> None:
    """
    Turn automatic collection off; collect from a GUI-thread timer instead.

    ``timer=False`` is for a process with no event loop (the test suite,
    the self-test), which calls :func:`collect_if_due` at its own safe
    moments. Calling it again is harmless.
    """
    gc.disable()
    _STATE["managed"] = True
    if timer and _STATE["timer"] is None:
        from PySide6.QtCore import QCoreApplication, QTimer
        owner = app or QCoreApplication.instance()
        clock = QTimer(owner)
        clock.setInterval(INTERVAL_MS)
        clock.timeout.connect(collect_if_due)
        clock.start()
        _STATE["timer"] = clock


def managed() -> bool:
    """Whether collection is run by :func:`collect_if_due` rather than Python."""
    return _STATE["managed"]


def collect_if_due() -> int:
    """
    Collect the generations Python would have collected by now.

    The same rule as the automatic collector: generation 0 once its count
    passes the first threshold, an older one when its count passes its
    own. Returns the number of objects freed. Call it on the GUI thread only,
    and only where no Qt call is in progress.
    """
    t0, t1, t2 = gc.get_threshold()
    c0, c1, c2 = gc.get_count()
    if t0 <= 0 or c0 <= t0:
        return 0
    if c1 > t1:
        return gc.collect(2 if c2 > t2 else 1)
    return gc.collect(0)
