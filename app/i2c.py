"""I²C-Geräte: Displays (HD44780-LCD, OLED 128x64) und RFID-Leser PN532.

Die App setzt den Displaytext zusammen, der Arduino schreibt ihn nur auf das Display.
"""
import re
import time

from .config import I2C_KINDS, OUTPUT_KINDS, SOFT_KINDS, Control, Profile
from .drivers import PACKAGE_ID

# Übliche Adressen je Geräteart (die erste ist die Vorgabe)
ADDRESSES = {"lcd": (0x27, 0x3F), "oled": (0x3C, 0x3D), "rfid": (0x24,)}
LCD_SIZES = {"20x4": (20, 4), "16x2": (16, 2)}
MIN_FIRMWARE = 3
ONBOARD = 127         # so heißt das eingebaute OLED der Heltec-Boards (eigener Bus, nicht SDA/SCL)
LORA_FIRMWARE = 8     # ab hier gibt es die ESP32-Boards und den Funk
OFFLINE_FIRMWARE = 6  # ab hier kann ein Display ohne App weiterlaufen
SCROLL_FIRMWARE = 7   # ab hier schiebt der Arduino Lauftexte auf LCDs selbst
DRIVER_FIRMWARE = 7   # ab hier gibt es Treiberpakete (nur in selbst gebauter Mega-Firmware)
DVAL_FIRMWARE = 11    # ab hier zeigt ein Heltec Zustände von Ein-/Ausgängen auch ohne App selbst an
DVAL_MAX, DVAL_LEN = 14, 8
DVAL_KINDS = ("toggle", "momentary", "pulse", "input", "vswitch", "vbutton")
MODULE_SLOTS = 4      # so viele Zusatzmodule (Treiber + Adresse) kennt die Firmware
_SCROLL_CHUNK = 18    # Zeichen je SCR-Zeile (der Empfangspuffer ist klein)

# Sonderzeichen in TXT, siehe MegaIO.ino
_TIME = "".join(chr(0x80 + i) for i in range(8))        # hh:mm:ss aus der Uhr am Arduino
_DATE = "".join(chr(0x80 + i) for i in range(8, 18))    # tt.mm.jjjj

_REPLACE = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss",
                          "°": "'", "€": "EUR", "–": "-", "„": '"', "“": '"'})
_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")


def on_bus(c: Control) -> bool:
    """Braucht das Gerät die I²C-Pins SDA/SCL des Boards? Das eingebaute OLED nicht."""
    return c.kind in I2C_KINDS and c.address != ONBOARD


def dims(c: Control) -> tuple[int, int]:
    """(Spalten, Zeilen) eines Displays."""
    return (21, 8) if c.kind == "oled" else LCD_SIZES.get(c.lcd_size, (20, 4))


def device_text(text: str) -> str:
    """Nur Zeichen, die beide Displays darstellen können."""
    return "".join(ch if 32 <= ord(ch) <= 126 else "?" for ch in text.translate(_REPLACE))


def module_slots(profile: Profile) -> list[tuple[str, int]]:
    """Zusatzmodule des Profils als (Treiber, Adresse); die Position ist die Nummer auf dem Arduino."""
    return list(dict.fromkeys((c.driver, c.address) for c in profile.controls
                              if c.kind == "module" and PACKAGE_ID.fullmatch(c.driver)))[:MODULE_SLOTS]


def value_text(c: Control, v: int) -> str:
    if c.kind == "module":
        return f"{v * c.factor:.{c.decimals}f} {c.unit}".strip()
    if c.kind == "analog":
        span = abs(c.scale_max - c.scale_min)
        dec = 2 if span < 10 else 1 if span < 100 else 0
        return f"{c.scale_min + (c.scale_max - c.scale_min) * v / 1023.0:.{dec}f} {c.unit}".strip()
    if c.kind == "pwm":
        return f"{round(v * 100 / 255)} %"
    if v:
        return c.on_text or "AN"
    return c.off_text or "AUS"


