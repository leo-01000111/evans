"""
Errors nothing caught: shown to the user and kept in a log file.

Qt reports an exception raised in a slot to ``sys.excepthook``, whose default
prints to a console the installed app does not have, so a failed command
looked like nothing had happened. :func:`install` writes the traceback to
``evans.log`` beside the recovery folder and says what failed.
"""

from __future__ import annotations

import sys
import threading
import time
import traceback
from pathlib import Path

#: The log starts again past this size.
MAX_BYTES = 1_000_000

_SHOWING = False


def log_path() -> Path:
    from .recovery import default_root
    return default_root().parent / "evans.log"


def record(kind, value, tb) -> Path | None:
    """Append a traceback to the log; None if it cannot be written."""
    from .. import __version__
    path = log_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        big = path.exists() and path.stat().st_size > MAX_BYTES
        with open(path, "w" if big else "a", encoding="utf-8") as out:
            out.write(f"\n{time.strftime('%Y-%m-%d %H:%M:%S')}  Evans "
                      f"{__version__}\n")
            out.write("".join(traceback.format_exception(kind, value, tb)))
    except OSError:
        return None
    return path


def message(value: BaseException, path: Path | None) -> str:
    said = str(value).strip().splitlines()
    text = f"{type(value).__name__}: {said[0]}" if said else type(value).__name__
    where = f"\n\nThe details are in {path}" if path is not None else ""
    return ("The last action did not finish. Your documents are still open; "
            f"save them before going on.\n\n{text}{where}")


def _show(text: str) -> None:
    from PySide6.QtWidgets import QApplication, QMessageBox
    QMessageBox.warning(QApplication.activeWindow(), "Something went wrong",
                        text)


def install() -> None:
    """Take over ``sys.excepthook``; threads are logged, not shown."""
    def hook(kind, value, tb) -> None:
        global _SHOWING
        if issubclass(kind, KeyboardInterrupt):
            sys.__excepthook__(kind, value, tb)
            return
        path = record(kind, value, tb)
        if sys.__stderr__ is not None:
            sys.__excepthook__(kind, value, tb)
        # One at a time: a failing timer must not stack up dialogs.
        if _SHOWING or threading.current_thread() is not threading.main_thread():
            return
        _SHOWING = True
        try:
            _show(message(value, path))
        finally:
            _SHOWING = False

    sys.excepthook = hook
    threading.excepthook = lambda args: record(
        args.exc_type, args.exc_value, args.exc_traceback)
