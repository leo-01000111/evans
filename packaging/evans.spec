# PyInstaller spec — a one-folder build.
#
# One folder rather than one file. A one-file build unpacks the whole Qt
# runtime to a temporary directory on every launch, which for PySide6 plus
# scipy plus sympy is a few seconds of disk churn before the window appears.
# The folder starts immediately and is what you want for something people
# open several times a day.
#
#   pyinstaller --clean --noconfirm packaging/evans.spec
#
# Then check the result actually works:
#
#   dist/Evans/Evans-check.exe --check                  (Windows)
#   dist/Evans.app/Contents/MacOS/Evans --check         (macOS)
#
# On macOS the same folder is then wrapped in Evans.app; see the end.

import re
import runpy
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

SPEC_DIR = Path(SPECPATH)
ROOT = SPEC_DIR.parent
MAC = sys.platform == "darwin"
VERSION = re.search(r'__version__ = "([^"]+)"',
                    (ROOT / "src" / "evans" / "__init__.py").read_text()
                    ).group(1)

# Our own modules are imported lazily at the bottom of functions all over the
# codebase — the console's `sim` and the tuner's `tuning`.
#
# `control` is deliberately *not* collected wholesale. `collect_submodules`
# walks every submodule, which reaches `control.tests.*`; those import pytest,
# pytest drags in its plugin ecosystem, and that reaches whatever else is
# installed. On a development machine with torch, jax, OpenCV and transformers
# present, that turned a 1.5 GB folder out of a 400 MB application. The static
# scan already follows the parts of `control` this code actually imports.
HIDDEN = (
    collect_submodules("evans")
    + ["scipy.special._cdflib", "scipy._lib.messagestream",
       # Imported only when a .xlsx is read or written.
       "openpyxl",
       # Imported only when a version 7.3 .mat file is read or written.
       "h5py", "h5py.defs", "h5py.utils", "h5py._proxy", "h5py.h5ac",
       # Imported only when a figure needs them: 3-D axes (asked for by the
       # name "3d"), their canvas in the figure area, and contour lines.
       "mpl_toolkits.mplot3d", "matplotlib.backends.backend_qtagg",
       "matplotlib.backends.backend_pdf", "matplotlib.backends.backend_ps",
       "matplotlib.backends.backend_svg", "contourpy"]
)

# Qt modules this app never touches. Dropping them takes a large bite out of
# the build without changing what runs: the whole WebEngine stack alone is
# bigger than everything else put together.
EXCLUDES = [
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick", "PySide6.QtQuick", "PySide6.QtQml",
    "PySide6.QtQuick3D", "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtBluetooth", "PySide6.QtNfc",
    "PySide6.QtPositioning", "PySide6.QtLocation", "PySide6.QtSerialPort",
    "PySide6.QtDesigner", "PySide6.QtHelp",
    # Not QtPdf / QtPdfWidgets: the live script's PDF preview shows its PDF
    # with them (evans.ui.console.live_preview), and the self-test opens one.
    # Not QtTest: pyqtgraph imports it for its input-simulation helpers, so
    # excluding it breaks the frozen build where the source tree works.
    # The other Qt bindings. All three are installed in the dev environment
    # and PyInstaller will happily bundle every one of them; two of the three
    # would then fight the first over the Qt DLLs at run time, which is the
    # same conflict `app.py` pins the binding to avoid.
    "PyQt5", "PyQt6", "tkinter",

    # Test suites. `control.tests` is the one that matters: it imports pytest
    # at module level, and pytest's plugin discovery is what opens the door to
    # everything below.
    "pytest", "_pytest", "control.tests", "scipy.tests", "numpy.tests",
    "sympy.testing",

    # NOT excluded, though it is tempting: matplotlib, and python-control's
    # plotting modules. This application draws with pyqtgraph and never calls
    # them — but `control/__init__.py` imports `ctrlplot`, `freqplot`,
    # `timeplot`, `nichols`, `pzmap`, `rlocus`, `sisotool` and `phaseplot`
    # unconditionally, and those import matplotlib at module level. Excluding
    # any of them turns `import control` into ModuleNotFoundError, which is
    # what the frozen build's own self-test reported when this was tried.
    # matplotlib is a hard runtime dependency of python-control 0.10.

    # Present in the development environment, used by none of this. Named
    # explicitly rather than trusted to the import scan, because a fat
    # site-packages is the normal case on a machine that does other work.
    "torch", "torchvision", "jax", "jaxlib", "transformers", "tokenizers",
    "cv2", "sklearn", "skimage", "pandas", "pyarrow", "llvmlite", "numba",
    "plotly", "pygame", "grpc", "nltk", "wandb", "IPython", "notebook",
    "jupyter", "jupyter_client", "jupyter_core", "zmq", "tornado",
]

