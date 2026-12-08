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

from . import boards, i2c
from .config import I2C_KINDS, SOFT_KINDS, SOFT_SLOTS, Profile, new_id

MIN_FIRMWARE = 4
MAX_INPUTS = 4
NO_INPUT = 255
DAY_NAMES = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
_RECORD = struct.Struct("<BBBB4BII")

GROUPS = ("Eingänge", "Bitverknüpfung", "Flipflops / Flanken", "Zeiten / Zähler", "Zuweisungen", "Funk")
LORA_KINDS = ("lrx", "ltx")  # Funk-Bausteine: nur für Boards mit LoRa (Heltec V3)


@dataclass(frozen=True)
class BlockType:
    code: int               # muss zum enum in MegaIO.ino passen; 0 = nur in der App (Merker)
    title: str              # Bezeichnung wie in der SPS
    label: str              # deutsche Erklärung für die Palette
    group: str
    inputs: tuple           # Beschriftung der Eingänge
    output: bool
    help: str
    ref: tuple = ()         # Element-Arten, auf die sich der Baustein bezieht
    params: dict = field(default_factory=dict)
    grows: bool = False     # AND/OR: bis zu 4 Eingänge
    out_name: str = "Q"


_OUTPUTS = ("toggle", "momentary", "pulse", "pwm")

