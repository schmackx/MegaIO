"""Treiberpakete verwalten und die Firmware damit bauen."""
import os
import shutil
import tempfile

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout,
                               QWidget)

from . import drivers, fwbuild
from .boards import BoardType
from .config import Profile, config_dir
from .resources import resource
from .ui import FitScroll, fit_dialog

WARNING = ("<b>Achtung: Das funktioniert möglicherweise nicht.</b> Der Code aus einem Paket wird in die Firmware "
           "eingebaut. Die Firmware lässt sich dann vielleicht nicht übersetzen, oder der Arduino bleibt hängen – "
           "dann wirken auch <b>Failsafe, Not-Verhalten und Logik nicht mehr</b>. Nimm nur Pakete aus "
           "vertrauenswürdiger Quelle und teste zuerst ohne gefährliche Lasten. Zurück geht es mit "
           "„Ohne Treiber aufspielen“.")


def _button(text: str, slot, name: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setAutoDefault(False)
    if name:
        b.setObjectName(name)
    b.clicked.connect(slot)
    return b


def _label(text: str, name: str = "") -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    if name:
        label.setObjectName(name)
    return label


class DriverDialog(QDialog):
    """Nur für Admins öffnen. Angenommen = jetzt aufspielen, mit oder ohne Treiber (with_drivers)."""

    def __init__(self, profile: Profile, parent=None):
        super().__init__(parent)
        self.profile = profile
        self.with_drivers = True
        self.setWindowTitle("Treiberpakete")

        self.list = QListWidget()
        self.list.setMinimumHeight(80)
        self.list.currentItemChanged.connect(lambda *_: self._selected())
        self.info = _label("")

        edit = QHBoxLayout()
        edit.addWidget(_button("Paket importieren …", self._import))
        self.example_btn = _button("Beispiel hinzufügen (DS3231 Temperatur)", self._example)
        edit.addWidget(self.example_btn)
        edit.addStretch(1)
        self.remove_btn = _button("Entfernen", self._remove, "Danger")
        edit.addWidget(self.remove_btn)

        self.with_btn = _button("Firmware mit Treibern aufspielen …", lambda: self._flash(True), "Primary")
        flash = QHBoxLayout()
        flash.addWidget(_button("Ohne Treiber aufspielen …", lambda: self._flash(False)))
        flash.addWidget(self.with_btn)
        flash.addStretch(1)
        flash.addWidget(_button("Schließen", self.reject))

        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(12)
        v.addWidget(_label("Treiberpakete", "DialogTitle"))
        body = QWidget()
        inner = QVBoxLayout(body)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(12)
        inner.addWidget(_label(WARNING, "Info"))
        inner.addWidget(_label("Ein Paket ist eine ZIP-Datei mit „treiber.json“, „treiber.cpp“ und bei Bedarf den "
                           "Dateien einer Arduino-Bibliothek. Eine Bibliothek allein reicht nicht. Treiber liefern "
                           "bis zu 4 Messwerte; nur Mega 2560."))
        inner.addWidget(self.list, 1)
        inner.addWidget(self.info)
        inner.addLayout(edit)
        v.addWidget(FitScroll(body), 1)
        v.addLayout(flash)
        self._fill()
        fit_dialog(self, 660)

    def _fill(self, select: str = ""):
        self.list.clear()
        for p in drivers.installed():
            item = QListWidgetItem(f"{p.name}  ·  Version {p.version}  ·  Adresse 0x{p.address:02X}")
            item.setData(256, p)
            self.list.addItem(item)
            if p.id == select:
                self.list.setCurrentItem(item)
        if not self.list.currentItem() and self.list.count():
            self.list.setCurrentRow(0)
        self._selected()

    def _package(self):
        item = self.list.currentItem()
        return item.data(256) if item else None

    def _selected(self):
        p = self._package()
        if p:
            values = ", ".join(v.name for v in p.values)
            self.info.setText(f"{p.info}\nMesswerte: {values}")
        else:
            self.info.setText("Noch kein Paket vorhanden.")
        self.remove_btn.setEnabled(p is not None)
        mega = self.profile.board == "mega"
        self.with_btn.setEnabled(mega and self.list.count() > 0)
        self.with_btn.setToolTip("" if mega else "Nur mit dem Mega 2560")

    def _accept_risk(self) -> bool:
        box = QMessageBox(QMessageBox.Icon.Warning, "Treiber hinzufügen", WARNING, parent=self)
        yes = box.addButton("Verstanden, hinzufügen", QMessageBox.ButtonRole.AcceptRole)
        no = box.addButton("Abbrechen", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no)
        box.exec()
        return box.clickedButton() is yes

    def _add(self, archive: str):
        try:
            package = drivers.import_zip(archive)
        except drivers.PackageError as e:
            QMessageBox.warning(self, "Paket nicht übernommen", str(e))
            return
        self._fill(package.id)

    def _import(self):
        if not self._accept_risk():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Treiberpaket wählen", "", "Treiberpaket (*.zip)")
        if path:
            self._add(path)

    def _example(self):
        if not self._accept_risk():
            return
        source = resource("examples", "treiber", "ds3231_temperatur")
        if not os.path.isdir(source):
            QMessageBox.warning(self, "Beispiel fehlt", f"Der Ordner „{source}“ ist nicht vorhanden.")
            return
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            self._add(shutil.make_archive(os.path.join(tmp, "beispiel"), "zip", source))

    def _remove(self):
        p = self._package()
        if not p:
            return
        used = [c.name for c in self.profile.controls if c.kind == "module" and c.driver == p.id]
        text = f"Treiber „{p.name}“ entfernen?"
        if used:
            text += f"\n\nDiese Elemente brauchen ihn: {', '.join(used)}"
        text += "\n\nAuf dem Arduino bleibt er, bis du die Firmware neu aufspielst."
        if QMessageBox.question(self, "Entfernen", text) == QMessageBox.StandardButton.Yes:
            drivers.remove(p)
            self._fill()

    def _flash(self, with_drivers: bool):
        self.with_drivers = with_drivers
        self.accept()


class _Builder(QThread):
    message = Signal(str)
    done = Signal(bool, str)

    def __init__(self, board: str, tools, packages, target: str, parent=None):
        super().__init__(parent)
        self.args = (board, tools, fwbuild.sketch_path(), target, packages)

    def run(self):
        try:
            flash, ram = fwbuild.build(*self.args, log=self.message.emit)
            self.done.emit(True, f"Fertig: {flash} Byte Programm, {ram} Byte Arbeitsspeicher.")
        except fwbuild.BuildError as e:
            if e.output:
                self.message.emit(e.output.strip())
            self.done.emit(False, str(e))
        except Exception as e:  # auch Unerwartetes anzeigen statt ewig zu warten
            self.done.emit(False, f"Übersetzen fehlgeschlagen: {e}")


class BuildDialog(QDialog):
    """Firmware mit Treiberpaketen übersetzen. Angenommen: hexfile gesetzt, oder None = ohne Treiber weiter."""

    def __init__(self, board: BoardType, packages, parent=None):
        super().__init__(parent)
        self.hexfile: str | None = None
        self._target = os.path.join(config_dir(), "firmware_treiber.hex")
        self._thread: _Builder | None = None
        self.ok = False
        self.setWindowTitle("Firmware bauen")

        self.status = _label("Übersetze … das kann eine Minute dauern.")
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(8)
        self.log = QPlainTextEdit()
        self.log.setObjectName("Log")
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(70)

        self.plain_btn = _button("Ohne Treiber aufspielen …", self._plain)
        self.cancel_btn = _button("Abbrechen", self.reject)
        self.next_btn = _button("Weiter zum Aufspielen", self._next, "Primary")
        buttons = QHBoxLayout()
        buttons.addWidget(self.plain_btn)
        buttons.addStretch(1)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.next_btn)

        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(12)
        v.addWidget(_label("Firmware mit Treibern bauen", "DialogTitle"))
        v.addWidget(_label("Treiber: " + ", ".join(p.name for p in packages)))
        for w in (self.status, self.bar, self.log):
            v.addWidget(w)
        v.addLayout(buttons)
        self.next_btn.setEnabled(False)
        fit_dialog(self, 660)
        self.resize(self.width(), min(460, self.maximumHeight()))

        tools = fwbuild.find_toolchain()
        if tools is None:
            self._done(False, "Kein Compiler gefunden. Installiere MegaIO neu oder die Arduino IDE.")
            return
        for b in (self.plain_btn, self.cancel_btn):
            b.setEnabled(False)
        self._thread = _Builder(board.key, tools, packages, self._target, self)
        self._thread.message.connect(self.log.appendPlainText)
        self._thread.done.connect(self._done)
        self._thread.start()

    @property
    def busy(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    def _done(self, ok: bool, message: str):
        if self._thread:
            self._thread.wait()
        self.ok = ok
        self.status.setText(message)
        self.bar.setRange(0, 1)
        self.bar.setValue(int(ok))
        for b in (self.plain_btn, self.cancel_btn):
            b.setEnabled(True)
        self.next_btn.setEnabled(ok)

    def _next(self):
        self.hexfile = self._target
        self.accept()

    def _plain(self):
        self.hexfile = None
        self.accept()

    def reject(self):
        if not self.busy:
            super().reject()

    def closeEvent(self, ev):
        if self.busy:
            ev.ignore()
        else:
            super().closeEvent(ev)