# The third-party licence notices, written fresh from what is installed. It
# stops the build if a main library's licence text is missing.
NOTICES = runpy.run_path(str(ROOT / "tools" / "build_notices.py"))["write"](
    Path(workpath) / "THIRD-PARTY-NOTICES.txt")

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(ROOT), str(ROOT / "src")],
    binaries=[],
    # The Holding Point typefaces and their licences. Loaded by path at start-up,
    # so without this the frozen build silently falls back to a system font.
    datas=[(str(ROOT / "src" / "evans" / "ui" / "fonts" / "*"),
            "evans/ui/fonts"),
           # The icon set, read by path like the fonts: without it every
           # button in the frozen build would show its text and no icon.
           (str(ROOT / "src" / "evans" / "ui" / "icons" / "*"),
            "evans/ui/icons"),
           # The help pages, read by path too: without them the help window
           # opens on "No page" for everything.
           (str(ROOT / "src" / "evans" / "help" / "pages" / "*.md"),
            "evans/help/pages"),
           # File ▸ Examples' models, read by path like the help pages.
           (str(ROOT / "src" / "evans" / "examples" / "*.evx"),
            "evans/examples"),
           # The licences travel with the build: GPL v3 for the code, and
           # Cedric's own terms, for the character it shows.
           (str(ROOT / "LICENSE"), "."),
           (str(ROOT / "LICENSE-CEDRIC"), "."),
           # And the notices of everything else in the bundle.
           (str(NOTICES), ".")],
    hiddenimports=HIDDEN,
    hookspath=[],
    # Runs before any package is imported. A windowed build has no standard
    # streams, and several scientific packages capture `sys.stderr.write` at
    # import time — see the hook for the numpy chain that crashed the launch.
    runtime_hooks=[str(SPEC_DIR / "rthook_stdio.py")],
    excludes=EXCLUDES,
    noarchive=False,
)

# Qt Virtual Keyboard is GPL only, and nothing else here uses the Qt Quick and
# QML libraries it brings. `datas` too: a Mac framework has files there.
KEYBOARD = runpy.run_path(str(ROOT / "tools" / "qt_keyboard.py"))
a.binaries = KEYBOARD["without_keyboard"](a.binaries)
a.datas = KEYBOARD["without_keyboard"](a.datas)

pyz = PYZ(a.pure)

def _version_info(name: str):
    """What Windows shows under Properties > Details of the exe."""
    if sys.platform != "win32":
        return None
    from PyInstaller.utils.win32 import versioninfo as vi
    numbers = (*(int(n) for n in VERSION.split(".")[:3]), 0)
    strings = {
        "ProductName": "Evans", "ProductVersion": VERSION,
        "FileDescription": "Evans", "FileVersion": VERSION,
        "InternalName": name, "OriginalFilename": f"{name}.exe",
        "CompanyName": "Leon Gorecki",
    }
    return vi.VSVersionInfo(
        ffi=vi.FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[vi.StringFileInfo([vi.StringTable("040904B0", [
                  vi.StringStruct(k, v) for k, v in strings.items()])]),
              vi.VarFileInfo([vi.VarStruct("Translation", [0x409, 1200])])])


