"""
What outlives a session: the command history, the recent-files list and
the integrated-title-bar preference.

All live in ``QSettings``, beside the window layout but not inside it:
*Reset layout* clears the layout's settings wholesale, and forgetting what was
typed and opened is not part of putting the panels back. The location is read
from :data:`ORG` / :data:`APP` each time, so the test suite can point it at a
scratch key before anything is written — a test run must never overwrite a
user's real history.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Iterable
from pathlib import Path

from PySide6.QtCore import QSettings

#: Where ``QSettings`` keeps it: the app's organisation, its own application.
ORG = "Evans"
APP = "Evans History"


#: (old organisation, old application) → (new organisation, new application).
#: The program was FauxMatlab before 0.9; these are where it kept things.
LEGACY_STORES = {
    ("FauxMatlab", "FauxMatlab"): ("Evans", "Evans"),
    ("FauxMatlab", "FauxMatlab History"): ("Evans", "Evans History"),
}


def open_settings(org: str, app: str) -> QSettings:
    """
    The settings store for ``org`` / ``app``.

    ``QSettings(org, app)`` always uses the native format (the registry on
    Windows) and ignores :meth:`QSettings.setDefaultFormat`. When a default
    format has been chosen, as the test suite does to keep its settings in a
    scratch folder, honour it here; otherwise this is the plain constructor.
    """
    fmt = QSettings.defaultFormat()
    if fmt == QSettings.Format.NativeFormat:
        return QSettings(org, app)
    return QSettings(fmt, QSettings.Scope.UserScope, org, app)


def migrate_legacy_settings(stores=None) -> int:
    """
    Copy settings saved under the old name into the new one, once.

    A store that already has keys under the new name is left alone, so this
    never overwrites anything and is safe to call at every start. Returns how
    many keys were copied.
    """
    copied = 0
    for (old_org, old_app), (org, app) in (stores or LEGACY_STORES).items():
        old, new = open_settings(old_org, old_app), open_settings(org, app)
        # On macOS, allKeys() otherwise includes the system-wide preferences
        # (AppleLocale and the rest), so neither store is ever empty: nothing
        # would migrate, and if it did, Apple's keys would come along.
        old.setFallbacksEnabled(False)
        new.setFallbacksEnabled(False)
        if new.allKeys() or not old.allKeys():
            continue
        for key in old.allKeys():
            new.setValue(key, old.value(key))
            copied += 1
        new.sync()
    return copied


def settings() -> QSettings:
    return open_settings(ORG, APP)


def _string_list(value) -> list[str]:
    """
    A stored list back as a list of strings.

    ``QSettings`` hands a one-element list back as a bare string and an empty
    one back as ``None`` (both on the registry backend), and a hand-edited key
    can hold anything at all.
    """
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    try:
        return [str(item) for item in value]
    except TypeError:
        return []


class CommandHistory:
    """
    The commands typed at the prompt, oldest first, kept across sessions.

    Like MATLAB's history: an immediate repeat is stored once, blank lines are
    not stored at all, and the oldest entries fall off past :attr:`limit`.
    Every append is written straight away, so a crash loses nothing.
    """

    KEY = "console/history"

    def __init__(self, limit: int = 1000) -> None:
        self.limit = limit
        self._items = _string_list(settings().value(self.KEY))[-limit:]

    @property
    def items(self) -> list[str]:
        return list(self._items)

    def append(self, command: str) -> bool:
        """Record a command. Returns whether it was stored."""
        command = command.rstrip()
        if not command.strip() or (self._items and self._items[-1] == command):
            return False
        self._items.append(command)
        del self._items[:-self.limit]
        self._save()
        return True

    def clear(self) -> None:
        self._items.clear()
        self._save()

    def _save(self) -> None:
        settings().setValue(self.KEY, list(self._items))


class RecentFiles:
    """
    The last few scripts and models opened or saved, newest first.

    Files that have since been moved or deleted are dropped when the list is
    read, rather than offered and then failing to open.
    """

    KEY = "recentFiles"
    #: What counts: MATLAB and Python scripts, and Simulink-style models.
    SUFFIXES = (".m", ".py", ".evx", ".fmdl", ".evproj")

    def __init__(self, limit: int = 10) -> None:
        self.limit = limit

    def add(self, path: str | Path) -> None:
        path = Path(path).resolve()
        if path.suffix.lower() not in self.SUFFIXES:
            return
        key = _key(path)
        items = [p for p in self._stored() if _key(Path(p)) != key]
        self._store([str(path), *items])

    def paths(self) -> list[Path]:
        """
        The files still there, newest first; the deleted ones forgotten.

        A file is forgotten only when its folder is reachable and the file is
        not in it. A file whose folder cannot be seen (a drive that is not
        mounted, a synced or network folder still connecting) is left in the
        stored list, and only left out of the answer: forgetting it on the
        spot would lose it for good over a moment's absence.
        """
        stored = self._stored()
        present = [p for p in stored if Path(p).is_file()]
        keep = [p for p in stored
                if Path(p).is_file() or not Path(p).parent.is_dir()]
        if keep != stored:
            self._store(keep)
        return [Path(p) for p in present]

    def clear(self) -> None:
        self._store([])

    def stored(self) -> list[Path]:
        """Everything remembered, newest first, the missing files too: the
        Start page shows a vanished project marked, not silently gone."""
        return [Path(p) for p in self._stored()]

    def remove(self, path: str | Path) -> None:
        key = _key(Path(path).resolve())
        self._store(p for p in self._stored()
                    if _key(Path(p).resolve()) != key)

    def _stored(self) -> list[str]:
        return _string_list(settings().value(self.KEY))

    def _store(self, items: Iterable[str]) -> None:
        settings().setValue(self.KEY, list(items)[:self.limit])


def _key(path: Path) -> str:
    """The same file however its case was spelled, where the OS ignores it."""
    return os.path.normcase(str(path))


#: What a project had open (scripts, the model, the workspace in view, the
#: panes), under ``projects/<key>/state``. Kept here, not in the project
#: file, which would otherwise change every session (and be dirty in git).
PROJECTS_GROUP = "projects"


def _project_key(root: str | Path) -> str:
    """``_key`` of the project's folder, flattened to one settings key:
    a slash or backslash would otherwise open a group per folder."""
    key = _key(Path(root).resolve())
    return key.replace("\\", "|").replace("/", "|")


def project_state(root: str | Path) -> dict:
    """What the project at ``root`` had open last time; ``{}`` if nothing."""
    raw = settings().value(f"{PROJECTS_GROUP}/{_project_key(root)}/state")
    try:
        value = json.loads(raw) if isinstance(raw, str) and raw else {}
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def set_project_state(root: str | Path, state: dict) -> None:
    settings().setValue(f"{PROJECTS_GROUP}/{_project_key(root)}/state",
                        json.dumps(state))


def project_key(root: str | Path) -> str:
    """The project's folder as one settings key (also how a session
    remembers a refusal)."""
    return _project_key(root)


def project_scripts_trusted(root: str | Path) -> bool:
    """Whether the user trusted the scripts in the project at ``root`` on
    this computer. In the settings, not the project file: a project that
    arrives from someone else asks again."""
    value = settings().value(
        f"{PROJECTS_GROUP}/{_project_key(root)}/trustScripts")
    if isinstance(value, str):            # the INI backend stores text
        return value.lower() in ("true", "1")
    return bool(value)


def trust_project_scripts(root: str | Path) -> None:
    settings().setValue(
        f"{PROJECTS_GROUP}/{_project_key(root)}/trustScripts", True)


#: Whether the menus and window buttons share one strip (Windows only).
#: Kept here rather than with the layout: *Reset layout* puts panels back,
#: it does not undo a preference.
INTEGRATED_TITLE_BAR_KEY = "window/integratedTitleBar"


def integrated_title_bar(default: bool) -> bool:
    value = settings().value(INTEGRATED_TITLE_BAR_KEY)
    if value is None:
        return default
    if isinstance(value, str):            # the INI backend stores text
        return value.lower() in ("true", "1")
    return bool(value)


def set_integrated_title_bar(on: bool) -> None:
    settings().setValue(INTEGRATED_TITLE_BAR_KEY, bool(on))


#: Whether the snapshot bar shows above the analysis panes. A preference
#: like the title bar's: those who never take snapshots want the row back.
SNAPSHOT_BAR_KEY = "analysis/snapshotBar"


def snapshot_bar() -> bool:
    value = settings().value(SNAPSHOT_BAR_KEY)
    if value is None:
        return False          # off until asked for (View ▸ Snapshot bar)
    if isinstance(value, str):            # the INI backend stores text
        return value.lower() in ("true", "1")
    return bool(value)


def set_snapshot_bar(on: bool) -> None:
    settings().setValue(SNAPSHOT_BAR_KEY, bool(on))


#: Help ▸ Check for updates: whether Evans looks by itself, when it last did,
#: and the one release the user asked not to hear about again.
UPDATE_AUTO_KEY = "updates/autoCheck"
UPDATE_LAST_CHECK_KEY = "updates/lastCheck"
UPDATE_SKIPPED_KEY = "updates/skipped"


def _bool(value, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, str):            # the INI backend stores text
        return value.lower() in ("true", "1")
    return bool(value)


def update_auto_check() -> bool:
    return _bool(settings().value(UPDATE_AUTO_KEY), True)


def set_update_auto_check(on: bool) -> None:
    settings().setValue(UPDATE_AUTO_KEY, bool(on))


def update_last_check() -> float:
    try:
        return float(settings().value(UPDATE_LAST_CHECK_KEY) or 0.0)
    except (TypeError, ValueError):
        return 0.0


def set_update_last_check(when: float) -> None:
    settings().setValue(UPDATE_LAST_CHECK_KEY, float(when))


def update_skipped() -> str:
    return str(settings().value(UPDATE_SKIPPED_KEY) or "")


def set_update_skipped(tag: str) -> None:
    settings().setValue(UPDATE_SKIPPED_KEY, tag)


#: View ▸ Classic block boxes: draw every block on the Model tab as the plain
#: rectangle instead of its shape (a triangle for Gain, a circle for Sum…).
CLASSIC_BLOCK_BOXES_KEY = "model/classicBlockBoxes"


def classic_block_boxes() -> bool:
    return _bool(settings().value(CLASSIC_BLOCK_BOXES_KEY), False)


def set_classic_block_boxes(on: bool) -> None:
    settings().setValue(CLASSIC_BLOCK_BOXES_KEY, bool(on))


#: The Model tab's global scope (every logged signal): shown or folded away.
#: Folded by default; a Scope block's own window is the usual way in.
GLOBAL_SCOPE_KEY = "model/globalScopeOpen"


def global_scope_open() -> bool:
    return _bool(settings().value(GLOBAL_SCOPE_KEY), False)


def set_global_scope_open(on: bool) -> None:
    settings().setValue(GLOBAL_SCOPE_KEY, bool(on))


#: Preferences ▸ General ▸ On launch: the Start page, or the project and
#: workspace left open last time (`MainWindow.apply_startup`).
STARTUP_SHOW_KEY = "startup/show"
STARTUP_CHOICES = ("start", "reopen")


def startup_show() -> str:
    value = str(settings().value(STARTUP_SHOW_KEY) or "")
    return value if value in STARTUP_CHOICES else "start"


LAST_PROJECT_KEY = "startup/lastProject"


def last_project() -> str:
    """The project's file that was open when Evans last closed; "" if none."""
    return str(settings().value(LAST_PROJECT_KEY) or "")