def _find(profile: Profile, key: str) -> Control | None:
    return next((o for o in profile.controls
                 if o.name.lower() == key and (o.kind in OUTPUT_KINDS | SOFT_KINDS
                                               or o.kind in ("input", "analog", "module"))), None)


def _value(key: str, profile: Profile, values: dict, card: str) -> str | None:
    """Text eines Platzhalters; None, wenn er unbekannt ist."""
    if key == "zeit":
        return time.strftime("%H:%M:%S")
    if key == "datum":
        return time.strftime("%d.%m.%Y")
    if key == "karte":
        return card or "-"
    o = _find(profile, key)
    if o:
        return value_text(o, values[o.id]) if o.id in values else "-"
    return None


def expand(line: str, profile: Profile, values: dict, card: str) -> str:
    """Platzhalter einsetzen; noch nicht auf die Displaybreite gekürzt."""
    def fill(match):
        text = _value(match.group(1).strip().lower(), profile, values, card)
        return match.group(0) if text is None else text  # unbekannt stehen lassen: Tippfehler fällt auf

    return device_text(_PLACEHOLDER.sub(fill, line))


def _from_app(text: str) -> str:
    """Als Wert der App markieren: Ist die App weg, zeigt der Arduino dafür "-"."""
    return "".join(chr(0x80 | ord(ch)) for ch in device_text(text))


def dval_slots(profile: Profile) -> dict[str, int]:
    """Elemente, deren Zustand der Arduino (Heltec) selbst anzeigt: {Element-ID: Nummer}. Gilt für alle Displays,
    die ohne App weiterlaufen. Was nicht passt (andere Art, zu langer Text, Tabelle voll), zeigt "-"."""
    slots: dict[str, int] = {}
    for c in profile.controls:
        if c.kind not in ("lcd", "oled") or not c.keep_text:
            continue
        for line in c.lines:
            for key in _PLACEHOLDER.findall(line):
                o = _find(profile, key.strip().lower())
                if (o and o.kind in DVAL_KINDS and o.id not in slots and len(slots) < DVAL_MAX
                        and (o.slot >= 0 if o.kind in SOFT_KINDS else o.pin >= 0)
                        and max(len(device_text(value_text(o, v))) for v in (0, 1)) <= DVAL_LEN):
                    slots[o.id] = len(slots)
    return slots


def dval_commands(profile: Profile, slots: dict[str, int]) -> list[str]:
    """Befehle DVT für die Tabelle der Anzeigewerte."""
    by_id = {c.id: c for c in profile.controls}
    result = []
    for cid, n in slots.items():
        o = by_id[cid]
        soft = o.kind in SOFT_KINDS
        on, off = (device_text(value_text(o, v)).replace("|", "/") for v in (1, 0))
        result.append(f"DVT {n} {2 if soft else 1} {o.slot if soft else o.pin} {0 if soft else int(o.inverted)} "
                      f"{on}|{off}")
    return result


def expand_offline(line: str, profile: Profile, values: dict, card: str, rtc: bool,
                   slots: dict | None = None) -> str:
    """Wie expand, aber für Displays, die ohne App weiterlaufen. rtc: Die Uhr am Arduino stimmt.

    slots: siehe dval_slots; diese Zustände zeigt der Arduino selbst (Zeichen 0x92 + Nummer, so oft wie der Text lang ist)."""
    parts = _PLACEHOLDER.split(line)  # abwechselnd fester Text und Name eines Platzhalters
    result = []
    for i, part in enumerate(parts):
        if not i % 2:
            result.append(device_text(part))
            continue
        key = part.strip().lower()
        if rtc and key in ("zeit", "datum"):
            result.append(_TIME if key == "zeit" else _DATE)
            continue
        o = _find(profile, key)
        if slots and o and o.id in slots:
            width = max(len(device_text(value_text(o, v))) for v in (0, 1))
            result.append(chr(0x92 + slots[o.id]) * max(1, width))
            continue
        text = _value(key, profile, values, card)
        result.append(device_text("{" + part + "}") if text is None else _from_app(text))
    return "".join(result)


def uses_time(c: Control) -> bool:
    return any(m.strip().lower() in ("zeit", "datum") for line in c.lines for m in _PLACEHOLDER.findall(line))


