"""
Bug loop, round 10: what the round-9 hunt found (tickets 901-916).

The window tests press real keys and buttons where offscreen Qt allows it.
"""

from __future__ import annotations

import os

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from evans.console.interpreter import Interpreter
from evans.core.architecture import CourseArchitecture
from evans.ui import recovery
from evans.ui.mainwindow import MainWindow, Workspace


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def window(app):
    w = MainWindow(CourseArchitecture())
    w.resize(1400, 900)
    w.show()
    pump()
    yield w
    w._console.editor.close_all_settled()
    w._sim_tab.mark_saved()
    w.hide()
    w.deleteLater()          # or it slows every test file after this one


@pytest.fixture
def win(window, monkeypatch):
    w = window
    monkeypatch.setattr(w._console.live, "_ask_to_save", lambda: "discard")
    monkeypatch.setattr(w._console.editor, "_ask_to_save",
                        lambda _d: "discard")
    monkeypatch.setattr(w._sim_tab, "_ask_to_save", lambda: "discard")
    yield w
    w._console.editor.close_all_settled()
    w._sim_tab.mark_saved()
    if w.project is not None:
        w.close_project()
    controller = getattr(w, "_recovery", None)
    if controller is not None:
        controller.stop()
        del w._recovery


def pump():
    for _ in range(5):
        QApplication.processEvents()


@pytest.fixture
def it():
    return Interpreter()


def run(it, source: str):
    results = it.run_script(source, "matlab")
    failed = [r for r in results if r.error]
    assert not failed, f"{failed[0].source!r} → {failed[0].error}"
    return results


# ── 914, 915, 916: what save writes, load gives back ──────────────

FLAGS = ["", "-v7.3"]


def round_trip(it, tmp_path, flag, setup, checks):
    """Make variables, save and load them, and check each expression."""
    path = (tmp_path / "v.mat").as_posix()
    run(it, setup)
    run(it, f"save {path} {flag}\nclear\nload {path}")
    for expression, expected in checks:
        run(it, f"got = {expression};")
        got = it.namespace["got"]
        assert np.array_equal(got, expected), f"{expression} = {got!r}"
        if isinstance(expected, str):
            assert isinstance(got, str)


@pytest.mark.parametrize("flag", FLAGS)
def test_914_whole_numbers_stay_double(it, tmp_path, flag):
    round_trip(it, tmp_path, flag,
               "x = 1; n = numel([1 2]); s.a = 2; c = {4}; t = struct('v', {5, 6});",
               [("class(x)", "double"), ("x/3", 1 / 3), ("class(n)", "double"),
                ("class(s.a)", "double"), ("class(c{1})", "double"),
                ("class(t(2).v)", "double"), ("size(t)", [1, 2])])


@pytest.mark.parametrize("flag", FLAGS)
def test_915_cells_and_struct_arrays_keep_their_shape(it, tmp_path, flag):
    round_trip(it, tmp_path, flag,
               "c = {1, 'x', [1 2]; 2, 'y', 3}; s.c = {1, 2; 3, 4};\n"
               "col = {1; 2}; e = cell(2, 0); nd = cell(2, 2, 2);\n"
               "sa = struct('a', {1, 2; 3, 4});\n"
               "cs = {struct('a', 1), struct('a', 2)};",
               [("size(c)", [2, 3]), ("c{2, 2}", "y"), ("size(s.c)", [2, 2]),
                ("s.c{2, 1}", 3), ("size(col)", [2, 1]), ("size(e)", [2, 0]),
                ("size(nd)", [2, 2, 2]), ("size(sa)", [2, 2]),
                ("sa(2, 1).a", 3), ("class(cs)", "cell"), ("size(cs)", [1, 2])])


