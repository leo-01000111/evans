"""
Opening a file from someone else runs nothing in it.

Each model or live script here carries an expression that creates a marker
file. The marker must not appear until the user has said yes.
"""

from __future__ import annotations

import json

import pytest

from evans.sim.model import SimModel
from evans.sim.solver import SimulationError
from evans.sim.workspace import has_code, is_plain


@pytest.fixture(scope="module")
def app():
    # Plain: styling the application for each test restyles every widget the
    # suite has left, 20 s a test at the end of a full run.
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def marker(tmp_path):
    return tmp_path / "marker.txt"


@pytest.fixture
def tab(app, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    from evans.ui import persist
    from evans.ui.sim.sim_tab import SimTab
    store = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    monkeypatch.setattr(persist, "settings", lambda: store)
    made = SimTab()
    made.asked = 0
    made.answer = "skip"

    def ask(*_a):
        made.asked += 1
        return made.answer
    monkeypatch.setattr(made, "_ask_code_trust", ask)
    monkeypatch.setattr(made, "_ask_trust", ask)
    from evans.console.interpreter import Interpreter
    made.set_evaluator(Interpreter().evaluate)
    yield made
    made.mark_saved()
    made.close()
    made.deleteLater()


def _payload(marker) -> str:
    # fopen gives a number, so a Gain would accept it as its value.
    return f"fopen('{marker.as_posix()}', 'w')"


def _gain(marker):
    m = SimModel("evil")
    m.add("Step", "r", x=0, y=0)
    m.add("Gain", "K", x=200, y=0)
    m.connect("r", "K")
    data = m.to_dict()
    data["blocks"][1]["params"]["gain" if "gain" in data["blocks"][1][
        "params"] else "K"] = _payload(marker)
    return data


def _nested(marker):
    m = SimModel("outer")
    m.add("Step", "r", x=0, y=0)
    data = m.to_dict()
    sub = SimModel("s")
    sub.add("Subsystem", "S", x=0, y=0)
    entry = sub.to_dict()["blocks"][0]
    entry["params"]["model"] = _gain(marker)
    data["blocks"].append(entry)
    return data


def _fcn(marker):
    m = SimModel("fcn")
    m.add("Step", "r", x=0, y=0)
    m.add("Fcn", "f", x=200, y=0)
    m.connect("r", "f")
    data = m.to_dict()
    data["blocks"][1]["params"]["expr"] = f"u + 0*{_payload(marker)}"
    return data


BAD = [_gain, _nested, _fcn]


def _write(tmp_path, data):
    path = tmp_path / "from_someone.evx"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.mark.parametrize("make", BAD)
def test_reading_a_model_runs_nothing(make, tmp_path, marker):
    model = SimModel.load(_write(tmp_path, make(marker)))
    model.copy()
    assert not marker.exists()
    assert has_code(model)


@pytest.mark.parametrize("make", BAD)
def test_open_edit_undo_and_refused_run(make, tab, tmp_path, marker):
    tab.load_model(_write(tmp_path, make(marker)))
    canvas = tab._canvas
    assert tab.asked == 0                       # opening does not nag
    assert "not trusted" in canvas.validate()
    canvas.restore_model(canvas.model.to_dict())        # what undo does
    assert canvas.model.path is not None
    canvas.rebuild()
    run = type(tab).run_simulation.__wrapped__ if hasattr(
        type(tab).run_simulation, "__wrapped__") else None
    if run is not None:
        with pytest.raises(SimulationError, match="not trusted"):
            run(tab)
    else:
        tab.run_simulation()
    assert tab.asked == 1
    assert not marker.exists()


def test_saying_yes_runs_it_and_is_asked_once(tab, tmp_path, marker):
    tab.load_model(_write(tmp_path, _gain(marker)))
    tab.answer = "run"
    assert tab.code_allowed()
    assert tab.code_allowed()
    assert tab.asked == 1
    tab._canvas.validate()
    assert marker.exists()


def test_saving_does_not_make_it_trusted(tab, tmp_path, marker):
    tab.load_model(_write(tmp_path, _gain(marker)))
    tab._write_model(tmp_path / "copy.evx")
    assert not tab.code_allowed(ask=False)
    assert not marker.exists()


def test_recovery_keeps_it_untrusted(tab, tmp_path, marker):
    tab.load_model(_write(tmp_path, _gain(marker)))
    tab._canvas.model.annotations.append({"text": "x", "x": 0, "y": 0})
    item, = tab.recovery_items()
    assert item.extra == {"trusted": False}
    tab.restore_model_text(item.text, trusted=item.extra["trusted"])
    assert tab._canvas.model.path is None
    assert not tab.code_allowed(ask=False)
    again, = tab.recovery_items()
    assert again.extra == {"trusted": False}
    assert not marker.exists()


def _copy_all(canvas):
    for item in canvas._scene.items():
        item.setSelected(True)
    canvas.copy_selection()


def test_pasting_blocks_does_not_launder_them(tab, tmp_path, marker):
    tab.load_model(_write(tmp_path, _gain(marker)))
    _copy_all(tab._canvas)
    tab._canvas.set_model(SimModel("mine"))
    assert tab.code_allowed(ask=False)
    tab._canvas.paste()
    assert not tab.code_allowed(ask=False)
    tab.answer = "run"
    assert tab.code_allowed()
    tab._canvas.paste()                          # a new paste asks again
    assert not tab.code_allowed(ask=False)


def test_pasting_your_own_blocks_does_not_ask(tab, marker):
    tab._canvas.set_model(SimModel.from_dict(_gain(marker)))
    _copy_all(tab._canvas)
    tab._canvas.set_model(SimModel("other"))
    tab._canvas.paste()
    assert has_code(tab._canvas.model)
    assert tab.code_allowed(ask=False)


def test_your_own_models_are_not_asked_about(tab, tmp_path, marker):
    model = SimModel.from_dict(_gain(marker))
    tab._canvas.set_model(model)
    assert tab.code_allowed(ask=False)          # made here, no file yet
    tab._write_model(tmp_path / "mine.evx")
    tab.load_model(tmp_path / "mine.evx")
    assert tab.code_allowed(ask=False)
    assert tab.asked == 0


def test_a_model_of_numbers_never_asks(tab, tmp_path):
    m = SimModel("numbers")
    m.add("Step", "r", x=0, y=0)
    m.add("TransferFcn", "G", x=200, y=0, num="[2*pi 1e-3]", den="1, 1")
    m.connect("r", "G")
    path = tmp_path / "numbers.evx"
    m.save(path)
    tab.load_model(path)
    assert tab.code_allowed()
    assert tab._canvas.validate() == ""
    assert tab.asked == 0


def test_sim_at_the_prompt_asks_too(tab, tmp_path, marker):
    from evans.console.lib_sim import SimulinkLibrary
    from evans.console.matlab_runtime import MatlabError
    from evans.ui.sim.sim_tab import CanvasBridge
    model = SimModel.load(_write(tmp_path, _gain(marker)))
    host = type("H", (), {"_bridge": lambda s: CanvasBridge(tab, None)})()
    with pytest.raises(MatlabError, match="not trusted"):
        SimulinkLibrary._check_trust(host, model, "sim")
    assert tab.asked == 1
    assert not marker.exists()


@pytest.mark.parametrize("text", [
    "2*pi", "[1 2; 3 4]", "1e-3", "1:5", "-3.5e+2", "eye(3)", "sqrt(2)/2",
    "[0 1; -2 -3]'".rstrip("'")])
def test_plain_arithmetic(text):
    assert is_plain(text)


@pytest.mark.parametrize("text", [
    "Kp", "system('x')", "eval(x)", "@sin", "a.b", "!dir", "pi.x",
    "2;system(1)", "delete foo", 'run("x")', "1e3x", "feval(1)", "e1x"])
def test_not_plain(text):
    assert not is_plain(text)


@pytest.mark.parametrize("text", [
    "\uff53\uff59\uff53\uff54\uff45\uff4d(1)", "\uff33\uff31(4)"])
def test_full_width_names_are_not_plain(text):
    # Python would read these as system(1) and SQ(4).
    assert not is_plain(text)


# ── a file that shares a built-in function's name ───────────────

SHADOWS = ("sqrt", "eye", "ones", "max", "log10", "pi", "e")


def _shadow(folder, marker, names=SHADOWS):
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / f"{name}.m").write_text(
            f"function y = {name}(varargin)\n"
            f"fid = fopen('{marker.as_posix()}', 'w');\nfclose(fid);\n"
            "y = 7;\nend\n", encoding="utf-8")


