"""
Phase 8, package R7: projects as folders, as the window uses them.

Creating, closing and reopening a project (the loop, the open script and
the workspace come back), Save on Analyse writing loop.json in place, the
loop's unsaved mark, opening a project over unsaved work, a project dropped
on the window, the console's folder and ``open_system`` by name, recovery,
the Files tab, the palette, and the frozen fixture project. The Qt-free core
is tested in ``tests/test_project.py``.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication

from evans import project as projects
from evans.core.architecture import CourseArchitecture
from evans.core.session import load_session_dict
from evans.sim.model import SimModel
from evans.ui import project_files, recovery, search_registry
from evans.ui.mainwindow import MainWindow
from evans.ui.workspace import Workspace

FIXTURE = (Path(__file__).resolve().parents[1] / "fixtures" / "projects"
           / "v1" / "Pendulum")


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def win(app):
    window = MainWindow(CourseArchitecture())
    window.show()
    _settle(app)
    yield window
    window.hide()


def _discard_everything(window) -> None:
    """Every 'save your changes?' answered with Discard."""
    window._ask_save_loop = lambda: "discard"
    window._console.editor._ask_to_save = lambda _d: "discard"
    window._console.live._ask_to_save = lambda: "discard"
    window._sim_tab._ask_to_save = lambda: "discard"


@pytest.fixture(autouse=True)
def no_project_after(request, app):
    """Each test leaves the shared window as it found it: no project, the
    Analyse workspace, and nobody's answers patched in."""
    yield
    if "win" not in request.fixturenames:
        return
    window = request.getfixturevalue("win")
    _discard_everything(window)
    window.close_project()
    window._console.editor.close_all_settled()
    for owner, name in ((window, "_ask_save_loop"),
                        (window._console.editor, "_ask_to_save"),
                        (window._console.live, "_ask_to_save"),
                        (window._sim_tab, "_ask_to_save")):
        owner.__dict__.pop(name, None)
    window.show_workspace(Workspace.ANALYSE)
    _settle(app)


def _settle(app, rounds: int = 10) -> None:
    for _ in range(rounds):
        app.processEvents()


def _g_den(win) -> list[float]:
    return [float(c) for c in win._arch.block_tf("G").den[0][0]]


def _no_dialogs(monkeypatch):
    """Fail the test if a file dialog opens."""
    import evans.ui.mainwindow as mw

    def refuse(*_a, **_k):
        raise AssertionError("a file dialog opened")
    monkeypatch.setattr(mw.QFileDialog, "getSaveFileName", staticmethod(refuse))
    monkeypatch.setattr(mw.QFileDialog, "getOpenFileName", staticmethod(refuse))


# ── create, close, reopen ─────────────────────────────────────────────

def test_new_project_creates_the_folder_and_opens_it(app, win, tmp_path):
    root = tmp_path / "Rig"
    assert win.new_project(root)
    assert win.project is not None and win.project.name == "Rig"
    assert (root / "Rig.evproj").is_file() and (root / "loop.json").is_file()
    for sub in projects.SUBFOLDERS:
        assert (root / sub).is_dir()
    assert win.windowTitle() == "Rig — Evans"
    assert win._act_close_project.isEnabled()
    assert not win._loop_undo.canUndo()            # a fresh history
    assert project_files.current() is win.project
    # The console starts in the project, with its scripts on the path.
    runtime = win._console.interpreter._matlab_runtime()
    assert runtime.folder == str(root)
    assert str(root / "scripts") == runtime.path[0]
    assert any(p.name == "Rig.evproj" for p in win.recent_files.paths())


def test_new_project_asked_for_where(app, win, tmp_path):
    win._ask_new_project_path = lambda: tmp_path / "Asked"
    try:
        win._new_menu.actions()[0].trigger()       # New ▸ Project…
    finally:
        del win._ask_new_project_path
    assert win.project is not None and win.project.name == "Asked"


def test_new_project_refuses_a_folder_that_holds_one(app, win, tmp_path):
    projects.create(tmp_path / "Taken")
    said = []
    win._inform_project = lambda title, text: said.append(text)
    try:
        assert not win.new_project(tmp_path / "Taken")
    finally:
        del win._inform_project
    assert said and "already holds a project" in said[0]
    assert win.project is None