@pytest.mark.parametrize("flag", FLAGS)
def test_916_classes_and_empties_survive(it, tmp_path, flag):
    round_trip(it, tmp_path, flag,
               "a = int8([1 2; 3 4]); k = uint16(7); y = single(1.5);\n"
               "w = single(1 + 2i); e = zeros(2, 0, 'int8'); l = logical([]);\n"
               "r = zeros(1, 0); b = true; z = complex(1, 0); ch = ['ab'; 'cd'];\n"
               "m.z = complex(1, 2); m.l = true; es = struct();",
               [("class(a)", "int8"), ("class(k)", "uint16"),
                ("class(y)", "single"), ("class(w)", "single"), ("w", 1 + 2j),
                ("class(e)", "int8"), ("size(e)", [2, 0]),
                ("class(l)", "logical"), ("size(r)", [1, 0]),
                ("class(b)", "logical"), ("z", 1), ("size(ch)", [2, 2]),
                ("class(ch)", "char"), ("m.z", 1 + 2j),
                ("class(m.l)", "logical"), ("isstruct(es)", True)])


def test_915_append_keeps_what_was_there(it, tmp_path):
    path = (tmp_path / "v.mat").as_posix()
    run(it, f"x = 1; c = {{1, 2; 3, 4}}; z = complex(1, 2); save {path}\n"
            f"q = 3; save {path} q -append\nclear; load {path}")
    assert it.namespace["z"] == 1 + 2j and it.namespace["q"] == 3
    run(it, "n = size(c); k = class(x);")
    assert list(it.namespace["n"]) == [2, 2] and it.namespace["k"] == "double"


def test_915_a_file_from_an_older_evans_still_loads(it, tmp_path):
    """It wrote a struct array as a row of structs, in scipy's own header."""
    import scipy.io
    cells = np.empty((1, 2), dtype=object)
    cells[0, 0], cells[0, 1] = {"a": 1.0}, {"a": 2.0}
    path = tmp_path / "old.mat"
    scipy.io.savemat(path, {"s": cells})
    run(it, f"load {path.as_posix()}\nv = s(2).a;")
    assert it.namespace["v"] == 2


# ── 901, 902: crash recovery ──────────────────────────────────────


def crash(root, pid, items):
    store = recovery.RecoveryStore(root, pid=pid, started=float(pid))
    store.begin()
    store.write(items)
    return store


def script(text, path):
    return recovery.Item(recovery.SCRIPT, "script-1", "a.m", text, str(path))


def two_crashes(win, tmp_path, monkeypatch):
    path = tmp_path / "a.m"
    path.write_text("disk = 0", encoding="utf-8")
    root = tmp_path / "recovery"
    first = crash(root, 999_001, [script("first = 1", path)])
    second = crash(root, 999_002, [script("second = 2", path)])
    monkeypatch.setattr(recovery, "process_alive", lambda _pid: False)
    monkeypatch.setattr(win, "_ask_recovery", lambda items: "restore")
    return path, root, first, second


def test_901_both_versions_of_a_file_come_back(win, tmp_path, monkeypatch):
    path, root, first, second = two_crashes(win, tmp_path, monkeypatch)
    win.start_recovery(root=root)
    editor = win._console.editor
    open_ = {d.name: d for d in editor.documents() if d.modified}
    assert open_["a.m"].text() == "second = 2"
    assert open_["a.m (older copy)"].text() == "first = 1"
    assert open_["a.m (older copy)"].path is None
    assert path.read_text(encoding="utf-8") == "disk = 0"


def test_902_restored_work_is_on_disk_at_once(win, tmp_path, monkeypatch):
    path, root, first, second = two_crashes(win, tmp_path, monkeypatch)
    win.start_recovery(root=root)
    assert not first.folder.exists() and not second.folder.exists()
    copies = [p.read_text(encoding="utf-8") for p in root.rglob("*.txt")]
    assert sorted(copies) == ["first = 1", "second = 2"]
    # A second crash keeps the older copy's name.
    store = win._recovery.store
    [left] = recovery.orphans(root)
    assert left.folder == store.folder
    assert {i.extra.get("label", "") for i in left.items} \
        == {"", "a.m (older copy)"}