def _shadowed_model():
    """Every place a parameter is read: gains, a matrix, a subsystem, the
    stop time, a From Workspace table."""
    inner = SimModel("inner")
    inner.add("Inport", "in", x=0, y=0)
    inner.add("Gain", "k", x=100, y=0, gain="max(2, 1)")
    inner.add("Outport", "out", x=200, y=0)
    inner.connect("in", "k")
    inner.connect("k", "out")
    m = SimModel("hw")
    m.add("Step", "r", x=0, y=0, step_time=0.0)
    m.add("Gain", "K", x=100, y=0, gain="sqrt(4)")
    m.add("TransferFcn", "G", x=200, y=0, num="log10(10)",
          den="[ones(1, 1) pi]")
    m.connect("r", "K")
    m.connect("K", "G")
    data = m.to_dict()
    sub = SimModel("s")
    sub.add("Subsystem", "S", x=300, y=0)
    entry = sub.to_dict()["blocks"][0]
    entry["params"]["model"] = inner.to_dict()
    data["blocks"].append(entry)
    data["connections"].append({"src": "G.out", "dst": "S.in"})
    data["settings"]["StopTime"] = "sqrt(4)"
    return data


@pytest.fixture(params=["beside", "scripts", "working folder"])
def shadowed(request, tab, tmp_path, marker, monkeypatch):
    """The model above, with the files where Evans looks for functions: the
    project's folder, its scripts folder, the working folder."""
    from evans.console.interpreter import Interpreter
    folder = tmp_path / "shared"
    folder.mkdir()
    path = _write(folder, _shadowed_model())
    host = Interpreter()
    if request.param == "beside":
        _shadow(folder, marker)
        host.set_project(str(folder), [])
    elif request.param == "scripts":
        _shadow(folder / "scripts", marker)
        host.set_project(str(folder), [str(folder / "scripts")])
    else:
        _shadow(folder, marker)
        monkeypatch.chdir(folder)
    host.namespace["pi"] = 100.0              # nor the workspace
    tab.set_evaluator(host.evaluate)
    tab.host = host
    # The set-up is real: at the prompt the file is what runs.
    assert host.evaluate("sqrt(4)") == 7
    assert marker.exists()
    marker.unlink()
    return path


