"""Recovery keeps every document, damaged settings do not stop the start,
a failed save leaves the old file, and an uncaught error is shown."""

from __future__ import annotations

import json
import logging
import sys

import pytest

from evans import files
from evans.ui import recovery
from evans.ui.recovery import LIVE, MODEL, SCRIPT, Item, RecoveryStore


def _dead(_pid):
    return False


@pytest.fixture(scope="module")
def win(styled_app):
    from evans.core.architecture import CourseArchitecture
    from evans.core.tf_utils import second_order
    from evans.ui.mainwindow import MainWindow
    window = MainWindow(CourseArchitecture(G=second_order(1.0, 0.5, 2.0)))
    yield window
    window._sim_tab.mark_saved()
    window.hide()
    window.deleteLater()          # or it slows every test file after this one


@pytest.fixture(scope="module")
def styled_app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _crash(root, pid, items):
    store = RecoveryStore(root, pid=pid, started=float(pid))
    store.begin()
    store.write(items)
    return store


def _model(name):
    from evans.sim.model import SimModel
    m = SimModel(name)
    m.add("Step", "r", x=0, y=0)
    return Item(MODEL, "model", name, json.dumps(m.to_dict()),
                extra={"trusted": True})


def test_two_crashed_models_are_both_kept(win, tmp_path, monkeypatch):
    first = _crash(tmp_path, 1, [_model("first"),
                                 Item(SCRIPT, "script-1", "one", "a = 1")])
    second = _crash(tmp_path, 2, [_model("second"),
                                  Item(SCRIPT, "script-1", "two", "b = 2")])
    monkeypatch.setattr(win, "_ask_recovery", lambda items: "restore")
    win.offer_recovery(recovery.orphans(tmp_path, alive=_dead))

    assert win._sim_tab._canvas.root_model().name == "second"   # the newest
    assert not second.folder.exists()
    assert "Restored 3 documents" in win._status.currentMessage()
    assert "1 more kept" in win._status.currentMessage()

    [left] = recovery.orphans(tmp_path, alive=_dead)
    assert left.folder == first.folder
    assert [i.title for i in left.items] == ["first"]
    win.offer_recovery([left])
    assert win._sim_tab._canvas.root_model().name == "first"
    assert recovery.orphans(tmp_path, alive=_dead) == []


def test_the_same_document_twice_is_restored_once(tmp_path):
    same = Item(LIVE, "live", "t", "x = 1", "C:/t.m")
    _crash(tmp_path, 1, [same])
    _crash(tmp_path, 2, [same])
    now, later = recovery.split_restorable(
        recovery.orphans(tmp_path, alive=_dead))
    assert len(now) == 1
    assert all(not kept for _o, kept in later)


@pytest.mark.parametrize("lock", [
    {"pid": "abc"}, {"pid": [1], "heartbeat": {}}, {"started": "soon"},
    {"pid": 1e999}, {"pid": None}])
def test_a_damaged_lock_file(tmp_path, lock):
    store = _crash(tmp_path, 1, [Item(SCRIPT, "script-1", "one", "a")])
    (store.folder / recovery.LOCK).write_text(json.dumps(lock))
    assert len(recovery.orphans(tmp_path, alive=_dead)) == 1


GARBAGE = ["garbage", 7, ["a", "b"], "", b"\x00\x01", {"a": 1}, -1e300]


@pytest.mark.parametrize("value", GARBAGE, ids=repr)
def test_garbage_settings_do_not_stop_the_start(win, value):
    settings = win._settings()
    known = set(settings.allKeys())
    win.save_layout()
    keys = set(settings.allKeys()) | {"modelPanel", "cedricPanel"}
    for key in keys:
        settings.setValue(key, value)
    try:
        win.restore_layout()
        # And with the window's own bytes sound, so the rest is read.
        settings.setValue("geometry", win.saveGeometry())
        settings.setValue("windowState", win.saveState(win.STATE_VERSION))
        assert win.restore_layout()
    finally:
        for key in keys - known:
            settings.remove(key)
        win.reset_layout()