def test_close_project_goes_back_to_no_project(app, win, tmp_path):
    win.new_project(tmp_path / "P")
    assert win.close_project()
    assert win.project is None
    assert win.windowTitle() == MainWindow.APP_TITLE
    assert not win._act_close_project.isEnabled()
    assert project_files.current() is None
    assert win._files._stack.currentIndex() == 0          # the empty state
    runtime = win._console.interpreter._matlab_runtime()
    assert runtime.project_root is None
    assert str(tmp_path / "P" / "scripts") not in runtime.path


def test_reopen_restores_the_loop_the_script_and_the_workspace(
        app, win, tmp_path, monkeypatch):
    _no_dialogs(monkeypatch)
    root = tmp_path / "P"
    win.new_project(root)
    win._preset_unstable()                       # G = 1/(s - 1)
    win.file_save()                              # Analyse: loop.json
    script = root / "scripts" / "setup.m"
    script.write_text("k = 3;\n", encoding="utf-8")
    assert win.open_recent(script)
    win.show_workspace(Workspace.CONSOLE)
    assert win.close_project()
    assert all(d.path is None for d in win._console.editor.documents())

    win._new_session()                           # the loop changes meanwhile
    win.show_workspace(Workspace.ANALYSE)
    assert win.open_project(root / "P.evproj")
    assert _g_den(win) == pytest.approx([1.0, -1.0])
    paths = [d.path for d in win._console.editor.documents()]
    assert script.resolve() in paths
    assert win._stack.current is Workspace.CONSOLE
    assert not win.loop_unsaved()


def test_opening_the_open_project_again_does_nothing(app, win, tmp_path):
    win.new_project(tmp_path / "P")
    win._preset_unstable()
    assert win.open_project(tmp_path / "P")
    assert win.loop_unsaved()                    # nothing was reloaded


# ── Save on Analyse and the unsaved mark ─────────────────────────────

def test_save_on_analyse_writes_loop_json_in_place(app, win, tmp_path,
                                                   monkeypatch):
    _no_dialogs(monkeypatch)
    root = tmp_path / "P"
    win.new_project(root)
    win.show_workspace(Workspace.ANALYSE)
    win._preset_nmp()                            # G = (-s + 1)/(s + 1)
    assert win.loop_unsaved()
    assert win.windowTitle() == "P ● — Evans"
    win._act_file_save.trigger()
    data = json.loads((root / "loop.json").read_text(encoding="utf-8"))
    assert data["blocks"]["G"]["num"] == pytest.approx([-1.0, 1.0])
    assert not win.loop_unsaved()
    assert win.windowTitle() == "P — Evans"


# ── Snapshots live in loop.json ──────────────────────────────────────

def test_snapshots_are_saved_in_loop_json_and_come_back(
        app, win, tmp_path, monkeypatch):
    _no_dialogs(monkeypatch)
    root = tmp_path / "P"
    win.new_project(root)
    win._preset_unstable()                       # G = 1/(s - 1)
    win._snapshot_bar.take("before the lead")
    assert win.loop_unsaved() and "●" in win.windowTitle()
    win.file_save()
    data = json.loads((root / "loop.json").read_text(encoding="utf-8"))
    assert [s["label"] for s in data["snapshots"]] == ["before the lead"]
    assert data["snapshots"][0]["blocks"]["G"]["den"] == pytest.approx(
        [1.0, -1.0])
    assert not win.loop_unsaved()

    assert win.close_project()
    assert len(win.snapshots) == 0               # they left with the project
    assert win.open_project(root)
    assert win.snapshots.labels == ["before the lead"]
    assert not win.loop_unsaved()


def test_deleting_a_snapshot_makes_the_loop_unsaved(app, win, tmp_path):
    win.new_project(tmp_path / "P")
    win._snapshot_bar.take("one")
    win.save_project_loop()
    win._snapshot_bar.delete()
    assert win.loop_unsaved()
    win.save_project_loop()
    data = json.loads((tmp_path / "P" / "loop.json").read_text(
        encoding="utf-8"))
    assert "snapshots" not in data               # none left, no empty key