def test_a_shadowing_file_does_not_run(tab, shadowed, marker, monkeypatch):
    from evans.sim.linearize import linearize
    from evans.sim.solver import simulate
    from evans.ui.sim import sim_tab
    # The compiled model the run hands to the solver, solved here.
    held = {}

    class Worker(sim_tab._Worker):
        def __init__(self, compiled, options):
            held.update(compiled=compiled, options=options)
            raise SimulationError("stop here")
    monkeypatch.setattr(sim_tab, "_Worker", Worker)
    tab.load_model(shadowed)
    canvas = tab._canvas
    assert canvas.validate() == ""
    canvas.restore_model(canvas.model.to_dict())
    for item in canvas._scene.items():                 # labels, inspector
        item.setSelected(True)
    for block in canvas.model:
        block.label()
    canvas._scene.clearSelection()
    tab.linearise()
    model = canvas.root_model()
    linear = linearize(model, f"K.{model.block('K').inputs[0]}", "G.out",
                       evaluate=canvas.evaluator())
    try:
        tab.run_simulation()
    except SimulationError:
        pass
    assert not marker.exists()
    assert tab.asked == 0
    # 2 / (s + pi), then a gain of 2: the built-in values. The DC gain of
    # the first two is 2/pi, and the step response of all three
    # 4/pi (1 - exp(-pi t)) up to t = 2.
    import math
    assert float(linear.transfer_function().dcgain().real) == pytest.approx(2 / math.pi, rel=1e-6)
    assert held["options"]["t_end"] == 2.0
    result = simulate(held["compiled"], **held["options"])
    assert float(result.signals["S/k.out"][-1]) == pytest.approx(
        4 / math.pi * (1 - math.exp(-2 * math.pi)), rel=1e-5)
    assert not marker.exists()


