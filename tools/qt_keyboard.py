"""
Keep Qt Virtual Keyboard out of a build. ``packaging/evans.spec`` runs this.

Qt offers that module under GPL v3 or a commercial licence only, while the
build's notices say Qt is used under LGPL v3. PyInstaller collects its plugin
with the other input methods, and with it Qt Quick and Qt QML, which nothing
else in Evans uses.
"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

#: A file or folder of the keyboard, or of the Qt Quick and QML it brings:
#: ``Qt6Quick.dll``, ``QtQml.framework``, ``libQt6QmlModels.so.6``.
_KEYBOARD = re.compile(r"virtualkeyboard", re.IGNORECASE)
_BROUGHT = re.compile(r"(lib)?Qt6?(Quick|Qml)\w*(\.|$)")


def is_keyboard(name: str) -> bool:
    """Whether a path inside the bundle is the keyboard's."""
    parts = PurePosixPath(str(name).replace("\\", "/")).parts
    return any(_KEYBOARD.search(p) or _BROUGHT.match(p) for p in parts)


def without_keyboard(toc: list[tuple]) -> list[tuple]:
    """PyInstaller's list of files (name first), less the keyboard's."""
    return [entry for entry in toc if not is_keyboard(entry[0])]


def check(folder: Path) -> None:
    """Stop the build if the keyboard is in ``folder``."""
    folder = Path(folder)
    if not folder.is_dir():
        raise SystemExit(f"{folder} is not there to check")
    found = [str(p.relative_to(folder)) for p in sorted(folder.rglob("*"))
             if _KEYBOARD.search(p.name)]
    if found:
        raise SystemExit("Qt Virtual Keyboard (GPL only) is in the build: "
                         + ", ".join(found))
