r"""Greek, subscripts and faces in the labels a script writes."""

import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import QApplication

from evans.console import figure_mpl
from evans.console.figures import recording_sink, set_figure_sink
from evans.console.interpreter import Interpreter
from evans.console.tex_text import Label, html, mathtext, plain
from evans.ui.console.figure_view import FigureView


@pytest.mark.parametrize("typed, shown", [
    (r"\alpha (rad)", "α (rad)"),
    ("x_1", "x<sub>1</sub>"),
    ("x_12", "x<sub>1</sub>2"),
    (r"x_{max}^2", "x<sub>max</sub><sup>2</sup>"),
    (r"e^{-\alpha t}", "e<sup>-α t</sup>"),
    (r"\omega_n = 2\pi f", "ω<sub>n</sub> = 2π f"),
    (r"\bfbold \rmand not", "<b>bold </b>and not"),
    (r"{\bf bold} and not", "<b>bold</b> and not"),
    (r"\ite^x", "<i>e</i><sup><i>x</i></sup>"),
    (r"\fontsize{14}big \color{red}red", "big red"),
    (r"100\% of a\_b", "100% of a_b"),
    ("a<b & c", "a&lt;b &amp; c"),
    ("two\nlines", "two<br>lines"),
    ("cost $5 to $6", "cost $5 to $6"),
    # not TeX: as typed
    (r"C:\data\my_file.m", r"C:\data\my_file.m"),
    ("a_", "a_"), ("{open", "{open"), ("closed}", "closed}"),
])
def test_tex_on_screen(typed, shown):
    assert html(Label(typed)) == shown


def test_the_interpreter_and_evans_own_text():
    assert html(Label("x_1", "none")) == "x_1"
    assert html("G_1") == "G_1"             # a system's name, not a script's
    assert html(Label(r"$\frac{K}{\tau s + 1}$ of $G$", "latex")) == \
        "<i>K</i>/(τ<i>s</i>+1) of <i>G</i>"
    assert html(Label("a_b $x_b$", "latex")) == \
        "a_b <i>x</i><sub>b</sub>"
    assert plain(Label(r"\omega_n")) == "ω_n"


@pytest.mark.parametrize("typed", [
    r"\alpha_{a b}^{-1} {\bf x} \it y", "cost $5 to $6", "50% #1 & a~b",
    r"\{x\} \\ y_{\$}", "x_1y^2z_{a_b}", r"x'^2", "n_\\infty\nline",
])
def test_every_label_can_be_exported(typed):
    figure = Figure()
    FigureCanvasAgg(figure)
    figure.suptitle(mathtext(Label(typed)))
    figure.canvas.draw()                    # mathtext reads it here


SCRIPT = r"""
plot(1:3, 'DisplayName', 'e^{-t}'); legend
title('\zeta = 0.5'); xlabel('x_1'); ylabel('\theta', 'Interpreter', 'none')
text(2, 2, '\leftarrow here'); yline(1.5, '--', 'y_{ref}')
xticks(1:3); xticklabels({'0', '\pi', '2\pi'})
"""


@pytest.fixture
def figure_of():
    QApplication.instance() or QApplication([])
    recorder = recording_sink()
    previous = set_figure_sink(recorder)

    def run(code):
        results = Interpreter().run_script(code, "matlab")
        assert all(r.ok for r in results), [r.error for r in results]
        return recorder.last, results[-1]
    yield run
    set_figure_sink(previous)


def test_a_figure_shows_them_everywhere(figure_of):
    spec, _ = figure_of(SCRIPT)
    view = FigureView(spec)
    plot = view.plot_widgets()[0].getPlotItem()
    assert plot.titleLabel.text == "ζ = 0.5"
    assert plot.getAxis("bottom").labelText == "x<sub>1</sub>"
    assert plot.getAxis("left").labelText == r"\theta"
    assert plot.legend.items[0][1].text == "e<sup>-t</sup>"
    assert [w for _, w in plot.getAxis("bottom")._tickLevels[0]] == \
        ["0", "π", "2π"]
    texts = {i.textItem.toPlainText() for i in plot.items
             if hasattr(i, "textItem")}
    assert "← here" in texts

    figure = Figure()
    FigureCanvasAgg(figure)
    (ax,) = figure_mpl.draw(figure, spec)
    assert ax.get_title() == "ζ = 0.5"
    assert ax.get_xlabel() == r"x$_{\mathregular{1}}$"
    assert ax.get_ylabel() == r"\theta"
    assert spec.title == r"\zeta = 0.5"     # the figure itself is untouched