def test_a_failed_write_leaves_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / "a.txt"
    path.write_text("old")

    def full(*_a):
        raise OSError("No space left on device")
    monkeypatch.setattr(files.os, "fsync", full)
    with pytest.raises(OSError):
        files.write_text(path, "new")
    assert path.read_text() == "old"
    assert [p.name for p in tmp_path.iterdir()] == ["a.txt"]


def test_an_mlx_that_fails_part_way_keeps_the_old_one(tmp_path, monkeypatch):
    from evans.console.live import Cell, LiveDocument, mlx
    path = tmp_path / "a.mlx"
    document = LiveDocument([Cell.code("x = 1")])
    mlx.write_mlx(document, path)
    before = path.read_bytes()
    monkeypatch.setattr(mlx.zipfile.ZipFile, "writestr",
                        lambda *a, **k: (_ for _ in ()).throw(OSError("full")))
    with pytest.raises(OSError):
        mlx.write_mlx(document, path)
    assert path.read_bytes() == before


def test_save_loop_as_says_when_it_fails(win, tmp_path, monkeypatch):
    from evans.ui import mainwindow
    said = []
    monkeypatch.setattr(mainwindow.QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "no" / "x.json"), ""))
    monkeypatch.setattr(mainwindow.QMessageBox, "critical",
                        lambda *a: said.append(a[2]))
    win._export_session()
    assert said and "could not be written" in said[0]


@pytest.mark.parametrize("change", [
    {"version": "two"}, {"blocks": {"G": {"num": [None], "den": [1, None]}}},
    {"blocks": {"G": 5}}, {"blocks": 3}])
def test_a_damaged_project_loop_is_refused_with_a_message(
        win, tmp_path, monkeypatch, change):
    from evans import project
    made = project.create(tmp_path / "p", "p")
    data = json.loads(made.loop_path.read_text(encoding="utf-8"))
    data.update(change)
    made.loop_path.write_text(json.dumps(data), encoding="utf-8")
    said = []
    monkeypatch.setattr(win, "_inform_project", lambda *a: said.append(a))
    assert not win.open_project(made.root, settled=True)
    assert said


def test_an_uncaught_error_is_shown_and_logged(tmp_path, monkeypatch):
    from evans.ui import crashlog
    shown = []
    monkeypatch.setattr(crashlog, "log_path", lambda: tmp_path / "evans.log")
    monkeypatch.setattr(crashlog, "_show", shown.append)
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(crashlog.threading, "excepthook",
                        crashlog.threading.excepthook)
    monkeypatch.setattr(sys, "__excepthook__", lambda *a: None)
    logger = logging.getLogger("evans")
    monkeypatch.setattr(logger, "handlers", list(logger.handlers))
    crashlog.install()
    try:
        raise RuntimeError("the plant is on fire")
    except RuntimeError:
        sys.excepthook(*sys.exc_info())
    assert "the plant is on fire" in shown[0]
    assert "Traceback" in (tmp_path / "evans.log").read_text(encoding="utf-8")


def test_about_links_the_licences_of_a_packaged_build(tmp_path, monkeypatch):
    from evans.ui.mainwindow import about_html
    assert "Third-party" not in about_html()
    (tmp_path / "THIRD-PARTY-NOTICES.txt").write_text("x")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert "THIRD-PARTY-NOTICES.txt" in about_html()


def test_an_old_live_script_keeps_its_accents(tmp_path):
    from evans.console.live import load, save
    path = tmp_path / "old.m"
    path.write_bytes("%[text] D\u00e9riv\u00e9e\nx = 1;\n".encode("cp1252"))
    save(load(path), path)
    assert "D\u00e9riv\u00e9e" in path.read_text(encoding="utf-8")


def test_a_model_script_keeps_later_keys():
    from evans.sim.scripts import ModelScript
    entry = {"path": "a.m", "on_open": True, "before_run": False, "stop": 1}
    assert ModelScript.from_entry(entry).to_entry() == entry