def set_last_project(path: str | Path | None) -> None:
    settings().setValue(LAST_PROJECT_KEY, str(path) if path else "")


SCRATCH_LOOP_KEY = "startup/loop"


def scratch_loop() -> dict:
    """The Analyse loop Evans closed with, outside any project; {} if none."""
    raw = settings().value(SCRATCH_LOOP_KEY)
    try:
        value = json.loads(raw) if isinstance(raw, str) and raw else {}
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def set_scratch_loop(data: dict) -> None:
    settings().setValue(SCRATCH_LOOP_KEY, json.dumps(data) if data else "")


def set_startup_show(choice: str) -> None:
    if choice not in STARTUP_CHOICES:
        raise ValueError(f"startup choice must be one of {STARTUP_CHOICES}")
    settings().setValue(STARTUP_SHOW_KEY, choice)


#: Preferences ▸ Appearance ▸ Reduce motion: the search field opens at once,
#: without growing. Off by default (decided 2026-11-29, assumptions.md); where
#: the installed Qt reports the system's motion preference (QAccessibilityHints
#: ``motionPreference``, newer than Qt 6.10) that is the default instead.
REDUCE_MOTION_KEY = "appearance/reduceMotion"


def system_reduces_motion() -> bool:
    """Whether the operating system asks for less motion; False if Qt cannot say."""
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        hints = QGuiApplication.styleHints()
        pref = getattr(hints.accessibility(), "motionPreference", None)
        if pref is None:
            return False
        return pref() == Qt.MotionPreference.ReducedMotion
    except (AttributeError, RuntimeError):
        return False