# Die Schlüssel stehen in gespeicherten Profilen und dürfen sich nicht ändern.
TYPES: dict[str, BlockType] = {
    "di": BlockType(1, "Eingang", "digitaler Eingang", "Eingänge", (), True,
                    "Liefert TRUE, solange der digitale Eingang aktiv ist (Taster, Endschalter …). "
                    "„Invertiert“ und „Pull-up“ kommen aus den Einstellungen des Elements.", ("input",)),
    "vi": BlockType(22, "Software-Eingang", "Schalter / Taster in der App", "Eingänge", (), True,
                    "Liefert TRUE, solange ein Software-Schalter oder Software-Taster in der App eingeschaltet "
                    "bzw. gedrückt ist – wie eine BOOL-Variable, die die Visualisierung schreibt. Er braucht "
                    "keinen Pin. Ist die App weg, gilt beim Schalter dessen Failsafe, der Taster ist FALSE.",
                    ("vswitch", "vbutton")),
    "qs": BlockType(3, "Ausgang lesen", "Zustand eines Ausgangs", "Eingänge", (), True,
                    "Liefert TRUE, wenn ein Ausgang gerade eingeschaltet ist. So kann eine Kachel in der App "
                    "(z. B. ein Schalter „Automatik“) die Logik freigeben.", _OUTPUTS),
    "mget": BlockType(0, "Merker lesen", "aus einem anderen Netzwerk", "Eingänge", (), True,
                      "Liest einen Merker (wie eine BOOL-Variable). So kommen Signale von einem Netzwerk ins "
                      "nächste.", params={"name": "M1"}),
    "ai": BlockType(2, "Vergleicher", "GT / LT mit Analogwert", "Eingänge", (), True,
                    "GT (größer) bzw. LT (kleiner): vergleicht einen analogen Eingang mit einem Grenzwert. Die "
                    "Hysterese verhindert, dass der Ausgang bei Werten nahe der Grenze flattert.", ("analog",),
                    {"op": ">", "value": 50.0, "hyst": 2.0}),
    "clock": BlockType(4, "Zeitschaltuhr", "Uhrzeit und Wochentag", "Eingänge", (), True,
                       "Liefert TRUE zwischen Ein- und Ausschaltzeit an den gewählten Tagen (auch über "
                       "Mitternacht). Braucht eine Uhr DS3231 am I²C-Bus. Sommer-/Winterzeit stellt die App beim "
                       "Verbinden nach.", params={"on": "06:00", "off": "22:00", "days": 127}),
    "and": BlockType(5, "AND", "UND", "Bitverknüpfung", ("", ""), True,
                     "TRUE, wenn alle angeschlossenen Eingänge TRUE sind.", grows=True),
    "or": BlockType(6, "OR", "ODER", "Bitverknüpfung", ("", ""), True,
                    "TRUE, wenn mindestens ein Eingang TRUE ist.", grows=True),
    "xor": BlockType(7, "XOR", "Exklusiv-ODER", "Bitverknüpfung", ("", ""), True,
                     "TRUE, wenn genau einer der beiden Eingänge TRUE ist."),
    "sr": BlockType(8, "SR", "Flipflop, Setzen vorrangig", "Flipflops / Flanken", ("SET1", "RESET"), True,
                    "Bistabiler Baustein wie in TwinCAT (IEC 61131-3): SET1 setzt Q1, RESET setzt zurück. Sind "
                    "beide TRUE, gewinnt SET1. Achtung: In Siemens TIA ist der mit „SR“ bezeichnete Baustein "
                    "umgekehrt (Rücksetzen vorrangig).", out_name="Q1"),
    "rs": BlockType(9, "RS", "Flipflop, Rücksetzen vorrangig", "Flipflops / Flanken", ("SET", "RESET1"), True,
                    "Bistabiler Baustein wie in TwinCAT (IEC 61131-3): SET setzt Q1, RESET1 setzt zurück. Sind "
                    "beide TRUE, gewinnt RESET1 (sicherer für „Aus“). In Siemens TIA heißt dieses Verhalten „SR“.",
                    out_name="Q1"),
    "toggle": BlockType(12, "Stromstoß", "T-Flipflop mit Set / Reset", "Flipflops / Flanken", ("T", "R", "S"),
                        True, "Stromstoßschalter: Jede steigende Flanke an T schaltet um. S schaltet ein, R schaltet "
                              "aus. Sind S und R gleichzeitig TRUE, gewinnt R."),
    "rtrig": BlockType(10, "R_TRIG", "steigende Flanke", "Flipflops / Flanken", ("CLK",), True,
                       "Q ist für einen Zyklus TRUE, wenn CLK von FALSE auf TRUE wechselt."),
    "ftrig": BlockType(11, "F_TRIG", "fallende Flanke", "Flipflops / Flanken", ("CLK",), True,
                       "Q ist für einen Zyklus TRUE, wenn CLK von TRUE auf FALSE wechselt."),
    "ton": BlockType(14, "TON", "Einschaltverzögerung", "Zeiten / Zähler", ("IN",), True,
                     "Q wird erst TRUE, wenn IN die Zeit PT ununterbrochen TRUE war. Aus geht Q sofort.",
                     params={"t": 3.0}),
    "tof": BlockType(15, "TOF", "Ausschaltverzögerung / Nachlauf", "Zeiten / Zähler", ("IN",), True,
                     "Q wird sofort TRUE und bleibt nach der fallenden Flanke an IN noch die Zeit PT TRUE "
                     "(Treppenlicht, Lüfternachlauf).", params={"t": 30.0}),
    "tp": BlockType(16, "TP", "Impuls / Countdown", "Zeiten / Zähler", ("IN",), True,
                    "Eine steigende Flanke an IN macht Q genau für die Zeit PT TRUE, egal wie lange IN TRUE "
                    "bleibt. Währenddessen wird nicht neu gestartet.", params={"t": 10.0}),
    "blink": BlockType(17, "BLINK", "Blinker / Takt", "Zeiten / Zähler", ("ENABLE",), True,
                       "Solange ENABLE TRUE ist, wechselt Q zwischen TRUE (TIMEHIGH) und FALSE (TIMELOW).",
                       params={"on": 0.5, "off": 0.5}),
    "ctu": BlockType(13, "CTU", "Vorwärtszähler", "Zeiten / Zähler", ("CU", "RESET"), True,
                     "Zählt die steigenden Flanken an CU. Q ist TRUE, sobald der Zählwert PV erreicht ist. "
                     "RESET setzt auf 0.", params={"n": 5}),
    "out": BlockType(18, "= Zuweisung", "Ausgang folgt der Logik", "Zuweisungen", ("",), False,
                     "Der Ausgang folgt immer der Logik. Die Kachel in der App zeigt ihn dann nur noch an.",
                     _OUTPUTS, {"keep": True, "level": 100}),
    "set": BlockType(19, "S Setzen", "Ausgang einschalten", "Zuweisungen", ("",), False,
                     "Setzspule: schaltet den Ausgang ein, solange der Eingang TRUE ist. Er bleibt danach an. Die "
                     "Kachel in der App funktioniert weiterhin.", ("toggle", "momentary", "pulse"), {"keep": True}),
    "reset": BlockType(20, "R Rücksetzen", "Ausgang ausschalten", "Zuweisungen", ("",), False,
                       "Rücksetzspule: schaltet den Ausgang aus, solange der Eingang TRUE ist. Die Kachel in der "
                       "App funktioniert weiterhin.", ("toggle", "momentary", "pulse"), {"keep": True}),
    "mset": BlockType(0, "Merker =", "Signal merken", "Zuweisungen", ("",), False,
                      "Schreibt einen Merker (wie eine BOOL-Variable), den andere Netzwerke mit „Merker lesen“ "
                      "verwenden. Jeder Merker darf nur einmal geschrieben werden. Merker kosten keinen Platz.",
                      params={"name": "M1"}),
    "lrx": BlockType(23, "LoRa Empfang", "Stichwort per Funk empfangen", "Funk", (), True,
                     "Liefert TRUE, wenn dieses Board das Stichwort per Funk empfangen hat, und bleibt danach für die "
                     "Haltezeit TRUE (Funktaster, Alarmmeldung eines anderen Boards). Das Stichwort ist nicht "
                     "geheim und nicht geschützt: Jeder, der es kennt, kann es senden. Nicht für Sicherheitsfunktionen "
                     "verwenden.", params={"word": "Alarm", "hold": 2.0}),
    "ltx": BlockType(24, "LoRa Senden", "Stichwort per Funk senden", "Funk", ("",), False,
                     "Sendet bei jeder steigenden Flanke am Eingang das Stichwort per Funk. Die Sendezeit ist auf 1 % "
                     "begrenzt; kommt die Flanke zu früh, wird bis zu 10 s weiter versucht. Eine Antenne muss "
                     "angeschlossen sein.", params={"word": "Alarm"}),
    "dsp": BlockType(25, "Anzeige", "Displayzeile umschalten", "Zuweisungen", ("",), False,
                     "Schreibt eine Zeile eines Displays: bei TRUE den Text „wenn TRUE“, bei FALSE den Text „wenn "
                     "FALSE“ (leer = Zeile leer). Die Zeile gehört dann der Logik; sie muss im Display-Fenster leer "
                     "sein. Nur Heltec. Das eingebaute OLED startet dafür von selbst, andere Displays erst, wenn die "
                     "App verbunden ist.", ("lcd", "oled"), {"row": 1, "on": "Taste gedrueckt", "off": ""}),
}
PWM_CODE = 21
TEXT_CODE = 26  # Textdaten zu "Anzeige": am Ende der Datensätze, je Text 2 Stück (2 x 15 Byte)
DSP_TEXT = 21  # "out" auf einem Dimmer
SINKS = ("out", "set", "reset")
MERKER = ("mget", "mset")

