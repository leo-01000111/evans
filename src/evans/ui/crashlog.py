"""
What went wrong, kept in a log file and shown to the user.

Qt reports an exception raised in a slot to ``sys.excepthook``, whose default
prints to a console the installed app does not have, so a failed command
looked like nothing had happened. :func:`install` writes the traceback to
``evans.log`` beside the recovery folder and says what failed. Errors the
panels catch and show themselves (:mod:`evans.ui.guard`) go to the same file.

:func:`start_session` adds one line about the system per start, and has
Python write a hard crash inside Qt to ``evans-crash.log``; the next start
moves that into the log. Nothing here leaves the machine: Help ▸ Report a
problem shows :func:`report_text` for the user to copy.
"""

from __future__ import annotations

import faulthandler
import logging
import re
import sys
import threading
import time
import traceback
from pathlib import Path

#: Past this size the log becomes the previous one and a new one starts.
MAX_BYTES = 1_000_000
#: The same error again within this many seconds is not written twice: a
#: redraw that fails, fails on every mouse move.
REPEAT_SECONDS = 60.0
#: How much of one error a report quotes, from its end.
MAX_QUOTED = 4000

_SHOWING = False
_LOCK = threading.Lock()
_LAST: tuple[str, float] = ("", 0.0)
#: Open for as long as Evans runs: faulthandler writes to its descriptor.
_CRASH_FILE = None


def log_path() -> Path:
    from .recovery import default_root
    return default_root().parent / "evans.log"


def previous_path() -> Path:
    return log_path().with_name("evans.previous.log")


def crash_path() -> Path:
    return log_path().with_name("evans-crash.log")


def _append(text: str, note: str = "") -> Path | None:
    """One entry in the log; None if it cannot be written."""
    from .. import __version__
    global _LAST
    path = log_path()
    with _LOCK:
        if text and text == _LAST[0] \
                and time.monotonic() - _LAST[1] < REPEAT_SECONDS:
            return path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size > MAX_BYTES:
                path.replace(previous_path())
            with open(path, "a", encoding="utf-8", errors="replace") as out:
                out.write(f"\n{time.strftime('%Y-%m-%d %H:%M:%S')}  Evans "
                          f"{__version__}{note}\n{text}")
        except OSError:
            return None
        _LAST = (text, time.monotonic())
    return path


def record(kind, value, tb) -> Path | None:
    """Append a traceback to the log; None if it cannot be written."""
    return _append("".join(traceback.format_exception(kind, value, tb)))


class _LogFile(logging.Handler):
    """The ``evans`` logger's way into the log file."""

    def emit(self, entry: logging.LogRecord) -> None:
        try:
            _append(self.format(entry) + "\n")
        except Exception:                                 # noqa: BLE001
            self.handleError(entry)


# ── a session ─────────────────────────────────────────────────

def system_details() -> str:
    """The system, Qt and the screens, in one line; nothing about the user."""
    from PySide6.QtCore import QSysInfo, qVersion
    from PySide6.QtGui import QGuiApplication
    parts = [f"{QSysInfo.prettyProductName()} "
             f"({QSysInfo.kernelVersion()}, {QSysInfo.currentCpuArchitecture()})",
             "installed app" if getattr(sys, "frozen", False)
             else f"Python {sys.version.split()[0]}",
             f"Qt {qVersion()}"]
    if QGuiApplication.instance() is not None:
        for screen in QGuiApplication.screens():
            size, ratio = screen.size(), screen.devicePixelRatio()
            parts.append(f"screen {size.width()}x{size.height()} "
                         f"at {ratio * 100:.0f}%")
    return ", ".join(parts)


def start_session() -> None:
    """Note this start and its system, and watch for hard crashes."""
    global _CRASH_FILE
    path = crash_path()
    try:
        left = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        left = ""
    if left:
        _append(f"{left}\n", "  crash report of an earlier session")
    _append("", f"  started on {system_details()}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        _CRASH_FILE = open(path, "a", encoding="utf-8")   # noqa: SIM115
        faulthandler.enable(_CRASH_FILE)
    except OSError:
        pass


# ── a report ──────────────────────────────────────────────────

_ENTRY = re.compile(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d  Evans .*$", re.M)


def last_errors(count: int = 3) -> list[str]:
    """The newest errors in the log, newest first and each one once; starts
    are not errors."""
    found: list[str] = []
    seen: set[str] = set()
    for path in (log_path(), previous_path()):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        starts = [m.start() for m in _ENTRY.finditer(text)]
        for begin, end in reversed(list(zip(
                starts, [*starts[1:], len(text)], strict=True))):
            head, _, body = text[begin:end].strip().partition("\n")
            if not body.strip() or body in seen:
                continue
            seen.add(body)
            if len(body) > MAX_QUOTED:
                body = "…" + body[-MAX_QUOTED:]
            found.append(f"{head}\n{body}")
            if len(found) == count:
                return found
    return found


def _without_home(text: str) -> str:
    """The home folder, which often holds the user's name, written ``~``."""
    home = str(Path.home())
    for form in {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}:
        text = re.sub(re.escape(form), "~", text, flags=re.IGNORECASE)
    return text


def report_text() -> str:
    """What Help ▸ Report a problem shows, for the user to edit and copy."""
    from .. import __version__
    errors = last_errors()
    return _without_home(
        f"Evans {__version__}\n{system_details()}\n\n"
        "What I did:\n\n\nWhat happened:\n\n\n"
        + ("Last errors:\n\n" + "\n\n".join(errors) if errors
           else "No errors in the log.") + "\n")


# ── errors nothing caught ─────────────────────────────────────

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

    logger = logging.getLogger("evans")
    if not any(isinstance(h, _LogFile) for h in logger.handlers):
        logger.addHandler(_LogFile(logging.WARNING))
        if sys.__stderr__ is not None:          # a checkout's terminal too
            logger.addHandler(logging.StreamHandler(sys.__stderr__))
