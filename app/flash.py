"""Firmware ohne Arduino IDE aufspielen: ruft avrdude mit der mitgelieferten .hex-Datei auf."""
import glob
import html
import os
import shutil

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout

from .boards import BoardType
from .resources import resource
from .ui import fit_dialog


def find_avrdude() -> tuple[str, str] | None:
    """(avrdude, avrdude.conf): mitgeliefert, sonst aus einer vorhandenen Arduino-Installation."""
    exe = "avrdude.exe" if os.name == "nt" else "avrdude"
    candidates = [(resource("avrdude", exe), resource("avrdude", "avrdude.conf"))]
    home = os.environ.get("LOCALAPPDATA") if os.name == "nt" else os.path.expanduser("~/.arduino15")
    if home:
        root = os.path.join(home, "Arduino15") if os.name == "nt" else home
        for d in sorted(glob.glob(os.path.join(root, "packages", "arduino", "tools", "avrdude", "*")), reverse=True):
            candidates.append((os.path.join(d, "bin", exe), os.path.join(d, "etc", "avrdude.conf")))
    for pair in candidates:
        if all(os.path.isfile(x) for x in pair):
            return pair
    path = shutil.which("avrdude")
    if path:
        conf = os.path.join(os.path.dirname(os.path.dirname(path)), "etc", "avrdude.conf")
        return path, conf if os.path.isfile(conf) else ""
    return None


def find_esptool() -> str | None:
    """esptool: mitgeliefert, sonst aus einer vorhandenen Arduino-IDE mit ESP32-Paket."""
    exe = "esptool.exe" if os.name == "nt" else "esptool"
    candidates = [resource("esptool", exe)]
    root = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Arduino15") if os.name == "nt"         else os.path.expanduser("~/.arduino15")
    candidates += sorted(glob.glob(os.path.join(glob.escape(root), "packages", "esp32", "tools", "esptool_py", "*", exe)),
                         reverse=True)
    for c in candidates:
        if os.path.isfile(c):
            return c
    return shutil.which("esptool") or shutil.which("esptool.py")


def hex_path(board: BoardType) -> str:
    if board.is_esp:
        return resource("firmware", "esp", f"{board.key}.bin")
    return resource("firmware", "hex", f"{board.key}.hex")


def esptool_args(board: BoardType, port: str, image: str) -> list[str]:
    """Das fertig zusammengesetzte Abbild (Bootloader, Partitionen, Programm) kommt ab Adresse 0."""
    return ["--chip", board.chip, "--port", port, "--baud", "460800", "--before", "default-reset",
            "--after", "hard-reset", "write-flash", "0x0", image]


def avrdude_args(conf: str, board: BoardType, port: str, baud: int, hexfile: str) -> list[str]:
    args = ["-C", conf] if conf else []
    args += ["-p", board.mcu, "-c", board.programmer, "-P", port, "-b", str(baud)]
    if board.programmer == "wiring":
        args.append("-D")  # Mega-Bootloader löscht selbst
    return args + ["-U", f"flash:w:{hexfile}:i"]


