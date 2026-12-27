"""
Shared pytest setup.

PyQt5, PyQt6 and PySide6 are all installed in this environment. pyqtgraph
picks PyQt5 by default, which then fights PySide6 over the Qt DLLs and fails
with "DLL load failed while importing QtCore". ``app.py`` pins the binding
before importing pyqtgraph; tests that touch :mod:`evans.ui` need the
same pin, applied before any Qt import happens.
"""

import os

import pytest

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session", autouse=True)
def _scratch_persistence(tmp_path_factory):
    """
    Keep the command history and recent files out of the user's own.

    Session-wide, so it is in place first: a module-scoped window is built
    before any function fixture runs, and it reads and writes both as it goes.
    """
    try:
        from evans.ui import persist
    except ImportError:                      # no Qt: nothing to redirect
        yield
        return
    # ``QSettings(org, app)`` ignores the default format, so Evans builds
    # its stores with ``persist.open_settings``, which honours it; an INI
    # store in this run's own temporary folder isolates all of them: two
    # test runs at once (two sessions, or CI and a local run) no longer
    # share the registry keys and clear each other's saved layout.
    from PySide6.QtCore import QSettings

    from evans.ui.persist import open_settings
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                      str(tmp_path_factory.mktemp("qsettings")))
    persist.ORG, persist.APP = "EvansTest", "PersistTest"
    persist.settings().clear()
    # The window layout and the Model tab's palette state live in their own
    # QSettings store; without this, tests read (and some clear) the user's
    # real layout, so a palette folded in the app failed a test.
    from evans.ui.mainwindow import MainWindow
    from evans.ui.sim.sim_tab import SimTab
    for holder in (MainWindow, SimTab):
        holder.SETTINGS_ORG, holder.SETTINGS_APP = "EvansTest", "LayoutTest"
    open_settings("EvansTest", "LayoutTest").clear()
    # Evans's own typefaces, from the first test on, as in the app. Loaded
    # only by the tests that style the window, they reached every test
    # after those, and a size check measured with the fallback font passed
    # alone and failed in the suite.
    from PySide6.QtWidgets import QApplication

    from evans.ui import theme
    QApplication.instance() or QApplication([])
    # Garbage collection only between tests, as the app collects only from
    # its event loop (ui/collector.py): an automatic collection could start
    # anywhere, delete a widget Python owned while Qt still used it, and
    # corrupt the heap. It did, in PySide's conversion of
    # ``topLevelWidgets()``. ``_flush_deferred_deletes`` collects instead.
    from evans.ui import collector
    collector.install(timer=False)
    theme.load_fonts()
    # The completion lists, built now and on this thread. Every console
    # otherwise builds them on a background thread, and a garbage
    # collection there could free a widget while the main thread flushed
    # deferred deletes (``_flush_deferred_deletes``): each held the lock the
    # other needed, and the run hung for good.
    from evans.ui.code.completion import warm_up
    warm_up(wait=True)
    yield
    persist.settings().clear()
    open_settings("EvansTest", "LayoutTest").clear()


@pytest.fixture(scope="session", autouse=True)
def _no_openrouter_key():
    """
    Hide the developer's own OpenRouter key from the suite.

    Cedric's panel is built with every main window; with a real key in the
    environment (or saved for the user on Windows) a test that showed it
    would fetch the model list from the network. Tests that want a key hand
    the panel one.
    """
    saved = os.environ.pop("OPENROUTER_API_KEY", None)
    try:
        from evans.ui.assistant import panel
    except ImportError:                      # no Qt: no panel
        panel = None
    if panel is not None:
        real, panel.windows_user_key = panel.windows_user_key, lambda: None
        kept, panel.saved_key = panel.saved_key, lambda: None
    yield
    if panel is not None:
        panel.windows_user_key = real
        panel.saved_key = kept
    if saved is not None:
        os.environ["OPENROUTER_API_KEY"] = saved


@pytest.fixture(scope="session", autouse=True)
def _no_modal_dialogs():
    """
    Fail at once on a dialog no test answered, instead of hanging.

    A modal dialog waits for a click that never comes on a headless runner.
    One did: an SVG export failed on a newer PySide6, the figure view showed
    "Save failed" in a QMessageBox, and CI sat on it until GitHub cancelled
    the job six hours later. A test that expects a dialog patches it itself
    (``monkeypatch.setattr``), which takes precedence over this.
    """
    try:
        from PySide6.QtWidgets import QFileDialog, QMessageBox
    except ImportError:                      # no Qt: no dialogs
        yield
        return

    def refuse(what):
        def dialog(*args, **kwargs):
            text = " | ".join(str(a) for a in args[1:3] if isinstance(a, str))
            raise AssertionError(f"unexpected modal {what}: {text}")
        return dialog

    saved = {}
    for owner, names in ((QMessageBox, ("warning", "information",
                                        "critical", "question", "exec")),
                         (QFileDialog, ("getSaveFileName", "getOpenFileName",
                                        "getOpenFileNames",
                                        "getExistingDirectory"))):
        for name in names:
            saved[owner, name] = getattr(owner, name)
            setattr(owner, name, refuse(f"{owner.__name__}.{name}"))
    yield
    for (owner, name), original in saved.items():
        setattr(owner, name, original)


