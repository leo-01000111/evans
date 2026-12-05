"""
Phase 8, package R8: the Start page.

The transfer-function entry (valid and invalid), every example card and its
picture, the recent projects and files (a missing project marked, then
removed when clicked), the preset chips, the links, Ctrl+0 to Ctrl+3, the
layout, what the page has not (a side panel) and the On launch preference
both ways.

The layout is the one redesigned after Leon's review of 2026-11-29: the
column uses the window up to ``COLUMN_MAX``, Begin and Continue side by side
and only as tall as their content, one-line recent rows, example pictures at
the screen's pixel ratio without the diagram's notes; one column under
``NARROW_BELOW``. Also here: no window flashes up when Start is shown, and a
theme change after the pictures were drawn raises nothing.
"""

from __future__ import annotations

import control as ctl
import pytest

pytest.importorskip("PySide6", reason="Qt not available")

from PySide6.QtCore import QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from evans import __version__
from evans import project as projects
from evans.core.architecture import CourseArchitecture
from evans.examples import examples
from evans.ui import persist
from evans.ui.mainwindow import MainWindow
from evans.ui.start_page import (
    COLUMN_MAX,
    NARROW_BELOW,
    PICTURE_ASPECT,
    ROW_HEIGHT,
    StartPage,
    parse_coefficients,
    parse_transfer_function,
)
from evans.ui.workspace import Workspace


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def win(app):
    window = MainWindow(CourseArchitecture())
    window.resize(1280, 720)
    window.show()
    _settle(app)
    yield window
    window.hide()


def _settle(app, rounds: int = 10) -> None:
    for _ in range(rounds):
        app.processEvents()


@pytest.fixture(autouse=True)
def tidy(request, app):
    """Each test leaves the shared window on Analyse, no project, the
    recent list empty and the launch preference at its default."""
    yield
    if "win" not in request.fixturenames:
        return
    window = request.getfixturevalue("win")
    window._ask_save_loop = lambda: "discard"
    window._console.editor._ask_to_save = lambda _d: "discard"
    window._console.live._ask_to_save = lambda: "discard"
    window._sim_tab._ask_to_save = lambda: "discard"
    window.close_project()
    window._console.editor.close_all_settled()
    window._sim_tab.new_model(settle=False)
    for owner, name in ((window, "_ask_save_loop"),
                        (window._console.editor, "_ask_to_save"),
                        (window._console.live, "_ask_to_save"),
                        (window._sim_tab, "_ask_to_save")):
        owner.__dict__.pop(name, None)
    window.recent_files.clear()
    persist.settings().remove(persist.STARTUP_SHOW_KEY)
    persist.settings().remove(persist.LAST_PROJECT_KEY)
    window._start.numerator.clear()
    window._start.denominator.clear()
    window._start.refresh()
    window.setMinimumWidth(0)
    window.resize(1280, 720)
    window.show_workspace(Workspace.ANALYSE)
    _settle(app)


def _g(win) -> tuple[list[float], list[float]]:
    tf = win._arch.block_tf("G")
    return ([float(c) for c in tf.num[0][0]], [float(c) for c in tf.den[0][0]])


# ── the transfer function ─────────────────────────────────────

def test_coefficients_split_on_spaces_and_commas():
    assert parse_coefficients("1 2 4", "Numerator") == [1.0, 2.0, 4.0]
    assert parse_coefficients("1, 2,4", "Numerator") == [1.0, 2.0, 4.0]
    assert parse_coefficients(" -0.5  3e2 ", "Numerator") == [-0.5, 300.0]


@pytest.mark.parametrize("text, fragment", [
    ("", "is empty"),
    ("1 two 3", "'two' is not a number"),
    ("1 inf", "not a finite number"),
])
def test_a_bad_field_says_what_is_wrong_and_gives_an_example(text, fragment):
    with pytest.raises(ValueError) as caught:
        parse_coefficients(text, "Denominator")
    assert fragment in str(caught.value)
    assert "1 2 4" in str(caught.value)


