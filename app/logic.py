"""Logik und Timer: Bausteine wie in einem Funktionsplan (FUP).

Die App prüft und sortiert die Bausteine und übersetzt sie in Datensätze zu 16 Byte.
Ausgeführt werden sie auf dem Arduino (siehe MegaIO.ino), auch ohne PC.

Ein Baustein im Profil ist ein Wörterbuch:
    {"id": "…", "t": "ton", "x": 20, "y": 20, "ref": "<Element-ID>", "p": {…}, "in": [[id, negiert] | None, …]}
"""
from __future__ import annotations

import binascii
import struct
from dataclasses import dataclass, field

from . import boards
from .config import I2C_KINDS, Profile, new_id

MIN_FIRMWARE = 4
MAX_INPUTS = 4
NO_INPUT = 255
DAY_NAMES = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
_RECORD = struct.Struct("<BBBB4BII")


@dataclass(frozen=True)
class BlockType:
    code: int               # muss zum enum in MegaIO.ino passen
    title: str
    group: str
    inputs: tuple           # Beschriftung der Eingänge
    output: bool
    help: str
    ref: tuple = ()         # Element-Arten, auf die sich der Baustein bezieht
    params: dict = field(default_factory=dict)
    grows: bool = False     # UND/ODER: bis zu 4 Eingänge


_OUTPUTS = ("toggle", "momentary", "pulse", "pwm")

TYPES: dict[str, BlockType] = {
    "di": BlockType(1, "Eingang", "Signale", (), True,
                    "Liefert AN, solange der digitale Eingang aktiv ist (Taster, Endschalter …). "
                    "„Invertiert“ und „Pull-up“ kommen aus den Einstellungen des Elements.", ("input",)),
    "ai": BlockType(2, "Analogwert", "Signale", (), True,
                    "Vergleicht einen analogen Eingang mit einem Grenzwert. Die Hysterese verhindert, dass der "
                    "Ausgang bei Werten nahe der Grenze flattert.", ("analog",),
                    {"op": ">", "value": 50.0, "hyst": 2.0}),
    "qs": BlockType(3, "Ausgangszustand", "Signale", (), True,
                    "Liefert AN, wenn ein Ausgang gerade eingeschaltet ist. So kann eine Kachel in der App "
                    "(z. B. ein Schalter „Automatik“) die Logik freigeben.", _OUTPUTS),
    "clock": BlockType(4, "Zeitschaltuhr", "Signale", (), True,
                       "Liefert AN zwischen Ein- und Ausschaltzeit an den gewählten Tagen (auch über Mitternacht). "
                       "Braucht eine Uhr DS3231 am I²C-Bus. Sommer-/Winterzeit stellt die App beim Verbinden nach.",
                       params={"on": "06:00", "off": "22:00", "days": 127}),
    "and": BlockType(5, "& UND", "Verknüpfen", ("", ""), True,
                     "AN, wenn alle angeschlossenen Eingänge AN sind.", grows=True),
    "or": BlockType(6, "≥1 ODER", "Verknüpfen", ("", ""), True,
                    "AN, wenn mindestens ein Eingang AN ist.", grows=True),
    "xor": BlockType(7, "=1 XOR", "Verknüpfen", ("", ""), True,
                     "AN, wenn genau einer der beiden Eingänge AN ist."),
    "sr": BlockType(8, "SR-Speicher", "Verknüpfen", ("S", "R"), True,
                    "S setzt den Ausgang, R setzt ihn zurück. Sind beide AN, gewinnt S."),
    "rs": BlockType(9, "RS-Speicher", "Verknüpfen", ("S", "R"), True,
                    "S setzt den Ausgang, R setzt ihn zurück. Sind beide AN, gewinnt R (sicherer für „Aus“)."),
    "rtrig": BlockType(10, "Flanke ↑", "Verknüpfen", ("IN",), True,
                       "Ganz kurzer Impuls in dem Moment, in dem der Eingang von AUS auf AN wechselt."),
    "ftrig": BlockType(11, "Flanke ↓", "Verknüpfen", ("IN",), True,
                       "Ganz kurzer Impuls in dem Moment, in dem der Eingang von AN auf AUS wechselt."),
    "toggle": BlockType(12, "Stromstoß", "Verknüpfen", ("T", "R"), True,
                        "Jeder neue Impuls an T schaltet um (wie ein Stromstoßschalter). R schaltet aus."),
    "ctu": BlockType(13, "Zähler", "Verknüpfen", ("Z", "R"), True,
                     "Zählt die Impulse an Z. AN, sobald die eingestellte Anzahl erreicht ist. R setzt auf 0.",
                     params={"n": 5}),
    "ton": BlockType(14, "Einschaltverzög.", "Zeit", ("IN",), True,
                     "TON: Der Ausgang geht erst an, wenn der Eingang die eingestellte Zeit ununterbrochen AN war. "
                     "Aus geht er sofort.", params={"t": 3.0}),
    "tof": BlockType(15, "Nachlauf", "Zeit", ("IN",), True,
                     "TOF, Ausschaltverzögerung: Geht sofort an und bleibt nach dem Ausschalten des Eingangs noch "
                     "die eingestellte Zeit an (Treppenlicht, Lüfternachlauf).", params={"t": 30.0}),
    "tp": BlockType(16, "Impuls / Countdown", "Zeit", ("IN",), True,
                    "TP: Ein Start am Eingang schaltet genau die eingestellte Zeit ein, egal wie lange der Eingang "
                    "AN bleibt. Währenddessen wird nicht neu gestartet.", params={"t": 10.0}),
    "blink": BlockType(17, "Blinker / Takt", "Zeit", ("EN",), True,
                       "Solange der Eingang AN ist, wechselt der Ausgang zwischen AN und AUS.",
                       params={"on": 0.5, "off": 0.5}),
    "out": BlockType(18, "Ausgang =", "Ausgänge", ("",), False,
                     "Der Ausgang folgt immer der Logik. Die Kachel in der App zeigt ihn dann nur noch an.",
                     _OUTPUTS, {"keep": True, "level": 100}),
    "set": BlockType(19, "Setzen S", "Ausgänge", ("",), False,
                     "Schaltet den Ausgang ein, solange der Eingang AN ist. Er bleibt danach an. Die Kachel in der "
                     "App funktioniert weiterhin.", ("toggle", "momentary", "pulse"), {"keep": True}),
    "reset": BlockType(20, "Rücksetzen R", "Ausgänge", ("",), False,
                       "Schaltet den Ausgang aus, solange der Eingang AN ist. Die Kachel in der App funktioniert "
                       "weiterhin.", ("toggle", "momentary", "pulse"), {"keep": True}),
}
PWM_CODE = 21  # "out" auf einem Dimmer
SINKS = ("out", "set", "reset")