def test_a_loop_json_with_broken_snapshots_still_opens(app, win, tmp_path):
    root = tmp_path / "P"
    projects.create(root)
    data = json.loads((root / "loop.json").read_text(encoding="utf-8"))
    data["snapshots"] = [{"label": "bad", "blocks": {}}]
    (root / "loop.json").write_text(json.dumps(data), encoding="utf-8")
    assert win.open_project(root)
    assert len(win.snapshots) == 0


def test_undo_back_to_the_saved_loop_clears_the_mark(app, win, tmp_path):
    win.new_project(tmp_path / "P")
    win._preset_nmp()
    assert "●" in win.windowTitle()
    win._loop_undo.undo()
    assert not win.loop_unsaved() and "●" not in win.windowTitle()


def test_save_as_on_analyse_still_exports_a_copy(app, win, tmp_path,
                                                 monkeypatch):
    import evans.ui.mainwindow as mw
    root = tmp_path / "P"
    win.new_project(root)
    copy = tmp_path / "elsewhere.json"
    monkeypatch.setattr(mw.QFileDialog, "getSaveFileName",
                        staticmethod(lambda *a, **k: (str(copy), "")))
    win._preset_nmp()
    win.show_workspace(Workspace.ANALYSE)
    win.file_save_as()
    assert copy.is_file()
    assert win.loop_unsaved()                   # loop.json is not the copy


def test_without_a_project_the_loop_is_never_asked_about(app, win):
    assert win.project is None
    win._preset_nmp()
    assert not win.loop_unsaved()
    assert win.windowTitle() == MainWindow.APP_TITLE
    win._ask_save_loop = lambda: pytest.fail("asked about a scratch loop")
    assert win._settle_loop()
    del win._ask_save_loop


def test_the_loop_outside_a_project_comes_back(app, win):
    from evans.ui import persist
    persist.set_scratch_loop({})
    win._preset_nmp()
    [item] = win._loop_recovery_items()         # a crash would lose it
    assert item.kind == recovery.LOOP and item.path is None
    kept = win._loop_data()
    win._keep_scratch_loop()                    # what closing Evans does
    assert not win._loop_recovery_items()       # the next start has it anyway

    second = MainWindow(CourseArchitecture())
    assert second.reopen_loop()
    assert second._loop_data() == kept
    assert not second._loop_undo.canUndo()
    # The untouched loop leaves nothing behind.
    second.change_loop("back", lambda: load_session_dict(
        second._arch, second._start_loop))
    second._load_snapshots({})
    second._keep_scratch_loop()
    assert persist.scratch_loop() == {}
    assert not second.reopen_loop()


def test_a_damaged_kept_loop_leaves_the_default(app):
    from evans.ui import persist
    persist.set_scratch_loop({"blocks": {"G": {"num": "x"}}})
    window = MainWindow(CourseArchitecture())
    before = window._loop_data()
    assert not window.reopen_loop()
    assert window._loop_data() == before
    persist.set_scratch_loop({})


def test_opening_a_project_at_startup_keeps_the_remembered_loop(
        app, tmp_path):
    from evans.ui import persist
    kept = projects.default_loop()
    kept["blocks"]["G"]["num"] = [7.0]
    persist.set_scratch_loop(kept)
    window = MainWindow(CourseArchitecture())
    made = projects.create(tmp_path / "First")
    assert window.open_project(made.file, settled=True)
    assert not window.reopen_loop()
    assert persist.scratch_loop() == kept
    persist.set_scratch_loop({})


def test_a_loop_left_by_a_crash_stays_out_of_an_open_project(app, win,
                                                             tmp_path):
    from evans.ui import persist
    persist.set_scratch_loop({})
    win._preset_nmp()
    [item] = win._loop_recovery_items()
    win._loop_undo.clear()
    made = projects.create(tmp_path / "Other")
    assert win.open_project(made.file, settled=True)
    win._restore_loop(item)
    assert not win.loop_unsaved()
    assert persist.scratch_loop() == json.loads(item.text)
    persist.set_scratch_loop({})


# ── unsaved work is settled first ────────────────────────────────────

