"""
The console against answers from outside: GNU Octave's, for the lines of
``tools/octave_cases.m`` on which the two agreed when
``tools/compare_octave.py --record`` last ran. A difference here is a change in
Evans. Write a new line there, record again, and look at what moved.
"""

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
ANSWERS = json.loads((ROOT / "tests/fixtures/octave_answers.json")
                     .read_text("utf-8"))


@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location(
        "compare_octave", ROOT / "tools/compare_octave.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("section", ANSWERS)
def test_evans_agrees_with_octave(section, tool, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    wrong = []
    for source, answers in ANSWERS[section].items():
        octave = {a["name"]: tool.unpacked(a) for a in answers}
        error, evans = tool.evans_values(source, octave)
        why = [error] if error else [
            f"{name}: " + (tool.difference(value, evans[name], 1e-6)
                           if name in evans else "missing")
            for name, value in octave.items() if name not in evans
            or tool.difference(value, evans[name], 1e-6)]
        if why:
            wrong.append(f"{source}\n    {'; '.join(why)}")
    assert not wrong, "\n" + "\n".join(wrong)


def test_the_comparison_notices_a_wrong_answer(tool):
    octave = {"a": tool.unpacked(dict(name="a", cls="double", size=[1, 1],
                                      kind="num", value=[["3"], [1, 1]]))}
    _, evans = tool.evans_values("a = 2;", octave)
    assert tool.difference(octave["a"], evans["a"], 1e-6) == "value"


def test_there_are_enough_answers():
    assert sum(map(len, ANSWERS.values())) > 700
