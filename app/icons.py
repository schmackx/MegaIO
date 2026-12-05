"""Symbole: mitgelieferte Piktogramme (selbst gezeichnete SVG-Linien) und eigene Bilder.

Ein Symbol steht im Control als Text:
    ""              kein Symbol
    "pic:lampe"     mitgeliefertes Piktogramm
    "img:<id>.png"  eigenes Bild aus dem Ordner "icons" neben der config.json
    alles andere    Emoji bzw. kurzer Text (so wie in älteren Configs)
"""
import base64
import hashlib
import os
import re

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .config import config_dir

# Name -> (Anzeigename, SVG-Inhalt im 24x24-Raster)
PICTOGRAMS = {
    "lampe": ("Lampe", '<path d="M9 17h6M10 20h4M8 14c-1.3-1.1-2-2.7-2-4.5a6 6 0 0 1 12 0c0 1.8-.7 3.4-2 4.5-.6.5-1 1.2-1 2v1H9v-1c0-.8-.4-1.5-1-2z"/>'),
    "led": ("LED", '<path d="M8 15V9a4 4 0 0 1 8 0v6M6 15h12M10 15v6M14 15v6M4 5L2.5 3.5M20 5l1.5-1.5M12 2V1"/>'),
    "luefter": ("Lüfter", '<circle cx="12" cy="12" r="2"/><path d="M12 10c-1-4 0-7 3-7 3 1 2 5-1.5 8M14 12c4-1 7 0 7 3-1 3-5 2-8-1.5M12 14c1 4 0 7-3 7-3-1-2-5 1.5-8M10 12c-4 1-7 0-7-3 1-3 5-2 8 1.5"/>'),
    "motor": ("Motor", '<circle cx="12" cy="12" r="8"/><path d="M8.5 15.5v-7l3.5 4 3.5-4v7M20 12h3M1 12h3"/>'),
    "pumpe": ("Pumpe", '<circle cx="12" cy="13" r="7"/><path d="M8 7.5L19 11M8 18.5L19 15M12 6V2h8"/>'),
    "ventil": ("Ventil", '<path d="M3 10v10l9-5zM21 10v10l-9-5zM12 15V6M8 6h8"/>'),
    "heizung": ("Heizung", '<path d="M7 3c-3 3 3 5 0 9M12 3c-3 3 3 5 0 9M17 3c-3 3 3 5 0 9M4 17h16M4 21h16"/>'),
    "steckdose": ("Steckdose", '<circle cx="12" cy="12" r="9"/><circle cx="8.5" cy="12" r="1"/><circle cx="15.5" cy="12" r="1"/><path d="M12 3v3M12 18v3"/>'),
    "relais": ("Relais", '<path d="M3 6h5v12H3zM8 12h4M12 18h3M18 18h3M15 18l5-9"/>'),
    "strom": ("Strom", '<path d="M13 2L5 14h6l-1 8 9-13h-6z"/>'),
    "ein_aus": ("Ein/Aus", '<path d="M12 3v9M7 6a8 8 0 1 0 10 0"/>'),
    "schalter": ("Schalter", '<rect x="2" y="7" width="20" height="10" rx="5"/><circle cx="16" cy="12" r="3"/>'),
    "taster": ("Taster", '<path d="M4 20h16M7 20v-5h10v5M12 3v9M8 8l4 4 4-4"/>'),
    "hupe": ("Hupe", '<path d="M3 10v4h4l9 5V5L7 10zM19 9c1.3 1.7 1.3 4.3 0 6"/>'),
    "glocke": ("Glocke", '<path d="M6 17v-6a6 6 0 0 1 12 0v6l2 1H4zM10 21h4"/>'),
    "tuer": ("Tür", '<path d="M5 21V3h14v18M3 21h18"/><circle cx="15" cy="12" r="1"/>'),
    "schloss": ("Schloss", '<rect x="5" y="11" width="14" height="10" rx="1"/><path d="M8 11V7a4 4 0 0 1 8 0v4M12 15v2"/>'),
    "tor": ("Garagentor", '<path d="M3 21V9l9-6 9 6v12M7 21v-9h10v9M7 15h10M7 18h10"/>'),
    "rollladen": ("Rollladen", '<path d="M4 3h16v18H4zM4 7h16M4 11h16M4 15h16M12 15v3"/>'),
    "alarm": ("Warnung", '<path d="M12 3L2 21h20zM12 10v5M12 18v.5"/>'),
    "stopp": ("Not-Halt", '<path d="M8 2h8l6 6v8l-6 6H8l-6-6V8zM9 9h6v6H9z"/>'),
    "start": ("Start", '<path d="M7 4l13 8-13 8z"/>'),
    "endschalter": ("Endschalter", '<path d="M3 15h11v6H3zM5 15l13-7"/><circle cx="19" cy="7" r="2.5"/>'),
    "sensor": ("Sensor", '<circle cx="6" cy="12" r="2"/><path d="M11 8c2 2 2 6 0 8M15 5c4 4 4 10 0 14"/>'),
    "thermometer": ("Temperatur", '<path d="M10 14V5a2 2 0 0 1 4 0v9a4 4 0 1 1-4 0zM12 10v7M17 6h3M17 10h2"/>'),
    "wasser": ("Wasser", '<path d="M12 3c4 5 6 8 6 11a6 6 0 0 1-12 0c0-3 2-6 6-11z"/>'),
    "sonne": ("Helligkeit", '<circle cx="12" cy="12" r="4"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/>'),
    "mond": ("Nacht", '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a7 7 0 0 0 10.5 10.5z"/>'),
    "messgeraet": ("Messwert", '<path d="M3 18a9 9 0 0 1 18 0zM12 18l5-6M12 9v2M6 13l1.5 1"/>'),
    "poti": ("Drehregler", '<circle cx="12" cy="12" r="7"/><path d="M12 12l4-4M4 20l2-2M20 20l-2-2"/>'),
    "uhr": ("Uhr", '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l4 2"/>'),
    "kamera": ("Kamera", '<path d="M3 7h5l2-3h4l2 3h5v13H3z"/><circle cx="12" cy="13" r="4"/>'),
    "display": ("Display", '<rect x="2" y="5" width="20" height="14" rx="1"/><path d="M6 10h12M6 14h7"/>'),
    "werkzeug": ("Werkzeug", '<path d="M14.5 6a4 4 0 0 0 5 5L10 20.500a2.5 2.5 0 0 1-3.500-3.500L16 7.500"/><path d="M19.500 11a4 4 0 0 0 1-5l-3 2.5-2-2L18 3.500a4 4 0 0 0-3.500 2.5"/>'),
}

