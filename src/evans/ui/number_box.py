"""
The one spin box for numbers with a decimal part.

Qt reads and shows numbers in the system's locale. Where the decimal mark is
a comma it takes the point for a thousands separator and drops it, so ``0.5``
became 5 without a word; where it is a point, ``0,5`` did the same. This box
reads both marks as the decimal mark and shows a point, as the console does.
"""

from __future__ import annotations

from PySide6.QtCore import QLocale
from PySide6.QtWidgets import QDoubleSpinBox


class NumberBox(QDoubleSpinBox):
    """A ``QDoubleSpinBox`` that means the same number on every system."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        locale = QLocale(QLocale.C)
        # No thousands separators, read or shown: a second mark is a typing
        # error, never a number a thousand times off.
        locale.setNumberOptions(QLocale.OmitGroupSeparator
                                | QLocale.RejectGroupSeparator)
        self.setLocale(locale)

    def validate(self, text: str, pos: int):
        # A comma turns into the point as it is typed.
        return super().validate(text.replace(",", "."), pos)

    def valueFromText(self, text: str) -> float:  # noqa: N802 (Qt API)
        return super().valueFromText(text.replace(",", "."))

    def setValue(self, value: float) -> None:  # noqa: N802 (Qt API)
        """
        As Qt's, but a value the box already has leaves what is being typed
        alone. A panel that writes the value back on every change would
        otherwise turn the first 0 of ``0.5`` into ``0.00000`` and lose the
        rest.
        """
        if self.lineEdit().isModified() \
                and round(float(value), self.decimals()) == self.value():
            return
        super().setValue(value)
