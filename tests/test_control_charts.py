"""
The console's control charts, on screen and exported: their own grids, the
limits a script sets, and what is marked on them. They were once drawn only
in the export.
"""

import control as ctl
import numpy as np
import pyqtgraph as pg
import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import QApplication

from evans.console import figure_mpl
from evans.console.figures import recording_sink, set_figure_sink
from evans.console.interpreter import Interpreter
from evans.core.stability import marginal_gain, root_locus
from evans.ui.console.figure_view import FigureView


class Screen:
    """What the on-screen figure shows."""

    def __init__(self, spec):
        self.view = FigureView(spec)
        self.view.resize(700, 500)
        self.plot = self.view.plot_widgets()[0].getPlotItem()

    @property
    def labels(self):
        return {i.textItem.toPlainText() for i in self.plot.items
                if isinstance(i, pg.TextItem)}

    @property
    def limits(self):
        self.plot.getViewBox().updateAutoRange()
        return self.plot.getViewBox().viewRange()

    def marks(self, symbol):
        return [complex(x, y) for i in self.plot.items
                if isinstance(i, pg.PlotDataItem)
                and i.opts["symbol"] == symbol
                for x, y in zip(*i.getOriginalDataset(), strict=True)]


class Export:
    def __init__(self, spec):
        figure = Figure()
        FigureCanvasAgg(figure)
        (self.ax,) = figure_mpl.draw(figure, spec)

    @property
    def labels(self):
        return {t.get_text() for t in self.ax.texts}

    @property
    def limits(self):
        return [list(self.ax.get_xlim()), list(self.ax.get_ylim())]

    def marks(self, symbol):
        return [complex(x, y) for line in self.ax.lines
                if line.get_marker() == symbol
                for x, y in zip(line.get_xdata(), line.get_ydata(),
                                strict=True)]


@pytest.fixture(params=[Screen, Export], ids=["screen", "export"])
def draw(request):
    QApplication.instance() or QApplication([])
    recorder = recording_sink()
    previous = set_figure_sink(recorder)

    def drawn(code):
        result = Interpreter().run_script(code, "matlab")[-1]
        assert result.ok, result.error
        return request.param(recorder.figures[-1])
    yield drawn
    set_figure_sink(previous)


SETUP = "L = tf([1 4], [1 3 2 0]); "


@pytest.mark.parametrize("code, wanted", [
    ("nyquist(L); grid on", {"0 dB", "6 dB", "-6 dB"}),
    ("nichols(L); ngrid", {"6 dB", "-20 dB"}),
    ("rlocus(L); sgrid", {"0.5", "0.7", "2"}),
    ("rlocus(L); grid on", {"0.5", "0.7", "2"}),
    ("rlocus(L); sgrid(0.45, 1.8)", {"0.45", "1.8"}),
    ("pzmap(tf([1 4], [1 1 5])); sgrid", {"0.5"}),
    ("rlocus(tf([1 0.5], [1 -1.5 0.7], 0.1)); zgrid", {"0.5", "0.5π/T"}),
])
def test_a_chart_draws_its_own_grid(draw, code, wanted):
    assert wanted <= draw(SETUP + code).labels


@pytest.mark.parametrize("chart", ["nyquist", "rlocus", "pzmap"])
def test_a_script_sets_the_limits(draw, chart):
    x, y = draw(SETUP + f"{chart}(L); axis([-6 2 -5 5]); grid on").limits
    if chart == "nyquist":          # its circles stay round: one side widens
        assert x[0] <= -6 and x[1] >= 2 and y[0] <= -5 and y[1] >= 5
    else:
        assert (x, y) == (pytest.approx([-6, 2]), pytest.approx([-5, 5]))


def test_a_root_locus_marks_where_it_starts_and_ends(draw):
    chart = draw(SETUP + "rlocus(L)")
    assert sorted(chart.marks("x"), key=lambda p: p.real) == \
        pytest.approx([-2, -1, 0])
    assert chart.marks("o") == pytest.approx([-4])
    assert chart.limits[0][0] < -4                      # and shows them


def test_a_nyquist_with_an_integrator_shows_the_critical_point(draw):
    x, y = draw(SETUP + "nyquist(L)").limits
    assert -10 < x[0] < -1 and max(map(abs, y)) < 10
    x, _ = draw("nyquist(tf(10, [1 3 2]))").limits      # all of a finite one
    assert x[1] >= 5


def test_the_locus_is_smooth_at_the_breakaway():
    """1/(s(s + 2)): the poles meet at -1 for K = 1, and leave straight up."""
    data = root_locus(ctl.tf([1], [1, 2, 0]))
    off = data.roots[np.abs(data.roots.imag) > 1e-9]
    assert off.real == pytest.approx(np.full(off.size, -1.0))
    assert np.abs(off.imag).min() < 0.02 * np.abs(off.imag).max()


@pytest.mark.parametrize("system, gain, frequency", [
    # z^2 + (K - 1.5) z + 0.7 + 0.5 K: the product of the poles is 1 at 0.6
    (ctl.tf([1, 0.5], [1, -1.5, 0.7], 0.1), 0.6, np.arccos(0.45) / 0.1),
    (ctl.tf([1], [1, -0.5], 0.1), 1.5, np.pi / 0.1),     # leaves through -1
    (ctl.tf([1], [1, 3, 3, 1]), 8.0, np.sqrt(3)),
])
def test_the_limit_gain_of_a_sampled_loop_is_at_the_unit_circle(
        system, gain, frequency):
    assert marginal_gain(system) == pytest.approx((gain, frequency))
    locus = root_locus(system)
    assert (locus.K_marginal, locus.omega_marginal) == \
        pytest.approx((gain, frequency))


def test_sgrid_says_what_it_takes():
    result = Interpreter().run_script("sgrid(0.5)", "matlab")[-1]
    assert "sgrid(z, wn)" in result.error


def test_analyse_shows_the_critical_point_too():
    from evans.core.collection import SystemCollection
    from evans.core.viewer import ResponseKind
    from evans.ui.apps.lti_viewer import LTIViewer

    QApplication.instance() or QApplication([])
    systems = SystemCollection()
    systems.add("L", ctl.tf([4], [1, 3, 2, 0]))
    viewer = LTIViewer(systems, compact=True)
    viewer.set_response(ResponseKind.NYQUIST)
    viewer.resize(700, 500)
    (plot,) = viewer.findChildren(pg.PlotWidget)
    x, y = plot.getPlotItem().getViewBox().viewRange()
    assert -10 < x[0] < -1 and max(map(abs, y)) < 10


def test_a_real_pole_crossing_the_axis_is_named():
    import control as ctl

    from evans.core.stability import marginal_gain, root_locus
    unstable = ctl.tf([2.0], [1.0, -1.0])
    data = root_locus(unstable)
    assert (data.K_marginal, data.omega_marginal) == (0.5, 0.0)
    assert data.K_values[-1] > 0.5
    assert marginal_gain(unstable) is None          # nothing oscillates there
    sampled = root_locus(ctl.tf([1.0], [1.0, -1.5], 0.1))
    assert sampled.omega_marginal > 0               # z = -1, at K = 2.5
    away = root_locus(ctl.tf([-1.0], [1.0, 1.0, 4.0]))
    assert (away.K_marginal, away.omega_marginal) == (4.0, 0.0)
    assert np.isnan(root_locus(ctl.tf([1.0], [1.0, 1.0])).K_marginal)
    assert np.isnan(root_locus(ctl.tf([1.0], [1.0, 1.0, 0.0])).K_marginal)