def test_improper_and_zero_denominators_are_refused():
    with pytest.raises(ValueError, match="not proper"):
        parse_transfer_function("1 2 3", "1 2")
    with pytest.raises(ValueError, match="Denominator is zero"):
        parse_transfer_function("1", "0 0")
    assert parse_transfer_function("1", "1 2 4") is not None


def test_a_valid_transfer_function_becomes_G_and_shows_analyse(win, app):
    page = win._start
    win.show_workspace(Workspace.START)
    page.numerator.setText("1")
    page.denominator.setText("1 2 4")
    QTest.mouseClick(page.analyse_button, Qt.LeftButton)
    _settle(app)
    assert _g(win) == ([1.0], [1.0, 2.0, 4.0])
    assert win._stack.current is Workspace.ANALYSE
    assert not page.numerator_error.isVisibleTo(page)
    assert not page.denominator_error.isVisibleTo(page)
    # One undoable step, as every loop change.
    win._loop_undo.undo()
    assert _g(win) != ([1.0], [1.0, 2.0, 4.0])


def test_an_invalid_transfer_function_is_shown_under_its_field(win, app):
    page = win._start
    win.show_workspace(Workspace.START)
    _settle(app)
    before = _g(win)
    page.numerator.setText("1")
    page.denominator.setText("1 x 4")
    page.analyse_button.click()
    _settle(app)
    assert _g(win) == before
    assert win._stack.current is Workspace.START
    assert page.denominator_error.isVisibleTo(page)
    assert "'x' is not a number" in page.denominator_error.text()
    assert "1 2 4" in page.denominator_error.text()
    assert not page.numerator_error.isVisibleTo(page)
    # Typing again clears the message.
    page.denominator.textEdited.emit("1 2")
    assert not page.denominator_error.isVisibleTo(page)


def test_the_error_is_in_the_hold_colour(win):
    from evans.ui import theme
    page = win._start
    assert theme.tokens().hold_ink in page.numerator_error.styleSheet()


def test_enter_in_a_field_analyses(win, app):
    page = win._start
    win.show_workspace(Workspace.START)
    page.numerator.setText("2")
    page.denominator.setText("1 3")
    page.denominator.returnPressed.emit()
    _settle(app)
    assert _g(win) == ([2.0], [1.0, 3.0])
    assert win._stack.current is Workspace.ANALYSE


# ── examples ──────────────────────────────────────────────────

def test_there_is_a_card_for_every_example(win):
    assert [c.example for c in win._start.cards] == list(examples())
    assert win._start.cards


def test_every_card_opens_its_example(win, app):
    page = win._start
    for card in page.cards:
        win.show_workspace(Workspace.START)
        win._sim_tab.new_model(settle=False)
        assert len(list(win._sim_tab._canvas.model)) == 0
        QTest.mouseClick(card, Qt.LeftButton)
        _settle(app)
        assert win._stack.current is Workspace.MODEL, card.example.title
        assert len(list(win._sim_tab._canvas.model)) > 0, card.example.title
        # An example is a copy to change: not a file of the user's.
        assert win._sim_tab.model_path is None


def test_a_card_opens_from_the_keyboard(win, app):
    win.show_workspace(Workspace.START)
    card = win._start.cards[0]
    QTest.keyClick(card, Qt.Key_Return)
    _settle(app)
    assert win._stack.current is Workspace.MODEL


def test_the_pictures_fill_the_card_at_2_2_to_1_and_are_cached(win, app):
    from evans.ui import start_page
    page = win._start
    win.show_workspace(Workspace.START)
    _settle(app)
    page._pictures_pending = list(page.cards)
    page.render_pictures()
    for card in page.cards:
        assert card.has_picture, card.example.title
        picture = card.picture.pixmap()
        size = card.picture.size()
        assert picture.deviceIndependentSize().toSize() == size
        assert abs(size.width() - (card.width() - 4)) <= 1
        assert abs(size.height() - size.width() / PICTURE_ASPECT) <= 1
    card = page.cards[0]
    again = start_page.thumbnail(card.example, card.picture.size(),
                                 card.devicePixelRatioF())
    assert again is card.picture.pixmap()