def test_902_with_autosave_off(win, tmp_path, monkeypatch):
    path, root, first, second = two_crashes(win, tmp_path, monkeypatch)
    monkeypatch.setattr(win, "_autosave_enabled", False)
    win.start_recovery(root=root)
    assert len(list(root.rglob("*.txt"))) == 2


def test_902_old_folders_stay_when_the_copy_cannot_be_written(
        win, tmp_path, monkeypatch):
    path, root, first, second = two_crashes(win, tmp_path, monkeypatch)

    def full(self, items):
        raise OSError("disk full")

    win._recovery = recovery.RecoveryController(win.recovery_items, root)
    left = recovery.orphans(root)
    monkeypatch.setattr(recovery.RecoveryStore, "write", full)
    win.offer_recovery(left)
    assert first.folder.exists() and second.folder.exists()


# ── 903: renaming and deleting in the Files tab ───────────────────


def files_project(win, tmp_path, monkeypatch):
    from evans import project as projects
    from evans.sim.model import SimModel
    made = projects.create(tmp_path / "proj")
    scripts = made.root / "scripts"
    scripts.mkdir(exist_ok=True)
    (scripts / "a.m").write_text("x = 1", encoding="utf-8")
    (scripts / "l.m").write_text("%[text] Hello\n", encoding="utf-8")
    model = SimModel("m")
    model.add("Step", "r", x=0, y=0)
    model.save(made.root / "m.evx")
    win.open_project(made.file, settled=True)
    pump()
    return made.root


def rename(win, monkeypatch, path, name):
    panel = win._files
    monkeypatch.setattr(panel, "_ask_name", lambda *a, **k: name)
    menu = panel.menu_for(path)
    next(a for a in menu.actions() if a.text() == "Rename…").trigger()
    pump()


def test_903_an_open_script_follows_its_rename(win, tmp_path, monkeypatch):
    root = files_project(win, tmp_path, monkeypatch)
    editor = win._console.editor
    old = root / "scripts" / "a.m"
    win.open_recent(old)
    document = editor.current_document()
    rename(win, monkeypatch, old, "b.m")
    assert document.path == (root / "scripts" / "b.m").resolve()
    win._stack.set_current(Workspace.CONSOLE)
    document.code.selectAll()
    QTest.keyClicks(document.code, "x = 2")
    QTest.keyClick(document.code, Qt.Key_S, Qt.ControlModifier)
    pump()
    assert not old.exists()
    assert (root / "scripts" / "b.m").read_text(encoding="utf-8") == "x = 2"
    # The folder renamed under it.
    rename(win, monkeypatch, root / "scripts", "code")
    assert document.path == (root / "code" / "b.m").resolve()


def test_903_an_open_model_follows_its_rename(win, tmp_path, monkeypatch):
    root = files_project(win, tmp_path, monkeypatch)
    tab = win._sim_tab
    tab.load_model(root / "m.evx")
    win._stack.set_current(Workspace.MODEL)
    rename(win, monkeypatch, root / "m.evx", "n.evx")
    assert tab.model_path == (root / "n.evx").resolve()
    assert tab._canvas.root_model().name == "n" and not tab.is_unsaved()
    tab._canvas.root_model().add("Gain", "g", x=100, y=0)
    tab.save_model()
    assert not (root / "m.evx").exists()
    assert '"g"' in (root / "n.evx").read_text(encoding="utf-8")


def test_903_a_deleted_file_shows_as_unsaved(win, tmp_path, monkeypatch):
    root = files_project(win, tmp_path, monkeypatch)
    tab, editor = win._sim_tab, win._console.editor
    tab.load_model(root / "m.evx")
    win.open_recent(root / "scripts" / "a.m")
    document = editor.current_document()
    monkeypatch.setattr(win._files, "_ask_delete", lambda _p: True)
    # A CI runner has no recycle bin.
    from PySide6 import QtCore

    class Trash:
        @staticmethod
        def moveToTrash(path):
            os.remove(path)
            return True
    monkeypatch.setattr(QtCore, "QFile", Trash)
    for path in (root / "scripts" / "a.m", root / "m.evx"):
        assert win._files.delete(path)
    assert document.modified and tab.is_unsaved()