TEMPLATES = (
    ("Treppenlicht", ("di", "tof", "out")),
    ("Einschaltverzögerung", ("di", "ton", "out")),
    ("Countdown", ("di", "tp", "out")),
    ("Blinklicht", ("di", "blink", "out")),
    ("Stromstoßschalter", ("di", "toggle", "out")),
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
    aliases: dict = field(default_factory=dict)  # Merker-Baustein -> (Nummer des Datensatzes, negiert)
    uses_clock: bool = False
    uses_lora: bool = False
    needs: int = MIN_FIRMWARE                    # nötige Firmware-Version

    @property
    def crc(self) -> int:
        return binascii.crc_hqx(b"".join(self.records), 0xFFFF)

    def __len__(self):
        return len(self.records)


def max_blocks(board: str) -> int:
    return 20 if board in ("uno", "nano") else 64


def new_block(kind: str, x: int, y: int, ref: str = "", net: str = "") -> dict:
    bt = TYPES[kind]
    return {"id": new_id(), "t": kind, "x": x, "y": y, "ref": ref, "net": net, "p": dict(bt.params),
            "in": [None] * len(bt.inputs)}


def new_network(title: str = "") -> dict:
    return {"id": new_id(), "title": title, "comment": "", "collapsed": False}


def input_count(b: dict) -> int:
    """Sichtbare Eingänge. AND/OR bieten immer einen freien an (höchstens 4)."""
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


def _clean_params(defaults: dict, given) -> dict:
    """Parameter aus der Datei übernehmen, falsche Typen durch die Vorgabe ersetzen."""
    result = dict(defaults)
    for key, value in (given.items() if isinstance(given, dict) else ()):
        if key not in defaults:
            result[key] = value
            continue
        if value is None:
            continue
        try:
            result[key] = type(defaults[key])(value)
        except (TypeError, ValueError, OverflowError):
            pass
    return result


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
                       "ref": str(b.get("ref", "")), "net": str(b.get("net", "")),
                       "p": _clean_params(bt.params, b.get("p")), "in": links})
    return result


