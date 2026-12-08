import os
import sys
import time

from PySide6.QtCore import QIODevice, QObject, Qt, QTimer, Signal
from PySide6.QtSerialPort import QSerialPort, QSerialPortInfo

FIRMWARE_VERSION = "12"  # muss zu FW_VERSION in MegaIO.ino passen
ARDUINO_VIDS = {0x2341, 0x2A03, 0x1A86, 0x10C4, 0x0403, 0x303A}  # Arduino, CH340, CP210x, FTDI, Espressif


class SerialLink(QObject):
    """USB-Verbindung zum Arduino: Zeilenprotokoll, Heartbeat, Sendepuffer."""

    opened = Signal(str)
    ready = Signal(str, str)  # Firmware-Version, Board-Name der Firmware
    closed = Signal(str)
    rx = Signal(str)
    tx = Signal(str)
    output_state = Signal(int, int)
    pwm_state = Signal(int, int)
    input_state = Signal(int, int)
    analog_state = Signal(int, int)
    device_error = Signal(str)
    failsafe = Signal()
    i2c_found = Signal(int)
    i2c_done = Signal()
    i2c_status = Signal(int, bool)  # Adresse, antwortet
    card = Signal(str)  # UID der RFID-Karte
    lg_info = Signal(bool, int, int)  # Logik läuft, Anzahl Bausteine, Prüfsumme
    lg_ok = Signal(str)
    lg_error = Signal(str)
    lg_values = Signal(str)  # Zustände der Bausteine als Hex
    clock = Signal(str, str, bool)  # Datum, Uhrzeit, gültig; Datum "" = keine Uhr
    soft_state = Signal(int)  # Software-Eingänge als Bitmaske
    driver_status = Signal(int, bool)  # Nummer des Zusatzmoduls, Treiber läuft
    driver_value = Signal(int, int, object)  # Nummer, Messwert, Rohwert oder None (nicht lesbar)
    lora_rx = Signal(int, int, str)  # RSSI in dBm, SNR in Zehntel dB, Text
    lora_event = Signal(str, str)  # OK, ERR, WAIT, TXOK, INFO und der Rest der Zeile

    def __init__(self, parent=None):
        super().__init__(parent)
        self.port = QSerialPort(self)
        self.port.readyRead.connect(self._read)
        self.port.errorOccurred.connect(self._on_error)
        self._buf = bytearray()
        self._queue: list[str] = []
        self.is_ready = False
        self._last_rx = 0.0
        self._hello_tries = 0
        self._pause_until = 0.0

        self._flush_t = QTimer(self)
        self._flush_t.setTimerType(Qt.TimerType.PreciseTimer)
        self._flush_t.setInterval(3)
        self._flush_t.timeout.connect(self._flush)

        self._hb = QTimer(self)
        self._hb.setInterval(500)
        self._hb.timeout.connect(self._heartbeat)

        self._hello_t = QTimer(self)
        self._hello_t.setSingleShot(True)
        self._hello_t.timeout.connect(self._hello)

    # ---------------------------------------------------------------- ports
    @staticmethod
    def available_ports() -> list[tuple[str, str]]:
        res = []
        for info in QSerialPortInfo.availablePorts():
            vid = info.vendorIdentifier() if info.hasVendorIdentifier() else 0
            if sys.platform == "win32":
                name = info.portName()
            else:
                name = info.systemLocation()
                base = info.portName()
                if not (vid or base.startswith(("ttyACM", "ttyUSB", "cu.usb", "tty.usb"))):
                    continue  # die vielen ttyS* ausblenden
            desc = info.description() or info.manufacturer() or ""
            is_ard = vid in ARDUINO_VIDS or "arduino" in desc.lower()
            res.append((name, desc, is_ard))
        extra = os.environ.get("MEGAIO_PORT")  # z. B. Simulator
        if extra:
            res.append((extra, "Simulator", True))
        res.sort(key=lambda x: (not x[2], x[0]))
        return [(n, d) for n, d, _ in res]

    @property
    def is_open(self) -> bool:
        return self.port.isOpen()

    # ------------------------------------------------------------ open/close
    def open(self, name: str) -> bool:
        if self.port.isOpen():
            self.close("")
        self.port.setPortName(name)
        self.port.setBaudRate(115200)
        if not self.port.open(QIODevice.OpenModeFlag.ReadWrite):
            self.device_error.emit(f"Port {name} lässt sich nicht öffnen: {self.port.errorString()}")
            return False
        # DTR aus lassen: sonst startet der Arduino beim Verbinden neu und die Logik verliert ihren Zustand
        self.port.setDataTerminalReady(False)
        self._buf.clear()
        self._queue.clear()
        self.is_ready = False
        self._hello_tries = 0
        self._pause_until = 0.0
        self._last_rx = time.monotonic()
        self._flush_t.start()
        self._hello_t.start(1800)  # manche Systeme starten den Arduino beim Öffnen trotzdem neu
        self.opened.emit(name)
        return True

    def close(self, reason: str = "", safe: bool = False) -> None:
        was_open = self.port.isOpen()
        self._hb.stop()
        self._hello_t.stop()
        self._flush_t.stop()
        self._queue.clear()
        if was_open:
            if safe and self.is_ready:
                self.port.write(b"SAFE\n")
                self.port.waitForBytesWritten(200)
            self.port.close()
        self.is_ready = False
        if was_open:
            self.closed.emit(reason)

    def drain(self, timeout_ms: int = 600) -> None:
        """Wartet, bis alles gesendet ist (z. B. vor dem Trennen). Ohne Ereignisschleife."""
        end = time.monotonic() + timeout_ms / 1000
        while self._queue and self.port.isOpen() and time.monotonic() < end:
            self._flush()
            self.port.waitForBytesWritten(20)
            time.sleep(0.004)  # dem Arduino Zeit lassen, den Empfangspuffer zu leeren

    def send(self, line: str, pause_ms: int = 0) -> None:
        """pause_ms: danach so lange nichts senden (für Befehle, die den Arduino kurz beschäftigen)."""
        if not self.port.isOpen():
            return
        self._queue.append(line)
        if pause_ms:
            self._queue.append(f"~{pause_ms}")
        if line != "PING":
            self.tx.emit(line)

    # -------------------------------------------------------------- intern
    def _flush(self):
        budget = 32  # der Arduino hat nur 64 Byte Empfangspuffer
        if time.monotonic() < self._pause_until:
            return
        while self._queue and budget > 0:
            if self._queue[0].startswith("~"):
                self._pause_until = time.monotonic() + int(self._queue.pop(0)[1:]) / 1000
                return
            # ein Byte je Zeichen: Displaytext nutzt 0x80..0xFE als Sonderzeichen
            data = (self._queue[0] + "\n").encode("latin-1", errors="replace")
            if budget < 32 and len(data) > budget:
                return  # lange Zeilen (Displaytext) erst im nächsten Takt
            self._queue.pop(0)
            self.port.write(data)
            budget -= len(data)

    def _hello(self):
        if self.is_ready:
            return
        self._hello_tries += 1
        if self._hello_tries > 6:
            self.close("Keine Antwort vom Arduino – ist die MegaIO-Firmware aufgespielt?")
            return
        if self._hello_tries == 3:  # keine Antwort: Arduino doch neu starten
            self.port.setDataTerminalReady(True)
            self._hello_t.start(1800)
            return
        self.send("HELLO")
        self._hello_t.start(1000)

    def _heartbeat(self):
        self.send("PING")
        if time.monotonic() - self._last_rx > 3.0:
            self.close("Arduino antwortet nicht mehr (Zeitüberschreitung)")

    def _read(self):
        self._buf += bytes(self.port.readAll().data())
        while b"\n" in self._buf:
            line, _, rest = self._buf.partition(b"\n")
            self._buf = bytearray(rest)
            s = line.decode(errors="replace").strip()
            if s:
                self._last_rx = time.monotonic()
                self._handle(s)

    def _handle(self, s: str):
        parts = s.split()
        cmd = parts[0]
        if cmd == "PONG":
            return
        if cmd != "LV":  # Online-Werte der Logik würden das Protokoll fluten
            self.rx.emit(s)
        if cmd == "READY":
            self.is_ready = True
            self._hello_t.stop()
            self._hb.start()
            # Firmware 1 nannte kein Board, sie gab es nur für den Mega
            self.ready.emit(parts[2] if len(parts) > 2 else "?", parts[3] if len(parts) > 3 else "MEGA")
            return
        try:
            if cmd == "S":
                self.output_state.emit(int(parts[1]), int(parts[2]))
            elif cmd == "P":
                self.pwm_state.emit(int(parts[1]), int(parts[2]))
            elif cmd == "IN":
                self.input_state.emit(int(parts[1]), int(parts[2]))
            elif cmd == "A":
                self.analog_state.emit(int(parts[1]), int(parts[2]))
            elif cmd == "I2C":
                if parts[1] == "END":
                    self.i2c_done.emit()
                else:
                    self.i2c_found.emit(int(parts[1]))
            elif cmd in ("I2COK", "I2CERR"):
                self.i2c_status.emit(int(parts[1]), cmd == "I2COK")
            elif cmd in ("DRVOK", "DRVERR"):
                self.driver_status.emit(int(parts[1]), cmd == "DRVOK")
            elif cmd == "DV":
                self.driver_value.emit(int(parts[1]), int(parts[2]), None if parts[3] == "-" else int(parts[3]))
            elif cmd == "VM":
                self.soft_state.emit(int(parts[1]))
            elif cmd == "CARD":
                self.card.emit(parts[1])
            elif cmd == "LG":
                if parts[1] == "INFO":
                    self.lg_info.emit(parts[2] == "1", int(parts[3]), int(parts[4]))
                elif parts[1] == "OK":
                    self.lg_ok.emit(parts[2])
                else:
                    self.lg_error.emit(" ".join(parts[2:]))
            elif cmd == "LV":
                self.lg_values.emit(parts[1])
            elif cmd == "CLOCK":
                if parts[1] == "NONE":
                    self.clock.emit("", "", False)
                else:
                    self.clock.emit(parts[1], parts[2], parts[3] == "1")
            elif cmd == "LORA":
                if parts[1] == "RX":
                    r = s.split(None, 4)
                    self.lora_rx.emit(int(r[2]), int(r[3]), r[4] if len(r) > 4 else "")
                else:
                    self.lora_event.emit(parts[1], s.split(None, 2)[2] if len(parts) > 2 else "")
            elif cmd == "FAILSAFE":
                self.failsafe.emit()
            elif cmd == "ERR":
                self.device_error.emit("Arduino: " + " ".join(parts[1:]))
        except (IndexError, ValueError):
            pass

    def _on_error(self, err):
        E = QSerialPort.SerialPortError
        if err in (E.NoError, E.TimeoutError):
            return
        if err == E.ResourceError:
            self.close("Verbindung verloren – USB-Kabel abgezogen?")
        elif self.port.isOpen():
            self.device_error.emit(self.port.errorString())