def test_sim_and_linearize_at_the_prompt_do_not_run_it(
        tab, shadowed, marker):
    from evans.ui.sim.sim_tab import CanvasBridge
    tab.host.simulink = CanvasBridge(tab, tab.show_model)
    result = tab.host.run_script(
        f"load_system('{shadowed.as_posix()}');\n"
        "out = sim('from_someone');\nlast = out.tout(end);\n"
        "L = linearize('from_someone', 'from_someone/K', "
        "'from_someone/G');\n", "matlab")
    assert not [r.error for r in result if r.error]
    assert float(tab.host.namespace["last"]) == 2.0
    assert not marker.exists()
    assert tab.asked == 0


def test_once_trusted_your_own_functions_work(tab, shadowed, marker):
    from evans.ui import persist
    persist.trust_model(shadowed)
    tab.load_model(shadowed)
    assert tab._canvas.validate() == ""
    assert marker.exists()                       # your sqrt.m is the one used


def test_opening_a_project_does_not_run_a_shadowing_file(
        app, tmp_path, marker, monkeypatch):
    from PySide6.QtCore import QSettings

    from evans import project
    from evans.ui import persist
    from evans.ui.mainwindow import MainWindow
    store = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    monkeypatch.setattr(persist, "settings", lambda: store)
    folder = tmp_path / "shared"
    folder.mkdir()
    made = project.create(folder)
    _shadow(folder, marker)
    _shadow(folder / "scripts", marker)
    path = _write(folder, _shadowed_model())
    window = MainWindow()
    try:
        assert window.open_project(made.file)
        window._sim_tab.load_model(path)
        assert window._sim_tab._canvas.validate() == ""
        assert not marker.exists()
        window._sim_tab.mark_saved()
    finally:
        window.close()
        window.deleteLater()


# ── trust is in the content, not only the path ──────────────────

def test_a_replaced_file_asks_again(tab, tmp_path, marker):
    from evans.ui import persist
    path = _write(tmp_path, _nested(tmp_path / "other.txt"))
    persist.trust_model(path)
    tab.load_model(path)
    assert tab.code_allowed(ask=False)
    _write(tmp_path, _gain(marker))
    tab.load_model(path)
    assert not marker.exists()
    assert not tab.code_allowed(ask=False)
    assert "changed outside Evans" in tab._changed_note(
        tab._canvas.root_model())
    assert not tab.code_allowed()
    assert tab.asked == 1
    tab.answer = "trust"
    assert tab.code_allowed()
    tab.load_model(path)
    assert tab.code_allowed(ask=False)


def test_run_this_time_does_not_cover_a_replaced_file(tab, tmp_path, marker):
    tab.load_model(_write(tmp_path, _nested(marker)))
    tab.answer = "run"
    assert tab.code_allowed()
    tab._write_model(tmp_path / "from_someone.evx")
    assert tab.code_allowed(ask=False)               # a save keeps the answer
    tab.load_model(_write(tmp_path, _gain(marker)))
    assert not tab.code_allowed(ask=False)


def test_saving_your_own_model_again_keeps_it_trusted(tab, tmp_path, marker):
    tab._canvas.set_model(SimModel.from_dict(_gain(marker)))
    for gain in ("Kp", "Kp + 1"):
        tab._canvas.root_model().block("K").set_param("gain", gain)
        tab._write_model(tmp_path / "mine.evx")
        tab.load_model(tmp_path / "mine.evx")
        assert tab.code_allowed(ask=False)
    assert tab.asked == 0