def clean_networks(networks, blocks: list) -> list:
    """Netzwerke prüfen. Bausteine ohne gültiges Netzwerk (Version 1.3) kommen in das erste."""
    result = [{"id": str(n["id"]), "title": str(n.get("title", "")), "comment": str(n.get("comment", "")),
               "collapsed": bool(n.get("collapsed", False))}
              for n in (networks if isinstance(networks, list) else []) if isinstance(n, dict) and n.get("id")]
    if not result:
        result = [new_network()]
    known = {n["id"] for n in result}
    for b in blocks:
        if b.get("net") not in known:
            b["net"] = result[0]["id"]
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


def lora_hash(word: str) -> int:
    """32-Bit-FNV-1a des Stichworts (ohne Leerzeichen am Rand, Groß-/Kleinschreibung egal)."""
    h = 0x811C9DC5
    for byte in str(word).strip().casefold().encode("utf-8"):
        h = ((h ^ byte) * 0x01000193) & 0xFFFFFFFF
    return h


def merker_name(b: dict) -> str:
    return str(b["p"].get("name", "")).strip()


def _resolve_merkers(blocks: list) -> tuple[dict, dict]:
    """Merker auflösen. Liefert die Bausteine mit direkten Verbindungen {ID: [(Quelle, negiert) | None]}
    und für jeden Merker-Baustein die eigentliche Quelle {ID: (Quelle, negiert)}."""
    by_id = {b["id"]: b for b in blocks}
    writers = {}
    for b in blocks:
        if b["t"] not in MERKER:
            continue
        name = merker_name(b)
        if not name:
            raise LogicError("Ein Merker hat keinen Namen.", b["id"])
        if b["t"] == "mset":
            if name in writers:
                raise LogicError(f"Der Merker „{name}“ wird zweimal geschrieben.", b["id"])
            writers[name] = b

    def source(bid: str, negated: bool, seen: frozenset):
        b = by_id[bid]
        if b["t"] != "mget":
            return bid, negated
        name = merker_name(b)
        writer = writers.get(name)
        if writer is None:
            raise LogicError(f"Der Merker „{name}“ wird nirgends geschrieben.", bid)
        link = writer["in"][0] if writer["in"] else None
        if not link or link[0] not in by_id:
            raise LogicError(f"„Merker = {name}“: Der Eingang ist nicht angeschlossen.", writer["id"])
        if name in seen:
            raise LogicError(f"Der Merker „{name}“ verweist nur auf sich selbst.", bid)
        return source(link[0], negated != bool(link[1]), seen | {name})

    links, aliases = {}, {}
    for b in blocks:
        if b["t"] == "mset":
            link = b["in"][0] if b["in"] else None
            if not link or link[0] not in by_id:
                raise LogicError(f"„Merker = {merker_name(b)}“: Der Eingang ist nicht angeschlossen.", b["id"])
            aliases[b["id"]] = source(link[0], bool(link[1]), frozenset({merker_name(b)}))
        elif b["t"] == "mget":
            aliases[b["id"]] = source(b["id"], False, frozenset())
        else:
            links[b["id"]] = [source(l[0], bool(l[1]), frozenset()) if l and l[0] in by_id else None
                              for l in b["in"][:MAX_INPUTS]]
    return links, aliases


def _ordered(blocks: list, links: dict, rank: dict) -> list:
    """Netzwerk für Netzwerk; darin Quellen vor Verbrauchern. Bei einer Rückkopplung zählt der Wert aus
    dem letzten Durchlauf."""
    real = {b["id"]: b for b in blocks if b["t"] not in MERKER}
    seen, result = set(), []

    def visit(b):
        if b["id"] in seen:
            return
        seen.add(b["id"])
        for link in links[b["id"]]:
            if link and real[link[0]].get("net") == b.get("net"):
                visit(real[link[0]])
        result.append(b)

    for b in sorted(real.values(), key=lambda b: (rank.get(b.get("net"), 0), b["y"], b["x"])):
        visit(b)
    return result