TEMPLATES = (
    ("Treppenlicht", ("di", "tof", "out")),
    ("Einschaltverzögerung", ("di", "ton", "out")),
    ("Countdown", ("di", "tp", "out")),
    ("Blinklicht", ("di", "blink", "out")),
    ("Taster schaltet um", ("di", "toggle", "out")),
    ("Zeitschaltuhr", ("clock", "out")),
)


class LogicError(Exception):
    def __init__(self, message: str, block: str = ""):
        super().__init__(message)
        self.block = block


@dataclass
class Program:
    records: list = field(default_factory=list)  # je 16 Byte
    order: list = field(default_factory=list)    # Baustein-IDs in Ausführungsreihenfolge
    roles: dict = field(default_factory=dict)    # Element-ID -> "input" | "assign" | "setreset"
    uses_clock: bool = False

    @property
    def crc(self) -> int:
        return binascii.crc_hqx(b"".join(self.records), 0xFFFF)

    def __len__(self):
        return len(self.records)


def max_blocks(board: str) -> int:
    return 64 if board == "mega" else 20


def new_block(kind: str, x: int, y: int, ref: str = "") -> dict:
    bt = TYPES[kind]
    return {"id": new_id(), "t": kind, "x": x, "y": y, "ref": ref, "p": dict(bt.params),
            "in": [None] * len(bt.inputs)}


def input_count(b: dict) -> int:
    """Sichtbare Eingänge. UND/ODER bieten immer einen freien an (höchstens 4)."""
    bt = TYPES[b["t"]]
    if not bt.grows:
        return len(bt.inputs)
    used = [i for i, link in enumerate(b["in"]) if link]
    return min(MAX_INPUTS, max(2, used[-1] + 2 if used else 2))


def connect(b: dict, index: int, source: str | None, negated: bool = False) -> None:
    while len(b["in"]) <= index:
        b["in"].append(None)
    b["in"][index] = [source, negated] if source else None


