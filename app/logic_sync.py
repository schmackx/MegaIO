"""Logikprogramm mit dem Arduino abgleichen und übertragen.

Jede Zeile wartet auf die Bestätigung des Arduino, weil das Speichern im EEPROM dauert.
"""
from PySide6.QtCore import QObject, QTimer, Signal

from .logic import Program
from .serial_link import SerialLink

TIMEOUT_MS = 3000


class LogicSync(QObject):
    compared = Signal(bool, int)  # stimmt überein, Anzahl Bausteine auf dem Arduino
    failed = Signal(str)
    progress = Signal(int, int)

    def __init__(self, link: SerialLink, parent=None):
        super().__init__(parent)
        self.link = link
        self._expect = ""      # erwartete Antwort
        self._line = ""        # zuletzt gesendet, für Wiederholung
        self._steps: list = []
        self._done = None
        self._total = 0
        self._program = Program()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self._fail("Der Arduino antwortet nicht auf die Logik-Befehle."))
        link.lg_info.connect(self._on_info)
        link.lg_ok.connect(self._on_ok)
        link.lg_error.connect(self._on_error)
        link.closed.connect(lambda _: self.cancel())

    @property
    def busy(self) -> bool:
        return bool(self._expect)

    def cancel(self):
        self._timer.stop()
        self._expect = ""
        self._steps = []
        self._done = None

    def query(self, program: Program):
        """Fragt, welches Programm der Arduino hat -> compared."""
        self.cancel()
        self._program = program
        self._send("LG INFO", "INFO")

    def clear(self, done):
        """Programm auf dem Arduino löschen, danach done() aufrufen."""
        self.cancel()
        self._done = done
        self._send("LG CLR", "C")

    def upload(self, program: Program, done):
        """Nach clear() aufrufen."""
        self.cancel()
        self._done = done
        self._steps = [(f"LG B {i} {record.hex()}", str(i)) for i, record in enumerate(program.records)]
        self._steps.append((f"LG END {len(program)} {program.crc}", "E"))
        self._total = len(self._steps)
        self._next()

    # -------------------------------------------------------------- intern
    def _send(self, line: str, expect: str):
        self._line, self._expect = line, expect
        self.link.send(line)
        self._timer.start(TIMEOUT_MS)

    def _next(self):
        if self._steps:
            self.progress.emit(self._total - len(self._steps) + 1, self._total)
            self._send(*self._steps.pop(0))
        else:
            self._finish()

    def _finish(self):
        done = self._done
        self.cancel()
        if done:
            done()

    def _fail(self, message: str):
        if self._expect:
            self.cancel()
            self.failed.emit(message)

    def _on_info(self, running: bool, count: int, crc: int):
        if self._expect != "INFO":
            return
        self.cancel()
        mine = self._program
        if len(mine):
            same = running and count == len(mine) and crc == mine.crc
        else:
            same = count == 0
        self.compared.emit(same, count)

    def _on_ok(self, what: str):
        if what == self._expect:
            self._timer.stop()
            self._next()

    def _on_error(self, message: str):
        if not self._expect:
            return
        if message == "beschaeftigt":  # schreibt noch am vorigen Auftrag
            line, expect = self._line, self._expect
            QTimer.singleShot(100, lambda: self._expect == expect and self._send(line, expect))
            return
        self._fail(f"Der Arduino lehnt die Logik ab: {message}")
