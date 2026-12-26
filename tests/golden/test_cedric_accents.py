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
    assert sheet != panel.question_style(
        theme.NIGHT if tokens is theme.DAY else theme.DAY)


def _luminance(colour: str) -> float:
    from PySide6.QtGui import QColor
    c = QColor(colour)
    parts = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
             for v in (c.redF(), c.greenF(), c.blueF())]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


@pytest.mark.parametrize("tokens", [theme.DAY, theme.NIGHT],
                         ids=["day", "night"])
def test_the_question_is_readable_on_its_band(app, tokens):
    """WCAG's 4.5:1 for each colour of text on the band, in both themes."""
    import re

    from evans.ui.assistant import panel
    band = re.search(r"background: (#\w+)",
                     panel.question_style(tokens)).group(1)
    text = panel._question_html("Why?", _Context(), tokens)
    colours = re.findall(r"color: (#\w+)", text) + [tokens.ink]
    assert len(colours) == 3
    for colour in colours:
        low, high = sorted((_luminance(colour), _luminance(band)))
        assert (high + 0.05) / (low + 0.05) >= 4.5, colour
    # A tint of the panel, not a block of the accent.
    assert abs(_luminance(band) - _luminance(tokens.surface)) < 0.15