# Symbole der Oberfläche (nicht in der Auswahl)
_UI = {
    "stift": '<path d="M4 20l1-4L16 5l3 3L8 19zM14 7l3 3"/>',
    "haken": '<path d="M4 12l5 5L20 6"/>',
    "logik": '<rect x="7" y="5" width="10" height="14"/><path d="M3 9h4M3 15h4M17 12h4M10 10l4 4M14 10l-4 4"/>',
    "zahnrad": '<circle cx="12" cy="12" r="3"/><path d="M10 2h4l.5 3 2 1.2 2.8-1.1 2 3.4-2.3 1.9v2.4l2.3 1.9-2 3.4-2.8-1.1-2 1.2-.5 3h-4l-.5-3-2-1.2-2.8 1.1-2-3.4 2.3-1.9v-2.4L2.700 8.500l2-3.4 2.8 1.100 2-1.2z"/>',
    "neu_laden": '<path d="M20 12a8 8 0 1 1-2.5-5.800M20 3v5h-5"/>',
    "mehr": '<path d="M5 12h.5M12 12h.5M19 12h.5"/>',
    "protokoll": '<path d="M5 3h14v18H5zM8 8h8M8 12h8M8 16h5"/>',
    "chip": '<path d="M7 7h10v10H7zM10 7V3M14 7V3M10 21v-4M14 21v-4M7 10H3M7 14H3M21 10h-4M21 14h-4"/>',
    "benutzer": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.5 3.500-7 8-7s8 2.5 8 7"/>',
    "admin": '<rect x="5" y="11" width="14" height="10" rx="1"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/>',
    "rein": '<path d="M13 4h7v16h-7M3 12h12M11 8l4 4-4 4"/>',
    "raus": '<path d="M11 4H4v16h7M9 12h12M17 8l4 4-4 4"/>',
}

_IMG = re.compile(r"^[0-9a-f]{16}\.png$")
_MAX_SIDE = 256
_cache: dict = {}


