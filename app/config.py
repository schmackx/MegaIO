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
}
OUTPUT_KINDS = {"toggle", "momentary", "pulse", "pwm"}
INPUT_KINDS = {"input", "analog"}

PWM_PINS = list(range(2, 14)) + [44, 45, 46]
DIGITAL_PINS = list(range(2, 54))
ANALOG_PINS = list(range(54, 70))

SWATCHES = ["#5b8cff", "#22c55e", "#f59e0b", "#ef4444", "#a855f7", "#06b6d4", "#ec4899", "#94a3b8"]


def pin_label(p: int) -> str:
    return f"A{p - 54}" if p >= 54 else f"D{p}"


def allowed_pins(kind: str) -> list[int]:
    if kind == "pwm":
        return PWM_PINS
    if kind == "analog":
        return ANALOG_PINS
    return DIGITAL_PINS + ANALOG_PINS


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
    color: str = "#5b8cff"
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

    @staticmethod
    def from_dict(d: dict) -> "Control":
        known = {f.name for f in fields(Control)}
        return Control(**{k: v for k, v in d.items() if k in known})


@dataclass
class Profile:
    name: str
    columns: int = 4
    controls: list[Control] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"name": self.name, "columns": self.columns,
                "controls": [asdict(c) for c in self.controls]}

    @staticmethod
    def from_dict(d: dict) -> "Profile":
        return Profile(name=d.get("name", "Profil"), columns=int(d.get("columns", 4)),
                       controls=[Control.from_dict(c) for c in d.get("controls", [])])


def demo_profile() -> Profile:
    return Profile("Standard", 4, [
        Control(new_id(), "Licht", "toggle", 22, 0, 0, color="#f59e0b", icon="💡"),
        Control(new_id(), "Hupe", "momentary", 23, 0, 1, color="#ef4444", icon="📣"),
        Control(new_id(), "Tür öffnen", "pulse", 24, 0, 2, color="#22c55e", icon="🚪", pulse_ms=800),
        Control(new_id(), "Lüfter", "toggle", 25, 0, 3, color="#06b6d4", icon="🌀", on_text="LÄUFT", off_text="STOP"),
        Control(new_id(), "LED-Streifen", "pwm", 9, 1, 0, w=2, color="#a855f7", icon="✨"),
        Control(new_id(), "Endschalter", "input", 30, 1, 2, color="#22c55e", inverted=True,
                on_text="BETÄTIGT", off_text="FREI"),
        Control(new_id(), "Poti", "analog", 54, 1, 3, color="#5b8cff"),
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
            for k in ("port", "autoconnect", "timeout_ms", "tile_height", "active", "geometry",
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
            "theme": self.theme, "admin_salt": self.admin_salt, "admin_hash": self.admin_hash,
            "profiles": [p.to_dict() for p in self.profiles],
        }
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)
