"""
Write the third-party licence notices that travel with every build.

``packaging/evans.spec`` calls :func:`write` on each build; by hand:

    python tools/build_notices.py [FILE]

The list is the runtime dependencies of ``pyproject.toml`` with everything
they require, as installed, plus PyInstaller's bootloader, Python, OpenSSL
and Evans' bundled fonts. Each licence text is read from the installed
files. Three that the wheels do not carry are kept in ``packaging/licences``
(LGPL-3.0 for Qt, Apache-2.0 for OpenSSL) and in ``LICENSE`` (GPL-3.0). A
missing text stops the build.
"""

from __future__ import annotations

import re
import ssl
import sys
import sysconfig
import tomllib
from importlib import metadata
from pathlib import Path

from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parents[1]
TEXTS = ROOT / "packaging" / "licences"
FONTS = ROOT / "src" / "evans" / "ui" / "fonts"

#: The Qt for Python wheels: LGPL, and no copy of its text inside them.
QT = ("pyside6", "pyside6-addons", "pyside6-essentials", "pyside6-pdf",
      "pyside6-webengine", "shiboken6")

_NAMED = re.compile(r"(licen[cs]e|copying|notice)", re.I)
_CODE = {".py", ".pyc", ".pyi", ".h", ".c"}

RULE = "=" * 76


def _key(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def distributions() -> list[metadata.Distribution]:
    """What a build bundles: the dependencies and what they require here."""
    project = tomllib.loads(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    todo = [Requirement(text).name for text in project["dependencies"]]
    found: dict[str, metadata.Distribution] = {}
    while todo:
        name = todo.pop()
        if _key(name) in found:
            continue
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            raise SystemExit(f"notices: {name} is not installed") from None
        found[_key(name)] = dist
        for text in dist.requires or []:
            need = Requirement(text)
            if need.marker is None or need.marker.evaluate({"extra": ""}):
                todo.append(need.name)
    # Its bootloader is the program's own executable.
    try:
        found["pyinstaller"] = metadata.distribution("pyinstaller")
    except metadata.PackageNotFoundError:
        pass                    # a source run of this script, not a build
    return [found[key] for key in sorted(found)]


def licence_files(dist: metadata.Distribution) -> list[tuple[str, str]]:
    """``(path, text)`` of the licence files a distribution installed."""
    out = []
    for file in dist.files or []:
        path = file.as_posix()
        in_folder = ".dist-info/licenses/" in path
        if not (in_folder or _NAMED.search(file.name)) \
                or file.suffix.lower() in _CODE \
                or "Qt-Commercial" in file.name:
            continue
        try:
            text = Path(file.locate()).read_text(encoding="utf-8",
                                                  errors="replace")
        except OSError:
            continue
        out.append((path, text.strip()))
    return sorted(out)


def _required(path: Path, what: str) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        text = ""
    if not text:
        raise SystemExit(f"notices: the licence text of {what} is missing "
                         f"({path})")
    return text


def _python_licence() -> str:
    places = (Path(sys.base_prefix) / "LICENSE.txt",            # Windows
              Path(sysconfig.get_path("stdlib")) / "LICENSE.txt")
    return _required(next((p for p in places if p.is_file()), places[0]),
                     "Python")


def _section(title: str, *parts: str) -> str:
    return "\n\n".join([f"{RULE}\n{title}\n{RULE}", *parts])


def notices() -> str:
    lgpl = _required(TEXTS / "LGPL-3.0.txt", "Qt and PySide6 (LGPL-3.0)")
    gpl = _required(ROOT / "LICENSE", "GPL-3.0")
    apache = _required(TEXTS / "Apache-2.0.txt", "OpenSSL (Apache-2.0)")
    dists = distributions()

    sections = [
        "Evans: third-party software in this build\n\n"
        "Evans itself is under the GNU GPL v3 or later (the file LICENSE); "
        "Cedric is\nnot (LICENSE-CEDRIC). The software below keeps its own "
        "licences.",

        _section(
            "Qt, PySide6 and shiboken6",
            "Qt and Qt for Python are used under the GNU Lesser General "
            "Public License\nversion 3. They are separate shared libraries "
            "beside the program and can be\nreplaced by your own build.\n\n"
            "Source code of Qt:  https://download.qt.io/official_releases/qt/\n"
            "Source code of PySide6 and shiboken6:\n"
            "  https://download.qt.io/official_releases/QtForPython/\n"
            "Third-party code inside Qt:\n"
            "  https://doc.qt.io/qt-6/licenses-used-in-qt.html",
            lgpl,
            "The LGPL adds to the GNU General Public License version 3:",
            gpl),
    ]

    for dist in dists:
        name, key = dist.metadata["Name"], _key(dist.metadata["Name"])
        declared = (dist.metadata.get("License-Expression")
                    or (dist.metadata.get("License") or "").split("\n")[0])
        head = [f"Licence: {declared}"] if declared else []
        if key in QT:
            body = ["Licence text: see Qt, PySide6 and shiboken6 above."]
        else:
            files = licence_files(dist)
            if not files:
                raise SystemExit(
                    f"notices: no licence text found for {name}")
            body = [f"--- {path} ---\n\n{text}" for path, text in files]
        sections.append(_section(f"{name} {dist.version}", *head, *body))

    sections.append(_section(
        f"Python {sys.version.split()[0]}",
        "Source code: https://www.python.org/downloads/source/",
        _python_licence()))
    sections.append(_section(
        ssl.OPENSSL_VERSION,
        "Licence: Apache-2.0\n"
        "Source code: https://openssl-library.org/source/",
        apache))
    for family, file in (("Archivo", "OFL-Archivo.txt"),
                         ("Martian Mono", "OFL-MartianMono.txt")):
        sections.append(_section(f"{family} (typeface)",
                                 _required(FONTS / file, family)))
    return "\n\n\n".join(sections) + "\n"


def write(path: str | Path) -> Path:
    """Write the notices to ``path``. Nothing is written if a text is missing."""
    path = Path(path)
    text = notices()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "THIRD-PARTY-NOTICES.txt"
    print(write(target))
