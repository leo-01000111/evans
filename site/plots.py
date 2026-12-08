"""
The plots under the Commands page's examples.
=============================================
Each command's help-page example is typed at a fresh console, headless, and
the last figure it draws is saved as an SVG by the same matplotlib renderer
that live-script reports use (:mod:`evans.console.figure_mpl`). So the plot
on the site is what the example draws, made from the current code at every
build.

The figure is drawn in placeholder colours that become the site's CSS colour
variables, and its text uses the site's mono font, so one file follows the
Day and Night themes once the page inlines it (site.js does, as it scrolls
into view). Ids are prefixed with the command's name: several plots share
one page.
"""

from __future__ import annotations

import io
import re

#: Placeholder colour -> site CSS variable. The first series is ink, as the
#: app draws one curve; the rest take the theme's accents in turn.
_COLOURS = {
    "#fffffe": "--surface",     # the axes
    "#000000": "--ink",         # tick marks
    "#000001": "--ink",
    "#000002": "--ink-muted",
    "#000003": "--rule",        # the grid
    "#000004": "--edge",        # reference lines
    "#000005": "--hold-ink",    # danger
    "#000006": "--ink",
    "#000007": "--edge",
    "#000008": "--hold-ink",
    "#000009": "--lamp-go",
    "#00000a": "--ink-muted",
    "#00000b": "--rule",
    "#ffffff": "--surface",     # matplotlib's own legend fill
    "#cccccc": "--rule",        # and its frame
}
_NUMBER = re.compile(r"\d+\.\d{2,}")


def _look():
    from evans.console.figure_mpl import Look
    return Look(background="#fffffe", ink="#000001", muted="#000002",
                grid="#000003", reference="#000004", danger="#000005",
                cycle=("#000006", "#000007", "#000008", "#000009",
                       "#00000a", "#00000b"))


def _figures(example: str) -> list:
    """The figures an example draws, typed at a fresh console."""
    from evans.console.figures import set_figure_sink
    from evans.console.interpreter import Interpreter

    figures: list = []
    previous = set_figure_sink(figures.append)
    try:
        Interpreter().command(example)
    finally:
        set_figure_sink(previous)
    return figures


def _svg(spec) -> str:
    import matplotlib
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from evans.console.figure_mpl import draw

    with matplotlib.rc_context({"svg.fonttype": "none", "svg.hashsalt": "evans",
                                "font.size": 9}):
        figure = Figure(figsize=(6.4, 4.6 if spec.kind == "bode" else 3.2))
        FigureCanvasAgg(figure)
        draw(figure, spec, _look())
        buffer = io.StringIO()
        figure.savefig(buffer, format="svg", bbox_inches="tight", facecolor="none",
                       metadata={"Date": None, "Creator": None})
    return buffer.getvalue()


def clean(svg: str, name: str) -> str:
    """matplotlib's SVG, themed and smaller, safe to inline next to others."""
    svg = svg[svg.index("<svg"):]
    svg = re.sub(r"<metadata>.*?</metadata>", "", svg, flags=re.S)
    # Its `*{...}` rule would style the whole page once inlined; site.css
    # gives .plot the same joins instead.
    svg = re.sub(r"<style[^>]*>.*?</style>", "", svg, flags=re.S)
    svg = re.sub(r'<svg [^>]*viewBox="([^"]+)"[^>]*>',
                 lambda m: f'<svg class="plot" viewBox="{m[1]}" xmlns="http://www.w3.org/2000/svg" '
                           f'xmlns:xlink="http://www.w3.org/1999/xlink" role="img" '
                           f'aria-label="The plot this example draws">', svg, count=1)
    for hex_colour, var in _COLOURS.items():
        svg = svg.replace(hex_colour, f"var({var})")
    svg = re.sub(r'font: ([\d.]+)px [^;"]*', r"font: \1px var(--font-mono)", svg)
    svg = re.sub(r"font-family:[^;\"]*", "font-family: var(--font-mono)", svg)
    # Ids: keep only those something points at, each under this plot's name.
    used = set(re.findall(r'(?:url\(#|href="#)([^)"]+)', svg))
    svg = re.sub(r'\sid="([^"]+)"',
                 lambda m: f' id="{name}-{m[1]}"' if m[1] in used else "", svg)
    svg = re.sub(r'(url\(#|href="#)([^)"]+)', lambda m: f"{m[1]}{name}-{m[2]}", svg)
    svg = _NUMBER.sub(lambda m: f"{float(m[0]):.1f}", svg)
    svg = re.sub(r"\s*\n\s*", " ", svg).replace("> <", "><")
    return svg.strip() + "\n"


def example_plots(examples: dict[str, str]) -> dict[str, str]:
    """Command name -> the cleaned SVG of the last figure its example (the
    code the page shows) draws, for the commands whose example draws one."""
    out = {}
    for name, code in examples.items():
        figures = _figures(code)
        if figures:
            out[name] = clean(_svg(figures[-1]), name)
    return out