def pixmap(name: str, color: str, size: int, scale: float = 2.0) -> QPixmap:
    """Piktogramm in beliebiger Farbe. scale sorgt für scharfe Darstellung auf HiDPI."""
    key = (name, color, size, scale)
    if key not in _cache:
        body = PICTOGRAMS[name][1] if name in PICTOGRAMS else _UI.get(name, "")
        c = QColor(color)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c.name()}" '
               f'stroke-opacity="{c.alphaF():.2f}" stroke-width="1.8" stroke-linecap="round" '
               f'stroke-linejoin="round">{body}</svg>')
        pm = QPixmap(int(size * scale), int(size * scale))
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, pm.width(), pm.height()))
        p.end()
        pm.setDevicePixelRatio(scale)
        _cache[key] = pm
    return _cache[key]


def icon(name: str, color: str, size: int = 18) -> QIcon:
    return QIcon(pixmap(name, color, size))


# ------------------------------------------------------------- eigene Bilder
def images_dir() -> str:
    d = os.path.join(config_dir(), "icons")
    os.makedirs(d, exist_ok=True)
    return d


def _store(img: QImage) -> str:
    """Bild verkleinert als PNG ablegen, Name = Prüfsumme des Inhalts."""
    if max(img.width(), img.height()) > _MAX_SIDE:
        img = img.scaled(_MAX_SIDE, _MAX_SIDE, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    raw = bytes(data.data())
    name = hashlib.sha256(raw).hexdigest()[:16] + ".png"
    with open(os.path.join(images_dir(), name), "wb") as f:
        f.write(raw)
    return "img:" + name


def import_image(path: str) -> str | None:
    """Bilddatei (PNG, JPG, BMP, GIF, SVG, ICO) übernehmen. None, wenn sie nicht lesbar ist."""
    if path.lower().endswith(".svg"):
        renderer = QSvgRenderer(path)
        if not renderer.isValid():
            return None
        size = renderer.defaultSize().scaled(_MAX_SIDE, _MAX_SIDE, Qt.AspectRatioMode.KeepAspectRatio)
        img = QImage(size, QImage.Format.Format_ARGB32_Premultiplied)
        if img.isNull():
            return None
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        renderer.render(p)
        p.end()
    else:
        img = QImage(path)
    return None if img.isNull() else _store(img)


def _image_path(symbol: str) -> str | None:
    name = symbol[4:]
    return os.path.join(images_dir(), name) if _IMG.match(name) else None


def export_images(symbols) -> dict:
    """Eigene Bilder als Base64, damit ein exportiertes Profil auf anderen PCs vollständig ist."""
    res = {}
    for s in symbols:
        path = _image_path(s) if s.startswith("img:") else None
        if path and os.path.isfile(path):
            with open(path, "rb") as f:
                res[s] = base64.b64encode(f.read()).decode()
    return res


def import_images(data: dict) -> dict:
    """Gegenstück zu export_images. Liefert {alter Symbolname: neuer Symbolname}."""
    mapping = {}
    for old, text in data.items():
        try:
            img = QImage.fromData(base64.b64decode(text))
        except (ValueError, TypeError):
            continue
        if not img.isNull():
            mapping[old] = _store(img)  # Dateiname wird neu berechnet, nie aus der Datei übernommen
    return mapping


# ------------------------------------------------------------------ zeichnen
def paint_symbol(p: QPainter, r: QRectF, symbol: str, color: str) -> None:
    """Symbol mittig in das Rechteck zeichnen."""
    if symbol.startswith("pic:"):
        name = symbol[4:]
        if name in PICTOGRAMS:
            side = min(r.width(), r.height())
            pm = pixmap(name, color, int(side), 3.0)
            p.drawPixmap(QRectF(r.center().x() - side / 2, r.center().y() - side / 2, side, side),
                         pm, QRectF(pm.rect()))
        return
    if symbol.startswith("img:"):
        path = _image_path(symbol)
        if path is None:
            return
        if path not in _cache:
            _cache[path] = QPixmap(path)
        pm = _cache[path]
        if pm.isNull():
            return
        s = pm.size().scaled(r.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio)
        p.save()
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(QRectF(r.center().x() - s.width() / 2, r.center().y() - s.height() / 2,
                            s.width(), s.height()), pm, QRectF(pm.rect()))
        p.restore()
        return
    if symbol:
        p.save()
        f = QFont(p.font())
        f.setPixelSize(int(r.height() * 0.72))
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, symbol)
        p.restore()
