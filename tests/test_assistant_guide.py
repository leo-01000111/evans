"""
What Cedric is told about Evans: the commands that act on what is on screen,
and the help pages that fit the question. Nothing in it is the user's.
"""

import pytest

from evans.assistant import guide, protocol
from evans.assistant.context import Context


@pytest.mark.parametrize("question, topic", [
    ("how do I get the phase margin?", "margin"),
    ("design a lead compensator", "lead"),
    ("the overshoot is too big", "stepinfo"),
    ("fit a curve to my data", "fit"),
    ("how do I solve this ode", "ode45"),
    ("convert to discrete time", "c2d"),
])
def test_a_question_brings_the_page_that_answers_it(question, topic):
    assert topic in guide.fitting(question)


def test_small_talk_brings_none_and_the_code_brings_its_commands():
    assert guide.fitting("hello, how are you?") == []
    assert "place" in guide.fitting("why does this fail?",
                                    "p = place(A, B, [-1 -2]);")


def test_a_request_stays_small():
    longest = max(len(guide.about(q, Context("model"))) for q in (
        "how do I plot two lines with a legend", "tune the pid controller",
        "phase margin", "overshoot and settling time"))
    assert longest < 3000                       # some 750 tokens


def test_each_workspace_gets_its_own_commands():
    def sent(where):
        return protocol.messages(Context(where), "why?")[-1]["content"]

    assert "arch.set_block" in sent("loop") and "set_param" not in sent("loop")
    assert "set_param" in sent("model") and "arch." not in sent("model")
    assert "arch." not in sent("console") and sent("console").endswith("why?")


def test_the_prompt_names_him_and_asks_for_evans_own_commands():
    assert "You are Cedric" in protocol.SYSTEM_PROMPT
    assert "Evans has them" in protocol.SYSTEM_PROMPT


def test_the_commands_he_is_told_about_work_in_the_open_window():
    """Each one, with real names, against the window's loop and diagram."""
    from PySide6.QtWidgets import QApplication

    from evans.core.architecture import CourseArchitecture
    from evans.core.tf_utils import second_order
    from evans.ui.mainwindow import MainWindow
    app = QApplication.instance() or QApplication([])
    win = MainWindow(CourseArchitecture(G=second_order(1.0, 0.5, 2.0)))
    source = next(iter(win._sim_tab._canvas.model.blocks))
    names = {"/BLOCK'": "/New'", "/NEW_NAME'": "/New'", "'TYPE'": "'Gain'",
             "'PARAMETER'": "'gain'", "'VALUE'": "'5'",
             "FROM_BLOCK": source, "TO_BLOCK": "New"}
    order = ("arch.", "margin(", "L =", "add_block", "set_param", "add_line",
             "out =", "delete_block")
    lines = {start: line.split("    ")[0]
             for text in guide.ACTIONS.values() for line in text.splitlines()
             for start in order if line.startswith(start)}
    assert len(lines) == len(order)
    for start in ("L =", *(o for o in order if o != "L =")):
        line = lines[start]
        for old, new in names.items():
            line = line.replace(old, new)
        result = win._console.execute(line)
        app.processEvents()
        assert result.ok, (line, result.error)