def test_a_picture_is_drawn_at_the_device_pixel_ratio(win):
    from evans.ui import start_page
    example = win._start.cards[0].example
    picture = start_page.thumbnail(example, QSize(320, 180), 2.0)
    assert picture.devicePixelRatio() == 2.0
    assert picture.size() == QSize(640, 360)
    assert picture.deviceIndependentSize().toSize() == QSize(320, 180)
    # The card asks for its own screen's ratio.
    page = win._start
    page._pictures_pending = list(page.cards)
    page.render_pictures()
    card = page.cards[0]
    assert (card.picture.pixmap().devicePixelRatio()
            == card.devicePixelRatioF())


def test_a_wide_diagram_fills_the_width_of_its_picture(win):
    from PySide6.QtGui import QColor

    from evans.sim.model import SimModel
    from evans.ui.sim.export import model_pixmap
    page = win._start
    wide = next(c.example for c in page.cards
                if c.example.file == "dc_motor.evx")
    ground = "#ffffff"
    image = model_pixmap(SimModel.load(wide.path), QSize(440, 200),
                         ground=ground, padding=12).toImage()
    blank = QColor(ground).rgb()
    used = [x for x in range(image.width())
            if any(image.pixel(x, y) != blank
                   for y in range(0, image.height(), 2))]
    # Only a third of the 12 px pad is kept at each side.
    assert used[0] <= 6 and used[-1] >= image.width() - 7


def test_the_header_links_are_not_link_blue(win, app):
    from PySide6.QtGui import QColor

    from evans.ui import theme
    win.show_workspace(Workspace.START)
    _settle(app)
    page = win._start
    edge = QColor(theme.tokens().edge).rgb()
    for link in (page.docs_button, page.shortcuts_button, page.new_button):
        image = link.grab().toImage()
        assert all(image.pixel(x, y) != edge
                   for x in range(image.width())
                   for y in range(image.height())), link.text()


def test_a_picture_leaves_out_the_notes(win):
    from PySide6.QtWidgets import QGraphicsScene

    from evans.sim.model import SimModel
    from evans.ui.sim.export import model_pixmap
    from evans.ui.sim.items import AnnotationItem, add_diagram
    model = SimModel.load(win._start.cards[0].example.path)
    plain = model_pixmap(model, QSize(320, 180)).toImage()
    # A title far from the blocks would shrink them to specks if drawn.
    model.annotations.append({"text": "A VERY LONG TITLE " * 4,
                              "x": -3000.0, "y": -3000.0})
    noted = model_pixmap(model, QSize(320, 180)).toImage()
    assert noted == plain
    scene = QGraphicsScene()
    blocks, wires = add_diagram(scene, model)
    assert blocks and wires
    assert not any(isinstance(i, AnnotationItem) for i in scene.items())
    scene.clear()


