"""
The second batch of small faults a review of Evans found: results printed as
Python, brackets that swallowed what followed, files and blocks that were hard
to find or read.
"""

import numpy as np
import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from evans.console.interpreter import Interpreter
from evans.console.matlab import incomplete
from evans.console.mfile import decode_m
from evans.sim.model import ModelError, SimModel


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def shown(code: str) -> str:
    results = Interpreter().run_script(code, "matlab")
    assert not [r.error for r in results if r.error]
    return "\n".join(r.display() for r in results)


# ── results of Evans's own commands ─────────────────────────────────

def test_a_routh_table_prints_as_a_table():
    text = shown("r = routh([1 2 3 4 5])")
    rows = [line.split() for line in text.splitlines() if "s^" in line]
    assert rows == [["s^4", "1", "3", "5"], ["s^3", "2", "4", "0"],
                    ["s^2", "1", "5", "0"], ["s^1", "-6", "0", "0"],
                    ["s^0", "5", "0", "0"]]
    assert "2 roots in the right half-plane" in text


def test_a_symbolic_routh_table_says_the_range_and_not_unstable():
    text = shown("syms K; r = routh([1 3 2 K])")
    assert "Stable for: 0 < K < 6" in text
    assert "Not stable" not in text


@pytest.mark.parametrize("code, words", [
    ("r = routh([1 3 3 1])", "Stable: every root"),
    ("r = routh([1 0 4])", "2 roots on the imaginary axis"),
    ("r = jury([1 -0.5 0.06])", "inside the unit circle"),
    ("r = jury([1 -1.5 0.7 0.9])", "2 roots on or outside"),
    ("p = zn(tf(1,[1 3 3 1]))", "Kp: 4.8000"),
    ("e = errconst(tf(4,[1 2 0]))", "Kv: 2"),
])
def test_a_result_reads_like_a_result(code, words):
    text = shown(code)
    assert words in text
    assert "Result(" not in text and "Params(" not in text and "{" not in text


# ── brackets ────────────────────────────────────────────────────────

@pytest.mark.parametrize("line", ["G = tf(1,[1 2)", "x = {1, 2)", "y = (1]",
                                  "f = @(x]x"])
def test_a_wrong_closing_bracket_is_an_error_at_once(line):
    assert not incomplete(line)
    (result,) = Interpreter().run_script(line, "matlab")
    assert "is closed by" in result.error


@pytest.mark.parametrize("line", ["G = tf(1,[1 2", "if x", "A = [1 2"])
def test_an_open_one_still_waits(line):
    assert incomplete(line)


def test_the_empty_line_says_how_to_leave_an_unfinished_block(app):
    from evans.ui.console.console_widget import ConsoleWidget
    console = ConsoleWidget()
    before = console._input.placeholderText()
    console._submit("A = [1 2")
    assert "Esc" in console._input.placeholderText()
    console._cancel()
    assert console._input.placeholderText() == before


# ── finding and placing blocks ──────────────────────────────────────

@pytest.mark.parametrize("typed, block", [
    ("pulse generator", "Pulse"), ("zero-order hold", "ZeroOrderHold"),
    ("pid controller", "PID"), ("state-space", "StateSpace"),
    ("discrete transfer fcn", "DiscreteTF"),
    ("band-limited white noise", "Noise"), ("divide", "Product"),
    ("sqrt", "MathFunction"),
])
def test_a_block_is_found_by_the_name_in_the_handout(app, typed, block):
    from evans.ui.sim.palette import BlockPalette
    from evans.ui.sim.quick_insert import rank
    assert rank(typed)[0] == block
    palette = BlockPalette()
    palette._filter.setText(typed)
    tree = palette._tree
    left = [group.child(j).text(0)
            for group in map(tree.topLevelItem, range(tree.topLevelItemCount()))
            for j in range(group.childCount()) if not group.child(j).isHidden()]
    assert block in left


def test_evans_own_names_still_come_first(app):
    from evans.ui.sim.quick_insert import rank
    assert rank("gain")[0] == "Gain"
    assert rank("sum")[0] == "Sum"
    assert rank("scope")[0] == "Scope"


def test_blocks_added_without_moving_the_mouse_do_not_pile_up(app):
    from evans.ui.sim.canvas import SimCanvas
    canvas = SimCanvas()
    for kind in ("Gain", "Gain", "Sum", "Scope", "Step", "Constant", "Gain"):
        canvas.add_block(kind, QPointF(0, 20))
    spots = [canvas.model.placement(b) for b in canvas.model.blocks]
    assert (spots[0].x, spots[0].y) == (0, 20)
    assert len({(p.x, p.y) for p in spots}) == len(spots)


# ── files ───────────────────────────────────────────────────────────