def remove_block(blocks: list, bid: str) -> None:
    blocks[:] = [b for b in blocks if b["id"] != bid]
    for b in blocks:
        b["in"] = [None if link and link[0] == bid else link for link in b["in"]]


def clean(blocks) -> list:
    """Aus der Konfigurationsdatei geladene Bausteine prüfen, Unbekanntes weglassen."""
    result = []
    for b in blocks if isinstance(blocks, list) else []:
        if not isinstance(b, dict) or b.get("t") not in TYPES or "id" not in b:
            continue
        bt = TYPES[b["t"]]
        links = [list(link) if isinstance(link, (list, tuple)) and len(link) == 2 else None
                 for link in list(b.get("in", []))[:MAX_INPUTS]]
        links += [None] * (len(bt.inputs) - len(links))
        result.append({"id": str(b["id"]), "t": b["t"], "x": int(b.get("x", 0)), "y": int(b.get("y", 0)),
                       "ref": str(b.get("ref", "")), "p": {**bt.params, **dict(b.get("p", {}))}, "in": links})
    return result


def minutes(text: str) -> int:
    hours, _, mins = str(text).partition(":")
    value = int(hours) * 60 + int(mins or 0)
    if not 0 <= value < 24 * 60:
        raise ValueError(text)
    return value


def _ms(seconds, least: float = 0.01) -> int:
    return int(round(min(max(float(seconds), least), 4_000_000.0) * 1000))


def _raw(value: float, c) -> int:
    span = c.scale_max - c.scale_min
    if not span:
        return 0
    return min(1023, max(0, round((value - c.scale_min) / span * 1023)))


def _ordered(blocks: list) -> list:
    """Quellen vor Verbrauchern. Bei einer Rückkopplung zählt der Wert aus dem letzten Durchlauf."""
    by_id = {b["id"]: b for b in blocks}
    seen, result = set(), []

    def visit(b):
        if b["id"] in seen:
            return
        seen.add(b["id"])
        for link in b["in"]:
            if link and link[0] in by_id:
                visit(by_id[link[0]])
        result.append(b)

    for b in sorted(blocks, key=lambda b: (b["y"], b["x"])):
        visit(b)
    return result


