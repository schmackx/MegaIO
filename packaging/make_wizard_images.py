"""Zeichnet die Bilder für das Installationsfenster (build/wizard/*.png).

large_*  großes Bild links auf der Willkommens- und Fertig-Seite
small_*  Symbol oben rechts auf allen anderen Seiten
Mehrere Größen, damit es auch bei 150–250 % Bildschirmskalierung scharf bleibt.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPointF, QRectF, Qt  # noqa: E402
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter,  # noqa: E402
                           QPainterPath, QPen)

from app.theme import make_icon  # noqa: E402

LARGE = (240, 459)  # Entwurfsmaß; Seitenverhältnis wie die Vorlage von Inno Setup (164 × 314)
SCALES = (1.0, 1.5, 2.0, 2.5)
SMALL = (58, 87, 116, 145)
TEAL = "#3a9a9e"
TEXT = "#f1f3f4"
MUTED = "#9aa4a8"


def canvas(w: int, h: int) -> QImage:
    image = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    return image


def chip(p: QPainter, rect: QRectF):
    """Das App-Symbol mit runden Ecken."""
    path = QPainterPath()
    path.addRoundedRect(rect, rect.width() * 0.2, rect.width() * 0.2)
    p.save()
    p.setClipPath(path)
    p.drawPixmap(rect.toRect(), make_icon().pixmap(128, 128))
    p.restore()


def font(size: float, bold: bool = False) -> QFont:
    f = QFont("Segoe UI")
    f.setPixelSize(round(size))
    if bold:
        f.setWeight(QFont.Weight.DemiBold)
    return f


def traces(p: QPainter):
    """Leiterbahnen mit Lötpunkten als Verzierung."""
    runs = (((-10, 268), (38, 268), (62, 244), (132, 244)),
            ((250, 226), (196, 226), (176, 246), (176, 262)),
            ((-10, 446), (70, 446), (88, 428), (150, 428)),
            ((250, 410), (214, 410), (196, 428), (178, 428)))
    for index, run in enumerate(runs):
        color = QColor(TEAL if index % 2 == 0 else "#c08429")
        color.setAlpha(150)
        p.setPen(QPen(color, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        path = QPainterPath(QPointF(*run[0]))
        for point in run[1:]:
            path.lineTo(QPointF(*point))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.setBrush(color)
        p.drawEllipse(QPointF(*run[-1]), 3.5, 3.5)


def tile(p: QPainter, rect: QRectF, color: str, title: str, state: str, on: bool):
    """Eine kleine Kachel wie in der App."""
    p.setPen(QPen(QColor(color if on else "#3b3e3f"), 1.4))
    p.setBrush(QColor("#292b2c"))
    p.drawRoundedRect(rect, 6, 6)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(rect.x() + 8, rect.y() + 8, 14, 14), 3, 3)
    p.setPen(QColor(TEXT))
    p.setFont(font(11, True))
    p.drawText(QRectF(rect.x() + 28, rect.y() + 6, rect.width() - 32, 18), Qt.AlignmentFlag.AlignVCenter, title)
    bar = QRectF(rect.x() + 8, rect.bottom() - 26, rect.width() - 16, 18)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color if on else "#333637"))
    p.drawRoundedRect(bar, 3, 3)
    p.setPen(QColor("white" if on else MUTED))
    p.setFont(font(9.5, True))
    p.drawText(bar, Qt.AlignmentFlag.AlignCenter, state)


def large(scale: float) -> QImage:
    w, h = LARGE
    image = canvas(round(w * scale), round(h * scale))
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing |
                     QPainter.RenderHint.SmoothPixmapTransform)
    p.scale(scale, scale)
    back = QLinearGradient(0, 0, w, h)
    back.setColorAt(0, QColor("#17383d"))
    back.setColorAt(0.55, QColor("#1b2427"))
    back.setColorAt(1, QColor("#141516"))
    p.fillRect(QRectF(0, 0, w, h), back)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 16))
    for x in range(12, w, 18):
        for y in range(12, h, 18):
            p.drawEllipse(QPointF(x, y), 0.9, 0.9)
    traces(p)
    chip(p, QRectF(w / 2 - 44, 44, 88, 88))
    p.setPen(QColor(TEXT))
    p.setFont(font(36, True))
    p.drawText(QRectF(0, 146, w, 48), Qt.AlignmentFlag.AlignCenter, "MegaIO")
    p.setPen(QColor(MUTED))
    p.setFont(font(14))
    p.drawText(QRectF(0, 192, w, 22), Qt.AlignmentFlag.AlignCenter, "Arduino-Steuerpult")
    tile(p, QRectF(22, 276, 94, 64), "#c08429", "Licht", "AN", True)
    tile(p, QRectF(124, 276, 94, 64), "#2c8c8c", "Lüfter", "LÄUFT", True)
    tile(p, QRectF(22, 348, 94, 64), "#3d8b5f", "Tür", "800 ms", False)
    tile(p, QRectF(124, 348, 94, 64), "#7a5c99", "LED", "65 %", True)
    p.end()
    return image


def small(size: int) -> QImage:
    image = canvas(size, size)
    p = QPainter(image)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    chip(p, QRectF(size * 0.08, size * 0.08, size * 0.84, size * 0.84))  # etwas Abstand zum Fensterrand
    p.end()
    return image


def main(target: str):
    app = QGuiApplication(sys.argv)
    os.makedirs(target, exist_ok=True)
    for scale in SCALES:
        large(scale).save(os.path.join(target, f"large_{round(scale * 100)}.png"))
    for size in SMALL:
        small(size).save(os.path.join(target, f"small_{size}.png"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join("build", "wizard"))
