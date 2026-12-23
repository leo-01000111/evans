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