def compile_logic(profile: Profile, blocks: list | None = None) -> Program:
    """Bausteine prüfen und übersetzen. Wirft LogicError mit verständlicher Meldung."""
    blocks = profile.logic if blocks is None else blocks
    board = boards.get(profile.board)
    if len(blocks) > max_blocks(board.key):
        raise LogicError(f"Zu viele Bausteine: {len(blocks)}, der {board.name} schafft {max_blocks(board.key)}.")
    controls = {c.id: c for c in profile.controls}
    ordered = _ordered(blocks)
    index = {b["id"]: i for i, b in enumerate(ordered)}
    prog = Program(order=[b["id"] for b in ordered])
    sinks: dict[str, set] = {}

    for b in ordered:
        kind, bt, p = b["t"], TYPES[b["t"]], b["p"]
        name = bt.title
        c = None
        if bt.ref:
            c = controls.get(b["ref"])
            if c is None:
                raise LogicError(f"„{name}“: Wähle ein Element aus.", b["id"])
            if c.kind not in bt.ref:
                raise LogicError(f"„{name}“: „{c.name}“ passt nicht zu diesem Baustein.", b["id"])
            if c.pin not in board.allowed_pins(c.kind):
                raise LogicError(f"„{name}“: „{c.name}“ hat keinen passenden Pin.", b["id"])

        links = [NO_INPUT] * MAX_INPUTS
        negate = 0
        for i, link in enumerate(b["in"][:MAX_INPUTS]):
            if link and link[0] in index:
                links[i] = index[link[0]]
                negate |= (1 if link[1] else 0) << i
        if bt.inputs and all(link == NO_INPUT for link in links):
            raise LogicError(f"„{name}“ hat keinen angeschlossenen Eingang.", b["id"])
        if kind in ("ton", "tof", "tp", "blink", "rtrig", "ftrig", "out", "set", "reset") and links[0] == NO_INPUT:
            raise LogicError(f"„{name}“: Der Eingang ist nicht angeschlossen.", b["id"])

        code, flags, pin, a, v = bt.code, 0, 0, 0, 0
        try:
            if kind == "di":
                pin = c.pin
                flags = int(c.pullup) | (int(c.inverted) << 1)
                prog.roles[c.id] = "input"
            elif kind == "ai":
                pin = c.pin
                # bei einer fallenden Skala ist „größer“ im Rohwert „kleiner“
                flags = int((p["op"] == "<") != (c.scale_max < c.scale_min))
                a = _raw(float(p["value"]), c)
                span = abs(c.scale_max - c.scale_min) or 1
                v = min(1023, max(0, round(abs(float(p["hyst"])) / span * 1023)))
                prog.roles[c.id] = "input"
            elif kind == "qs":
                pin = c.pin
                flags = int(c.inverted) << 1
            elif kind == "clock":
                flags = int(p["days"]) & 127
                a, v = minutes(p["on"]), minutes(p["off"])
                if a == v:
                    raise LogicError("„Zeitschaltuhr“: Ein- und Ausschaltzeit sind gleich.", b["id"])
                if not flags:
                    raise LogicError("„Zeitschaltuhr“: Es ist kein Wochentag gewählt.", b["id"])
                prog.uses_clock = True
            elif kind == "ctu":
                a = min(65535, max(1, int(p["n"])))
            elif kind in ("ton", "tof", "tp"):
                a = _ms(p["t"])
            elif kind == "blink":
                a, v = _ms(p["on"], 0.05), _ms(p["off"], 0.05)
            elif kind in SINKS:
                pin = c.pin
                fs = {"off": 0, "on": 1, "keep": 2}.get(c.failsafe, 0)
                flags = (int(c.inverted) << 1) | (int(bool(p.get("keep", True))) << 2) | (fs << 3)
                used = sinks.setdefault(c.id, set())
                if kind in used or (used and (kind == "out" or "out" in used)):
                    raise LogicError(f"„{c.name}“ wird von mehreren Ausgangsbausteinen geschrieben. Erlaubt ist "
                                     "ein „Ausgang =“ oder je ein „Setzen“ und „Rücksetzen“.", b["id"])
                used.add(kind)
                prog.roles[c.id] = "assign" if kind == "out" else "setreset"
                if kind == "out" and c.kind == "pwm":
                    code = PWM_CODE
                    level = min(255, max(0, round(float(p.get("level", 100)) * 255 / 100)))
                    a, v = (255 - level, 255) if c.inverted else (level, 0)
        except (KeyError, TypeError, ValueError):
            raise LogicError(f"„{name}“: Ein Wert ist ungültig.", b["id"]) from None
        prog.records.append(_RECORD.pack(code, flags, pin, negate, *links, a, v))

    if prog.uses_clock:
        for c in profile.controls:
            if c.kind not in I2C_KINDS and c.pin in (board.sda, board.scl):
                raise LogicError(f"Die Uhr braucht die I²C-Pins, aber „{c.name}“ belegt {board.pin_label(c.pin)}.")
    return prog


def uses_clock(profile: Profile) -> bool:
    return any(b["t"] == "clock" for b in profile.logic)


def summary(b: dict, profile: Profile) -> str:
    """Kurztext unter dem Bausteintitel."""
    kind, p = b["t"], b["p"]
    bt = TYPES[kind]
    c = next((c for c in profile.controls if c.id == b["ref"]), None)
    if bt.ref and c is None:
        return "Element wählen"
    if kind == "ai":
        return f"{c.name} {p['op']} {float(p['value']):g} {c.unit}".strip()
    if kind == "clock":
        days = int(p["days"]) & 127
        names = "täglich" if days == 127 else " ".join(n for i, n in enumerate(DAY_NAMES) if days >> i & 1)
        return f"{p['on']}–{p['off']} {names}"
    if kind == "ctu":
        return f"bis {p['n']}"
    if kind in ("ton", "tof", "tp"):
        return duration(p["t"])
    if kind == "blink":
        return f"{duration(p['on'])} an, {duration(p['off'])} aus"
    if c is not None:
        return c.name + (f" ({int(p.get('level', 100))} %)" if kind == "out" and c.kind == "pwm" else "")
    return ""


def duration(seconds) -> str:
    s = float(seconds)
    if s >= 3600:
        return f"{s / 3600:g} h"
    if s >= 120:
        return f"{s / 60:g} min"
    return f"{s:g} s"
