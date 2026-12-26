"""
A typed number means the same on every system.

Expected values are the numbers as written. The locales: Polish and French
write 0,5; US English writes 0.5.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QLocale, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import evans.ui
from evans.ui.number_box import NumberBox


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(params=["pl_PL", "fr_FR", "en_US"])
def system(app, request):
    """The app on a system with this locale."""
    old = QLocale()
    QLocale.setDefault(QLocale(request.param))
    yield request.param
    QLocale.setDefault(old)


def _type(box, text: str) -> None:
    box.selectAll()
    QTest.keyClicks(box.lineEdit(), text)
    QTest.keyClick(box.lineEdit(), Qt.Key_Return)


@pytest.mark.parametrize("text, value", [
    ("0.5", 0.5), ("0,5", 0.5), ("1.25", 1.25), ("1,25", 1.25),
    ("-3,75", -3.75), ("12", 12.0), (",5", 0.5), (".5", 0.5)])
def test_both_marks_are_the_decimal_mark(system, text, value):
    box = NumberBox()
    box.setRange(-1e6, 1e6)
    box.setDecimals(4)
    _type(box, text)
    assert box.value() == value
    assert float(box.text()) == value            # shown with a point
    box.deleteLater()


def test_no_thousands_separator_is_read_or_shown(system):
    box = NumberBox()
    box.setRange(0, 1e6)
    box.setDecimals(1)
    box.setValue(12345.5)
    assert box.text() == "12345.5"
    # The second mark is refused at the keyboard, not dropped.
    box.setDecimals(3)
    state, *_ = box.validate("1,234.5", 7)
    assert state.name == "Invalid"
    box.deleteLater()


def test_suffix_and_special_text_still_work(system):
    box = NumberBox()
    box.setRange(0, 100)
    box.setDecimals(3)
    box.setSuffix(" s")
    box.setSpecialValueText("auto")
    box.setValue(0)
    assert box.text() == "auto"
    _type(box, "0,02")
    assert box.value() == 0.02
    assert box.text() == "0.020 s"
    box.deleteLater()


def test_the_gain_box_of_the_design_tab(system):
    from evans.ui.apps.designer_app import ControlSystemDesigner
    designer = ControlSystemDesigner()
    for text in ("0.5", "0,5"):
        designer._gain_spin.setValue(3)
        _type(designer._gain_spin, text)
        assert designer._gain_spin.value() == 0.5
    designer.deleteLater()


def test_the_stop_time_and_step_of_a_model(system):
    from evans.ui.sim.sim_tab import SimTab
    tab = SimTab()
    _type(tab._t_end, "2,5")
    _type(tab._step, "0.01")
    settings = tab._canvas.root_model().settings
    assert (settings["StopTime"], settings["MaxStep"]) == (2.5, 0.01)
    tab.mark_saved()
    tab.deleteLater()


def test_no_other_decimal_box_is_used():
    """A plain QDoubleSpinBox brings the bug back."""
    root = Path(evans.ui.__file__).parent
    for path in root.rglob("*.py"):
        if path.name in ("number_box.py", "theme_qt.py"):
            continue
        assert not re.search(r"\bQDoubleSpinBox\b|\bgetDouble\b",
                             path.read_text(encoding="utf-8")), path