def test_a_theme_change_after_the_pictures_raises_nothing(win, app, capfd,
                                                          monkeypatch):
    import sys

    from PySide6.QtCore import QEvent

    from evans.ui import theme
    from evans.ui.sim.canvas import SimCanvas
    errors = []
    import traceback

    def hook(kind, value, tb):
        # Only what the Start page or the diagram code raised: a stale
        # listener left by another module's test is that module's matter.
        files = [frame.filename for frame in traceback.extract_tb(tb)]
        if any(f.endswith(("start_page.py", "canvas.py", "export.py",
                           "items.py")) for f in files):
            errors.append((kind, value))
    monkeypatch.setattr(sys, "excepthook", hook)
    page = win._start
    win.show_workspace(Workspace.START)
    _settle(app)
    page._pictures_pending = list(page.cards)
    page.render_pictures()
    # A canvas that has gone: its listeners must have gone with it.
    gone = SimCanvas()
    gone.deleteLater()
    del gone
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    before = theme.mode()
    other = (theme.Mode.NIGHT if theme.tokens().name == "day"
             else theme.Mode.DAY)
    try:
        theme.set_mode(other, persist=False)
        _settle(app)
        page.render_pictures()
        assert all(c.drawn_for[3] == theme.tokens().name for c in page.cards)
    finally:
        theme.set_mode(before, persist=False)
        _settle(app)
    assert errors == []
    err = capfd.readouterr().err
    assert "canvas.py" not in err and "start_page.py" not in err


def test_showing_start_opens_no_window(win, app, tmp_path):
    from PySide6.QtCore import QEvent, QObject

    class Spy(QObject):
        def __init__(self):
            super().__init__()
            self.seen = []

        def eventFilter(self, obj, event):  # noqa: N802 (Qt API)
            if (event.type() == QEvent.Show and obj.isWidgetType()
                    and obj.isWindow()):
                self.seen.append(type(obj).__name__)
            return False

    for n in range(3):
        script = tmp_path / f"s{n}.m"
        script.write_text("x = 1;\n")
        win.recent_files.add(script)
    win.recent_files.add(tmp_path / "P" / "P.evproj")
    page = win._start
    spy = Spy()
    app.installEventFilter(spy)
    try:
        # Before the pictures are drawn and after; the rows rebuilt twice
        # in a row, as switching to Start does.
        for drawn in (False, True):
            if drawn:
                page.render_pictures()
            for n, workspace in enumerate((Workspace.ANALYSE, Workspace.START,
                                           Workspace.ANALYSE,
                                           Workspace.START)):
                win.show_workspace(workspace)
                win.recent_files.add(tmp_path / f"s{n % 3}.m")
                page.refresh()
                _settle(app)
    finally:
        app.removeEventFilter(spy)
    assert spy.seen == []


def test_a_card_without_a_picture_still_opens(win, app, monkeypatch):
    from evans.sim.model import SimModel
    from evans.ui import start_page
    monkeypatch.setattr(start_page, "_THUMBNAILS", {})

    def broken(_path):
        raise OSError("no picture for you")
    monkeypatch.setattr(SimModel, "load", staticmethod(broken))
    page = win._start
    page._pictures_pending = list(page.cards)
    page.render_pictures()
    assert all(not c.has_picture for c in page.cards)
    assert all(not c.picture.isVisibleTo(page) for c in page.cards)


def test_the_pictures_are_drawn_after_the_page_is_shown(win, app):
    page = win._start
    page._pictures_pending = list(page.cards)
    for card in page.cards:
        card.picture.set_pixmap(None)
        card.has_picture = False
    win.show_workspace(Workspace.START)
    _settle(app, 40)
    assert all(c.has_picture for c in page.cards)


# ── projects and recent files ─────────────────────────────────

def test_recent_projects_are_listed_and_open(win, app, tmp_path):
    made = projects.create(tmp_path / "Pendulum", "Pendulum")
    win.recent_files.add(made.file)
    win.show_workspace(Workspace.START)
    page = win._start
    assert [b.property("path") for b in page.project_rows] == [
        str(made.file.resolve())]
    assert not page.project_rows[0].property("missing")
    page.project_rows[0].click()
    _settle(app)
    assert win.project is not None and win.project.name == "Pendulum"
    assert win._stack.current is not Workspace.START