def test_903_trust_follows_and_is_not_inherited(tmp_path):
    from evans.sim.scripts import path_key
    from evans.ui import persist
    persist.trust_model(tmp_path / "mine.evx")
    persist.trust_model(tmp_path / "old.evx")
    persist.move_trust(tmp_path / "mine.evx", tmp_path / "new.evx")
    persist.move_trust(tmp_path / "theirs.evx", tmp_path / "old.evx")
    trusted = persist.trusted_models()
    assert path_key(tmp_path / "new.evx") in trusted
    assert path_key(tmp_path / "mine.evx") not in trusted
    assert path_key(tmp_path / "old.evx") not in trusted


# ── 911, 912, 913: which file the model on the canvas is ──────────


def model_file(path, name="m"):
    from evans.sim.model import SimModel
    model = SimModel(name)
    model.add("Step", "r", x=0, y=0)
    model.save(path)
    return path


def console(win, source):
    failed = [r for r in win._console.interpreter.run_script(source, "matlab")
              if r.error]
    pump()
    assert not failed, failed[0].error


def ctrl_s(win):
    win._stack.set_current(Workspace.MODEL)
    pump()
    QTest.keyClick(win._sim_tab._canvas, Qt.Key_S, Qt.ControlModifier)
    pump()


def add_gain(tab, name="g"):
    model = tab._canvas.root_model()
    model.add("Gain", name, x=100, y=0)
    tab.model_edited(model)


def test_912_save_system_moves_the_model_to_the_new_file(win, tmp_path):
    orig = model_file(tmp_path / "orig.evx")
    copy = tmp_path / "copy.evx"
    tab = win._sim_tab
    tab.load_model(orig)
    before = orig.read_bytes()
    console(win, f"save_system('orig', '{copy.as_posix()}')")
    assert tab.model_path == copy and not tab.is_unsaved()
    add_gain(tab)
    ctrl_s(win)
    assert orig.read_bytes() == before
    assert '"g"' in copy.read_text(encoding="utf-8")


def test_912_save_system_of_an_untitled_model(win, tmp_path, monkeypatch):
    tab = win._sim_tab
    tab.new_model()
    add_gain(tab)
    monkeypatch.setattr(QFileDialog, "getSaveFileName",
                        lambda *a, **k: pytest.fail("Save asked for a name"))
    console(win, f"cd('{tmp_path.as_posix()}')\nsave_system")
    assert tab.model_path == tmp_path / "untitled.evx"
    assert not tab.is_unsaved()


def test_913_open_system_keeps_the_file(win, tmp_path):
    path = model_file(tmp_path / "disk1.evx")
    tab = win._sim_tab
    tab.new_model()
    console(win, f"cd('{tmp_path.as_posix()}')\n"
                 "load_system('disk1')\nopen_system('disk1')")
    assert tab.model_path == path and not tab.is_unsaved()
    # Edited before it was opened: unsaved.
    tab.new_model()
    model_file(tmp_path / "disk2.evx")
    console(win, f"cd('{tmp_path.as_posix()}')\n"
                 "load_system('disk2')\nadd_block('built-in/Gain', 'disk2/g')"
                 "\nopen_system('disk2')")
    assert tab.model_path == tmp_path / "disk2.evx" and tab.is_unsaved()


def test_913_a_new_system_does_not_take_over_the_open_file(win, tmp_path):
    orig = model_file(tmp_path / "orig.evx")
    tab = win._sim_tab
    tab.load_model(orig)
    console(win, "new_system('fresh')\nopen_system('fresh')")
    assert tab.model_path is None and tab.is_unsaved()


