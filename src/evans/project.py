"""
Projects: a folder of ordinary files plus one small project file.
=================================================================
A project is a folder holding ``<name>.evproj`` and whatever else the user
keeps there: block diagrams, scripts, figures, data. The project file is
JSON and says only which project this is and where its Analyse loop lives::

    {"format": "evans-project", "version": 1, "name": "MyProject",
     "loop": "loop.json"}

Window state (open tabs, layout) is deliberately *not* stored here: it
changes every session and would make the folder dirty in version control.
The window keeps it in its settings, keyed by the project's path.

Qt-free, so the console, the tests and the app's file handling can all use it.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: The project file's extension. Frozen from 1.0 (stability policy rule 1).
EXTENSION = ".evproj"
FORMAT = "evans-project"
#: Bumped when the project file changes in a way older readers cannot handle.
VERSION = 1
DEFAULT_LOOP = "loop.json"
#: The starting layout *New project* makes. Files anywhere in the folder
#: belong to the project; these are only where the file dialogs start.
SUBFOLDERS = ("models", "scripts", "figures", "data")

#: What ``files`` lists: the documents a user opens, not every file.
FILE_SUFFIXES = frozenset({
    ".evx", ".fmdl",                    # models
    ".m", ".mlx",                       # scripts and live scripts
    ".mat", ".csv",                     # data
    ".png", ".svg", ".pdf", ".eps",     # figures
})
#: ``files`` stops looking after this many directory entries, so pointing a
#: project at a huge folder (a home directory) cannot hang the window.
MAX_ENTRIES = 5000
_SKIP_DIRS = frozenset({"__pycache__", "node_modules"})
_FORBIDDEN = set('<>:"/\\|?*')


class ProjectError(Exception):
    """A project that cannot be created, read or written; the message says why."""


@dataclass
class Project:
    root: Path
    name: str
    loop_file: str = DEFAULT_LOOP
    #: Keys from a newer minor writer that this build does not know; kept
    #: so saving here does not throw them away.
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def file(self) -> Path:
        """The ``.evproj`` file itself."""
        return self.root / f"{self.name}{EXTENSION}"

    @property
    def loop_path(self) -> Path:
        return self.root / self.loop_file

    def subfolder(self, kind: str) -> Path:
        """``models``, ``scripts``, ``figures`` or ``data``, or the root
        when the user has removed that folder."""
        path = self.root / kind
        return path if path.is_dir() else self.root

    def to_dict(self) -> dict[str, Any]:
        return {**self.extra, "format": FORMAT, "version": VERSION,
                "name": self.name, "loop": self.loop_file}


def _write(path: Path, text: str) -> None:
    """Written whole beside the target, then swapped in, as model saves are:
    a failure part way leaves the old file as it was."""
    part = path.with_name(path.name + ".part")
    try:
        part.write_text(text, encoding="utf-8")
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


def _check_name(name: str) -> str:
    name = str(name).strip()
    if not name:
        raise ProjectError("a project needs a name")
    bad = sorted(set(name) & _FORBIDDEN)
    if bad or name in (".", "..") or name.endswith("."):
        raise ProjectError(
            f"{name!r} cannot be a file name"
            + (f" (it contains {' '.join(bad)})" if bad else ""))
    return name


def _project_files(folder: Path) -> list[Path]:
    try:
        return sorted(p for p in folder.glob(f"*{EXTENSION}") if p.is_file())
    except OSError:
        return []


def default_loop() -> dict[str, Any]:
    """The session dict of a fresh Analyse loop: the window's default,
    a first-order plant in a unity loop."""
    from .core.architecture import CourseArchitecture
    from .core.session import session_dict
    from .core.tf_utils import first_order, unity
    return session_dict(CourseArchitecture(
        G=first_order(1.0, 1.0), K2=unity(), K1=unity(), H=unity()))


def create(folder: str | Path, name: str | None = None) -> Project:
    """
    Make ``folder`` a project: the project file, the starting subfolders and
    a default loop. The folder may exist already (its files then belong to
    the project) but must not hold a project file.
    """
    root = Path(folder)
    name = _check_name(name if name is not None else root.name)
    if root.exists() and not root.is_dir():
        raise ProjectError(f"{root} is a file, not a folder")
    existing = _project_files(root) if root.is_dir() else []
    if existing:
        raise ProjectError(
            f"{root} already holds a project ({existing[0].name})")
    try:
        root.mkdir(parents=True, exist_ok=True)
        for sub in SUBFOLDERS:
            (root / sub).mkdir(exist_ok=True)
        project = Project(root=root, name=name)
        if not project.loop_path.exists():
            save_loop(project, default_loop())
        save(project)
    except OSError as exc:
        raise ProjectError(f"could not create the project in {root}: {exc}") \
            from exc
    return project


def project_file(path: str | Path) -> Path:
    """The ``.evproj`` that ``path`` names: the file itself, or the one in a
    folder. A folder holding several picks the one named after the folder."""
    path = Path(path)
    if path.is_file():
        if path.suffix.lower() != EXTENSION:
            raise ProjectError(f"{path.name} is not a project file "
                               f"(expected {EXTENSION})")
        return path
    if not path.is_dir():
        raise ProjectError(f"no such project: {path}")
    found = _project_files(path)
    if not found:
        raise ProjectError(f"{path} holds no {EXTENSION} project file")
    if len(found) > 1:
        named = [p for p in found if p.stem == path.name]
        if len(named) != 1:
            raise ProjectError(
                f"{path} holds several project files "
                f"({', '.join(p.name for p in found)}); open one of them")
        return named[0]
    return found[0]


def load(path: str | Path) -> Project:
    """Read a project from its folder or its ``.evproj`` file."""
    file = project_file(path)
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ProjectError(f"could not read {file.name}: {exc}") from exc
    except ValueError as exc:
        raise ProjectError(f"{file.name} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ProjectError(f"{file.name} is not an Evans project file")
    version = data.get("version", 1)
    if not isinstance(version, int) or isinstance(version, bool):
        raise ProjectError(f"{file.name} has an unreadable version {version!r}")
    if version > VERSION:
        raise ProjectError(
            f"this project was written by a newer version "
            f"(file format {version}, this build reads {VERSION})")
    loop = data.get("loop", DEFAULT_LOOP)
    if not isinstance(loop, str) or not loop.strip():
        raise ProjectError(f"{file.name} names no loop file")
    extra = {k: v for k, v in data.items()
             if k not in ("format", "version", "name", "loop")}
    # The file's own name wins over the "name" key: a renamed .evproj is
    # the user's intent, and ``Project.file`` must point at what exists.
    return Project(root=file.parent, name=file.stem, loop_file=loop,
                   extra=extra)


def save(project: Project) -> None:
    """Write the project file."""
    _write(project.file, json.dumps(project.to_dict(), indent=2) + "\n")


def load_loop(project: Project) -> dict[str, Any]:
    """The loop's session dict; a missing ``loop.json`` is a fresh loop."""
    path = project.loop_path
    if not path.exists():
        return default_loop()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProjectError(f"could not read the loop {path.name}: {exc}") \
            from exc
    if not isinstance(data, dict):
        raise ProjectError(f"{path.name} is not an Evans session")
    return data


