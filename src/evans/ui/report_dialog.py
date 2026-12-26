"""
Help ▸ Report a problem: the text of a report, for the user to send.

Evans sends nothing. The dialog shows what a report would say, the user
edits and copies it, and the site's form opens in the browser. Only the
version and the system's name go into the address.
"""

from __future__ import annotations

from urllib.parse import urlencode

from PySide6.QtCore import QSysInfo, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from . import crashlog, theme
from .design import NORMAL, PANEL

FORM_PAGE = "https://evans.leongorecki.eu/issues.html"


def form_url() -> str:
    """The report form's address, with the version and the system only."""
    from .. import __version__
    about = urlencode({"version": __version__,
                       "system": QSysInfo.prettyProductName()})
    return f"{FORM_PAGE}?{about}#report"


class ReportDialog(QDialog):
    """Non-modal; built by ``MainWindow.show_report``."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Report a problem")
        self.setObjectName("ReportDialog")
        self.setAccessibleName("Report a problem")
        self.setModal(False)
        self.setMinimumSize(360, 300)
        self.resize(640, 520)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(PANEL, PANEL, PANEL, PANEL)
        outer.setSpacing(NORMAL)

        intro = QLabel("Evans sends nothing by itself. Change this text as "
                       "you like, then paste it into the form on the website.")
        intro.setWordWrap(True)
        outer.addWidget(intro)

        self.text = QPlainTextEdit(crashlog.report_text())
        self.text.setAccessibleName("Report text")
        self.text.setFont(theme.data_font(9))
        self.text.setTabChangesFocus(True)
        outer.addWidget(self.text, stretch=1)

        row = QHBoxLayout()
        row.setSpacing(NORMAL)
        self.said = QLabel("")
        row.addWidget(self.said, stretch=1)
        self.copy_button = QPushButton("Copy")
        self.copy_button.setAutoDefault(False)
        self.copy_button.clicked.connect(self.copy)
        row.addWidget(self.copy_button)
        self.open_button = QPushButton("Copy and open the form")
        self.open_button.setProperty("role", "primary")
        self.open_button.setDefault(True)
        self.open_button.clicked.connect(self.open_form)
        row.addWidget(self.open_button)
        outer.addLayout(row)

    def copy(self) -> None:
        """The text as it stands now, on the clipboard."""
        QApplication.clipboard().setText(self.text.toPlainText())
        self.said.setText("Copied")

    def open_form(self) -> None:
        self.copy()
        if not QDesktopServices.openUrl(QUrl(form_url())):
            self.said.setText(f"Copied. The form is at {FORM_PAGE}")
