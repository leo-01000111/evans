"""
Regenerate Evans's screenshots from real windows.

    python tools/capture_screenshots.py [--out DIR] [--only NAME ...] [--size WxH]

Run it at every release. It builds the main window the way ``app.py`` does
(the same QApplication setup, fonts, theme and stylesheet), puts each scene in
a known state, waits for the pictures and plots to finish, and saves
``window.grab()`` as a PNG, once in Day and once in Night.

Windows really open on the screen for a few seconds each (the ``windows``
platform, not offscreen), so leave the mouse alone while it runs.

Your settings are not touched: ``QSettings`` is pointed at an INI file in a
temporary folder (``persist.open_settings`` honours that), so the registry, the
saved layout, the recent files and the theme choice stay as they were. The
recent files on the Start page are fake ones made in the same folder.

Scenes and where they go (``--out DIR`` writes every file flat into DIR instead):

    analyse   docs/theme-day.png, docs/theme-night.png   (README and the site's
              home page; ``site/build.py`` copies them to ``assets/shots/``)
    start     docs/screenshots/start-{day,night}.png
    model     docs/screenshots/model-{day,night}.png
    console   docs/screenshots/console-{day,night}.png
    design    docs/screenshots/design-{day,night}.png    (these last three are on
              the site too)

The size is 1800x1075 by default, the size of the two theme pictures the README
and the site already use (their ``width`` and ``height``); change it with
``--size`` only for a dry run.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

# Before any Qt import: pyqtgraph must use PySide6 on a machine that also has
# PyQt5 and PyQt6 (the Qt DLLs clash otherwise).
os.environ["PYQTGRAPH_QT_LIB"] = "PySide6"

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

#: Size of the saved pictures, as in the README and the site.
DEFAULT_SIZE = (1800, 1075)
MODES = ("day", "night")

#: The plant of the Analyse and Console scenes: G(s) = 4 / (s^2 + 2s + 4).
PLANT_NUM = [4.0]
PLANT_DEN = [1.0, 2.0, 4.0]
#: The Model scene's example, by its title in File > Examples.
MODEL_EXAMPLE = "PID with a saturating actuator"
#: The most a simulation may take before the capture gives up on it.
RUN_TIMEOUT_MS = 60_000


@dataclass(frozen=True)
class Scene:
    """One picture: a name, where it goes, and how to set it up."""

    name: str
    #: Folder under the repository root, and the file name for a mode.
    folder: str
    pattern: str
    summary: str
    #: Puts the window in the scene's state; see the ``_scene_*`` functions.
    prepare: Callable[..., None]

    def filename(self, mode: str) -> str:
        return self.pattern.format(mode=mode)

    def destination(self, mode: str, out: Path | None) -> Path:
        base = out if out is not None else ROOT / self.folder
        return base / self.filename(mode)


# ── Qt helpers (everything below imports Qt lazily) ───────────────────────

def _settle(ms: int) -> None:
    """Let the event loop run for ``ms`` milliseconds."""
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def _wait_until(done: Callable[[], bool], timeout_ms: int) -> bool:
    waited = 0
    while not done():
        if waited >= timeout_ms:
            return False
        _settle(50)
        waited += 50
    return True


# ── Scenes ────────────────────────────────────────────────────────────────

def _scene_start(win, workdir: Path) -> None:
    """The Start page with five fixed, fake recent files."""
    from evans.ui.workspace import Workspace
    folder = workdir / "Documents" / "Control systems" / "Lab assignments"
    folder.mkdir(parents=True, exist_ok=True)
    # The page writes the home folder as ``~``: make the temporary folder
    # the home one, so the list reads ~\Documents\... and not the temp path.
    # A throwaway process, so nothing else sees the change.
    Path.home = classmethod(lambda cls: workdir)        # type: ignore[method-assign]
    # Oldest first: ``add`` puts each at the top.
    for name in ("notes_bode.m", "pendulum_lqr.evx", "rootlocus_sweep.m",
                 "lab3_pid_design.m", "cruise_tuning.evx"):
        path = folder / name
        path.write_text("x = 1;\n" if path.suffix == ".m" else "")
        win.recent_files.add(path)
    win.show_workspace(Workspace.START)
    _settle(2500)                       # the example thumbnails draw late
    win._start.verticalScrollBar().setValue(0)
    _settle(200)


def _scene_analyse(win, workdir: Path) -> None:
    """Analyse, the 2x2 grid, on G = 4/(s^2+2s+4) in unity feedback."""
    import control as ctl
    win.set_pane_layout(4)
    win.begin_with(ctl.TransferFunction(PLANT_NUM, PLANT_DEN))
    _settle(2500)


def scroll_tabs_to_start(panel) -> None:
    """
    Make a side panel's tab bar show its first tab, the current tab kept.

    A tab bar too narrow for its tabs scrolls to show the selected one, and
    the scroll offset is private: selecting the first tab resets it, but
    selecting the docked scope's tab scrolls it away again. So the panel is
    widened until every tab fits (as far as its splitter allows), then the
    tab is selected again with nothing left to scroll.
    """
    from PySide6.QtWidgets import QApplication
    keys, current = panel.keys, panel.current
    if not keys:
        return
    panel.set_current(keys[0])                 # resets the scroll offset
    QApplication.processEvents()
    bar = panel._bar
    panel.ensure_width(bar.sizeHint().width() + panel._close.sizeHint().width()
                       + 24)
    QApplication.processEvents()
    if current:
        panel.set_current(current)
        QApplication.processEvents()


def _scene_model(win, workdir: Path) -> None:
    """The PID-with-saturation example, run, its scope docked in the side panel."""
    from evans.examples import examples
    from evans.ui import persist
    example = next(e for e in examples() if e.title == MODEL_EXAMPLE)
    persist.set_scope_opens_in("panel")        # in the temporary settings
    if not win.open_example(example):
        raise RuntimeError("the example did not open")
    _settle(800)                               # the canvas fits to its size
    tab = win._sim_tab
    tab.run_simulation()
    if not _wait_until(lambda: not tab.running, RUN_TIMEOUT_MS):
        raise RuntimeError("the simulation did not finish")
    _settle(1500)
    for key in list(tab.docked_scopes()):
        tab.show_scope(key)
    _settle(500)
    # The docked scope narrowed the canvas after the first fit, and its tab
    # scrolled the panel's tab bar: fit again, to what is visible now, and
    # scroll the tabs back so "Properties" is not cut to "ERTIES".
    # The block library is hidden: beside the docked scope it leaves the
    # canvas too narrow, and the diagram fits it too small to read.
    tab.set_palette_visible(False)
    _settle(300)
    scroll_tabs_to_start(tab.side_panel)
    _settle(500)
    tab._canvas.fit_all()
    _settle(300)


def _scene_console(win, workdir: Path) -> None:
    """The Console: a system, its step metrics, and two figures side by side."""
    from evans.ui.workspace import Workspace
    win.show_workspace(Workspace.CONSOLE)
    win._console.execute("G = tf(4,[1 2 4]);")
    win._console.execute("stepinfo(G)")
    win._console.execute("step(G)")
    win._console.execute("figure, surf(peaks), shading interp")
    _settle(1500)
    win._console.figures.set_split(True)
    _settle(2000)


def _scene_design(win, workdir: Path) -> None:
    """Analyse with the Design tab open: a gain on the root locus."""
    import control as ctl

    from evans.ui.panes import Source
    win.set_pane_layout(1)
    win.begin_with(ctl.TransferFunction([10.0], [1.0, 7.0, 10.0, 0.0]))
    pane = win._grid.plot_panes()[0]
    pane.set_kind("step")
    pane.set_source(Source.CLOSED_LOOP)
    win.show_design("gain")
    win._side_panels[win._stack.current].set_preferred_width(780)
    _settle(2500)


SCENES: tuple[Scene, ...] = (
    Scene("analyse", "docs", "theme-{mode}.png",
          "Analyse, 2x2 grid, G = 4/(s^2+2s+4)", _scene_analyse),
    Scene("start", "docs/screenshots", "start-{mode}.png",
          "the Start page with five fake recent files", _scene_start),
    Scene("model", "docs/screenshots", "model-{mode}.png",
          "the saturating-PID example, run, scope docked", _scene_model),
    Scene("console", "docs/screenshots", "console-{mode}.png",
          "the Console with step metrics and two figures", _scene_console),
    Scene("design", "docs/screenshots", "design-{mode}.png",
          "Analyse, the step response and the root locus to drag", _scene_design),
)


def scene_names() -> list[str]:
    return [s.name for s in SCENES]


# ── Command line ──────────────────────────────────────────────────────────

def _size(text: str) -> tuple[int, int]:
    try:
        w, h = (int(part) for part in text.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError("size must look like 1800x1075") from None
    if w < 400 or h < 300:
        raise argparse.ArgumentTypeError("size is too small")
    return w, h


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="capture_screenshots.py",
        description="Regenerate Evans's screenshots from real windows, "
                    "in Day and in Night, without touching your settings.")
    parser.add_argument(
        "--out", type=Path, metavar="DIR", default=None,
        help="write every PNG flat into DIR instead of its real destination "
             "(a dry run)")
    parser.add_argument(
        "--only", nargs="+", choices=scene_names(), metavar="NAME",
        help="only these scenes: " + ", ".join(scene_names()))
    parser.add_argument(
        "--size", type=_size, default=DEFAULT_SIZE, metavar="WxH",
        help="window size in pixels (default {}x{})".format(*DEFAULT_SIZE))
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    return build_parser().parse_args(argv)


# ── The capture ───────────────────────────────────────────────────────────

def _make_application(settings_dir: Path):
    """The QApplication as ``evans.app.main`` sets it up, on throwaway settings."""
    from PySide6.QtCore import QSettings, Qt
    from PySide6.QtWidgets import QApplication

    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat,
                      QSettings.Scope.UserScope, str(settings_dir))

    import evans.app as evans_app
    evans_app._claim_taskbar_identity()
    app = QApplication.instance() or QApplication(sys.argv[:1])
    with warnings.catch_warnings():             # deprecated, and a no-op in Qt 6
        warnings.simplefilter("ignore", DeprecationWarning)
        app.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app.setApplicationName("Evans")
    app.setOrganizationName("Evans")

    from evans.ui import iconset, persist, theme, theme_qt
    # The guard: a store opened through persist must be the INI one, or the
    # user's registry would be written.
    probe = persist.open_settings("Evans", "Evans")
    if probe.format() != QSettings.Format.IniFormat:
        raise RuntimeError("settings are not in a temporary INI file")
    if not Path(probe.fileName()).resolve().is_relative_to(
            settings_dir.resolve()):
        raise RuntimeError("settings are not in the temporary folder")

    theme.load_fonts()
    theme.set_mode(theme.Mode.DAY, persist=False)
    theme_qt.apply(app)
    app.setWindowIcon(iconset.app_icon())

    import pyqtgraph as pg
    pg.setConfigOptions(antialias=True, useOpenGL=False)
    return app


def _make_window(size: tuple[int, int]):
    """A fresh main window, as ``main`` builds it, at the capture size."""
    from evans.core.architecture import CourseArchitecture
    from evans.core.tf_utils import second_order, unity
    from evans.ui.mainwindow import MainWindow

    arch = CourseArchitecture(G=second_order(K=1.0, zeta=0.5, wn=2.0),
                              K2=unity(), K1=unity(), H=unity())
    win = MainWindow(arch)
    win.set_pane_layout(4)
    win.show()
    win.raise_()
    # The size in logical pixels, whatever the display's scaling, so the window
    # holds as much as on a plain one; _save shrinks a scaled display's picture.
    win.resize(*size)
    _settle(800)
    if (win.width(), win.height()) != size:
        print(f"note: the window is {win.width()}x{win.height()}, "
              f"not {size[0]}x{size[1]}")
    return win


def _save(win, path: Path, size: tuple[int, int]) -> None:
    from PySide6.QtCore import Qt
    pixmap = win.grab()
    if (pixmap.width(), pixmap.height()) != size:
        pixmap = pixmap.scaled(size[0], size[1], Qt.IgnoreAspectRatio,
                               Qt.SmoothTransformation)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not pixmap.save(str(path), "PNG"):
        raise RuntimeError(f"could not write {path}")


def capture(args: argparse.Namespace) -> list[Path]:
    """Take every picture asked for; return the files written."""
    scenes = [s for s in SCENES if not args.only or s.name in args.only]
    settings_dir = Path(tempfile.mkdtemp(prefix="evans-shots-"))
    written: list[Path] = []
    try:
        app = _make_application(settings_dir)
        from evans.ui import theme, theme_qt
        for mode in MODES:
            theme_qt.choose(theme.Mode(mode), persist=False)
            _settle(300)
            for scene in scenes:
                # A fresh window per picture: no state carries over.
                win = _make_window(args.size)
                try:
                    scene.prepare(win, settings_dir)
                    path = scene.destination(mode, args.out)
                    _save(win, path, args.size)
                    written.append(path)
                    print(f"{scene.name:8s} {mode:6s} -> {path}")
                finally:
                    win.hide()
                    win.deleteLater()
                    _settle(200)
        app.processEvents()
    finally:
        shutil.rmtree(settings_dir, ignore_errors=True)
    return written


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    capture(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