def compile_logic(profile: Profile, blocks: list | None = None, networks: list | None = None) -> Program:
    """Bausteine prüfen und übersetzen. Wirft LogicError mit verständlicher Meldung."""
    if blocks is None:
        blocks, networks = profile.logic, profile.networks
    elif networks is None:
        networks = profile.networks
    board = boards.get(profile.board)
    links_of, aliases = _resolve_merkers(blocks)
    ordered = _ordered(blocks, links_of, {n["id"]: i for i, n in enumerate(networks)})
    if len(ordered) > max_blocks(board.key):
        raise LogicError(f"Zu viele Bausteine: {len(ordered)}, der {board.name} schafft {max_blocks(board.key)}.")
    controls = {c.id: c for c in profile.controls}
    index = {b["id"]: i for i, b in enumerate(ordered)}
    prog = Program(order=[b["id"] for b in ordered])
    prog.aliases = {bid: (index[src], neg) for bid, (src, neg) in aliases.items()}
    sinks: dict[str, set] = {}
    texts: list = []  # (Nummer des Anzeige-Datensatzes, Text TRUE, Text FALSE)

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
            if c.kind in SOFT_KINDS:
                if not 0 <= c.slot < SOFT_SLOTS:
                    raise LogicError(f"„{name}“: Öffne „{c.name}“ im Hauptfenster und speichere es neu.", b["id"])
            elif c.kind not in I2C_KINDS and c.pin not in board.allowed_pins(c.kind):
                raise LogicError(f"„{name}“: „{c.name}“ hat keinen passenden Pin.", b["id"])

        links = [NO_INPUT] * MAX_INPUTS
        negate = 0
        for i, link in enumerate(links_of[b["id"]]):
            if link:
                links[i] = index[link[0]]
                negate |= (1 if link[1] else 0) << i
        if bt.inputs and all(link == NO_INPUT for link in links):
            raise LogicError(f"„{name}“ hat keinen angeschlossenen Eingang.", b["id"])
        if kind in ("ton", "tof", "tp", "blink", "rtrig", "ftrig", "out", "set", "reset", "ltx", "dsp")                 and links[0] == NO_INPUT:
            raise LogicError(f"„{name}“: Der Eingang ist nicht angeschlossen.", b["id"])
        if kind == "toggle" and links[2] != NO_INPUT:
            prog.needs = max(prog.needs, 5)  # der S-Eingang kam mit Firmware 5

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
            elif kind == "vi":
                pin = c.slot
                if c.kind == "vswitch":  # der Taster fällt ohne App immer ab
                    flags = {"off": 0, "on": 1, "keep": 2}.get(c.failsafe, 0) << 3
                prog.needs = max(prog.needs, 6)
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
            elif kind == "dsp":
                if not board.is_esp:
                    raise LogicError(f"„{name}“: Gibt es nur für die Heltec-Boards.", b["id"])
                row = int(p["row"])
                if not 1 <= row <= 8:
                    raise LogicError(f"„{name}“: Die Zeile muss 1 bis 8 sein.", b["id"])
                if row - 1 < len(c.lines) and str(c.lines[row - 1]).strip():
                    raise LogicError(f"„{name}“: Zeile {row} von „{c.name}“ hat schon einen Text. Leere sie im "
                                     "Display-Fenster.", b["id"])
                pin, flags = c.address, row - 1
                for text in (p["on"], p["off"]):
                    if len(str(text)) > DSP_TEXT:
                        raise LogicError(f"„{name}“: Der Text ist länger als {DSP_TEXT} Zeichen.", b["id"])
                texts.append((len(prog.records), str(p["on"]), str(p["off"])))
                prog.needs = max(prog.needs, 10)
            elif kind in LORA_KINDS:
                if not board.lora:
                    raise LogicError(f"„{name}“: Der {board.name} hat keinen Funk.", b["id"])
                if not str(p["word"]).strip():
                    raise LogicError(f"„{name}“: Das Stichwort fehlt.", b["id"])
                if len(str(p["word"]).strip()) > 40:
                    raise LogicError(f"„{name}“: Das Stichwort ist zu lang (höchstens 40 Zeichen).", b["id"])
                a = lora_hash(p["word"])
                if kind == "lrx":
                    v = _ms(p["hold"], 0.05)
                prog.uses_lora = True
                prog.needs = max(prog.needs, 9)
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
                    raise LogicError(f"„{c.name}“ wird von mehreren Zuweisungen geschrieben. Erlaubt ist "
                                     "eine „=“ oder je eine „S“ und „R“.", b["id"])
                used.add(kind)
                prog.roles[c.id] = "assign" if kind == "out" else "setreset"
                if kind == "out" and c.kind == "pwm":
                    code = PWM_CODE
                    level = min(255, max(0, round(float(p.get("level", 100)) * 255 / 100)))
                    a, v = (255 - level, 255) if c.inverted else (level, 0)
        except (KeyError, TypeError, ValueError):
            raise LogicError(f"„{name}“: Ein Wert ist ungültig.", b["id"]) from None
        prog.records.append(_RECORD.pack(code, flags, pin, negate, *links, a, v))

    for number, on, off in texts:  # Textdaten ans Ende; der Anzeige-Datensatz zeigt auf den ersten
        first = len(prog.records)
        fields = list(_RECORD.unpack(prog.records[number]))
        fields[-2] = first
        prog.records[number] = _RECORD.pack(*fields)
        for text in (on, off):
            data = i2c.device_text(text).encode("ascii").ljust(30, b"\0")
            prog.records += [bytes([TEXT_CODE]) + data[:15], bytes([TEXT_CODE]) + data[15:]]
    if len(prog.records) > max_blocks(board.key):
        raise LogicError(f"Zu viele Bausteine samt Anzeige-Texten: {len(prog.records)}, der {board.name} "
                         f"schafft {max_blocks(board.key)}.")
    if prog.uses_clock:
        for c in profile.controls:
            if c.kind not in I2C_KINDS and c.pin in (board.sda, board.scl):
                raise LogicError(f"Die Uhr braucht die I²C-Pins, aber „{c.name}“ belegt {board.pin_label(c.pin)}.")
    return prog