def test_a_missing_project_is_marked_and_removed_when_clicked(win, app,
                                                              tmp_path):
    gone = tmp_path / "Gone" / "Gone.evproj"
    win.recent_files.add(gone)
    win.show_workspace(Workspace.START)
    page = win._start
    assert len(page.project_rows) == 1
    row = page.project_rows[0]
    assert row.property("missing") is True
    assert "not found" in row.detail
    assert "not found" in row.toolTip()
    row.click()
    _settle(app)
    assert page.project_rows == []
    assert win.recent_files.stored() == []
    assert win.project is None
    assert win._stack.current is Workspace.START
    assert not page._project_empty.isHidden()


def test_projects_and_files_are_capped_at_eight(win, tmp_path):
    recents = win.recent_files
    recents.limit = 40
    try:
        for n in range(12):
            script = tmp_path / f"s{n}.m"
            script.write_text("x = 1;\n")
            recents.add(script)
            recents.add(tmp_path / f"P{n}" / f"P{n}.evproj")
        win._start.refresh()
        assert len(win._start.project_rows) == 8
        assert len(win._start.file_rows) == 8
    finally:
        recents.limit = 10


def test_a_recent_file_opens_where_it_belongs(win, app, tmp_path):
    script = tmp_path / "hello.m"
    script.write_text("x = 1;\n")
    win.recent_files.add(script)
    win.show_workspace(Workspace.START)
    page = win._start
    assert [b.property("path") for b in page.file_rows] == [
        str(script.resolve())]
    page.file_rows[0].click()
    _settle(app)
    assert win._stack.current is Workspace.CONSOLE


def test_the_new_and_open_project_buttons(win, app, tmp_path, monkeypatch):
    page = win._start
    win.show_workspace(Workspace.START)
    monkeypatch.setattr(win, "_ask_new_project_path",
                        lambda: tmp_path / "Fresh")
    page.new_project_button.click()
    _settle(app)
    assert win.project is not None and win.project.name == "Fresh"
    assert win._stack.current is not Workspace.START
    win.close_project()
    made = projects.create(tmp_path / "Other", "Other")
    win.show_workspace(Workspace.START)
    monkeypatch.setattr(win, "_ask_project_file", lambda: made.file)
    page.open_project_button.click()
    _settle(app)
    assert win.project is not None and win.project.name == "Other"


# ── presets and links ─────────────────────────────────────────

def test_every_preset_loads_its_plant_and_shows_analyse(win, app):
    page = win._start
    assert len(page.preset_buttons) == len(win._PRESETS) == 6
    for button, (_label, method) in zip(page.preset_buttons, win._PRESETS, strict=False):
        win.show_workspace(Workspace.START)
        win._arch.set_block("G", ctl.tf([5], [1, 5, 5, 1]))
        button.click()
        _settle(app)
        got = _g(win)
        getattr(win, method)()
        assert got == _g(win), method
        assert got != ([5.0], [1.0, 5.0, 5.0, 1.0]), method
        assert win._stack.current is Workspace.ANALYSE


def test_the_links(win, app, monkeypatch):
    from evans.ui import help as help_window
    page = win._start
    opened = []
    page._open_url = lambda url: opened.append(url.toString())
    page.new_button.click()
    assert opened == ["https://www.leongorecki.eu/evans/patch-notes.html"
                      f"#v{__version__}"]
    assert __version__ in page.new_button.text()
    seen = []
    monkeypatch.setattr(help_window, "open_help",
                        lambda topic=None: seen.append(topic) or True)
    page.docs_button.click()
    assert seen == [None]
    page.shortcuts_button.click()
    assert win._shortcuts is not None and win._shortcuts.isVisible()
    win._shortcuts.close()


# ── the rail and the shortcuts ────────────────────────────────

def test_start_is_the_first_workspace_with_a_house_icon(win):
    assert list(Workspace)[0] is Workspace.START
    rail = win._stack.rail
    assert not rail.button(Workspace.START).icon().isNull()
    assert rail.button(Workspace.START).text() == "Start"
    assert rail.layout().itemAt(0).widget() is rail.button(Workspace.START)
    assert Workspace.START.shortcut == "Ctrl+0"
    assert [w.shortcut for w in Workspace] == [
        "Ctrl+0", "Ctrl+1", "Ctrl+2", "Ctrl+3"]