@pytest.fixture(scope="module", autouse=True)
def _hide_stray_windows():
    """
    After each test file, hide the windows it left on screen and collect.

    Many tests show a widget and never close it. Shown and unreachable, it
    is painted by any later ``processEvents`` until the garbage collector
    happens to run inside that very paint, frees the widget under it, and
    the process dies with an access violation in pyqtgraph's ``AxisItem``
    paint (it did, at 99 % of the suite, in ``test_update.py``). A hidden
    widget is never painted, and collecting here frees what is garbage at a
    moment when nothing is being drawn. Windows still in use are only
    hidden; a test that needs one shown shows it.
    """
    yield
    import sys
    widgets = sys.modules.get("PySide6.QtWidgets")
    if widgets is None or widgets.QApplication.instance() is None:
        return
    for window in widgets.QApplication.topLevelWidgets():
        if window.isVisible():
            window.hide()
    window = None                       # no reference kept past the collect
    import gc
    gc.collect()


@pytest.fixture
def styled_app():
    """
    The application in Evans's own styling for one test, then plain again.

    ``theme_qt.apply`` changes the whole application. Two tests used to call
    it and leave it on, and every test after them ran styled: the Start
    column and the Analyse minimum height then failed in the suite and
    passed alone.
    """
    from PySide6.QtWidgets import QApplication

    from evans.ui import theme, theme_qt
    app = QApplication.instance() or QApplication([])
    font, style, mode = app.font(), app.style().name(), theme.mode()
    theme_qt.apply(app)
    yield app
    theme.set_mode(mode, persist=False)
    theme_qt.remove(app, font=font, style=style)


@pytest.fixture(autouse=True)
def _flush_deferred_deletes():
    """
    After each test, delete the widgets it handed to ``deleteLater``, then
    collect the garbage that is due.

    The suite never runs Qt's event loop, and a ``deleteLater`` waits for
    that loop: without this, every replaced pane, closed menu and old plot
    stayed alive as a hidden top-level window (about 57 a test). Every
    later style change and ``processEvents`` walked all of them, so the
    suite slowed as it went, and took 74 minutes instead of about 25.
    Between tests nothing is being drawn, so deleting them here is safe.

    For the same reason this is where garbage is collected: automatic
    collection is off (``_scratch_persistence``), as in the app, where the
    event loop collects (``evans.ui.collector``).
    """
    yield
    import sys
    core = sys.modules.get("PySide6.QtCore")
    if core is None or core.QCoreApplication.instance() is None:
        return
    core.QCoreApplication.sendPostedEvents(None, core.QEvent.Type.DeferredDelete)
    from evans.ui import collector
    collector.collect_if_due()


def pytest_sessionfinish(session, exitstatus):
    session.config._evans_exitstatus = int(exitstatus)


@pytest.hookimpl(trylast=True)
def pytest_unconfigure(config):
    """
    End the process as soon as pytest has reported, with pytest's own status.

    The suite leaves hundreds of hidden windows behind, and PySide6 6.12
    crashes in Qt's own C++ teardown of them at interpreter exit: "Fatal
    Python error: Aborted" with no Python frame, after every test had
    passed — exit code 1 on the Windows runner, 139 on Linux. Each test file
    run alone exits cleanly, and so does the application (checked with the
    same versions), so only the full session's leftovers trigger it, and
    tearing them down checks nothing. When Qt was used, skip it. Every report
    has been written by now: this hook runs last, and it passes on pytest's
    own status, so a failing test still fails the run.
    """
    import sys

    widgets = sys.modules.get("PySide6.QtWidgets")
    if widgets is None or widgets.QApplication.instance() is None:
        return
    status = getattr(config, "_evans_exitstatus", 0)
    sys.stdout.flush()
    sys.stderr.flush()
    if sys.platform == "win32":
        # os._exit still runs every DLL's detach code on Windows, Qt's
        # teardown among it, and crashed there. TerminateProcess does not.
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32")
        # Declared, or the pseudo-handle is passed as a 32-bit int on 64-bit
        # Windows, the call fails silently and os._exit below runs anyway.
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        kernel32.TerminateProcess(kernel32.GetCurrentProcess(), status)
    os._exit(status)


@pytest.fixture(autouse=True)
def _scripted_dialogs():
    """
    Every test starts with a scripted dialog host that answers Cancel.

    The console window installs a Qt host for ``uigetfile`` and friends; one
    left over from an earlier test would try to open a real window.
    """
    from evans.console.dialogs import scripted_host, set_dialog_host
    previous = set_dialog_host(scripted_host())
    yield
    set_dialog_host(previous)
