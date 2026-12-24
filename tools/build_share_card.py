"""
The picture shown when a link to the site is shared: site/assets/share.png.

    python tools/build_share_card.py

1200x630, the size link previews expect. It uses the Night screenshot of the
Design view, so run it after ``tools/capture_screenshots.py``.
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site/assets/share.png"
SHOT = ROOT / "docs/screenshots/design-night.png"


def main() -> None:
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import (
        QColor,
        QFont,
        QFontDatabase,
        QGuiApplication,
        QImage,
        QPainter,
        QPen,
    )
    from PySide6.QtSvg import QSvgRenderer

    app = QGuiApplication([])
    QFontDatabase.addApplicationFont(str(ROOT / "src/evans/ui/fonts/Archivo-Variable.ttf"))
    card = QImage(1200, 630, QImage.Format_RGB32)
    card.fill(QColor("#0e0f11"))
    p = QPainter(card)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)

    shot = QImage(str(SHOT)).scaledToWidth(1100, Qt.SmoothTransformation)
    p.drawImage(520, 72, shot)
    p.setPen(QPen(QColor("#f5c518"), 3))
    p.drawRect(520, 72, 1100, shot.height())
    p.fillRect(0, 0, 500, 630, QColor("#0e0f11"))

    QSvgRenderer(str(ROOT / "src/evans/ui/icons/app.svg")).render(p, QRectF(56, 72, 84, 84))

    def text(y: int, height: int, size: int, weight, colour: str, words: str) -> None:
        font = QFont("Archivo")
        font.setPixelSize(size)
        font.setWeight(weight)
        p.setFont(font)
        p.setPen(QColor(colour))
        p.drawText(QRectF(56, y, 430, height), Qt.AlignLeft | Qt.TextWordWrap, words)

    text(182, 110, 92, QFont.Black, "#f5f5f2", "Evans")
    text(304, 170, 34, QFont.DemiBold, "#f5f5f2",
         "Control analysis, block diagrams and MATLAB scripts in one app")
    text(476, 50, 28, QFont.Bold, "#f5c518", "Free and open source")
    text(520, 50, 24, QFont.Medium, "#a4a7ad", "Windows and Mac")
    p.end()
    if not card.save(str(OUT), "PNG"):
        raise SystemExit(f"could not write {OUT}")
    del app


if __name__ == "__main__":
    main()
