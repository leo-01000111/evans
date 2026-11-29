"""
``tools/capture_screenshots.py``: the scene list and the command line.

No window is opened here; the tool itself needs a real screen. What this
guards is that every picture the README and the site use is still produced.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location(
        "capture_screenshots", ROOT / "tools" / "capture_screenshots.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_scene_names_are_unique_and_known(tool):
    names = tool.scene_names()
    assert len(names) == len(set(names))
    assert {"start", "analyse", "model", "console"} <= set(names)


def test_every_scene_has_a_file_per_mode(tool):
    for scene in tool.SCENES:
        files = {scene.filename(mode) for mode in tool.MODES}
        assert len(files) == len(tool.MODES)
        assert all(f.endswith(".png") for f in files)


def test_the_theme_pictures_of_the_readme_and_the_site_are_made(tool):
    made = {s.destination(m, None).relative_to(ROOT).as_posix()
            for s in tool.SCENES for m in tool.MODES}
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for path in set(re.findall(r"\((docs/theme-[a-z]+\.png)\)", readme)):
        assert path in made


def test_the_default_size_is_the_size_the_site_declares(tool):
    home = (ROOT / "site" / "pages" / "home.html").read_text(encoding="utf-8")
    w, h = tool.DEFAULT_SIZE
    assert f'width="{w}" height="{h}"' in home


def test_arguments_default_to_every_scene_and_the_real_folders(tool):
    args = tool.parse_args([])
    assert args.out is None and args.only is None
    assert args.size == tool.DEFAULT_SIZE


def test_arguments_out_only_and_size(tool, tmp_path):
    args = tool.parse_args(["--out", str(tmp_path), "--only", "start", "model",
                            "--size", "1280x720"])
    assert args.out == tmp_path
    assert args.only == ["start", "model"]
    assert args.size == (1280, 720)
    scene = next(s for s in tool.SCENES if s.name == "start")
    assert scene.destination("day", args.out) == tmp_path / "start-day.png"


def test_arguments_refuse_an_unknown_scene_and_a_bad_size(tool):
    with pytest.raises(SystemExit):
        tool.parse_args(["--only", "nope"])
    with pytest.raises(SystemExit):
        tool.parse_args(["--size", "big"])


def test_scroll_tabs_to_start_shows_the_first_tab(tool):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QSplitter, QWidget

    from evans.ui.side_panel import SidePanel
    app = QApplication.instance() or QApplication([])
    split = QSplitter(Qt.Horizontal)
    split.addWidget(QWidget())
    panel = SidePanel("test")
    for key, title in (("properties", "Properties"), ("scope", "Scope PID"),
                       ("cedric", "Cedric")):
        panel.add_tab(key, title)
    split.addWidget(panel)
    split.resize(900, 300)
    split.show()
    panel.set_open(True)
    panel.set_preferred_width(panel.MINIMUM_WIDTH)
    split.setSizes([900 - panel.MINIMUM_WIDTH, panel.MINIMUM_WIDTH])
    panel.set_current("cedric")
    app.processEvents()
    tool.scroll_tabs_to_start(panel)
    assert panel.current == "cedric"
    bar = panel._bar
    assert bar.tabRect(0).left() >= 0
    assert bar.tabRect(bar.count() - 1).right() <= bar.width()
    split.close()