def longest(line: str, profile: Profile) -> int:
    """So viele Zeichen kann die Zeile höchstens brauchen, wenn alle Platzhalter eingesetzt sind."""
    def fill(match):
        key = match.group(1).strip().lower()
        if key == "zeit":
            return "00:00:00"
        if key == "datum":
            return "00.00.0000"
        if key == "karte":
            names = [n or uid for o in profile.controls if o.kind == "rfid" for uid, n in o.cards.items()]
            return max(names + ["0" * 8], key=lambda t: len(device_text(t)))  # übliche Karte: 8 Zeichen
        o = _find(profile, key)
        if not o:
            return match.group(0)
        ends = {"pwm": (0, 255), "analog": (0, 1023), "module": (-32768, 32767)}.get(o.kind, (0, 1))
        return max((value_text(o, v) for v in ends), key=lambda t: len(device_text(t)))

    return len(device_text(_PLACEHOLDER.sub(fill, line)))


def scrolled(text: str, cols: int, step_ms: int, now: float) -> str:
    """Ausschnitt eines Lauftextes. Hängt nur von der Zeit ab, am Anfang bleibt er kurz stehen."""
    if len(text) <= cols:
        return text
    loop = text + "   "
    hold = 3
    step = int(now * 1000 / max(200, step_ms)) % (len(loop) + hold)
    start = max(0, step - hold)
    return (loop + loop)[start:start + cols]


def scroll_pool(c: Control) -> int:
    """So viele Zeichen Lauftext kann der Arduino für dieses Display speichern (siehe MegaIO.ino)."""
    return (8 - dims(c)[1]) * 21 - 6 if c.kind == "lcd" else 0


def device_scroll_rows(c: Control, profile: Profile) -> dict[int, int]:
    """Lauftextzeilen, die der Arduino selbst schiebt: {Zeile: größte Länge}.

    Gerechnet wird mit der größtmöglichen Länge, damit der Speicher auch bei anderen Werten reicht.
    """
    cols, rows = dims(c)
    free, result = scroll_pool(c), {}
    for i, line in enumerate(c.lines[:rows]):
        if i < len(c.scroll) and c.scroll[i]:
            n = longest(line, profile)
            if cols < n <= free:
                result[i] = n
                free -= n
    return result


def scroll_commands(address: int, row: int, text: str) -> list[str]:
    """Befehle, die einen Lauftext in Teilstücken übertragen."""
    return [f"SCR {address} {row} {len(text)} {i} {text[i:i + _SCROLL_CHUNK]}"
            for i in range(0, len(text), _SCROLL_CHUNK)]


def render(c: Control, profile: Profile, values: dict, card: str, now: float | None = None,
           offline: bool = False, rtc: bool = False, whole: dict | None = None,
           slots: dict | None = None) -> list[str]:
    """Zeilen eines Displays, wie sie gerade angezeigt werden.

    offline: mit den Sonderzeichen, die der Arduino auch ohne App versteht (nur zum Senden).
    whole: Zeilen {Zeile: größte Länge}, die ungekürzt bleiben, weil der Arduino sie selbst schiebt.
    """
    cols, rows = dims(c)
    now = time.monotonic() if now is None else now
    lines = (list(c.lines) + [""] * rows)[:rows]
    result = []
    for i, line in enumerate(lines):
        text = (expand_offline(line, profile, values, card, rtc, slots) if offline
                else expand(line, profile, values, card))
        if whole and i in whole:
            result.append(text[:whole[i]])
        elif i < len(c.scroll) and c.scroll[i]:
            result.append(scrolled(text, cols, c.scroll_ms, now))
        else:
            result.append(text[:cols])
    return result


def parse_cards(text: str) -> dict:
    """Zeilen "UID = Name" einlesen."""
    cards = {}
    for line in text.splitlines():
        uid, _, name = line.partition("=")
        uid = re.sub(r"[^0-9A-Fa-f]", "", uid).upper()
        if uid:
            cards[uid] = name.strip()
    return cards