def test_911_save_asks_before_replacing_a_change_on_disk(
        win, tmp_path, monkeypatch):
    path = model_file(tmp_path / "m.evx")
    tab = win._sim_tab
    tab.load_model(path)
    add_gain(tab)
    theirs = path.read_text(encoding="utf-8").replace('"r"', '"theirs"')
    path.write_text(theirs, encoding="utf-8")
    asked = []
    monkeypatch.setattr(tab, "_ask_overwrite",
                        lambda p: asked.append(p) or "cancel")
    ctrl_s(win)
    assert asked and path.read_text(encoding="utf-8") == theirs
    assert tab.is_unsaved()
    monkeypatch.setattr(tab, "_ask_overwrite", lambda p: "overwrite")
    ctrl_s(win)
    assert '"g"' in path.read_text(encoding="utf-8") and not tab.is_unsaved()
    # Its own save is not a change by someone else.
    add_gain(tab, "g2")
    monkeypatch.setattr(tab, "_ask_overwrite",
                        lambda p: pytest.fail("asked about its own file"))
    ctrl_s(win)
    assert not tab.is_unsaved()


# ── 910: a repeated pole does not stretch the window ──────────────


@pytest.mark.parametrize("a", [0.1, 1, 5])
@pytest.mark.parametrize("n", [2, 3, 4, 7, 9])
def test_910_repeated_real_poles(a, n):
    import control as ctl
    from scipy.special import gammaincc

    from evans.core.timeresp import compute_step_metrics, step_response
    den = np.poly([-a] * n)
    response = step_response(ctl.tf([den[-1]], den))
    t = np.linspace(0, 40 / a, 200001)
    y = 1 - gammaincc(n, a * t)
    ts = t[np.nonzero(np.abs(y - 1) > 0.02)[0][-1]]
    assert ts < response.t[-1] < 2 * ts
    assert compute_step_metrics(response).ts_2pct == pytest.approx(ts, rel=0.01)


def test_910_the_reported_cases(it):
    run(it, "[y, t] = step(tf(1, [1 3 3 1])); e = t(end);\n"
            "S = stepinfo(tf(1, [1 3 3 1]));\n"
            "[y, t] = step(tf(8, [1 6 12 8])); e2 = t(end);")
    assert 8 < it.namespace["e"] < 12 and it.namespace["e2"] < 8
    info = it.namespace["S"]
    assert info["RiseTime"] == pytest.approx(4.22, abs=0.02)
    assert info["SettlingTime"] == pytest.approx(7.52, abs=0.02)


# ── 907, 908, 909: step metrics, the report, gain for damping ─────


def test_907_negative_final_value():
    import control as ctl

    from evans.core.timeresp import compute_step_metrics, step_response
    loop = ctl.tf([-1], [1, 0.5])                      # settles at -2
    m = compute_step_metrics(step_response(loop))
    up = compute_step_metrics(step_response(-loop))
    assert m.y_inf == pytest.approx(-2)
    assert m.Mp_pct == 0 and np.isnan(m.tp) and np.isnan(m.Mu_abs)
    assert m.tr_1090 == pytest.approx(up.tr_1090)
    assert m.ts_2pct == pytest.approx(up.ts_2pct)
    # A negative peak is where the response goes furthest its own way.
    ringing = ctl.tf([-1], [1, 0.4, 1])
    m = compute_step_metrics(step_response(ringing))
    assert m.y_max < -1 and m.Mp_pct == pytest.approx(52.7, abs=0.5)


def test_908_no_steady_state_on_an_unstable_loop():
    import control as ctl

    from evans.core.report import text_report
    arch = CourseArchitecture(G=ctl.tf([-1, 1], [1, 2, 1]),
                              K2=ctl.tf([2.5], [1]))
    text = text_report(arch)
    assert "DC gain = N/A" in text
    after = text[text.index("STEADY-STATE"):]
    for line in ("e_ss (step)      = N/A", "|S(0)| = N/A,  |T(0)| = N/A",
                 "no steady state"):
        assert line in after
    assert "Bandwidth (−3 dB) =" not in after