def reduce_motion() -> bool:
    return _bool(settings().value(REDUCE_MOTION_KEY), system_reduces_motion())


def set_reduce_motion(on: bool) -> None:
    settings().setValue(REDUCE_MOTION_KEY, bool(on))


#: Preferences ▸ Model ▸ Scope opens in: its own window (default) or the Model
#: workspace's side panel (R6 reads this).
SCOPE_OPENS_IN_KEY = "model/scopeOpensIn"
SCOPE_CHOICES = ("window", "panel")


def scope_opens_in() -> str:
    value = str(settings().value(SCOPE_OPENS_IN_KEY) or "")
    return value if value in SCOPE_CHOICES else "window"


def set_scope_opens_in(choice: str) -> None:
    if choice not in SCOPE_CHOICES:
        raise ValueError(f"scope choice must be one of {SCOPE_CHOICES}")
    settings().setValue(SCOPE_OPENS_IN_KEY, choice)


#: Model files whose scripts run without asking: the ones saved from Evans
#: and the ones the user chose to trust (see ``sim/scripts.py``).
TRUSTED_MODELS_KEY = "model/trustedModels"
#: The SHA-256 each of those files had when it was trusted or last saved from
#: Evans, as JSON {path: digest}. Beside the list rather than in it, so an
#: older Evans still reads the list.
TRUSTED_DIGESTS_KEY = "model/trustedDigests"
#: What :func:`trust_of` answers.
TRUSTED, CHANGED, UNKNOWN = "trusted", "changed", "unknown"