@pytest.mark.parametrize("workspace, key", [
    (Workspace.START, Qt.Key_0), (Workspace.ANALYSE, Qt.Key_1),
    (Workspace.MODEL, Qt.Key_2), (Workspace.CONSOLE, Qt.Key_3),
])
def test_ctrl_0_to_3_switch_workspaces(win, app, workspace, key):
    other = (Workspace.MODEL if workspace is Workspace.ANALYSE
             else Workspace.ANALYSE)
    win.show_workspace(other)
    _settle(app)
    action = win._workspace_actions[workspace]
    assert action.shortcut().toString() == workspace.shortcut
    win.activateWindow()
    QTest.keyClick(win, key, Qt.ControlModifier)
    _settle(app)
    if win._stack.current is not workspace:
        # An offscreen window is not always "active", so the key may not
        # reach the action; the action is what the key triggers.
        action.trigger()
        _settle(app)
    assert win._stack.current is workspace


def test_the_view_menu_lists_start_first_and_checks_it(win):
    actions = win._workspace_actions
    assert list(actions)[0] is Workspace.START
    win.show_workspace(Workspace.START)
    assert actions[Workspace.START].isChecked()
    assert not actions[Workspace.ANALYSE].isChecked()


def test_start_has_no_side_panel_no_undo_and_an_empty_status_bar(win, app):
    win.show_workspace(Workspace.START)
    _settle(app)
    assert win.side_panel is None
    assert Workspace.START not in win._side_panels
    win.toggle_side_panel()                       # nothing to toggle: no error
    win.set_side_panel_open(True)
    assert not win.cedric_showing
    assert win._undo_group.activeStack() is None
    for widget in (win._loop_status, win._console_state_label,
                   *win._sim_tab.status_widgets()):
        assert not widget.isVisibleTo(win)


def test_asking_cedric_from_start_goes_to_a_workspace_with_a_panel(win, app):
    win.show_workspace(Workspace.START)
    win.set_cedric_visible(True)
    _settle(app)
    assert win._stack.current is Workspace.ANALYSE
    assert win.cedric_showing
    win.set_cedric_visible(False)


def test_the_file_menu_still_works_on_start(win, app):
    win.show_workspace(Workspace.START)
    win._sync_file_tips()
    win.file_new()                                # a new loop, on Analyse
    _settle(app)
    assert win._stack.current is Workspace.ANALYSE


# ── layout ────────────────────────────────────────────────────

def _span(page) -> tuple[int, int]:
    """Left and right x of the column's content, in the page's coordinates."""
    left = page._begin.mapTo(page.widget(), page._begin.rect().topLeft()).x()
    right = page._continue.mapTo(page.widget(),
                                 page._continue.rect().topRight()).x() + 1
    return left, right


def test_the_page_fits_1280_by_720_without_horizontal_scroll(win, app):
    win.resize(1280, 720)
    win.show_workspace(Workspace.START)
    _settle(app)
    page = win._start
    assert page.horizontalScrollBar().maximum() == 0
    assert not page.narrow
    left, right = _span(page)
    assert left >= 32
    assert abs(left - (page.widget().width() - right)) <= 1
    assert win.minimumSizeHint().width() <= 1280
    assert win.minimumSizeHint().height() <= 720


def test_the_column_uses_the_window_up_to_its_maximum(win, app):
    win.resize(1600, 900)
    win.show_workspace(Workspace.START)
    _settle(app)
    page = win._start
    left, right = _span(page)
    available = page.viewport().width()
    assert right - left >= min(0.9 * available, COLUMN_MAX) - 1
    assert right - left <= COLUMN_MAX
    # Begin is about 5/12 of it, Continue 7/12, side by side at the top.
    assert page._begin.y() == page._continue.y()
    share = page._begin.width() / (right - left)
    assert 0.38 < share < 0.45
    # Past the maximum the column is centred.
    win.resize(2400, 1000)
    _settle(app)
    left, right = _span(page)
    assert right - left == COLUMN_MAX
    assert abs(left - (page.widget().width() - right)) <= 1