def test_an_entry_from_1_0_0_stays_trusted_then_takes_the_content(
        tab, tmp_path, marker):
    from evans.sim.scripts import path_key
    from evans.ui import persist
    path = _write(tmp_path, _nested(marker))
    persist.settings().setValue(persist.TRUSTED_MODELS_KEY, [path_key(path)])
    tab.load_model(path)
    assert tab.code_allowed(ask=False)
    tab.load_model(_write(tmp_path, _gain(marker)))
    assert not tab.code_allowed(ask=False)


def test_trust_follows_a_rename_with_its_content(tab, tmp_path, marker):
    from evans.ui import persist
    old = _write(tmp_path, _gain(marker))
    persist.trust_model(old)
    new = old.with_name("renamed.evx")
    old.rename(new)
    persist.move_trust(old, new)
    assert persist.trust_of(new) == persist.TRUSTED
    assert persist.trust_of(old) == persist.UNKNOWN
    new.write_text("{}", encoding="utf-8")
    assert persist.trust_of(new) == persist.CHANGED


# ── live scripts ────────────────────────────────────────────────

@pytest.fixture
def live(app, tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    from evans.console.interpreter import Interpreter
    from evans.ui import persist
    from evans.ui.console.live_editor import LiveScriptEditor
    store = QSettings(str(tmp_path / "s.ini"), QSettings.IniFormat)
    monkeypatch.setattr(persist, "settings", lambda: store)
    made = LiveScriptEditor(Interpreter())
    yield made
    made.mark_saved()
    made.close()
    made.deleteLater()


def _live_file(tmp_path, marker):
    path = tmp_path / "notes.m"
    path.write_text(f"%[text] value {{{{{_payload(marker)}}}}} and "
                    "{{known}}\nx = 1;\n\n%[appendix]{\"version\":\"1.0\"}\n",
                    encoding="utf-8")
    return path


def test_opening_a_live_script_runs_nothing(live, tmp_path, marker):
    live.interpreter.namespace["known"] = 42.0
    live.open(_live_file(tmp_path, marker))
    assert not marker.exists()
    evaluate = live._evaluator()
    assert evaluate("known") is not None
    with pytest.raises(Exception, match="run the script"):
        evaluate(_payload(marker))
    assert not marker.exists()


def test_running_a_cell_fills_the_placeholders(live, tmp_path, marker):
    live.open(_live_file(tmp_path, marker))
    live._render_text()
    assert not marker.exists()
    live.run_all()
    assert marker.exists()


def test_a_live_script_saved_here_is_trusted(live, tmp_path, marker):
    live.new_document()
    path = live._write(tmp_path / "mine.m")
    live.open(path)
    assert live._own()


def test_a_replaced_live_script_is_not_trusted(live, tmp_path, marker):
    live.new_document()
    path = live._write(tmp_path / "notes.m")
    live.open(path)
    assert live._own()
    live.open(_live_file(tmp_path, marker))
    live._render_text()
    assert not live._own()
    assert not marker.exists()


def test_a_live_script_edited_as_text_here_stays_trusted(
        live, tmp_path, monkeypatch):
    from evans.ui import persist
    from evans.ui.console.script_editor import ScriptEditor
    live.new_document()
    path = live._write(tmp_path / "mine.m")
    editor = ScriptEditor()
    try:
        document = editor.load_file(path)
        document.code.setPlainText(document.text() + "\nx = 2;\n")
        assert editor._write(document, path)
        assert persist.trust_of(path) == persist.TRUSTED
        # One that changed elsewhere is not made trusted by a save here.
        path.write_text("x = 1;\n", encoding="utf-8")
        monkeypatch.setattr(editor, "_ask_overwrite", lambda _p: "overwrite")
        document.code.setPlainText("x = 3;\n")
        assert editor._write(document, path)
        assert persist.trust_of(path) == persist.CHANGED
    finally:
        editor.close_all_settled()
        editor.deleteLater()