def test_908_performance_tab(win):
    import control as ctl

    from evans.ui.tabs.performance_tab import PerformanceTab
    arch = CourseArchitecture(G=ctl.tf([-1, 1], [1, 2, 1]),
                              K2=ctl.tf([2.5], [1]))
    tab = PerformanceTab(arch)
    tab.refresh(arch)
    table = tab._ess_table
    shown = {table.item(r, 0).text(): table.item(r, 1).text()
             for r in range(table.rowCount())}
    assert shown["e_ss (step)"] == "N/A" and shown["|T(0)| (DC tracking)"] == "N/A"
    tab.deleteLater()


def test_909_gain_for_damping_meets_the_target_or_says_so():
    import control as ctl

    from evans.core.designer import gain_for_damping
    plants = [ctl.tf([1], [1, 3, 12, 10]), ctl.tf([1], [1, 4.5, 10, 4]),
              ctl.tf([1, 3], [1, 2, 2, 0])]
    for plant in plants:
        for zeta in (0.2, 0.5, 0.7):
            point = gain_for_damping(plant, zeta)
            assert point is None or point.zeta == pytest.approx(zeta, abs=1e-3)
    assert gain_for_damping(plants[0], 0.5) is None
    assert gain_for_damping(plants[0], 0.2) is not None


# ── 906: crossings are found with no continuous states too ────────


def relay_on_a_sine():
    from evans.sim.model import SimModel
    model = SimModel("m")
    model.add("Sine", "s", frequency=2 * np.pi / 100)
    model.add("Relay", "r", on_point=0.0, off_point=0.0)
    model.connect("s", "r.in")
    return model


def switching_times(result):
    y = np.ravel(next(v for k, v in result.signals.items()
                      if result.label(k).startswith("r")))
    return result.t[np.nonzero(np.diff(y))[0] + 1]


def test_906_a_relay_switches_at_the_crossing():
    from evans.sim.solver import simulate
    times = switching_times(simulate(relay_on_a_sine(), 1001, "RK45"))
    np.testing.assert_allclose(times, np.arange(50, 1001, 50), atol=1e-6)
    # A fixed-step solver still switches on its steps.
    fixed = switching_times(simulate(relay_on_a_sine(), 1001, "ode4",
                                     max_step=7.0))
    assert np.allclose(fixed % 7, 0)


def test_906_a_triggered_subsystem_samples_at_the_edge(it):
    run(it, "new_system('t')\n"
            "add_block('built-in/Clock', 't/c')\n"
            "add_block('built-in/Sine', 't/s', 'Frequency', '2*pi')\n"
            "add_block('built-in/SubSystem', 't/sub')\n"
            "add_block('built-in/Trigger', 't/sub/T')\n"
            "add_block('built-in/Inport', 't/sub/In1')\n"
            "add_block('built-in/Outport', 't/sub/Out1')\n"
            "add_line('t/sub', 'In1/1', 'Out1/1')\n"
            "add_block('built-in/ToWorkspace', 't/w', 'VariableName', 'y')\n"
            "add_line('t', 'c/1', 'sub/1')\n"
            "add_line('t', 's/1', 'sub/Trigger')\n"
            "add_line('t', 'sub/1', 'w/1')\n"
            "out = sim('t', 'StopTime', '3.25');\nv = unique(out.y.Data);")
    # (A sine leaving 0 at t = 0 also fires the trigger, as before.)
    np.testing.assert_allclose(np.unique(np.round(it.namespace["v"], 6)),
                               [0, 1, 2, 3], atol=1e-6)


# ── 904, 905: port names, and a Subsystem from add_block ──────────


def test_904_enable_and_trigger_port_names(it):
    run(it, "new_system('e')\n"
            "add_block('built-in/Constant', 'e/c')\n"
            "add_block('built-in/SubSystem', 'e/sub')\n"
            "add_block('built-in/Enable', 'e/sub/E')\n"
            "add_line('e', 'c/1', 'sub/Enable')\n"
            "delete_line('e', 'c/1', 'sub/Enable')\n"
            "add_line('e', 'c/1', 'sub/enable')")
