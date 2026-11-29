"""
The block diagram, out of the app: SVG, PDF, PNG or JPEG, and the printer.

The scene is drawn as the canvas shows it, in the current theme's colours on
its ground, with the selection cleared first so a selected block does not
come out highlighted. SVG and PDF are vector, so a diagram dropped into a
report stays sharp at any size.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPixmap,
)

from .. import theme

#: Space round the drawing, in scene units.
MARGIN = 24.0
#: Pixels per scene unit in a PNG or JPEG, so it is crisp on a modern screen.
RASTER_SCALE = 2.0


def export_scene(scene, path) -> Path:
    """Draw ``scene`` into ``path``; the extension picks the format."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in (".svg", ".pdf", ".png", ".jpg", ".jpeg"):
        raise ValueError(f"cannot export a diagram as {suffix or 'that'}; "
                         f"use .svg, .pdf or .png")
    selected = scene.selectedItems()
    scene.clearSelection()
    try:
        source = scene.itemsBoundingRect().adjusted(-MARGIN, -MARGIN,
                                                    MARGIN, MARGIN)
        if source.isEmpty():
            source = QRectF(0, 0, 200, 100)
        if suffix == ".svg":
            _svg(scene, source, path)
        elif suffix == ".pdf":
            _pdf(scene, source, path)
        else:
            _raster(scene, source, path)
    finally:
        for item in selected:
            item.setSelected(True)
    return path


def drawn_rect(scene) -> QRectF:
    """
    The part of ``scene`` that has ink on it, in scene units.

    ``itemsBoundingRect`` is the items' own boxes, and a block's box keeps
    room for its name and its ports either side, so a picture fitted to it
    has empty bands round the drawing. This draws the scene once, small, on
    a transparent image and measures what was painted.
    """
    box = scene.itemsBoundingRect()
    if box.isEmpty():
        return box
    scale = min(1.0, 800.0 / max(box.width(), box.height()))
    width = max(1, round(box.width() * scale))
    height = max(1, round(box.height() * scale))
    image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    scene.render(painter, QRectF(0, 0, width, height), box,
                 Qt.IgnoreAspectRatio)
    painter.end()
    alpha = image.convertToFormat(QImage.Format_Alpha8)
    stride = alpha.bytesPerLine()
    data = bytes(alpha.constBits())[:stride * height]
    rows = [y for y in range(height)
            if any(data[y * stride:y * stride + width])]
    if not rows:
        return box
    columns = [x for x in range(width)
               if any(data[y * stride + x] for y in range(rows[0],
                                                          rows[-1] + 1))]
    left, right = columns[0], columns[-1] + 1
    top, bottom = rows[0], rows[-1] + 1
    return QRectF(box.left() + (left - 1) / scale,
                  box.top() + (top - 1) / scale,
                  (right - left + 2) / scale,
                  (bottom - top + 2) / scale).intersected(box)


def model_pixmap(model, size: QSize, dpr: float = 1.0,
                 ground: str | None = None, padding: int = 12) -> QPixmap:
    """
    A picture of ``model``'s blocks and wires, for a thumbnail.

    The notes (free text, often a title) are left out, so the blocks get the
    room. ``size`` is in logical pixels and the picture is drawn at ``dpr``
    device pixels to each, so it is sharp on a high-density screen. The
    diagram is fitted inside ``padding`` logical pixels, aspect kept and
    centred, on ``ground`` (the theme's ground by default); a diagram wider
    than the frame keeps only a third of the side padding. No view and no
    canvas are made: the items go into a scene of their own, which is
    dropped afterwards.
    """
    from PySide6.QtWidgets import QGraphicsScene

    from .items import add_diagram
    width = max(1, round(size.width() * dpr))
    height = max(1, round(size.height() * dpr))
    image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor(ground or theme.tokens().ground))
    scene = QGraphicsScene()
    try:
        add_diagram(scene, model)
        source = drawn_rect(scene)
        if not source.isEmpty():
            pad = padding * dpr
            # A diagram wider than the frame (most are: a loop reads left to
            # right) gives up most of its side margin, never any of itself,
            # so it fills the width; the box is the blocks' and wires' own.
            wide = source.width() / source.height() > width / height
            pad_x = pad / 3 if wide else pad
            target = QRectF(pad_x, pad, width - 2 * pad_x, height - 2 * pad)
            # A small diagram is not blown up past twice its size on screen:
            # two blocks at 4x read as a cartoon, not a diagram.
            limit = 2.0 * dpr
            scale = min(target.width() / source.width(),
                        target.height() / source.height(), limit)
            fitted = QSizeF(source.width() * scale, source.height() * scale)
            target = QRectF(target.center().x() - fitted.width() / 2,
                            target.center().y() - fitted.height() / 2,
                            fitted.width(), fitted.height())
            painter = QPainter(image)
            painter.setRenderHints(QPainter.Antialiasing
                                   | QPainter.TextAntialiasing
                                   | QPainter.SmoothPixmapTransform)
            scene.render(painter, target, source, Qt.IgnoreAspectRatio)
            painter.end()
    finally:
        scene.clear()
        scene.deleteLater()
    picture = QPixmap.fromImage(image)
    picture.setDevicePixelRatio(dpr)
    return picture


def _ground(painter: QPainter, rect: QRectF) -> None:
    painter.fillRect(rect, QColor(theme.tokens().ground))


def _svg(scene, source: QRectF, path: Path) -> None:
    from PySide6.QtSvg import QSvgGenerator
    generator = QSvgGenerator()
    generator.setFileName(str(path))
    generator.setSize(source.size().toSize())
    generator.setViewBox(QRectF(0, 0, source.width(), source.height()))
    generator.setTitle(path.stem)
    painter = QPainter(generator)
    target = QRectF(0, 0, source.width(), source.height())
    _ground(painter, target)
    scene.render(painter, target, source)
    painter.end()


def _pdf(scene, source: QRectF, path: Path) -> None:
    from PySide6.QtGui import QPdfWriter
    writer = QPdfWriter(str(path))
    writer.setTitle(path.stem)
    # A page the size of the drawing, in points: no scaling, no blank A4.
    writer.setPageSize(QPageSize(QSizeF(source.width(), source.height()),
                                 QPageSize.Point))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Point)
    painter = QPainter(writer)
    target = QRectF(painter.viewport())
    _ground(painter, target)
    scene.render(painter, target, source)
    painter.end()


def _raster(scene, source: QRectF, path: Path) -> None:
    size = QSize(int(source.width() * RASTER_SCALE),
                 int(source.height() * RASTER_SCALE))
    image = QImage(size, QImage.Format_ARGB32)
    image.fill(QColor(theme.tokens().ground))
    painter = QPainter(image)
    painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    scene.render(painter, QRectF(0, 0, size.width(), size.height()), source)
    painter.end()
    if not image.save(str(path)):
        raise OSError(f"could not write {path}")


def print_scene(scene, parent=None) -> bool:
    """Ask for a printer and print the diagram, fitted to the page."""
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    printer = QPrinter(QPrinter.HighResolution)
    dialog = QPrintDialog(printer, parent)
    if dialog.exec() != QPrintDialog.Accepted:
        return False
    selected = scene.selectedItems()
    scene.clearSelection()
    try:
        source = scene.itemsBoundingRect().adjusted(-MARGIN, -MARGIN,
                                                    MARGIN, MARGIN)
        painter = QPainter(printer)
        scene.render(painter, QRectF(painter.viewport()), source)
        painter.end()
    finally:
        for item in selected:
            item.setSelected(True)
    return True