def test_a_model_with_a_byte_order_mark_opens(tmp_path):
    model = SimModel("m")
    model.add("Gain", "g")
    model.save(tmp_path / "m.evx")
    marked = tmp_path / "marked.evx"
    marked.write_bytes(b"\xef\xbb\xbf" + (tmp_path / "m.evx").read_bytes())
    assert list(SimModel.load(marked).blocks) == ["g"]


@pytest.mark.parametrize("data, words", [
    (b"", "is empty"), (b" \n", "is empty"), (b"{", "damaged"),
    (b"[1]", "damaged"), (b"\xff\xfe\x00", "damaged"),
])
def test_a_file_that_is_no_model_says_so_in_words(tmp_path, data, words):
    path = tmp_path / "x.evx"
    path.write_bytes(data)
    with pytest.raises(ModelError, match=words):
        SimModel.load(path)


def test_the_banner_names_only_pythons_errors(app):
    from evans.ui.guard import ErrorBanner
    banner = ErrorBanner()
    banner.show_error("Open model", ModelError("x.evx is empty."))
    assert banner._summary == "⚠  Open model failed — x.evx is empty."
    banner.show_error("Open model", KeyError("k"))
    assert "KeyError" in banner._summary


@pytest.mark.parametrize("encoding", ["utf-16", "utf-8-sig", "utf-8", "cp1252"])
def test_a_script_in_any_windows_encoding_opens(encoding):
    text = "% réglage\r\nx = 1;\r\n"
    assert decode_m(text.encode(encoding)) == "% réglage\nx = 1;\n"
    if encoding == "utf-16":
        assert decode_m(b"\xfe\xff" + text.encode("utf-16-be")) \
            == "% réglage\nx = 1;\n"


# ── long curves ─────────────────────────────────────────────────────

def test_only_a_long_curve_with_growing_x_and_no_gaps_is_thinned():
    from evans.ui.console.figure_view import THIN_FROM, _thins
    t = np.linspace(0, 1, THIN_FROM)
    y = np.sin(t)
    assert _thins(t, y)
    assert not _thins(t[:-1], y[:-1])
    assert not _thins(np.sin(20 * t), y)            # a phase portrait
    y[7] = np.nan
    assert not _thins(t, y)


# ── plain numbers ───────────────────────────────────────────────────

def test_the_shortcut_for_plain_numbers_gives_what_the_long_way_gives(
        monkeypatch):
    from evans.console import matlab_runtime as rt
    session = Interpreter()
    session.run_script("x = 1;", "matlab")
    runtime = session.namespace["__ml__"]
    values = [0, 1, -3, 7, 2**53 + 1, 0.0, -0.0, 0.1, -2.5, 1e308, 5e-324,
              float("inf"), float("-inf"), float("nan")]

    def answers():
        return {(name, repr(a), repr(b)): repr(getattr(runtime, name)(a, b))
                for name in rt._ON_NUMBERS for a in values for b in values}

    quick = answers()
    monkeypatch.setattr(rt, "_PLAIN", frozenset())
    assert answers() == quick


@pytest.mark.parametrize("code", [
    "f=1; for k=1:200, f=f*k; end, x = f == Inf;",
    "f=1; for k=1:30, f=f*k; end, x = f == factorial(30);",
    "a = 2^53; x = a + 1 == a;",
    "x = mod(3^40, 7) == 6;",            # 3^40 rounded to a double
    "x = 10^400 == Inf && (-10)^401 == -Inf && 7^(2^53) == Inf;",
    "x = 2^1023 < Inf && 2^1024 == Inf;",
])
def test_a_whole_number_past_2_53_is_a_double(code):
    session = Interpreter()
    results = session.run_script(code, "matlab")
    assert not [r.error for r in results if r.error]
    assert session.namespace["x"] is True


# ── verdicts that were guesses ──────────────────────────────────────

def test_stability_is_not_claimed_when_the_poles_cannot_be_computed(
        monkeypatch):
    from evans.core import freqresp

    def fails(_sys):
        raise ValueError("no poles")

    monkeypatch.setattr(freqresp.ctl, "poles", fails)
    stable, known, note = freqresp._closed_loop_stability(None, None, 6.0, 45.0)
    assert not stable and not known and "could not be computed" in note


def test_state_feedback_does_not_offer_an_nbar_that_cannot_work():
    import control as ctl

    from evans.core.statefbk import place
    A, B = [[0, 1], [-2, -3]], [[0], [1]]
    follows = place(ctl.ss(A, B, [[1, 0]], 0), [-2, -5])
    assert follows.Nbar == pytest.approx(10) and not follows.notes
    blocked = place(ctl.ss(A, B, [[0, 1]], 0), [-2, -5])    # a zero at s = 0
    assert "no Nbar" in blocked.summary()
    assert "unity DC gain" not in blocked.summary()
