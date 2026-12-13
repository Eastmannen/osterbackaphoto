"""Ritar ikon.png och ikon.icns. Kör med uppladdare/.venv/bin/python."""

import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen

HERE = Path(__file__).resolve().parent


def draw(size: int) -> QImage:
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size / 1024, size / 1024)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#0f1912"))
    painter.drawRoundedRect(QRectF(100, 100, 824, 824), 185, 185)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor("#e28b45"), 48))
    painter.drawEllipse(QPointF(512, 512), 250, 250)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#e28b45"))
    painter.drawEllipse(QPointF(512, 512), 66, 66)
    painter.end()
    return image


draw(1024).save(str(HERE / "ikon.png"))
with tempfile.TemporaryDirectory() as tmp:
    iconset = Path(tmp) / "ikon.iconset"
    iconset.mkdir()
    for base in (16, 32, 128, 256, 512):
        draw(base).save(str(iconset / f"icon_{base}x{base}.png"))
        draw(base * 2).save(str(iconset / f"icon_{base}x{base}@2x.png"))
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(HERE / "ikon.icns")], check=True)
