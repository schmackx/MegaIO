"""Erzeugt aus dem App-Icon (app/theme.py) eine .ico-Datei für EXE und Installer."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication

from app.theme import make_icon

SIZES = (16, 24, 32, 48, 64, 128, 256)


def main(target: str):
    app = QGuiApplication(sys.argv)
    source = make_icon().pixmap(128, 128).toImage()
    images = []
    for size in SIZES:
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        source.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.SmoothTransformation).save(buf, "PNG")
        images.append(bytes(data.data()))
    # ICO-Format: Kopf, ein Verzeichniseintrag je Größe, danach die PNG-Daten
    offset = 6 + 16 * len(SIZES)
    head = struct.pack("<HHH", 0, 1, len(SIZES))
    for size, png in zip(SIZES, images):
        head += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "wb") as f:
        f.write(head + b"".join(images))


if __name__ == "__main__":
    main(sys.argv[1])
