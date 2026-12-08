"""Funk (LoRa, SX1262 des Heltec V3): Einrichten, Mitlesen, Textnachrichten senden.

Die Firmware sendet erst nach "LORA CFG" und erlaubt nur 868,0–868,6 MHz, höchstens 14 dBm und 1 % Sendezeit.
Der Dialog lässt Senden und Einrichten erst zu, wenn bestätigt ist, dass eine Antenne angeschlossen ist.
"""
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QPushButton, QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from . import i2c
from .config import Profile
from .serial_link import SerialLink
from .ui import FitScroll, fit_dialog

DEFAULTS = {"khz": 868100, "bw": 125, "sf": 7, "cr": 5, "dbm": 14}
BANDWIDTHS = (125, 250, 500)


def settings(profile: Profile) -> dict:
    """Einstellungen des Profils, jeder Wert in den erlaubten Grenzen."""
    raw = profile.lora if isinstance(profile.lora, dict) else {}
    out = dict(DEFAULTS)
    for key, (lo, hi) in {"khz": (868000, 868600), "sf": (5, 12), "cr": (5, 8), "dbm": (-9, 14)}.items():
        try:
            out[key] = min(max(int(raw.get(key, out[key])), lo), hi)
        except (TypeError, ValueError):
            pass
    out["bw"] = raw.get("bw") if raw.get("bw") in BANDWIDTHS else DEFAULTS["bw"]
    return out


def _described(widget: QWidget, text: str) -> QWidget:
    """Eingabefeld mit Erklärung darunter (auch als Tooltip)."""
    widget.setToolTip(text)
    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(3)
    v.addWidget(widget)
    lab = QLabel(text)
    lab.setObjectName("Help")
    lab.setWordWrap(True)
    v.addWidget(lab)
    return box


HOWTO = ("So geht's: 1. Antenne anschließen und den Haken setzen. 2. Auf beiden Boards dieselben Werte einstellen "
         "und „Einschalten“ klicken. 3. Unten eine Nachricht eintippen und „Senden“ klicken (oder Enter). "
         "Gesendetes steht mit → im Fenster, Empfangenes mit ← samt Signalstärke. Zum Empfangen musst du nichts "
         "tun, solange der Funk an ist.")


