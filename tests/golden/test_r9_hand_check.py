"""Bugs found in the R9 hand check (2026-11-29), one test group each."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_log_frequency_axis_label_has_no_si_prefix(app):
    import numpy as np

    from evans.ui.plots import make_freq_plot, plot_freq
    pw = make_freq_plot("Bode", "dB")
    plot = pw.getPlotItem()
    plot_freq(plot, np.logspace(-1, 3, 50), np.zeros(50))
    pw.grab()
    axis = plot.getAxis("bottom")
    assert "(x" not in axis.labelString()


def test_linear_axes_have_no_auto_prefix(app):
    from evans.ui.plots import make_plot
    pw = make_plot("t", "Time (s)", "Amplitude")
    plot = pw.getPlotItem()
    plot.plot([0, 2000], [0, 5000])
    pw.grab()
    for name in ("left", "bottom"):
        assert not plot.getAxis(name).autoSIPrefix