def _exe(name: str, console: bool):
    return EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name=name,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=console,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        version=_version_info(name),
        # The plate in Explorer and on the taskbar before Qt has started;
        # the running window sets the same picture from app.svg.
        icon=str(ROOT / "src" / "evans" / "ui" / "icons"
                 / ("app.icns" if MAC else "app.ico")),
    )


# Two entry points over one bundle — the second costs a few hundred kilobytes,
# not a second copy of Qt.
#
# A windowed executable on Windows has no stdout at all, so `--check` from
# `Evans.exe` would set an exit code and print nothing, which is useless
# to anybody diagnosing an installation by hand. `Evans-check.exe` is the
# same program built as a console application, so its report is readable.
#
# Not on macOS: a Mac app's executable prints to the terminal it is run
# from like any other, so Evans.app/Contents/MacOS/Evans --check reports.
gui = _exe("Evans", console=False)
exes = [gui] if MAC else [gui, _exe("Evans-check", console=True)]

coll = COLLECT(
    *exes,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Evans",
)
KEYBOARD["check"](Path(DISTPATH) / "Evans")     # stops the build if it is back

# ── macOS: the folder becomes Evans.app ──
#
# Unsigned on purpose for now, but not unsigned at all: Apple Silicon will
# not run code without a signature, so PyInstaller signs ad hoc (identity
# "-"), which costs nothing and needs no Apple account. CI re-signs the
# finished bundle the same way and verifies it. What it cannot get without a
# paid Developer ID is notarisation, so Gatekeeper still stops the first
# launch; the install page walks through Privacy & Security → Open Anyway.
if MAC:
    app = BUNDLE(
        coll,
        name="Evans.app",
        icon=str(ROOT / "src" / "evans" / "ui" / "icons" / "app.icns"),
        bundle_identifier="eu.leongorecki.evans",
        version=VERSION,
        info_plist={
            "CFBundleDisplayName": "Evans",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            # PySide6 6.10's wheels are built for macOS 13; below that Qt
            # itself will not load, so say so before the launch, not after.
            "LSMinimumSystemVersion": "13.0",
            "LSApplicationCategoryType": "public.app-category.education",
            "NSHighResolutionCapable": True,
            # Follow the system's light/dark appearance for native chrome.
            "NSRequiresAquaSystemAppearance": False,
            "NSHumanReadableCopyright": "© Leon Gorecki",
            # .evx (and .fmdl, its older name) is Evans' own format, so
            # Evans owns it, as the Windows installer's association does.
            # Not .m: that belongs to MATLAB and to whatever editor the user
            # already has.
            "UTExportedTypeDeclarations": [{
                "UTTypeIdentifier": "eu.leongorecki.evans.model",
                "UTTypeDescription": "Evans model",
                "UTTypeConformsTo": ["public.data", "public.content"],
                "UTTypeTagSpecification": {
                    "public.filename-extension": ["evx", "fmdl"]},
            }, {
                # A project's file (Phase 8, R7); the folder around it is
                # the project, and opening either opens it.
                "UTTypeIdentifier": "eu.leongorecki.evans.project",
                "UTTypeDescription": "Evans project",
                "UTTypeConformsTo": ["public.data", "public.content"],
                "UTTypeTagSpecification": {
                    "public.filename-extension": ["evproj"]},
            }],
            "CFBundleDocumentTypes": [{
                "CFBundleTypeName": "Evans model",
                "CFBundleTypeRole": "Editor",
                "LSHandlerRank": "Owner",
                "LSItemContentTypes": ["eu.leongorecki.evans.model"],
            }, {
                "CFBundleTypeName": "Evans project",
                "CFBundleTypeRole": "Editor",
                "LSHandlerRank": "Owner",
                "LSItemContentTypes": ["eu.leongorecki.evans.project"],
            }],
        },
    )
