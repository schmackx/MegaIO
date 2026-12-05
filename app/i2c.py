"""I²C-Geräte: Displays (HD44780-LCD, OLED 128x64) und RFID-Leser PN532.

Die App setzt den Displaytext zusammen, der Arduino schreibt ihn nur auf das Display.
"""
import re
import time

from .config import OUTPUT_KINDS, Control, Profile

# Übliche Adressen je Geräteart (die erste ist die Vorgabe)
ADDRESSES = {"lcd": (0x27, 0x3F), "oled": (0x3C, 0x3D), "rfid": (0x24,)}
LCD_SIZES = {"20x4": (20, 4), "16x2": (16, 2)}
MIN_FIRMWARE = 3

_REPLACE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss",
                          "°": "'", "€": "EUR", "–": "-", "„": '"', "“": '"'})
_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


def dims(c: Control) -> tuple[int, int]:
    """(Spalten, Zeilen) eines Displays."""
    return (21, 8) if c.kind == "oled" else LCD_SIZES.get(c.lcd_size, (20, 4))


def device_text(text: str) -> str:
    """Nur Zeichen, die beide Displays darstellen können."""
    return "".join(ch if 32 <= ord(ch) <= 126 else "?" for ch in text.translate(_REPLACE))


def value_text(c: Control, v: int) -> str:
    if c.kind == "analog":
        span = abs(c.scale_max - c.scale_min)
        dec = 2 if span < 10 else 1 if span < 100 else 0
        return f"{c.scale_min + (c.scale_max - c.scale_min) * v / 1023.0:.{dec}f} {c.unit}".strip()
    if c.kind == "pwm":
        return f"{round(v * 100 / 255)} %"
    if v:
        return c.on_text or "AN"
    return c.off_text or "AUS"


def render(c: Control, profile: Profile, values: dict, card: str) -> list[str]:
    """Zeilen eines Displays mit eingesetzten Platzhaltern."""
    def fill(match):
        key = match.group(1).strip()
        low = key.lower()
        if low == "zeit":
            return time.strftime("%H:%M:%S")
        if low == "datum":
            return time.strftime("%d.%m.%Y")
        if low == "karte":
            return card or "-"
        for o in profile.controls:
            if o.name.lower() == low and (o.kind in OUTPUT_KINDS or o.kind in ("input", "analog")):
                return value_text(o, values[o.id]) if o.id in values else "-"
        return match.group(0)  # unbekannt: stehen lassen, damit der Tippfehler auffällt

    cols, rows = dims(c)
    lines = (list(c.lines) + [""] * rows)[:rows]
    return [device_text(_PLACEHOLDER.sub(fill, line))[:cols] for line in lines]


def parse_cards(text: str) -> dict:
    """Zeilen "UID = Name" einlesen."""
    cards = {}
    for line in text.splitlines():
        uid, _, name = line.partition("=")
        uid = re.sub(r"[^0-9A-Fa-f]", "", uid).upper()
        if uid:
            cards[uid] = name.strip()
    return cards
