"""
Small items of the pre-1.0 audit (0.38.2): fields a later 1.x adds survive
open and save, ``.m`` files in the old Windows encoding open, the installers
carry third-party notices, builds are pinned, the portable zip does not run
the installer.
"""

from __future__ import annotations

import json
import re
import runpy
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtWidgets import QApplication

from evans import project as projects
from evans import update
from evans.console.interpreter import Interpreter
from evans.core.architecture import CourseArchitecture
from evans.core.collection import SnapshotStore
from evans.core.session import load_session_dict, session_dict
from evans.sim.edit import group_into_subsystem, ungroup_subsystem
from evans.sim.model import SimModel
from evans.ui.sim.canvas import SimCanvas
from evans.ui.sim.commands import ModelEdit, PasteBlocks

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


# ── unknown keys ──────────────────────────────────────────────

def _later_model() -> dict:
    """A model as a later 1.x might write it: optional fields everywhere."""
    model = SimModel("later")
    model.add("Step", "Step1")
    model.add("Gain", "Gain1", x=100.0)
    model.connect("Step1", "Gain1")
    model.annotations.append({"text": "note", "x": 0.0, "y": 0.0})
    data = model.to_dict()
    data["later_top"] = {"a": [1, 2]}
    data["settings"]["LaterSetting"] = "on"
    for entry in data["blocks"]:
        entry["later_block"] = entry["id"]
    data["connections"][0]["later_wire"] = 3
    data["annotations"][0]["later_note"] = True
    return data


def _extras(data: dict) -> tuple:
    return (data.get("later_top"), data["settings"].get("LaterSetting"),
            sorted(e.get("later_block", "") for e in data["blocks"]),
            [c.get("later_wire") for c in data["connections"]],
            [a.get("later_note") for a in data.get("annotations", [])])


def test_unknown_keys_survive_open_save_and_copy(tmp_path):
    data = _later_model()
    path = tmp_path / "later.evx"
    path.write_text(json.dumps(data), encoding="utf-8")
    model = SimModel.load(path)
    # Not modified by being opened: what would be saved is what was read.
    assert model.to_dict() == data
    model.save(path)
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert _extras(saved) == _extras(data)
    assert _extras(model.copy().to_dict()) == _extras(data)


def test_a_known_key_wins_over_a_stored_unknown_one():
    model = SimModel.from_dict(_later_model())
    model.extra["name"] = "other"
    model.extra_settings["StopTime"] = 99
    model.block("Gain1").file_extra["type"] = "Step"
    data = model.to_dict()
    assert data["name"] == "later" and data["settings"]["StopTime"] == 10.0
    assert [e["type"] for e in data["blocks"]] == ["Step", "Gain"]


def test_unknown_keys_survive_undo_redo_and_copy_paste(app):
    data = _later_model()
    canvas = SimCanvas(SimModel.from_dict(data))
    canvas.undo_stack.push(ModelEdit(
        canvas, "remove", lambda m: m.remove("Gain1")))
    canvas.undo_stack.undo()
    assert _extras(canvas.model.to_dict()) == _extras(data)
    canvas.undo_stack.redo()
    canvas.undo_stack.undo()
    assert _extras(canvas.model.to_dict()) == _extras(data)

    full = canvas.model.to_dict()
    canvas.undo_stack.push(PasteBlocks(
        canvas, {"blocks": full["blocks"],
                 "connections": full["connections"]}, 40, 40))
    pasted = canvas.model.to_dict()
    assert [e["later_block"] for e in pasted["blocks"]] == [
        "Step1", "Gain1", "Step1", "Gain1"]
    assert [c["later_wire"] for c in pasted["connections"]] == [3, 3]