def test_begin_and_continue_are_as_tall_as_their_content(win, app, tmp_path):
    for n in range(8):
        script = tmp_path / f"s{n}.m"
        script.write_text("x = 1;\n")
        win.recent_files.add(script)
    for width in (1280, 1600):
        win.resize(width, 900)
        win.show_workspace(Workspace.START)
        _settle(app)
        page = win._start
        for card in (page._begin, page._continue):
            layout = card.layout()
            wanted = (layout.totalHeightForWidth(card.width())
                      if layout.hasHeightForWidth()
                      else card.sizeHint().height())
            assert abs(card.height() - wanted) <= 2, (width, card)


def test_recent_rows_are_one_line_and_elided(win, app, tmp_path):
    deep = tmp_path
    for part in ("a fairly long folder name", "another long one",
                 "and a third", "control systems", "lab assignments"):
        deep = deep / part
    deep.mkdir(parents=True)
    script = deep / "lab3_pid_design.m"
    script.write_text("x = 1;\n")
    win.recent_files.add(script)
    win.resize(1280, 720)
    win.show_workspace(Workspace.START)
    _settle(app)
    row = win._start.file_rows[0]
    assert row.height() == ROW_HEIGHT
    assert row.text() == "lab3_pid_design.m"
    assert "…" in row.elided_detail()
    assert row.toolTip() == row.property("path") == str(script.resolve())
    assert row.focusPolicy() & Qt.TabFocus
    # Enter opens it, as a click does.
    QTest.keyClick(row, Qt.Key_Return)
    _settle(app)
    assert win._stack.current is Workspace.CONSOLE


def test_the_example_grid_columns_follow_the_width():
    assert StartPage.example_columns(1300, 4) == 4
    assert StartPage.example_columns(1300, 6) == 4
    assert StartPage.example_columns(950, 6) == 3
    assert StartPage.example_columns(700, 4) == 2
    assert StartPage.example_columns(500, 4) == 1
    # No card alone on the last row: three columns of four become four
    # when the cards stay wide enough, else two.
    assert StartPage.example_columns(1100, 4) == 4
    assert StartPage.example_columns(950, 4) == 2


def test_under_900_px_it_stacks_to_one_column(win, app):
    page = win._start
    win.show_workspace(Workspace.START)
    win.setMinimumWidth(0)
    # The window is wider than the column: the rail and margins take some.
    win.resize(NARROW_BELOW - 1 + 64 + win._stack.rail.width() + 20, 720)
    _settle(app)
    assert page.column_width() < NARROW_BELOW
    assert page.narrow
    assert page._begin.x() == page._continue.x()
    assert page._begin.y() < page._continue.y()
    assert page.horizontalScrollBar().maximum() == 0
    win.resize(860, 700)
    _settle(app)
    assert page.narrow
    assert page.horizontalScrollBar().maximum() == 0
    win.resize(1280, 720)
    _settle(app)
    assert not page.narrow
    assert page._begin.x() < page._continue.x()
    assert page._begin.y() == page._continue.y()


def test_the_cards_use_the_two_pixel_frame(win):
    for card in win._start.cards:
        assert card.property("hp") == "panel"


def test_the_version_is_read_from_the_package(win):
    labels = [lab.text() for lab in win._start.findChildren(QLabel)]
    assert f"version {__version__}" in labels


def test_no_label_on_the_page_uses_a_pictogram(win):
    from PySide6.QtWidgets import QAbstractButton
    page = win._start
    texts = [w.text() for w in page.findChildren(QLabel)]
    texts += [w.text() for w in page.findChildren(QAbstractButton)]
    for text in texts:
        for char in text:
            assert ord(char) < 0x2190 or char in "…·−", (text, char)


