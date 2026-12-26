"""The error log, and Help ▸ Report a problem."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from evans import __version__
from evans.ui import crashlog, report_dialog
from evans.ui.guard import GuardedPanel, guard


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def log(app, tmp_path, monkeypatch):
    """A log of the test's own, with Evans' error hooks installed."""
    path = tmp_path / "logs" / "evans.log"
    logger = logging.getLogger("evans")
    monkeypatch.setattr(crashlog, "log_path", lambda: path)
    monkeypatch.setattr(crashlog, "_LAST", ("", 0.0))
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(crashlog.threading, "excepthook",
                        crashlog.threading.excepthook)
    monkeypatch.setattr(logger, "handlers", [])
    enabled = []
    monkeypatch.setattr(crashlog.faulthandler, "enable", enabled.append)
    crashlog.install()
    yield path
    for file in enabled:
        file.close()
    monkeypatch.setattr(crashlog, "_CRASH_FILE", None)


class Panel(QWidget, GuardedPanel):
    def __init__(self):
        super().__init__()
        self.install_error_banner(QVBoxLayout(self))

    @guard("Bode plot")
    def draw(self, what="no such pole"):
        raise ValueError(what)


def test_an_error_a_panel_caught_reaches_the_log(log):
    panel = Panel()
    panel.draw()
    text = log.read_text(encoding="utf-8")
    assert "Bode plot failed in Panel" in text and "Traceback" in text
    assert "ValueError: no such pole" in text


def test_the_same_error_again_at_once_is_written_once(log):
    panel = Panel()
    for _ in range(5):
        panel.draw()
    panel.draw("another")
    text = log.read_text(encoding="utf-8")
    assert text.count("ValueError: no such pole") == 1
    assert text.count("ValueError: another") == 1


def test_a_start_writes_one_line_about_the_system(log):
    crashlog.start_session()
    line, = [x for x in log.read_text(encoding="utf-8").splitlines() if x]
    assert f"Evans {__version__}  started on " in line
    assert "Qt 6" in line and "screen" in line
    assert crashlog.last_errors() == []                # a start is no error


def test_a_hard_crash_is_in_the_log_after_the_next_start(log):
    log.parent.mkdir()
    crashlog.crash_path().write_text(
        "Fatal Python error: Segmentation fault\n  File x.py, line 3\n")
    crashlog.start_session()
    error, = crashlog.last_errors()
    assert "Segmentation fault" in error
    assert crashlog.crash_path().read_text() == ""


def test_a_full_log_is_kept_as_the_previous_one(log, monkeypatch):
    panel = Panel()
    panel.draw("the old one")
    monkeypatch.setattr(crashlog, "MAX_BYTES", 10)
    panel.draw("the new one")
    assert "the old one" in crashlog.previous_path().read_text(encoding="utf-8")
    text = log.read_text(encoding="utf-8")
    assert "the new one" in text and "the old one" not in text
    assert ["the new one" in crashlog.last_errors()[0],
            "the old one" in crashlog.last_errors()[1]] == [True, True]


def test_a_report_quotes_a_repeated_error_once(log, monkeypatch):
    monkeypatch.setattr(crashlog, "REPEAT_SECONDS", 0.0)
    panel = Panel()
    for what in ("a", "b", "b", "b"):
        panel.draw(what)
    assert ["ValueError: b" in crashlog.last_errors()[0],
            "ValueError: a" in crashlog.last_errors()[1]] == [True, True]
    assert len(crashlog.last_errors()) == 2


def test_the_report_names_the_system_and_the_errors_but_not_the_home(log):
    Panel().draw(f"cannot read {Path.home() / 'secret.m'}")
    text = crashlog.report_text()
    assert text.startswith(f"Evans {__version__}\n")
    assert "Bode plot failed" in text and "secret.m" in text
    assert str(Path.home()).lower() not in text.lower()


def test_the_address_holds_the_version_and_the_system_only(log):
    Panel().draw("private words")
    parts = urlsplit(report_dialog.form_url())
    assert parts.hostname == "evans.leongorecki.eu"
    assert parts.path == "/issues.html" and parts.fragment == "report"
    query = parse_qs(parts.query)
    assert set(query) == {"version", "system"}
    assert query["version"] == [__version__]


def test_the_dialog_copies_what_the_user_left_in_it(log, monkeypatch):
    opened = []
    monkeypatch.setattr(report_dialog.QDesktopServices, "openUrl",
                        lambda url: opened.append(url.toString()) or True)
    Panel().draw()
    dialog = report_dialog.ReportDialog()
    try:
        assert "Bode plot failed" in dialog.text.toPlainText()
        assert opened == []                   # nothing until it is asked for
        dialog.text.setPlainText("only this")
        dialog.open_button.click()
        assert QApplication.clipboard().text() == "only this"
        address, = opened
        assert "only" not in address
    finally:
        dialog.deleteLater()


def test_help_opens_it_and_keeps_what_was_typed(log):
    from evans.core.architecture import CourseArchitecture
    from evans.ui.mainwindow import MainWindow
    win = MainWindow(CourseArchitecture())
    try:
        from evans.ui.search_registry import menu_actions
        action, = [a for path, a in menu_actions(win)
                   if path == ["Help", "Report a problem…"]]
        action.trigger()
        first = win._report
        first.text.setPlainText("half written")
        action.trigger()
        assert win._report is first
        assert first.text.toPlainText() == "half written"
        first.close()
    finally:
        win.close()
        win.deleteLater()