def test_unknown_keys_survive_subsystems(app):
    data = _later_model()
    model = SimModel.from_dict(data)
    sub = group_into_subsystem(model, ["Step1", "Gain1"])
    inner = model.block(sub).inner_dict()
    assert sorted(e["later_block"] for e in inner["blocks"]) == ["Gain1", "Step1"]
    assert inner["connections"][0]["later_wire"] == 3

    # Entering and leaving keeps what is inside, and the subsystem's own.
    model.block(sub).file_extra["later_block"] = "sub"
    canvas = SimCanvas(model)
    before = json.dumps(canvas.root_model().to_dict(), sort_keys=True)
    canvas.descend(sub)
    canvas.ascend()
    assert json.dumps(canvas.root_model().to_dict(), sort_keys=True) == before

    ungroup_subsystem(canvas.model, sub)
    out = canvas.model.to_dict()
    assert sorted(e["later_block"] for e in out["blocks"]) == ["Gain1", "Step1"]
    assert out["connections"][0]["later_wire"] == 3


def test_unknown_keys_of_a_loop_survive_open_save_and_undo(tmp_path):
    project = projects.create(tmp_path / "P", "P")
    data = projects.load_loop(project)
    data["later_top"] = 1
    data["blocks"]["G"]["later_block"] = 2
    data["blocks"]["F9"] = {"num": [1.0], "den": [1.0]}
    projects.save_loop(project, data)

    arch = CourseArchitecture()
    load_session_dict(arch, projects.load_loop(project))
    out = session_dict(arch)
    assert out == data
    fresh = projects.default_loop()
    load_session_dict(arch, fresh)
    assert session_dict(arch) == fresh            # "New loop" starts clean
    load_session_dict(arch, out)                  # what undo does
    assert session_dict(arch) == data


def test_unknown_keys_of_a_snapshot_survive():
    store = SnapshotStore()
    store.take(CourseArchitecture(), "a")
    entries = store.as_list()
    entries[0]["later_top"] = 1
    entries[0]["blocks"]["G"]["later_block"] = 2
    store.replace(entries + entries)                   # relabels the second
    assert [e["later_top"] for e in store.as_list()] == [1, 1]
    assert [e["blocks"]["G"]["later_block"] for e in store.as_list()] == [2, 2]


# ── .m files that are not UTF-8 ───────────────────────────────

SCRIPT = "% réponse indicielle\r\nx = 3;\r\n"


@pytest.fixture
def editor(app):
    from evans.ui.console.script_editor import ScriptEditor
    widget = ScriptEditor()
    yield widget
    widget.deleteLater()


@pytest.mark.parametrize("encoding", ["cp1252", "utf-8-sig", "utf-8"])
def test_the_script_editor_opens_a_script_in_any_of_them(
        editor, tmp_path, encoding):
    path = tmp_path / "s.m"
    raw = SCRIPT.encode(encoding)
    path.write_bytes(raw)
    document = editor.load_file(path)
    assert document.text() == "% réponse indicielle\nx = 3;\n"
    assert path.read_bytes() == raw               # not rewritten on open
    assert editor.save(document)
    assert path.read_bytes().decode("utf-8").startswith("% réponse")


@pytest.mark.parametrize("raw", [b"\x00\x01\x02MATLAB", b"ab\x00cd",
                                 bytes(range(1, 32)) * 4])
def test_the_script_editor_still_refuses_binary(editor, tmp_path, raw):
    path = tmp_path / "b.m"
    path.write_bytes(raw)
    with pytest.raises(UnicodeDecodeError):
        editor.load_file(path)


@pytest.mark.parametrize("encoding", ["cp1252", "utf-8-sig"])
def test_function_files_and_run_read_them(tmp_path, encoding):
    (tmp_path / "nom.m").write_bytes(
        "function s = nom()\n% réponse\ns = 'réponse';\nend\n"
        .encode(encoding))
    (tmp_path / "go.m").write_bytes("mark = 'é';\n".encode(encoding))
    it = Interpreter()
    result = it.command(f"cd('{tmp_path.as_posix()}'); word = nom(); run('go.m')")
    assert result.ok, result.error
    assert it.variables()["word"] == "réponse"
    assert it.variables()["mark"] == "é"


