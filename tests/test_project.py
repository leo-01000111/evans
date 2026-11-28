"""
Projects as folders (Phase 8, R7): the Qt-free core in ``evans/project.py``.

``tests/fixtures/projects/v1/`` holds a project written by the first build
with projects. THE FIXTURE MUST NEVER BE EDITED OR DELETED WITHIN 1.x: a
format change adds a new fixture and keeps this one loading.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evans import project
from evans.core.architecture import CourseArchitecture
from evans.core.session import load_session_dict
from evans.project import EXTENSION, FORMAT, VERSION, Project, ProjectError

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "projects" / "v1" / "Pendulum"


# ---------------------------------------------------------------- create

def test_create_makes_the_layout(tmp_path):
    root = tmp_path / "MyProject"
    proj = project.create(root, "MyProject")
    assert proj.root == root and proj.name == "MyProject"
    assert (root / f"MyProject{EXTENSION}").is_file()
    assert (root / "loop.json").is_file()
    for sub in project.SUBFOLDERS:
        assert (root / sub).is_dir()
    data = json.loads(proj.file.read_text(encoding="utf-8"))
    assert data == {"format": FORMAT, "version": VERSION,
                    "name": "MyProject", "loop": "loop.json"}


def test_create_writes_a_default_loop_that_loads(tmp_path):
    proj = project.create(tmp_path / "P")
    arch = CourseArchitecture()
    load_session_dict(arch, project.load_loop(proj))
    assert project.load_loop(proj) == project.default_loop()


def test_create_defaults_the_name_to_the_folder(tmp_path):
    assert project.create(tmp_path / "Rig").name == "Rig"


def test_create_in_an_existing_folder_keeps_its_files(tmp_path):
    (tmp_path / "notes.m").write_text("x = 1;\n", encoding="utf-8")
    proj = project.create(tmp_path, "Here")
    assert (tmp_path / "notes.m").read_text(encoding="utf-8") == "x = 1;\n"
    assert tmp_path / "notes.m" in project.files(proj)


def test_create_keeps_an_existing_loop(tmp_path):
    (tmp_path / "loop.json").write_text('{"keep": true}', encoding="utf-8")
    project.create(tmp_path, "Here")
    assert json.loads((tmp_path / "loop.json").read_text()) == {"keep": True}


def test_create_refuses_a_folder_that_holds_a_project(tmp_path):
    project.create(tmp_path, "First")
    with pytest.raises(ProjectError, match="already holds a project"):
        project.create(tmp_path, "Second")


def test_create_refuses_a_file(tmp_path):
    f = tmp_path / "file.txt"
    f.write_text("", encoding="utf-8")
    with pytest.raises(ProjectError, match="not a folder"):
        project.create(f, "X")


@pytest.mark.parametrize("name", ["", "  ", "a/b", "a\\b", "x:y", "..", "end."])
def test_create_refuses_a_bad_name(tmp_path, name):
    with pytest.raises(ProjectError):
        project.create(tmp_path / "P", name)
    assert not list(tmp_path.rglob(f"*{EXTENSION}"))


# ---------------------------------------------------------------- load / save

def test_load_accepts_the_folder_or_the_file(tmp_path):
    made = project.create(tmp_path / "P", "P")
    for path in (made.root, made.file):
        got = project.load(path)
        assert got.root == made.root and got.name == "P"
        assert got.loop_file == "loop.json"


def test_load_refuses_a_newer_version_naming_both(tmp_path):
    proj = project.create(tmp_path / "P")
    data = json.loads(proj.file.read_text())
    data["version"] = VERSION + 1
    proj.file.write_text(json.dumps(data))
    with pytest.raises(ProjectError) as info:
        project.load(proj.root)
    assert f"file format {VERSION + 1}" in str(info.value)
    assert f"this build reads {VERSION}" in str(info.value)


@pytest.mark.parametrize("text, match", [
    ("not json", "not valid JSON"),
    ("[1, 2]", "not an Evans project"),
    ('{"format": "evans-session"}', "not an Evans project"),
    ('{"format": "evans-project", "version": "one"}', "unreadable version"),
    ('{"format": "evans-project", "loop": ""}', "names no loop"),
])
def test_load_refuses_a_broken_file(tmp_path, text, match):
    (tmp_path / f"P{EXTENSION}").write_text(text, encoding="utf-8")
    with pytest.raises(ProjectError, match=match):
        project.load(tmp_path)


def test_load_refuses_what_is_not_a_project(tmp_path):
    with pytest.raises(ProjectError, match="holds no"):
        project.load(tmp_path)
    with pytest.raises(ProjectError, match="no such project"):
        project.load(tmp_path / "missing")
    other = tmp_path / "model.evx"
    other.write_text("{}", encoding="utf-8")
    with pytest.raises(ProjectError, match="not a project file"):
        project.load(other)


def test_load_with_several_project_files(tmp_path):
    root = tmp_path / "Rig"
    root.mkdir()
    for stem in ("Rig", "Other"):
        (root / f"{stem}{EXTENSION}").write_text(
            json.dumps({"format": FORMAT, "version": 1}), encoding="utf-8")
    assert project.load(root).name == "Rig"          # named after the folder
    (root / f"Rig{EXTENSION}").unlink()
    (root / f"Third{EXTENSION}").write_text("{}", encoding="utf-8")
    with pytest.raises(ProjectError, match="several project files"):
        project.load(root)


def test_unknown_keys_survive_a_save(tmp_path):
    proj = project.create(tmp_path / "P")
    data = json.loads(proj.file.read_text())
    data["future"] = {"x": [1, 2]}
    proj.file.write_text(json.dumps(data))
    again = project.load(proj.root)
    project.save(again)
    saved = json.loads(proj.file.read_text())
    assert saved["future"] == {"x": [1, 2]}
    assert saved["format"] == FORMAT and saved["version"] == VERSION


def test_the_file_name_is_the_project_name(tmp_path):
    proj = project.create(tmp_path / "P", "Old")
    proj.file.rename(proj.root / f"New{EXTENSION}")
    got = project.load(proj.root)
    assert got.name == "New" and got.file.is_file()


def test_save_leaves_no_part_file_and_survives_a_failed_write(tmp_path, monkeypatch):
    proj = project.create(tmp_path / "P")
    before = proj.file.read_text()
    assert not list(proj.root.glob("*.part"))

    def boom(src, dst):
        raise OSError("disk full")
    monkeypatch.setattr(project.os, "replace", boom)
    proj.extra["changed"] = True
    with pytest.raises(OSError):
        project.save(proj)
    assert proj.file.read_text() == before
    assert not list(proj.root.glob("*.part"))


def test_loop_round_trip_and_missing_loop(tmp_path):
    proj = project.create(tmp_path / "P")
    data = project.load_loop(proj)
    data["blocks"]["G"] = {"num": [2.0], "den": [1.0, 3.0]}
    project.save_loop(proj, data)
    assert project.load_loop(proj) == data
    proj.loop_path.unlink()
    assert project.load_loop(proj) == project.default_loop()
    proj.loop_path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ProjectError, match="could not read the loop"):
        project.load_loop(proj)


def test_subfolder_falls_back_to_the_root(tmp_path):
    proj = project.create(tmp_path / "P")
    assert proj.subfolder("models") == proj.root / "models"
    (proj.root / "figures").rmdir()
    assert proj.subfolder("figures") == proj.root


# ---------------------------------------------------------------- find

def test_find_walks_up_to_the_project(tmp_path):
    proj = project.create(tmp_path / "P")
    deep = proj.root / "scripts" / "sub" / "a.m"
    deep.parent.mkdir(parents=True)
    deep.write_text("", encoding="utf-8")
    assert project.find(deep) == proj.root.resolve()
    assert project.find(deep.parent) == proj.root.resolve()
    assert project.find(proj.file) == proj.root.resolve()


def test_find_outside_any_project(tmp_path):
    (tmp_path / "loose.m").write_text("", encoding="utf-8")
    # tmp_path sits under the system temp folder, which holds no project.
    assert project.find(tmp_path / "loose.m") is None


# ---------------------------------------------------------------- files

def test_files_lists_documents_and_skips_the_rest(tmp_path):
    proj = project.create(tmp_path / "P")
    wanted = [proj.root / "models" / "plant.evx",
              proj.root / "scripts" / "run.m",
              proj.root / "scripts" / "notes.mlx",
              proj.root / "data" / "log.MAT",
              proj.root / "data" / "log.csv",
              proj.root / "figures" / "bode.png",
              proj.root / "top.m"]
    skipped = [proj.root / ".git" / "config.m",
               proj.root / "scripts" / "__pycache__" / "x.m",
               proj.root / "readme.txt",
               proj.root / "loop.json"]
    for f in wanted + skipped:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("", encoding="utf-8")
    assert project.files(proj) == sorted(wanted)


def test_files_gives_up_on_a_huge_folder(tmp_path, monkeypatch):
    proj = project.create(tmp_path / "P")
    monkeypatch.setattr(project, "MAX_ENTRIES", 20)
    for i in range(50):
        (proj.root / f"s{i:02}.m").write_text("", encoding="utf-8")
    got = project.files(proj)
    assert 0 < len(got) <= 20


# ---------------------------------------------------------------- the frozen fixture

def test_the_v1_fixture_loads():
    proj = project.load(FIXTURE)
    assert proj.name == "Pendulum" and proj.loop_file == "loop.json"
    assert proj.extra == {}
    arch = CourseArchitecture()
    load_session_dict(arch, project.load_loop(proj))
    g = arch.block_tf("G")
    assert list(g.den[0][0]) == pytest.approx([1.0, 0.5, -9.81])
    names = {p.relative_to(FIXTURE).as_posix() for p in project.files(proj)}
    assert names == {"scripts/setup_pendulum.m", "data/step_response.csv"}


def test_the_v1_fixture_is_untouched():
    """Loading never writes: the fixture's bytes are what v1 wrote."""
    data = json.loads((FIXTURE / f"Pendulum{EXTENSION}").read_text("utf-8"))
    assert data == {"format": "evans-project", "version": 1,
                    "name": "Pendulum", "loop": "loop.json"}
    assert not list(FIXTURE.rglob("*.part"))


def test_project_is_a_plain_dataclass():
    p = Project(root=Path("x"), name="n")
    assert p.file == Path("x") / f"n{EXTENSION}"
    assert p.loop_path == Path("x") / "loop.json"
