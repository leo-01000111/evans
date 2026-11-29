"""Cedric's conversation: the question and the reply look different."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from evans.ui import theme  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class _Context:
    def summary(self) -> str:
        return "the loop"


@pytest.mark.parametrize("tokens", [theme.DAY, theme.NIGHT],
                         ids=["day", "night"])
def test_a_question_and_a_reply_are_dressed_differently(app, tokens,
                                                        monkeypatch):
    from evans.ui.assistant import panel
    monkeypatch.setattr(theme, "tokens", lambda: tokens)
    question = panel._question("Why is it unstable?", _Context())
    reply = panel._reply_label()
    sheet = question.styleSheet()
    assert tokens.signal in sheet and "border-left: 2px" in sheet
    assert reply.styleSheet() == ""
    assert "YOU" in question.text()
    assert tokens.signal in question.text()            # the label's accent
    assert sheet != panel.question_style(
        theme.NIGHT if tokens is theme.DAY else theme.DAY)