def uses_clock(profile: Profile) -> bool:
    return any(b["t"] == "clock" for b in profile.logic)


def title(b: dict) -> str:
    if b["t"] == "ai":
        return "GT  ( > )" if b["p"].get("op") != "<" else "LT  ( < )"
    return TYPES[b["t"]].title


def summary(b: dict, profile: Profile) -> str:
    """Kurztext unter dem Bausteintitel."""
    kind, p = b["t"], b["p"]
    bt = TYPES[kind]
    c = next((c for c in profile.controls if c.id == b["ref"]), None)
    if bt.ref and c is None:
        return "Element wählen"
    if kind in MERKER:
        return merker_name(b) or "Name fehlt"
    if kind == "ai":
        return f"{c.name} {p['op']} {float(p['value']):g} {c.unit}".strip()
    if kind == "clock":
        days = int(p["days"]) & 127
        names = "täglich" if days == 127 else " ".join(n for i, n in enumerate(DAY_NAMES) if days >> i & 1)
        return f"{p['on']}–{p['off']} {names}"
    if kind == "dsp":
        return f"{c.name} Z{p['row']}: „{p['on']}“"
    if kind in LORA_KINDS:
        word = str(p["word"]).strip() or "Stichwort fehlt"
        return f"„{word}“" + (f", Halten {iec_time(p['hold'])}" if kind == "lrx" else "")
    if kind == "ctu":
        return f"PV = {p['n']}"
    if kind in ("ton", "tof", "tp"):
        return f"PT = {iec_time(p['t'])}"
    if kind == "blink":
        return f"{iec_time(p['on'])} / {iec_time(p['off'])}"
    if c is not None:
        return c.name + (f" ({int(p.get('level', 100))} %)" if kind == "out" and c.kind == "pwm" else "")
    return bt.label


def iec_time(seconds) -> str:
    """Zeit in IEC-Schreibweise, z. B. T#1m30s."""
    rest = int(round(float(seconds) * 1000))
    parts = ""
    for unit, size in (("d", 86_400_000), ("h", 3_600_000), ("m", 60_000), ("s", 1000), ("ms", 1)):
        n, rest = divmod(rest, size)
        if n:
            parts += f"{n}{unit}"
    return "T#" + (parts or "0s")
