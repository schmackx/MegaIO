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
    # ESP32-Boards (Heltec): Pinnummer = GPIO-Nummer, nur die hier genannten Pins sind freigegeben
    usable: tuple = ()
    adc: tuple = ()
    led: int = 13
    chip: str = ""             # esptool-Chipname; leer = AVR
    lora: bool = False         # SX1262 mit Firmware-Unterstützung
    onboard_oled: int = 0      # I²C-Adresse, unter der die Firmware das eingebaute OLED anbietet (0 = keins)

    @property
    def is_esp(self) -> bool:
        return bool(self.chip)

    @property
    def analog_pins(self) -> list[int]:
        return list(self.adc) if self.is_esp else list(range(self.a0, self.a0 + self.analog_count))

    @property
    def digital_pins(self) -> list[int]:
        """Alle Pins, die digital nutzbar sind. D0/D1 sind für USB gesperrt."""
        if self.is_esp:
            return list(self.usable)
        return [p for p in range(2, self.a0 + self.analog_count) if p not in self.analog_only]

    def pin_label(self, p: int) -> str:
        if self.is_esp:
            return f"GPIO{p}"
        return f"A{p - self.a0}" if p >= self.a0 else f"D{p}"

    def allowed_pins(self, kind: str) -> list[int]:
        if kind == "pwm":
            return list(self.usable) if self.is_esp else list(self.pwm)
        if kind == "analog":
            return self.analog_pins
        return self.digital_pins

    def pin_note(self, p: int) -> str:
        """Hinweise für die Pin-Auswahl."""
        notes = []
        if p in self.pwm or (self.is_esp and p in self.usable):
            notes.append("PWM")
        if self.is_esp and p in self.adc:
            notes.append("Analog")
        if p == self.sda:
            notes.append("I²C SDA")
        if p == self.scl:
            notes.append("I²C SCL")
        if p == self.led:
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

# Heltec WiFi LoRa 32 (ESP32-S3). Freigegeben sind nur die Pins der Stiftleisten, die nichts Festes tun
# (Datenblätter V3.2 und V4 Rev 1.4). Gesperrt: GPIO0 (PRG/Boot), 1 (Akku), 36/37 (Vext, Akku-Schalter),
# 43/44 (USB-Seriell), 8-14 (LoRa), 15-18/21 (OLED, Quarz), 26/45/46 (Strapping/Flash); V4 zusätzlich
# 2/7 (Funkverstärker), 19/20 (USB), 38-42 (GNSS-Anschluss).
BOARDS["heltec3"] = BoardType(
    "heltec3", "Heltec WiFi LoRa 32 V3", "HELTEC3", 0, 0, (), 41, 42,
    usable=(2, 3, 4, 5, 6, 7, 19, 20, 33, 34, 35, 38, 39, 40, 41, 42, 47, 48), adc=(2, 3, 4, 5, 6, 7),
    led=35, chip="esp32s3", lora=True, onboard_oled=127)
BOARDS["heltec4"] = BoardType(
    "heltec4", "Heltec WiFi LoRa 32 V4 (ungetestet)", "HELTEC4", 0, 0, (), 3, 4,
    usable=(3, 4, 5, 6, 33, 34, 35, 47, 48), adc=(3, 4, 5, 6), led=35, chip="esp32s3", onboard_oled=127)


def get(key: str) -> BoardType:
    return BOARDS.get(key, BOARDS["mega"])


def by_fw_name(name: str) -> BoardType | None:
    return next((b for b in BOARDS.values() if b.fw_name == name.upper()), None)


def remap_pin(pin: int, old: BoardType, new: BoardType, kind: str) -> int | None:
    """Pin beim Wechsel des Arduino-Typs übernehmen (A0 bleibt A0, D9 bleibt D9). None = geht nicht."""
    if old.is_esp or new.is_esp:  # GPIO-Nummern und Arduino-Pins haben nichts miteinander zu tun
        return pin if old.is_esp and new.is_esp and pin in new.allowed_pins(kind) else None
    if pin >= old.a0:
        index = pin - old.a0
        target = new.a0 + index if index < new.analog_count else None
    else:
        target = pin if pin < new.a0 else None
    return target if target is not None and target in new.allowed_pins(kind) else None
