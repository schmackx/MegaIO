from __future__ import annotations

import json
import os
import uuid
from dataclasses import asdict, dataclass, field, fields

from PySide6.QtCore import QStandardPaths

KINDS = {
    "toggle": "Schalter",
    "momentary": "Taster",
    "pulse": "Impuls",
    "pwm": "Dimmer (PWM)",
    "input": "Eingang digital",
    "analog": "Eingang analog",
    "vswitch": "Software-Schalter",
    "vbutton": "Software-Taster",
    "lcd": "LCD-Display (HD44780)",
    "oled": "OLED-Display 128×64",
    "rfid": "RFID-Leser (PN532)",
    "module": "Zusatzmodul (Treiberpaket)",
}
OUTPUT_KINDS = {"toggle", "momentary", "pulse", "pwm"}
INPUT_KINDS = {"input", "analog"}
I2C_KINDS = {"lcd", "oled", "rfid", "module"}  # hängen am I²C-Bus, haben eine Adresse statt eines Pins
SOFT_KINDS = {"vswitch", "vbutton"}  # Software-Eingänge: nur in der App, ein Bit auf dem Arduino
NO_PIN_KINDS = I2C_KINDS | SOFT_KINDS  # pin = -1
SOFT_SLOTS = 16  # so viele Software-Eingänge kennt die Firmware

SWATCHES = ["#2f6f9f", "#3d8b5f", "#c08429", "#b4483f", "#7a5c99", "#2c8c8c", "#a85a7c", "#6b747c"]


def new_id() -> str:
    return uuid.uuid4().hex[:8]


@dataclass
class Control:
    id: str
    name: str
    kind: str = "toggle"
    pin: int = 22
    row: int = 0
    col: int = 0
    w: int = 1
    h: int = 1
    color: str = "#2f6f9f"
    icon: str = ""
    on_text: str = ""
    off_text: str = ""
    inverted: bool = False
    pulse_ms: int = 500
    failsafe: str = "off"  # off | on | keep
    restore: bool = True
    group: str = ""
    hotkey: str = ""
    pullup: bool = True
    scale_min: float = 0.0
    scale_max: float = 100.0
    unit: str = "%"
    state: int = 0
    address: int = 0  # I²C-Adresse
    lcd_size: str = "20x4"
    lines: list = field(default_factory=list)  # Displaytext, mit Platzhaltern wie {zeit}
    cards: dict = field(default_factory=dict)  # RFID: UID -> Name
    scroll: list = field(default_factory=list)  # Display: je Zeile True = Lauftext
    scroll_ms: int = 400  # Lauftext: Zeit je Schritt
    keep_text: bool = True  # Display: ohne App den Text stehen lassen
    slot: int = -1  # Software-Eingang: Nummer des Bits auf dem Arduino
    driver: str = ""  # Zusatzmodul: id des Treiberpakets
    channel: int = 0  # Zusatzmodul: welcher Messwert des Treibers
    factor: float = 1.0  # Zusatzmodul: Rohwert × Faktor (aus dem Paket übernommen)
    decimals: int = 0

    @staticmethod
    def from_dict(d: dict) -> "Control":
        """Aus Datei laden. Falsche Typen werden zur Vorgabe, damit nichts Fremdes in die Befehle gerät."""
        c = Control(str(d.get("id") or new_id()), str(d.get("name") or ""))
        for f in fields(Control):
            if f.name in ("id", "name") or d.get(f.name) is None:
                continue
            default, value = getattr(c, f.name), d[f.name]
            try:
                if isinstance(default, (list, dict)):
                    value = type(default)(value) if isinstance(value, type(default)) else default
                else:
                    value = type(default)(value)
            except (TypeError, ValueError, OverflowError):
                continue
            setattr(c, f.name, value)
        if c.kind not in KINDS:  # z. B. aus einer neueren Version: nie als Ausgang behandeln
            c.kind, c.pullup = "input", False
        c.row, c.col = min(max(c.row, 0), 200), min(max(c.col, 0), 15)
        c.lines = [str(line) for line in c.lines[:8]]
        c.scroll = [bool(s) for s in c.scroll[:8]]
        c.cards = {str(k): str(v) for k, v in c.cards.items()}
        return c


