"""What 1.0.2 put right: wrong answers in the console and in a simulation,
and links from other people's files."""

from __future__ import annotations

import control as ctl
import numpy as np
import pytest

from evans.console.interpreter import Interpreter
from evans.console.live.latex_text import inline_latex_text
from evans.console.live.markup import to_html, to_latex
from evans.sim.blocks import by_category  # noqa: F401  (registers library)
from evans.sim.model import SimModel
from evans.sim.solver import simulate


def q(code: str):
    it = Interpreter()
    results = it.run_matlab(code)
    for r in results if isinstance(results, list) else [results]:
        assert not r.error, r.error
    return it.variables()["q"]


# ── lsim ──────────────────────────────────────────────────────────

def test_lsim_holds_an_input_that_jumps():
    y = np.ravel(q("q = lsim(tf(1,[1 1]), [0 0 1 1 1], 0:4);"))
    assert y == pytest.approx([0, 0, 0, 1 - np.exp(-1), 1 - np.exp(-2)])


def test_lsim_joins_a_smooth_input():
    assert q("t = 0:0.5:5; u = sin(t); G = tf(1,[1 1]);"
             "q = max(abs(lsim(G,u,t) - lsim(G,u,t,'foh')));") == 0


def test_the_states_of_lsim_follow_the_same_rule():
    x = np.ravel(q("[~,~,q] = lsim(ss(-1,1,1,0), [0 0 1 1 1], 0:4);"))
    assert x[3] == pytest.approx(1 - np.exp(-1))


# ── dates and text ────────────────────────────────────────────────

@pytest.mark.parametrize("code, size", [
    ("diff(datetime(2020,1,[1 2 5]))", (1, 2)),
    ("diff(datetime(2020,1,[1 2 5])')", (2, 1)),
    ("diff(hours([1 2 5]))", (1, 2)),
    ("diff(hours([1 2 5]'))", (2, 1)),
])
def test_the_difference_of_a_row_is_a_row(code, size):
    assert tuple(np.ravel(q(f"q = size({code});"))) == size


def test_the_second_difference_of_dates():
    assert q("q = hours(diff(datetime(2020,1,[1 2 5]), 2));") == 48


@pytest.mark.parametrize("code, same", [
    ("strcmp(['ab';'cd'], ['ab';'cd'])", True),
    ("strcmp(['ab';'cd'], ['ab';'ce'])", False),
    ("strcmpi(['ab';'cd'], ['AB';'cd'])", True),
    ("strcmp(['ab';'cd'], 'ab')", False),
])
def test_char_matrices_compare_by_size_and_content(code, same):
    assert bool(q(f"q = {code};")) is same


# ── very fast transfer functions ──────────────────────────────────

@pytest.mark.parametrize("solver", ["RK45", "BDF", "LSODA", "Radau"])
@pytest.mark.parametrize("num, den, t_end", [
    ("1", "1e-9, 1", 5e-9),
    ("1e12", "1, 1e6, 1e12", 2e-5),
    ("1e18", "1, 2e6, 2e12, 1e18", 2e-5),
])
def test_a_fast_transfer_function_is_as_accurate_as_a_slow_one(
        num, den, t_end, solver):
    m = SimModel("fast")
    m.add("Constant", "r", value=1.0)
    m.add("TransferFcn", "G", num=num, den=den)
    m.connect("r", "G")
    r = simulate(m, t_end=t_end, n_points=200, solver=solver)
    # The same response in units of t_end, where the reference is easy.
    b = [float(c) for c in num.split(",")]
    a = [float(c) for c in den.split(",")]
    a = [c / t_end ** (len(a) - 1 - k) for k, c in enumerate(a)]
    _, expected = ctl.step_response(ctl.tf(b, a), T=r.t / t_end)
    assert np.max(np.abs(r.trace("G.out") - expected)) < 2e-5


# ── links in a live script ────────────────────────────────────────

@pytest.mark.parametrize("url", [
    "file:///C:/Windows/System32/calc.exe", "\\\\host\\share\\a.exe",
    "//host/a", "C:/a.exe", "javascript:alert(1)", "ms-settings:x"])
def test_a_script_cannot_link_to_a_program(url):
    text = f"See [this]({url}) now"
    assert "<a " not in to_html(text) and "this" in to_html(text)
    assert "href" not in to_latex(text) and "href" not in inline_latex_text(text)


@pytest.mark.parametrize("url", ["https://evans.leongorecki.eu",
                                 "http://a.b", "mailto:a@b.c"])
def test_web_links_stay(url):
    assert f'href="{url}"' in to_html(f"See [this]({url}) now")


def test_only_web_addresses_are_opened(monkeypatch):
    pytest.importorskip("PySide6")
    from PySide6.QtGui import QDesktopServices

    from evans.ui.links import open_link
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl",
                        lambda url: opened.append(url.toString()) or True)
    assert not open_link("file:///C:/Windows/System32/calc.exe")
    assert not open_link("ms-settings:about")
    assert open_link("https://evans.leongorecki.eu")
    assert opened == ["https://evans.leongorecki.eu"]