def test_a_binary_function_file_is_refused(tmp_path):
    (tmp_path / "junk.m").write_bytes(b"\x00\x01\x02\x03")
    it = Interpreter()
    result = it.command(f"cd('{tmp_path.as_posix()}'); junk()")
    assert not result.ok and "junk.m" in str(result.error)


# ── third-party notices ───────────────────────────────────────

def _notices():
    return runpy.run_path(str(ROOT / "tools" / "build_notices.py"))


def test_the_notices_hold_every_licence(tmp_path):
    out = tmp_path / "THIRD-PARTY-NOTICES.txt"
    _notices()["write"](out)
    text = out.read_text(encoding="utf-8")
    for name in ("PySide6", "shiboken6", "numpy", "scipy", "matplotlib",
                 "sympy", "control", "pyqtgraph", "h5py", "httpx",
                 "openpyxl", "Python", "OpenSSL", "Archivo", "Martian Mono"):
        assert re.search(rf"^{name}\b", text, re.M | re.I), name
    assert "GNU LESSER GENERAL PUBLIC LICENSE" in text
    assert "https://download.qt.io/" in text
    assert "SIL OPEN FONT LICENSE" in text
    assert "Apache License" in text


def test_a_missing_licence_text_fails_the_build(tmp_path):
    module = _notices()
    write = module["write"]
    real = write.__globals__["licence_files"]
    write.__globals__["licence_files"] = (
        lambda dist: [] if dist.metadata["Name"].lower() == "numpy"
        else real(dist))
    with pytest.raises(SystemExit, match="numpy"):
        write(tmp_path / "n.txt")
    assert not (tmp_path / "n.txt").exists()


def test_the_spec_bundles_the_notices():
    spec = (ROOT / "packaging" / "evans.spec").read_text(encoding="utf-8")
    assert "build_notices.py" in spec and "THIRD-PARTY-NOTICES.txt" in spec


# ── pinned builds ─────────────────────────────────────────────

def test_the_constraints_pin_every_dependency():
    import tomllib

    from packaging.requirements import Requirement

    project = tomllib.loads(
        (ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    pins = {}
    for line in (ROOT / "constraints.txt").read_text(
            encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            req = Requirement(line)
            assert [s.operator for s in req.specifier] == ["=="], line
            pins[req.name.lower()] = next(iter(req.specifier)).version
    extras = project["optional-dependencies"]
    wanted = [*project["dependencies"], *extras["site"],
              *[d for d in extras["dev"] if not d.startswith("evans")]]
    for text in wanted:
        req = Requirement(text)
        assert req.specifier.contains(pins[req.name.lower()]), text


def test_ci_and_the_readme_use_the_constraints():
    ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    installs = re.findall(r'pip install -e "\.\[dev\]".*', ci)
    assert len(installs) == 3
    assert all("-c constraints.txt" in line for line in installs)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert 'pip install -e ".[dev]" -c constraints.txt' in readme


# ── the portable zip ──────────────────────────────────────────

def test_only_an_installed_copy_runs_the_installer(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "Evans.exe"))
    assert update.is_packaged() and not update.can_install()
    (tmp_path / "unins000.exe").write_bytes(b"MZ")
    assert update.can_install()


@pytest.mark.parametrize("platform, words", [
    ("win32", "portable"), ("darwin", "Mac app")])
def test_the_prompt_says_which_copy_cannot_update(
        app, monkeypatch, platform, words):
    from PySide6.QtWidgets import QMessageBox, QWidget

    from evans.ui.updater import Updater

    asked = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a: asked.append(a[2]) or QMessageBox.No)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(update, "is_packaged", lambda: True)
    release = update.Release((9, 0), "v9.0", "u", "Evans-Setup-9.0.exe",
                             "u", 1, None)
    parent = QWidget()
    Updater(parent)._ask_open_page(release)
    assert words in asked[0]