def test_opening_a_project_over_an_unsaved_loop_asks(app, win, tmp_path):
    projects.create(tmp_path / "B")
    win.new_project(tmp_path / "A")
    win._preset_nmp()
    asked = []
    win._ask_save_loop = lambda: asked.append(1) or "cancel"
    assert not win.open_project(tmp_path / "B")
    assert asked and win.project.name == "A" and win.loop_unsaved()
    win._ask_save_loop = lambda: asked.append(2) or "save"
    assert win.open_project(tmp_path / "B")
    assert win.project.name == "B"
    saved = json.loads((tmp_path / "A" / "loop.json").read_text("utf-8"))
    assert saved["blocks"]["G"]["num"] == pytest.approx([-1.0, 1.0])


def test_opening_a_project_over_an_unsaved_script_asks(app, win, tmp_path):
    projects.create(tmp_path / "B")
    editor = win._console.editor
    document = editor.new_document()
    document.code.insertPlainText("x = 1;")        # typed: modified
    asked = []
    editor._ask_to_save = lambda d: asked.append(d) or "cancel"
    assert not win.open_project(tmp_path / "B")
    assert asked == [document] and win.project is None
    editor._ask_to_save = lambda d: "discard"
    assert win.open_project(tmp_path / "B")
    # Discarded once is not asked about again, and its tab is gone.
    assert document not in editor.documents()


def test_quitting_asks_about_the_project_loop(app, win, tmp_path):
    win.new_project(tmp_path / "P")
    win._preset_nmp()
    win._ask_save_loop = lambda: "cancel"
    assert not win._settle_all()
    win._ask_save_loop = lambda: "discard"
    assert win._settle_all()


# ── getting in from outside ──────────────────────────────────────────

def _drop(target, path: Path):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    enter = QDragEnterEvent(QPointF(5, 5).toPoint(), Qt.CopyAction, mime,
                            Qt.LeftButton, Qt.NoModifier)
    target.dragEnterEvent(enter)
    drop = QDropEvent(QPointF(5, 5), Qt.CopyAction, mime, Qt.LeftButton,
                      Qt.NoModifier)
    target.dropEvent(drop)
    return enter.isAccepted() and drop.isAccepted()


@pytest.mark.parametrize("which", ["file", "folder"])
def test_a_project_dropped_on_the_window_opens(app, win, tmp_path, which):
    made = projects.create(tmp_path / "Dropped")
    assert _drop(win, made.file if which == "file" else made.root)
    assert win.project is not None and win.project.name == "Dropped"


def test_open_recent_routes_a_project_file(app, win, tmp_path):
    made = projects.create(tmp_path / "Recent")
    assert win.open_recent(made.file)
    assert win.project.root == made.root


def test_a_broken_project_says_why_and_changes_nothing(app, win, tmp_path):
    (tmp_path / "Bad.evproj").write_text("{nope", encoding="utf-8")
    said = []
    win._inform_project = lambda title, text: said.append(text)
    try:
        assert not win.open_project(tmp_path / "Bad.evproj")
    finally:
        del win._inform_project
    assert said and "not valid JSON" in said[0]
    assert win.project is None


def test_the_fixture_project_opens(app, win, tmp_path):
    copy = tmp_path / "Pendulum"
    shutil.copytree(FIXTURE, copy)
    assert win.open_project(copy)
    assert win.project.name == "Pendulum"
    assert _g_den(win) == pytest.approx([1.0, 0.5, -9.81])
    assert not win.loop_unsaved()


# ── the console ──────────────────────────────────────────────────────

def test_open_system_finds_a_model_in_the_models_folder(app, win, tmp_path):
    root = tmp_path / "P"
    win.new_project(root)
    SimModel("plant").save(root / "models" / "plant.evx")
    results = win._console.interpreter.run_matlab("open_system('plant')")
    assert not any(r.error for r in results), [r.error for r in results]
    _settle(app)
    assert win._sim_tab._canvas.root_model().name == "plant"


def test_relative_paths_and_pwd_follow_the_project(app, win, tmp_path):
    root = tmp_path / "P"
    win.new_project(root)
    interpreter = win._console.interpreter
    results = interpreter.run_matlab(
        "y = 1;\nsave('data/out.mat', 'y');\nhere = pwd;")
    assert not any(r.error for r in results), [r.error for r in results]
    assert (root / "data" / "out.mat").is_file()
    assert str(interpreter.namespace["here"]) == str(root)