@pytest.mark.parametrize("code, printed", [
    (r"t = title('\alpha'); class(t.String), t.String", r"\alpha"),
    (r"plot(1); xticklabels({'\pi'}); c = xticklabels; c{1}", r"\pi"),
    (r"plot(1:2); l = legend('x_1'); s = l.String; s{1}", "x_1"),
    (r"h = plot(1:2, 'DisplayName', 'x_1'); h.DisplayName", "x_1"),
    (r"t = title('a', 'Interpreter', 'latex'); t.Interpreter", "latex"),
])
def test_a_script_reads_back_what_it_wrote(figure_of, code, printed):
    _, result = figure_of(code)
    assert result.output.strip().endswith(f"'{printed}'")


def test_the_default_for_every_label(figure_of):
    spec, _ = figure_of(
        "set(groot, 'defaultTextInterpreter', 'latex'); plot(1:2); "
        r"title('$\frac{1}{s}$')")
    assert html(spec.title) == "1/<i>s</i>"


def test_an_unknown_interpreter_is_refused(figure_of):
    result = Interpreter().run_script(
        "title('a', 'Interpreter', 'word')", "matlab")[-1]
    assert "'tex', 'latex' or 'none'" in result.error


# ── where the legend goes, and the angle of a 3-D plot ──────────────

@pytest.mark.parametrize("location, x, y", [
    ("northeast", 1, 0), ("north", 0.5, 0), ("northwest", 0, 0),
    ("west", 0, 0.5), ("southwest", 0, 1), ("south", 0.5, 1),
    ("southeast", 1, 1), ("east", 1, 0.5), ("southoutside", 0.5, 1),
])
def test_every_legend_location(figure_of, location, x, y):
    spec, _ = figure_of(f"plot(1:3); legend('a', 'Location', '{location}')")
    view = FigureView(spec)
    view.resize(700, 500)
    view.show()
    QApplication.processEvents()
    plot = view.plot_widgets()[0].getPlotItem()
    box, legend = plot.getViewBox().rect(), plot.legend
    at = legend.mapRectToItem(plot.getViewBox(), legend.boundingRect())
    middle = at.center()
    for value, size, half, where in (
            (middle.x(), box.width(), at.width() / 2, x),
            (middle.y(), box.height(), at.height() / 2, y)):
        wanted = {0: 10 + half, 0.5: size / 2, 1: size - 10 - half}[where]
        assert value == pytest.approx(wanted, abs=2)
    view.close()


def test_the_best_place_covers_no_curve(figure_of):
    spec, _ = figure_of("t = 0:0.01:1; plot(t, t.^0.2); "
                        "legend('a', 'Location', 'best')")
    view = FigureView(spec)
    legend = view.plot_widgets()[0].getPlotItem().legend
    x, y = legend._GraphicsWidgetAnchor__parentAnchor
    assert y == 1 and x > 0                 # under the curve


def test_view_reads_the_angle_the_mouse_left(figure_of):
    from matplotlib.backend_bases import MouseEvent
    spec, _ = figure_of("surf(peaks(9)); view(20, 40)")
    view = FigureView(spec)
    canvas = view.canvases[0]
    ax = canvas.figure.axes[0]
    ax.view_init(elev=15, azim=-60)
    canvas.callbacks.process("button_release_event", MouseEvent(
        "button_release_event", canvas, 10, 10, 1))
    assert spec.extra["view"] == pytest.approx((30, 15))


@pytest.mark.parametrize("code", ["bode(tf(10, [1 2 10]))",
                                  "pie([1 2]); legend('a', 'b')",
                                  "plot(1:3); lgd = legend('a'); title(lgd, 'Runs')"])
def test_a_saved_legend_is_written_in_the_figure_s_ink(code):
    drawn: list = []
    previous = set_figure_sink(drawn.append)
    try:
        Interpreter().command(code)
    finally:
        set_figure_sink(previous)
    look = figure_mpl.Look(background="#101112", ink="#f0f1f2", muted="#808182",
                           grid="#303132", reference="#909192", danger="#ff0000", cycle=("#00ff00",))
    figure = Figure()
    figure_mpl.draw(figure, drawn[-1], look)
    legend = next(ax.get_legend() for ax in figure.axes if ax.get_legend())
    assert {t.get_color() for t in (*legend.get_texts(), legend.get_title())} == {look.ink}
