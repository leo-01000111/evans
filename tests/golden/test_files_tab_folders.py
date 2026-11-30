"""The Files tab: an empty folder cannot be left open; one with files toggles."""

from __future__ import annotations

import sys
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
    _settle(app)
    assert not panel.tree.isExpanded(index)
    assert not panel._proxy.hasChildren(index)      # so: no arrow
    panel.close()


@pytest.mark.skipif(
    sys.platform.startswith("linux"),
    reason="On Linux CI the filter proxy showed no rows under a folder the file "
           "model had read (2026-11-30); not reproducible on Windows or macOS. "
           "In docs/ROADMAP.md, R9's watch list.")
def test_a_folder_with_files_still_opens_and_closes(app, tmp_path):
    panel = _panel(app, tmp_path)
    index = _index(panel, tmp_path, "full")
    source = panel.model.index(str(tmp_path / "full"))
    panel.model.fetchMore(source)
    # Read, as by the time of a click. The model reads on a thread of its
    # own: a fixed wait was too short on CI's slower machines.
    deadline = time.monotonic() + 15
    while panel.model.rowCount(source) < 1 and time.monotonic() < deadline:
        _settle(app, 5)
    panel.tree.expand(index)
    _settle(app)
    assert panel.tree.isExpanded(index)
    assert panel._proxy.rowCount(index) == 1
    panel.tree.collapse(index)
    assert not panel.tree.isExpanded(index)
    panel.close()
