"""The Files tab: an empty folder cannot be left open; one with files toggles."""

from __future__ import annotations

import time

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _settle(app, rounds=40):
    for _ in range(rounds):
        app.processEvents()
        time.sleep(0.01)


def _panel(app, tmp_path):
    from evans.ui.project_files import ProjectFilesPanel
    (tmp_path / "empty").mkdir()
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "a.m").write_text("x = 1\n")
    panel = ProjectFilesPanel()
    panel.model.setRootPath(str(tmp_path))
    panel.tree.setRootIndex(
        panel._proxy.mapFromSource(panel.model.index(str(tmp_path))))
    panel.resize(300, 300)
    panel.show()
    panel._stack.setCurrentWidget(panel.tree)
    _settle(app)
    return panel


def _index(panel, tmp_path, name):
    return panel._proxy.mapFromSource(panel.model.index(str(tmp_path / name)))


def test_an_empty_folder_does_not_stay_open(app, tmp_path):
    panel = _panel(app, tmp_path)
    index = _index(panel, tmp_path, "empty")
    panel.tree.expand(index)
    # Read on a thread of the model's own, as below: wait for it.
    deadline = time.monotonic() + 15
    while panel.tree.isExpanded(index) and time.monotonic() < deadline:
        _settle(app, 5)
        index = _index(panel, tmp_path, "empty")
    assert not panel.tree.isExpanded(index)
    assert not panel._proxy.hasChildren(index)      # so: no arrow
    panel.close()


def test_a_folder_with_files_still_opens_and_closes(app, tmp_path):
    panel = _panel(app, tmp_path)
    full = str(tmp_path / "full")
    panel.model.fetchMore(panel.model.index(full))
    # Read, as by the time of a click. The model reads on a thread of its
    # own: a fixed wait was too short on CI's slower machines. Indexes are
    # taken afresh each time: one held while the model changed went stale
    # (a segfault on macOS CI, no rows on Linux CI, 2026-11-30).
    deadline = time.monotonic() + 15
    while (panel.model.rowCount(panel.model.index(full)) < 1
           and time.monotonic() < deadline):
        _settle(app, 5)
    panel.tree.expand(_index(panel, tmp_path, "full"))
    _settle(app)
    index = _index(panel, tmp_path, "full")
    assert panel.tree.isExpanded(index)
    assert panel._proxy.rowCount(index) == 1
    panel.tree.collapse(index)
    assert not panel.tree.isExpanded(_index(panel, tmp_path, "full"))
    panel.close()