class FlashDialog(QDialog):
    """Der Port muss vorher geschlossen sein."""

    def __init__(self, board: BoardType, port: str, parent=None, hexfile: str | None = None, note: str = ""):
        """hexfile: selbst gebaute Firmware statt der mitgelieferten."""
        super().__init__(parent)
        self.board, self.port = board, port
        self.hexfile = hexfile or hex_path(board)
        self.success = False
        self._bauds: list[int] = []
        self.setWindowTitle("Firmware aufspielen")

        title = QLabel("Firmware aufspielen")
        title.setObjectName("DialogTitle")
        info = QLabel(
            f"<b>{board.name}</b> an <b>{port}</b><br><br>"
            "Das vorhandene Programm auf dem Board wird überschrieben. Währenddessen sind die Ausgänge "
            "kurz undefiniert – trenne vorher gefährliche Lasten (Motoren, Heizungen). "
            "Stelle sicher, dass der Board-Typ stimmt, und ziehe das USB-Kabel nicht ab."
            + (f"<br><br>{html.escape(note)}" if note else ""))
        info.setObjectName("Info")
        info.setWordWrap(True)

        self.status = QLabel("Bereit.")
        self.status.setWordWrap(True)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.log = QPlainTextEdit()
        self.log.setObjectName("Log")
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(60)

        self.close_btn = QPushButton("Schließen")
        self.close_btn.setAutoDefault(False)
        self.close_btn.clicked.connect(self.reject)
        self.start_btn = QPushButton("Jetzt aufspielen")
        self.start_btn.setObjectName("Primary")
        self.start_btn.clicked.connect(self.start)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.close_btn)
        buttons.addWidget(self.start_btn)

        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(12)
        for w in (title, info, self.status, self.bar, self.log):
            v.addWidget(w)
        v.addLayout(buttons)
        fit_dialog(self, 620)
        self.resize(self.width(), min(470, self.maximumHeight()))

        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._output)
        self.proc.finished.connect(self._finished)
        self.proc.errorOccurred.connect(self._process_error)

        self.tool = find_esptool() if board.is_esp else find_avrdude()
        if self.tool is None:
            self._fail("Das Programm esptool wurde nicht gefunden." if board.is_esp
                       else "Das Programm avrdude wurde nicht gefunden.")
            self.start_btn.setEnabled(False)
        elif not os.path.isfile(self.hexfile):
            self._fail(f"Die Firmware-Datei für {board.name} fehlt (aus dem Quellcode zuerst "
                       "packaging/build_firmware.py ausführen).")
            self.start_btn.setEnabled(False)

    @property
    def busy(self) -> bool:
        return self.proc.state() != QProcess.ProcessState.NotRunning

    def start(self):
        self._bauds = [0] if self.board.is_esp else list(self.board.bauds)
        self.log.clear()
        self.start_btn.setEnabled(False)
        self.close_btn.setEnabled(False)
        self.bar.setRange(0, 0)
        self._attempt()

    def _attempt(self):
        baud = self._bauds.pop(0)
        if self.board.is_esp:
            self.status.setText("Übertrage Firmware …")
            self.proc.start(self.tool, esptool_args(self.board, self.port, self.hexfile))
            return
        self.status.setText(f"Übertrage Firmware ({baud} Baud) …")
        exe, conf = self.tool
        self.proc.start(exe, avrdude_args(conf, self.board, self.port, baud, self.hexfile))

    def _output(self):
        text = bytes(self.proc.readAllStandardOutput().data()).decode(errors="replace")
        cursor = self.log.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(text.replace("\r", ""))
        self.log.setTextCursor(cursor)

    def _finished(self, code: int, status):
        self._output()
        if code == 0 and status == QProcess.ExitStatus.NormalExit:
            self.success = True
            self._done()
            self.status.setText("Fertig. Die Firmware ist aufgespielt.")
            self.bar.setValue(1)
            self.start_btn.hide()
        elif self._bauds:
            self._attempt()  # anderer Bootloader
        else:
            self._fail("Aufspielen fehlgeschlagen. Prüfe Board-Typ, Port und USB-Kabel und schließe andere "
                       "Programme, die den Port benutzen."
                       + (" Beim Heltec hilft es, PRG gedrückt zu halten und kurz RST zu drücken."
                          if self.board.is_esp else "") + " Details stehen unten.")

    def _process_error(self, err):
        if err == QProcess.ProcessError.FailedToStart:
            self._fail(f"{'esptool' if self.board.is_esp else 'avrdude'} lässt sich nicht starten: {self.proc.errorString()}")

    def _done(self):
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        self.close_btn.setEnabled(True)

    def _fail(self, message: str):
        self._done()
        self.status.setText(message)
        self.start_btn.setEnabled(True)

    def reject(self):
        if not self.busy:  # nie mitten im Schreiben abbrechen
            super().reject()

    def closeEvent(self, ev):
        if self.busy:
            ev.ignore()
        else:
            super().closeEvent(ev)