class LoraDialog(QDialog):
    def __init__(self, link: SerialLink, profile: Profile, on_change, parent=None):
        super().__init__(parent)
        self.link, self.profile, self.on_change = link, profile, on_change
        self.running = False
        self.setWindowTitle("Funk (LoRa)")
        title = QLabel("Funk (LoRa)")
        title.setObjectName("DialogTitle")
        info = QLabel("Nie ohne angeschlossene Antenne senden – der Funkbaustein kann sonst Schaden nehmen. "
                      "Die Firmware erlaubt nur 868,0–868,6 MHz mit höchstens 14 dBm und begrenzt die Sendezeit auf "
                      "1 % (so sieht es dieses Unterband in Europa vor; die Verantwortung für die Regeln deines Landes "
                      "bleibt bei dir). Nach dem Trennen oder bei Failsafe ist der Funk wieder aus.")
        info.setObjectName("Info")
        info.setWordWrap(True)
        howto = QLabel(HOWTO)
        howto.setObjectName("Help")
        howto.setWordWrap(True)
        self.antenna = QCheckBox("Antenne ist angeschlossen")

        s = settings(profile)
        self.freq = QDoubleSpinBox()
        self.freq.setRange(868.0, 868.6)
        self.freq.setDecimals(3)
        self.freq.setSingleStep(0.1)
        self.freq.setSuffix(" MHz")
        self.freq.setValue(s["khz"] / 1000)
        self.bw = QComboBox()
        for b in BANDWIDTHS:
            self.bw.addItem(f"{b} kHz", b)
        self.bw.setCurrentIndex(BANDWIDTHS.index(s["bw"]))
        self.sf = QSpinBox()
        self.sf.setRange(5, 12)
        self.sf.setPrefix("SF ")
        self.sf.setValue(s["sf"])
        self.cr = QSpinBox()
        self.cr.setRange(5, 8)
        self.cr.setPrefix("4/")
        self.cr.setValue(s["cr"])
        self.power = QSpinBox()
        self.power.setRange(-9, 14)
        self.power.setSuffix(" dBm")
        self.power.setValue(s["dbm"])

        form = QFormLayout()
        form.addRow("Frequenz", _described(
            self.freq, "Auf welcher Frequenz gefunkt wird. Sender und Empfänger müssen genau dieselbe haben. "
                       "Erlaubt sind 868,0–868,6 MHz."))
        form.addRow("Bandbreite", _described(
            self.bw, "Breite des Funkkanals. Schmal (125 kHz) hat mehr Reichweite, breit ist schneller. "
                     "Muss auf beiden Boards gleich sein."))
        form.addRow("Spreizfaktor", _described(
            self.sf, "SF 7 ist schnell und kurz, SF 12 sehr langsam mit der größten Reichweite. Jede Stufe macht die "
                     "Übertragung etwa doppelt so lang und braucht mehr der erlaubten Sendezeit (1 %). "
                     "Muss auf beiden Boards gleich sein."))
        form.addRow("Kodierrate", _described(
            self.cr, "Fehlerschutz von 4/5 (wenig) bis 4/8 (viel). Mehr Schutz hilft bei Störungen, "
                     "verlängert aber die Sendezeit. Muss auf beiden Boards gleich sein."))
        form.addRow("Sendeleistung", _described(
            self.power, "Wie stark gesendet wird, höchstens 14 dBm. Mehr Leistung bringt mehr Reichweite; "
                        "nur dieses Board sendet damit, der Empfänger muss nichts einstellen."))

        self.start_btn = QPushButton("Einschalten")
        self.start_btn.setObjectName("Primary")
        self.start_btn.setAutoDefault(False)
        self.start_btn.clicked.connect(self._start)
        self.stop_btn = QPushButton("Ausschalten")
        self.stop_btn.setAutoDefault(False)
        self.stop_btn.clicked.connect(lambda: self.link.send("LORA OFF"))
        self.save_btn = QPushButton("Für die Logik speichern")
        self.save_btn.setAutoDefault(False)
        self.save_btn.setToolTip("Speichert diese Einstellung auf dem Board. Die Funk-Bausteine der Logik benutzen "
                                 "sie nach jedem Einschalten, auch ohne PC.")
        self.save_btn.clicked.connect(lambda: self._start(save=True))
        self.state = QLabel("Aus")
        row = QHBoxLayout()
        row.addWidget(self.start_btn)
        row.addWidget(self.stop_btn)
        row.addStretch(1)
        self.state.setWordWrap(True)

        self.log = QPlainTextEdit()
        self.log.setObjectName("Log")
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(110)
        self.text = QLineEdit()
        self.text.setMaxLength(120)
        self.text.setPlaceholderText("Nachricht (höchstens 120 Zeichen)")
        self.text.returnPressed.connect(self._send)
        self.send_btn = QPushButton("Senden")
        self.send_btn.setAutoDefault(False)
        self.send_btn.clicked.connect(self._send)
        send_row = QHBoxLayout()
        send_row.addWidget(self.text, 1)
        send_row.addWidget(self.send_btn)

        close = QPushButton("Schließen")
        close.setAutoDefault(False)
        close.clicked.connect(self.close)
        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(10)
        for w in (title, info, howto, self.antenna):
            v.addWidget(w)
        v.addLayout(form)
        v.addLayout(row)
        v.addWidget(self.save_btn)
        v.addWidget(self.state)
        v.addWidget(self.log, 1)
        v.addLayout(send_row)
        v.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        for lab in body.findChildren(QLabel):  # umbrechende Texte sollen das Fenster nicht verbreitern
            if lab.wordWrap():
                lab.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(FitScroll(body))
        fit_dialog(self, 560)

        link.lora_rx.connect(self._rx)
        link.lora_event.connect(self._event)
        link.closed.connect(self._link_closed)
        self.antenna.toggled.connect(self._update)
        self._update()
        if link.is_ready:
            link.send("LORA INFO")

    # ------------------------------------------------------------------ Zustand
    def _update(self):
        ready = self.link.is_ready
        ok = ready and self.antenna.isChecked()
        for w in (self.freq, self.bw, self.sf, self.cr, self.power):
            w.setEnabled(not self.running)
        self.start_btn.setEnabled(ok and not self.running)
        self.save_btn.setEnabled(ok)
        self.stop_btn.setEnabled(ready and self.running)
        self.text.setEnabled(ok and self.running)
        self.send_btn.setEnabled(ok and self.running)
        if not ready:
            self.state.setText("Nicht verbunden")
        elif not self.running:
            self.state.setText("Aus")

    def _add(self, line: str):
        self.log.appendPlainText(f"{time.strftime('%H:%M:%S')}  {line}")

    def _link_closed(self, _reason: str):
        self.running = False
        self._update()

    # ------------------------------------------------------------------ Befehle
    def _start(self, save: bool = False):
        if not self.antenna.isChecked():
            return
        khz = round(self.freq.value() * 1000)
        self.profile.lora = {"khz": khz, "bw": self.bw.currentData(), "sf": self.sf.value(), "cr": self.cr.value(),
                             "dbm": self.power.value()}
        self.on_change()
        self.link.send(f"LORA {'SAVE' if save else 'CFG'} {khz} {self.bw.currentData()} {self.sf.value()} "
                       f"{self.cr.value()} {self.power.value()}")
        self.link.send("LORA LISTEN 1")

    def _send(self):
        text = i2c.device_text(self.text.text()).strip()
        if not (text and self.running and self.antenna.isChecked()):
            return
        self.link.send(f"LORA TX {text}")
        self._add(f"→ {text}")
        self.text.clear()

    # ------------------------------------------------------------------ Meldungen
    def _rx(self, rssi: int, snr: int, text: str):
        self._add(f"← {text}   ({rssi} dBm, SNR {snr / 10:.1f} dB)")

    def _event(self, kind: str, rest: str):
        if kind == "OK":
            self._add("Funk eingerichtet")
        elif kind == "ERR":
            self._add(f"Fehler: {rest}")
        elif kind == "WAIT":
            self._add(f"Sendepause (1 % Sendezeit): noch {int(rest or 0) / 1000:.0f} s")
        elif kind == "TXOK":
            self._add(f"gesendet ({rest} ms Sendezeit)")
        elif kind == "INFO":
            p = rest.split()
            if len(p) >= 7:
                self.running = p[0] == "1" and p[1] == "1"
                if p[0] == "1":
                    self.state.setText(f"An: {int(p[2]) / 1000:.3f} MHz, SF{p[4]}, {p[3]} kHz, {p[6]} dBm"
                                       + ("" if p[1] == "1" else " (Empfang aus)"))
                else:
                    self.state.setText("Aus")
                self._update()

    def done(self, result):
        self.link.lora_rx.disconnect(self._rx)
        self.link.lora_event.disconnect(self._event)
        self.link.closed.disconnect(self._link_closed)
        if self.running and self.link.is_ready:
            self.link.send("LORA OFF")  # beim Schließen nicht heimlich weiter funken
        super().done(result)