@dataclass
class Profile:
    name: str
    columns: int = 4
    controls: list[Control] = field(default_factory=list)
    board: str = "mega"  # Schlüssel aus boards.BOARDS
    logic: list = field(default_factory=list)  # Bausteine der Logik, siehe logic.py
    networks: list = field(default_factory=list)  # Netzwerke, in die die Bausteine einsortiert sind
    lora: dict = field(default_factory=dict)  # Funkeinstellungen der Heltec-Boards, siehe lora_dialog.py

    def to_dict(self) -> dict:
        return {"name": self.name, "columns": self.columns, "board": self.board,
                "controls": [asdict(c) for c in self.controls], "logic": self.logic, "networks": self.networks,
                "lora": self.lora}

    @staticmethod
    def from_dict(d: dict) -> "Profile":
        from .logic import clean, clean_networks  # logic.py baut auf diesem Modul auf
        blocks = clean(d.get("logic", []))
        return Profile(networks=clean_networks(d.get("networks"), blocks), name=str(d.get("name") or "Profil"),
                       columns=min(max(int(d.get("columns", 4)), 1), 12),
                       logic=blocks,
                       board=str(d.get("board", "mega")),
                       lora=d["lora"] if isinstance(d.get("lora"), dict) else {},
                       controls=[Control.from_dict(c) for c in d.get("controls", [])])


def demo_profile() -> Profile:
    return Profile("Standard", 4, [
        Control(new_id(), "Licht", "toggle", 22, 0, 0, color="#c08429", icon="pic:lampe"),
        Control(new_id(), "Hupe", "momentary", 23, 0, 1, color="#b4483f", icon="pic:hupe"),
        Control(new_id(), "Tür öffnen", "pulse", 24, 0, 2, color="#3d8b5f", icon="pic:tuer", pulse_ms=800),
        Control(new_id(), "Lüfter", "toggle", 25, 0, 3, color="#2c8c8c", icon="pic:luefter",
                on_text="LÄUFT", off_text="STOP"),
        Control(new_id(), "LED-Streifen", "pwm", 9, 1, 0, w=2, color="#7a5c99", icon="pic:led"),
        Control(new_id(), "Endschalter", "input", 30, 1, 2, color="#3d8b5f", icon="pic:endschalter",
                inverted=True, on_text="BETÄTIGT", off_text="FREI"),
        Control(new_id(), "Poti", "analog", 54, 1, 3, color="#2f6f9f", icon="pic:poti"),
    ])


def config_dir() -> str:
    d = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
    os.makedirs(d, exist_ok=True)
    return d


@dataclass
class AppConfig:
    port: str = ""
    autoconnect: bool = True
    timeout_ms: int = 2000
    tile_height: int = 130
    active: str = "Standard"
    geometry: str = ""
    logic_geometry: str = ""  # Größe und Lage des Logik-Fensters
    theme: str = "dark"  # dark | light
    admin_salt: str = ""
    admin_hash: str = ""
    profiles: list[Profile] = field(default_factory=list)
    path: str = ""

    def profile(self) -> Profile:
        for p in self.profiles:
            if p.name == self.active:
                return p
        if not self.profiles:
            self.profiles.append(demo_profile())
        self.active = self.profiles[0].name
        return self.profiles[0]

    def unique_name(self, base: str) -> str:
        names = {p.name for p in self.profiles}
        if base not in names:
            return base
        i = 2
        while f"{base} {i}" in names:
            i += 1
        return f"{base} {i}"

    @staticmethod
    def load(path: str | None = None) -> "AppConfig":
        path = path or os.path.join(config_dir(), "config.json")
        cfg = AppConfig(path=path)
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            for k in ("port", "autoconnect", "timeout_ms", "tile_height", "active", "geometry", "logic_geometry",
                      "theme", "admin_salt", "admin_hash"):
                if k in d:
                    setattr(cfg, k, d[k])
            cfg.profiles = [Profile.from_dict(p) for p in d.get("profiles", [])]
        except FileNotFoundError:
            pass
        except Exception as e:  # kaputte Datei nicht überschreiben
            print("Config konnte nicht gelesen werden:", e)
            cfg.path = path + ".neu"
        cfg.profile()
        return cfg

    def save(self) -> None:
        d = {
            "port": self.port, "autoconnect": self.autoconnect, "timeout_ms": self.timeout_ms,
            "tile_height": self.tile_height, "active": self.active, "geometry": self.geometry,
            "logic_geometry": self.logic_geometry,
            "theme": self.theme, "admin_salt": self.admin_salt, "admin_hash": self.admin_hash,
            "profiles": [p.to_dict() for p in self.profiles],
        }
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)