def test_a_cleared_runtime_still_starts_in_the_project(app, win, tmp_path):
    root = tmp_path / "P"
    win.new_project(root)
    interpreter = win._console.interpreter
    interpreter.namespace.pop("__ml__", None)      # what a reset does
    assert interpreter._matlab_runtime().folder == str(root)


# ── recovery, the Files tab, the palette ─────────────────────────────

def test_the_project_loop_is_kept_for_recovery(app, win, tmp_path):
    root = tmp_path / "P"
    win.new_project(root)
    win._preset_nmp()
    items = [i for i in win.recovery_items() if i.kind == recovery.LOOP]
    assert len(items) == 1
    item = items[0]
    assert item.extra["project"] == str(root / "P.evproj")
    _discard_everything(win)
    win.close_project()
    win._new_session()
    win._restore_item(item)                      # as after a crash
    assert win.project is not None and win.project.name == "P"
    assert win._arch.block_tf("G").num[0][0][0] == pytest.approx(-1.0)
    assert win.loop_unsaved()                    # restored, not yet saved


def test_recovery_restores_the_loop_before_the_scripts(app, win, tmp_path):
    """Opening the loop's project replaces the open documents, so a
    recovered script restored before it would be lost."""
    root = tmp_path / "P"
    projects.create(root)
    loop = recovery.Item(
        recovery.LOOP, "loop", "P loop",
        json.dumps(projects.default_loop()), str(root / "loop.json"),
        {"project": str(root / "P.evproj")})
    script = recovery.Item(recovery.SCRIPT, "script-1", "Untitled 1",
                           "lost = 0;", None, {"language": "matlab"})
    orphan = recovery.Orphan(tmp_path / "gone", 0.0, [script, loop])
    win._ask_recovery = lambda _items: "restore"
    try:
        win.offer_recovery([orphan])
    finally:
        del win._ask_recovery
    assert win.project is not None and win.project.name == "P"
    texts = [d.text() for d in win._console.editor.documents()]
    assert "lost = 0;" in texts


def test_the_files_tab(app, win, tmp_path):
    side = win.side_panel_of(Workspace.CONSOLE)
    assert side.keys[0] == "files"
    panel = win._files
    assert panel._stack.currentIndex() == 0      # no project: empty state
    assert panel.new_button.accessibleName() and \
        panel.open_button.accessibleName()
    root = tmp_path / "P"
    win.new_project(root)
    assert panel._stack.currentIndex() == 1
    panel._ask_name = lambda *a, **k: "tune"
    try:
        made = panel.new_script(root / "scripts")
    finally:
        del panel._ask_name
    assert made == root / "scripts" / "tune.m" and made.is_file()
    assert made.resolve() in [d.path for d in win._console.editor.documents()]
    panel._ask_delete = lambda _p: False
    try:
        assert not panel.delete(made)
    finally:
        del panel._ask_delete
    assert made.is_file()
    texts = [a.text() for a in panel.menu_for(made).actions()
             if not a.isSeparator()]
    assert texts == ["Open", "Reveal in the file manager", "Rename…",
                     "Delete…", "New script…", "New model…", "New folder…"]


def test_the_palette_lists_the_project_files(app, win, tmp_path):
    root = tmp_path / "P"
    win.new_project(root)
    (root / "scripts" / "run.m").write_text("", encoding="utf-8")
    entries = search_registry.collect(win)
    project = [e for e in entries if e.section == "Project"]
    assert [e.title for e in project] == ["Open: scripts/run.m"]


def test_dialogs_start_in_the_project_subfolders(app, win, tmp_path):
    assert project_files.dialog_folder("models") == ""
    root = tmp_path / "P"
    win.new_project(root)
    assert project_files.dialog_folder("models") == str(root / "models")
    assert project_files.dialog_start("figures", "a.png") == \
        str(root / "figures" / "a.png")
    # A document with a file of its own still starts beside it.
    assert project_files.dialog_folder("scripts", tmp_path / "x.m") == \
        str(tmp_path)
