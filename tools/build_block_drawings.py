"""
Draw every simulator block for the website's Blocks page.

    python tools/build_block_drawings.py

Each block is painted by the Model tab's own canvas code (``BlockItem`` and
its shape in ``evans.ui.sim.shapes``), offscreen, into an SVG in
``site/assets/blocks/``. The theme's colours become the site's CSS colour
variables and its fonts the site's font variables, so one drawing follows
the site's Day and Night themes. The site build inlines the files; it never
imports Qt, so the drawings are committed and this is run again when a
block's look, ports or default label change. ``tests/test_site.py`` checks
that every block has one.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
OUT = ROOT / "site" / "assets" / "blocks"

#: Theme token -> site CSS variable, in the order a shared colour is named
#: (by day, ink, plate and on-signal are all the same near-black).
_TOKENS = ("ink", "surface", "ink_muted", "rule", "signal", "ground",
           "hold_ink", "edge", "lamp_go", "hold")
_TAG = re.compile(r"<(g|text|path|rect|polygon|polyline|ellipse|circle|line)\b([^>]*?)(\s*/)?>")
_ATTR = re.compile(r'\s([\w:-]+)="([^"]*)"')
_NUMBER = re.compile(r"-?\d+\.\d{3,}")
_DROP = {("fill-opacity", "1"), ("stroke-opacity", "1"), ("vector-effect", "none"),
         ("font-style", "normal"), ("stroke-miterlimit", "2"), ("fill-rule", "evenodd")}


def _colours() -> dict[str, str]:
    from evans.ui import theme
    t = theme.tokens()
    names: dict[str, str] = {}
    for token in _TOKENS:
        names.setdefault(getattr(t, token).lower(), "--" + token.replace("_", "-"))
    return names


def clean(svg: str, colours: dict[str, str]) -> str:
    """Qt's SVG, small and themed: no empty groups, colours and fonts as
    CSS variables in a style attribute, numbers to two decimals."""
    found = re.search(r'viewBox="([^"]+)"', svg)
    assert found, "Qt wrote no viewBox"
    view = found[1]
    body = svg[svg.index("<g "):svg.rindex("</svg>")]
    while True:
        smaller = re.sub(r"<g\b[^>]*>\s*</g>", "", body)
        if smaller == body:
            break
        body = smaller

    def tag(m: re.Match) -> str:
        kept, style = [], []
        for name, value in _ATTR.findall(m[2]):
            if (name, value) in _DROP:
                continue
            if name in ("fill", "stroke") and value.lower() in colours:
                style.append(f"{name}:var({colours[value.lower()]})")
            elif name == "font-family":
                font = "--font-mono" if "mono" in value.lower() else "--font-sans"
                style.append(f"font-family:var({font})")
            else:
                kept.append(f'{name}="{value}"')
        if style:
            kept.append(f'style="{";".join(style)}"')
        return f"<{m[1]}{''.join(' ' + k for k in kept)}{'/' if m[3] else ''}>"

    body = _TAG.sub(tag, body)
    body = _NUMBER.sub(lambda m: f"{float(m[0]):.2f}".rstrip("0").rstrip("."), body)
    body = re.sub(r"\s*\n\s*", "\n", body).replace(" \n>", ">").replace("\n>", ">")
    _, _, w, h = view.split()
    return (f'<svg class="blk" viewBox="{view}" width="{w}" height="{h}" '
            f'xmlns="http://www.w3.org/2000/svg" aria-hidden="true" focusable="false">'
            f"{body.strip()}</svg>\n")


def draw(type_name: str) -> str:
    """One block, as Qt's SVG generator writes it."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, QSize
    from PySide6.QtGui import QPainter
    from PySide6.QtSvg import QSvgGenerator
    from PySide6.QtWidgets import QGraphicsScene

    from evans.sim import create
    from evans.ui.sim.items import BlockItem

    item = BlockItem(create(type_name, "b"), 0, 0)
    item.block_id = ""                  # the page heading names the block
    scene = QGraphicsScene()
    scene.addItem(item)
    # The block and its ports, without the margin the canvas keeps round
    # a block for its selection shadow.
    box = item.body_rect().united(item.childrenBoundingRect()).adjusted(-3, -3, 3, 3)
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    gen = QSvgGenerator()
    gen.setOutputDevice(buf)
    gen.setSize(QSize(int(box.width()), int(box.height())))
    gen.setViewBox(QRectF(0, 0, box.width(), box.height()))
    painter = QPainter(gen)
    scene.render(painter, QRectF(0, 0, box.width(), box.height()), box)
    painter.end()
    return data.data().decode("utf-8")


def main() -> int:
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication([])
    from evans.sim import block_types
    from evans.ui import theme
    theme.load_fonts()
    theme.set_mode(theme.Mode.DAY, persist=False)
    colours = _colours()
    OUT.mkdir(parents=True, exist_ok=True)
    names = sorted(name for name, cls in block_types().items() if not cls.hidden)
    for old in OUT.glob("*.svg"):
        if old.stem not in names:
            old.unlink()
    for name in names:
        (OUT / f"{name}.svg").write_text(clean(draw(name), colours), encoding="utf-8")
    print(f"Drew {len(names)} blocks into {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
