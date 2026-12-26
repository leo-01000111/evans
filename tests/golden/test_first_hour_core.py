"""
The first hour, without a window: polynomials typed as on a lab sheet, the
three stability words, closed-loop poles on the locus, a pane as a figure.
"""

from __future__ import annotations

import control as ctl
import numpy as np
import pytest

from evans.core import tf_utils
from evans.core.collection import SystemCollection
from evans.core.viewer import Characteristic, ResponseKind, compute


@pytest.mark.parametrize("text, expected", [
    ("s(s+1)(s+5)", [1, 6, 5, 0]),
    ("(s+1)*(s+2)", [1, 3, 2]),
    ("2s^2 + 3 s + 1", [2, 3, 1]),
    ("s² + 0.5s + 1", [1, 0.5, 1]),
    ("1 6 5 0", [1, 6, 5, 0]),
    ("1, 6, 5, 0", [1, 6, 5, 0]),
    ("10", [10]),
])
def test_a_polynomial_or_a_list_of_coefficients(text, expected):
    np.testing.assert_allclose(tf_utils.parse_polynomial(text), expected)


@pytest.mark.parametrize("text", [
    "s 2", "1/(s+1)", "exp(s)", "s(s+1", "s^0.5", "j*s", "x+1", ""])
def test_what_is_not_a_polynomial_is_refused(text):
    with pytest.raises(ValueError):
        tf_utils.parse_polynomial(text)


@pytest.mark.parametrize("text", ["0,5", "s + 0,5"])
def test_a_decimal_comma_is_still_refused(text):
    with pytest.raises(ValueError, match="decimal"):
        tf_utils.parse_polynomial(text)


@pytest.mark.parametrize("num, den, word", [
    ([1], [1, 1], "stable"),
    ([1], [1, 6, 5, 0], "marginally stable"),
    ([1], [1, 0, 1], "marginally stable"),
    ([1], [1, 0, 0], "unstable"),
    ([1], [1, 0, 2, 0, 1], "unstable"),
    ([1], [1, -1], "unstable"),
])
def test_three_words_for_stability(num, den, word):
    assert tf_utils.stability(ctl.tf(num, den)) == word


@pytest.mark.parametrize("den, word", [
    ([1, -0.5], "stable"), ([1, -1], "marginally stable"),
    ([1, -2, 1], "unstable"), ([1, -2], "unstable")])
def test_three_words_for_a_discrete_system(den, word):
    assert tf_utils.stability(ctl.tf([1], den, 0.1)) == word


def _data(kind, num, marks=frozenset()):
    entries = SystemCollection()
    entries.add("L", ctl.tf([num], [1, 6, 5, 0]))
    return compute(entries, kind, marks)


def test_the_locus_marks_where_the_closed_loop_is():
    """K = 30 is the critical gain of 1/(s(s+1)(s+5))."""
    styles = {c.style: c for c in _data(ResponseKind.RLOCUS, 10).curves}
    assert len(styles["closed"].x) == 3 and "closed-unstable" not in styles
    styles = {c.style: c for c in _data(ResponseKind.RLOCUS, 200).curves}
    assert len(styles["closed-unstable"].x) == 2
    assert (styles["closed-unstable"].x > 0).all()
    styles = {c.style for c in _data(ResponseKind.RLOCUS, 30).curves}
    assert "closed-unstable" not in styles          # on the axis, not past it


@pytest.mark.parametrize("kind", list(ResponseKind))
@pytest.mark.parametrize("suffix", ["png", "svg", "pdf"])
def test_every_pane_plot_becomes_a_white_figure(kind, suffix, tmp_path):
    from evans.ui.apps.viewer_figure import figure_spec
    from evans.ui.console.figure_view import save_spec
    spec = figure_spec(_data(kind, 10, frozenset(Characteristic)))
    path = save_spec(spec, tmp_path / f"figure.{suffix}")
    assert path.stat().st_size > 2000
    if suffix == "png":
        import matplotlib.image
        assert matplotlib.image.imread(path)[0, 0, :3].min() == 1.0


def test_a_bode_figure_has_both_halves():
    from evans.ui.apps.viewer_figure import figure_spec
    spec = figure_spec(_data(ResponseKind.BODE, 10))
    assert len(spec.traces) == 1 and len(spec.extra["phase"]) == 1