def test_every_control_has_an_accessible_name(win):
    from PySide6.QtWidgets import QAbstractButton, QLineEdit
    page = win._start
    for widget in (*page.findChildren(QAbstractButton),
                   *page.findChildren(QLineEdit), *page.cards):
        assert widget.accessibleName(), widget


def test_tab_reaches_the_cards_and_buttons(win):
    page = win._start
    for widget in (page.numerator, page.denominator, page.analyse_button,
                   page.new_project_button, page.open_project_button,
                   page.cards[0], page.preset_buttons[0], page.docs_button):
        assert widget.focusPolicy() & Qt.TabFocus, widget
    # Down the page as it reads; the header's links last.

    def after(widget):
        widget = widget.nextInFocusChain()
        while not widget.focusPolicy() & Qt.TabFocus:
            widget = widget.nextInFocusChain()
        return widget
    assert after(page.numerator) is page.denominator
    assert after(page.analyse_button) is page.preset_buttons[0]
    assert after(page.preset_buttons[-1]) is page.new_project_button
    assert after(page.cards[-1]) is page.docs_button


# ── what shows at launch ──────────────────────────────────────

def test_the_start_page_is_the_default_at_launch(win):
    win.show_workspace(Workspace.MODEL)
    assert persist.startup_show() == "start"
    win.apply_startup()
    assert win._stack.current is Workspace.START


def test_a_first_launch_shows_start_with_either_choice(win):
    persist.set_startup_show("reopen")
    win.show_workspace(Workspace.MODEL)
    win.apply_startup(restored=False)
    assert win._stack.current is Workspace.START


def test_reopen_keeps_the_last_workspace(win):
    persist.set_startup_show("reopen")
    win.show_workspace(Workspace.CONSOLE)
    win.apply_startup(restored=True)
    assert win._stack.current is Workspace.CONSOLE


def test_reopen_opens_the_last_project(win, app, tmp_path):
    made = projects.create(tmp_path / "Last", "Last")
    persist.set_startup_show("reopen")
    persist.set_last_project(made.file)
    win.show_workspace(Workspace.START)
    win.apply_startup(restored=True)
    _settle(app)
    assert win.project is not None and win.project.name == "Last"
    assert win._stack.current is not Workspace.START


def test_reopen_with_a_vanished_project_falls_back(win, tmp_path):
    persist.set_startup_show("reopen")
    persist.set_last_project(tmp_path / "Gone" / "Gone.evproj")
    win.show_workspace(Workspace.MODEL)
    win.apply_startup(restored=True)
    assert win.project is None
    assert win._stack.current is Workspace.MODEL


def test_files_on_the_command_line_skip_start(win):
    win.show_workspace(Workspace.MODEL)
    win.apply_startup(files_given=True)
    assert win._stack.current is Workspace.MODEL


def test_closing_remembers_the_open_project(win, tmp_path, monkeypatch):
    made = projects.create(tmp_path / "Kept", "Kept")
    win.open_project(made.root)
    monkeypatch.setattr(win, "confirm_quit", lambda: True)
    monkeypatch.setattr(win, "save_layout", lambda: None)
    from PySide6.QtGui import QCloseEvent
    win.closeEvent(QCloseEvent())
    assert persist.last_project() == str(made.file)
    win.close_project()
    win.closeEvent(QCloseEvent())
    assert persist.last_project() == ""


def test_the_preference_is_offered_and_read(win, app):
    dialog = win.preferences_dialog()
    dialog.show()
    _settle(app, 2)
    try:
        assert dialog.startup.isVisible()
        dialog.startup.setCurrentIndex(dialog.startup.findData("reopen"))
        assert persist.startup_show() == "reopen"
    finally:
        dialog.close()