def trusted_models() -> list[str]:
    return _string_list(settings().value(TRUSTED_MODELS_KEY))


def _trusted_digests() -> dict[str, str]:
    try:
        held = json.loads(str(settings().value(TRUSTED_DIGESTS_KEY) or "{}"))
    except ValueError:
        return {}
    return {str(k): str(v) for k, v in held.items()} \
        if isinstance(held, dict) else {}


def _set_trusted(items: list[str], digests: dict[str, str]) -> None:
    items = items[-500:]
    kept = {os.path.normcase(p) for p in items}
    settings().setValue(TRUSTED_MODELS_KEY, items)
    settings().setValue(TRUSTED_DIGESTS_KEY, json.dumps(
        {k: v for k, v in digests.items() if k in kept}))


def file_digest(path: str | Path) -> str | None:
    """The SHA-256 of the file's content; None when it cannot be read."""
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:
        return None


def trust_model(path: str | Path, digest: str | None = None) -> None:
    """
    Remember ``path`` as trusted with the content ``digest`` (by default
    what the file holds now); kept once, newest last.
    """
    from ..sim.scripts import path_key
    key = path_key(path)
    items = [p for p in trusted_models() if os.path.normcase(p) != key]
    digests = _trusted_digests()
    digests.pop(key, None)
    digest = digest or file_digest(path)
    if digest is not None:
        digests[key] = digest
    _set_trusted([*items, key], digests)


def trust_of(path: str | Path, digest: str | None = None) -> str:
    """
    ``TRUSTED``, ``CHANGED`` (trusted once, but its content is no longer what
    was trusted or saved from Evans) or ``UNKNOWN``. ``digest`` is that of
    the content in question, by default what the file holds now.

    An entry from before contents were remembered (1.0.0) has none: it stays
    trusted, and takes the content it is first asked about with.
    """
    from ..sim.scripts import path_key
    key = path_key(path)
    if key not in {os.path.normcase(p) for p in trusted_models()}:
        return UNKNOWN
    digest = digest or file_digest(path)
    held = _trusted_digests().get(key)
    if held is None:
        if digest is not None:
            trust_model(path, digest)
        return TRUSTED
    return TRUSTED if digest == held else CHANGED


def move_trust(old: str | Path, new: str | Path) -> None:
    """
    Trust follows a file (or folder) renamed from ``old`` to ``new``. What
    was trusted under the new name before is forgotten: it is another file.
    """
    from ..sim.scripts import path_key
    old, new = Path(path_key(old)), Path(path_key(new))
    items = [Path(p) for p in trusted_models()]
    kept = [str(p) for p in items
            if not p.is_relative_to(old) and not p.is_relative_to(new)]
    carried = [path_key(new / p.relative_to(old))
               for p in items if p.is_relative_to(old)]
    held = _trusted_digests()
    digests = {k: v for k, v in held.items()
               if not Path(k).is_relative_to(old)
               and not Path(k).is_relative_to(new)}
    digests |= {path_key(new / Path(k).relative_to(old)): v
                for k, v in held.items() if Path(k).is_relative_to(old)}
    _set_trusted([*kept, *carried], digests)


#: The command palette's recently used entries, newest first (their ids).
SEARCH_RECENT_KEY = "search/recent"
SEARCH_RECENT_LIMIT = 20


def search_recent() -> list[str]:
    return _string_list(settings().value(SEARCH_RECENT_KEY))[:SEARCH_RECENT_LIMIT]


def set_search_recent(ids: Iterable[str]) -> None:
    settings().setValue(SEARCH_RECENT_KEY,
                        [str(i) for i in ids][:SEARCH_RECENT_LIMIT])