def save_loop(project: Project, data: dict[str, Any]) -> None:
    path = project.loop_path
    path.parent.mkdir(parents=True, exist_ok=True)
    _write(path, json.dumps(data, indent=2) + "\n")


def find(path: str | Path) -> Path | None:
    """The nearest folder at or above ``path`` that holds a project file."""
    here = Path(path).resolve()
    if not here.is_dir():
        here = here.parent
    for folder in (here, *here.parents):
        if _project_files(folder):
            return folder
    return None


def files(project: Project) -> list[Path]:
    """The project's documents (models, scripts, data, figures), sorted.
    Dot-folders and ``__pycache__`` are skipped; the walk gives up after
    ``MAX_ENTRIES`` entries rather than crawl a huge folder."""
    found: list[Path] = []
    seen = 0
    stack = [project.root]
    while stack:
        folder = stack.pop()
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError:
            continue
        for entry in entries:
            seen += 1
            if seen > MAX_ENTRIES:
                return sorted(found)
            if entry.name.startswith("."):
                continue
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if is_dir:
                if entry.name not in _SKIP_DIRS:
                    stack.append(Path(entry.path))
            elif Path(entry.name).suffix.lower() in FILE_SUFFIXES:
                found.append(Path(entry.path))
    return sorted(found)
