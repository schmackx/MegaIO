"""Unterstützte Arduino-Typen und ihre Pins.

Die Pinnummern entsprechen denen des Arduino-Cores (A0 ist beim Mega 54, bei Uno/Nano 14).
"""
from dataclasses import dataclass

INPUT_KINDS = {"input", "analog"}


@dataclass(frozen=True)
class BoardType:
    key: str
    name: str
    fw_name: str               # so meldet sich die Firmware in der READY-Zeile
    a0: int                    # Pinnummer von A0
    analog_count: int
    pwm: tuple
    sda: int
    scl: int
    analog_only: tuple = ()    # Pins, die nur analog lesen können (Nano A6/A7)
    mcu: str = ""
    programmer: str = ""
    bauds: tuple = (115200,)   # beim Aufspielen der Reihe nach probiert

    @property
    def analog_pins(self) -> list[int]:
        return list(range(self.a0, self.a0 + self.analog_count))

    @property
    def digital_pins(self) -> list[int]:
        """Alle Pins, die digital nutzbar sind. D0/D1 sind für USB gesperrt."""
        return [p for p in range(2, self.a0 + self.analog_count) if p not in self.analog_only]

    def pin_label(self, p: int) -> str:
        return f"A{p - self.a0}" if p >= self.a0 else f"D{p}"

    def allowed_pins(self, kind: str) -> list[int]:
        if kind == "pwm":
            return list(self.pwm)
        if kind == "analog":
            return self.analog_pins
        return self.digital_pins

    def pin_note(self, p: int) -> str:
        """Hinweise für die Pin-Auswahl."""
        notes = []
        if p in self.pwm:
            notes.append("PWM")
        if p == self.sda:
            notes.append("I²C SDA")
        if p == self.scl:
            notes.append("I²C SCL")
        if p == 13:
            notes.append("Onboard-LED")
        return ", ".join(notes)


_SMALL_PWM = (3, 5, 6, 9, 10, 11)

BOARDS = {
    "mega": BoardType("mega", "Arduino Mega 2560", "MEGA", 54, 16, tuple(range(2, 14)) + (44, 45, 46),
                      20, 21, mcu="atmega2560", programmer="wiring"),
    "uno": BoardType("uno", "Arduino Uno", "UNO", 14, 6, _SMALL_PWM, 18, 19,
                     mcu="atmega328p", programmer="arduino"),
    "nano": BoardType("nano", "Arduino Nano (ATmega328P)", "NANO", 14, 8, _SMALL_PWM, 18, 19,
                      analog_only=(20, 21), mcu="atmega328p", programmer="arduino",
                      bauds=(115200, 57600)),  # neuer und alter Bootloader
}


def get(key: str) -> BoardType:
    return BOARDS.get(key, BOARDS["mega"])


def by_fw_name(name: str) -> BoardType | None:
    return next((b for b in BOARDS.values() if b.fw_name == name.upper()), None)


def remap_pin(pin: int, old: BoardType, new: BoardType, kind: str) -> int | None:
    """Pin beim Wechsel des Arduino-Typs übernehmen (A0 bleibt A0, D9 bleibt D9). None = geht nicht."""
    if pin >= old.a0:
        index = pin - old.a0
        target = new.a0 + index if index < new.analog_count else None
    else:
        target = pin if pin < new.a0 else None
    return target if target is not None and target in new.allowed_pins(kind) else None
