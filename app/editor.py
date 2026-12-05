import copy

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout,
                               QKeySequenceEdit, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QSpinBox, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from . import boards
from .auth import NewPasswordDialog
from .config import KINDS, OUTPUT_KINDS, SWATCHES, AppConfig, Control, Profile
from .icons import PICTOGRAMS, import_image, paint_symbol
from .theme import color as theme_color

KIND_HELP = {
    "toggle": "Ein Klick schaltet den Ausgang ein, der nächste wieder aus. Beispiel: Licht.",
    "momentary": "Der Ausgang ist nur an, solange du die Kachel gedrückt hältst. Beispiel: Hupe.",
    "pulse": "Ein Klick schaltet den Ausgang für eine feste Zeit ein, dann von selbst aus. Beispiel: Türöffner.",
    "pwm": "Stufenlos von 0 bis 100 % mit Schieberegler. Beispiel: LED-Streifen dimmen. Geht nur an PWM-Pins.",
    "input": "Zeigt an, ob an einem Pin ein Signal anliegt. Beispiel: Taster, Endschalter, Bewegungsmelder.",
    "analog": "Misst eine Spannung von 0 bis 5 V. Beispiel: Drehregler (Poti), Temperatur- oder Lichtsensor.",
}

FAILSAFE_HELP = {
    "off": "Reißt die Verbindung zum PC ab (Kabel gezogen, PC abgestürzt, App geschlossen), "
           "schaltet der Arduino diesen Ausgang von selbst AUS. Das ist meistens die sichere Wahl.",
    "on": "Reißt die Verbindung zum PC ab, schaltet der Arduino diesen Ausgang von selbst EIN. "
          "Sinnvoll z. B. für eine Kühlung oder Notbeleuchtung.",
    "keep": "Reißt die Verbindung zum PC ab, bleibt der Ausgang so, wie er gerade ist. "
            "Vorsicht: Ein laufender Motor läuft dann weiter.",
}


def _row(*widgets, stretch=True) -> QWidget:
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(8)
    for x in widgets:
        h.addWidget(x) if isinstance(x, QWidget) else h.addWidget(QLabel(x))
    if stretch:
        h.addStretch(1)
    return w


def _help(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Help")
    lab.setWordWrap(True)
    return lab


def _explained(widget: QWidget, help_label: QLabel | str) -> QWidget:
    """Eingabefeld mit Erklärung darunter."""
    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(3)
    v.addWidget(widget)
    v.addWidget(help_label if isinstance(help_label, QLabel) else _help(help_label))
    return box


def _form() -> tuple[QWidget, QFormLayout]:
    page = QWidget()
    form = QFormLayout(page)
    form.setContentsMargins(0, 14, 0, 6)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setHorizontalSpacing(14)
    form.setVerticalSpacing(12)
    return page, form


def symbol_pixmap(symbol: str, size: int = 28) -> QPixmap:
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    pm.setDevicePixelRatio(2)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint_symbol(p, pm.rect().toRectF().adjusted(0, 0, -size, -size), symbol, theme_color("text"))
    p.end()
    return pm


class ColorPicker(QWidget):
    changed = Signal(str)

    def __init__(self, color: str):
        super().__init__()
        self.color = color
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        self.buttons = []
        for c in SWATCHES:
            b = QPushButton()
            b.setFixedSize(28, 28)
            b.setAutoDefault(False)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, c=c: self.set_color(c))
            b.setProperty("swatch", c)
            self.buttons.append(b)
            h.addWidget(b)
        self.custom = QPushButton("…")
        self.custom.setFixedSize(34, 28)
        self.custom.setAutoDefault(False)
        self.custom.setToolTip("Eigene Farbe")
        self.custom.clicked.connect(self._pick)
        h.addWidget(self.custom)
        h.addStretch(1)
        self._refresh()

    def _pick(self):
        c = QColorDialog.getColor(QColor(self.color), self, "Farbe wählen")
        if c.isValid():
            self.set_color(c.name())

    def set_color(self, c: str):
        self.color = c
        self._refresh()
        self.changed.emit(c)

    def _refresh(self):
        def style(bg: str, selected: bool) -> str:
            border = "3px solid " + theme_color("strong") if selected else "1px solid " + theme_color("border")
            return f"QPushButton {{ background: {bg}; border: {border}; border-radius: 3px; padding: 0; }}"

        for b in self.buttons:
            c = b.property("swatch")
            b.setStyleSheet(style(c, c.lower() == self.color.lower()))
        custom = self.color.lower() not in [s.lower() for s in SWATCHES]
        self.custom.setStyleSheet(style(self.color if custom else theme_color("btn"), custom))


class SymbolDialog(QDialog):
    """Piktogramm auswählen, eigenes Bild laden oder Emoji eintippen."""

    COLUMNS = 7

    def __init__(self, symbol: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Symbol wählen")
        self.symbol = symbol
        title = QLabel("Symbol wählen")
        title.setObjectName("DialogTitle")

        grid = QGridLayout()
        grid.setSpacing(4)
        for i, (key, (label, _)) in enumerate(PICTOGRAMS.items()):
            b = QToolButton()
            b.setCheckable(True)
            b.setChecked(symbol == "pic:" + key)
            b.setToolTip(label)
            b.setIcon(symbol_pixmap("pic:" + key))
            b.setIconSize(QSize(28, 28))
            b.setFixedSize(52, 46)
            b.clicked.connect(lambda _=False, s="pic:" + key: self._take(s))
            grid.addWidget(b, i // self.COLUMNS, i % self.COLUMNS)

        own = QPushButton("Eigenes Bild laden …")
        own.setAutoDefault(False)
        own.clicked.connect(self._load)
        none = QPushButton("Kein Symbol")
        none.setAutoDefault(False)
        none.clicked.connect(lambda: self._take(""))

        self.text = QLineEdit("" if symbol.startswith(("pic:", "img:")) else symbol)
        self.text.setMaxLength(4)
        self.text.setFixedWidth(80)
        use = QPushButton("Übernehmen")
        use.setDefault(True)
        use.clicked.connect(lambda: self._take(self.text.text().strip()))
        cancel = QPushButton("Abbrechen")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)

        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(12)
        v.addWidget(title)
        v.addLayout(grid)
        v.addWidget(_row(own, none))
        v.addWidget(_help("Eigene Bilder: PNG, JPG, SVG, BMP, GIF oder ICO. Am besten quadratisch mit "
                          "durchsichtigem Hintergrund."))
        v.addWidget(_row("Oder Emoji / Kurztext:", self.text, use))
        v.addWidget(_row(cancel))

    def _take(self, symbol: str):
        self.symbol = symbol
        self.accept()

    def _load(self):
        path, _ = QFileDialog.getOpenFileName(self, "Bild wählen", "",
                                              "Bilder (*.png *.jpg *.jpeg *.svg *.bmp *.gif *.ico)")
        if not path:
            return
        try:
            symbol = import_image(path)
        except OSError as e:
            QMessageBox.warning(self, "Bild laden", f"Das Bild konnte nicht gespeichert werden:\n{e}")
            return
        if symbol is None:
            QMessageBox.warning(self, "Bild laden", "Diese Datei ist kein lesbares Bild.")
            return
        self._take(symbol)


class SymbolButton(QPushButton):
    def __init__(self, symbol: str):
        super().__init__()
        self.symbol = symbol
        self.setAutoDefault(False)
        self.setIconSize(QSize(22, 22))
        self.clicked.connect(self._choose)
        self._refresh()

    def _choose(self):
        dlg = SymbolDialog(self.symbol, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.symbol = dlg.symbol
            self._refresh()

    def _refresh(self):
        if self.symbol:
            self.setIcon(symbol_pixmap(self.symbol, 22))
            self.setText("Ändern …")
        else:
            self.setIcon(QPixmap())
            self.setText("Wählen …")


class ControlDialog(QDialog):
    def __init__(self, control: Control, profile: Profile, parent=None, is_new=False):
        super().__init__(parent)
        heading = "Neues Element" if is_new else "Element bearbeiten"
        self.setWindowTitle(heading)
        self.setMinimumWidth(640)
        self.c = copy.deepcopy(control)
        self.profile = profile
        self.board = boards.get(profile.board)
        self.orig_id = control.id
        self.deleted = False
        c = self.c

        title = QLabel(heading)
        title.setObjectName("DialogTitle")

        # ---- Richtung: das Wichtigste zuerst
        self.out_btn = QPushButton("AUSGANG  →\nDer Arduino schaltet etwas: LED, Relais, Motor")
        self.in_btn = QPushButton("←  EINGANG\nDer Arduino liest etwas: Taster, Sensor, Poti")
        group = QButtonGroup(self)
        for b in (self.out_btn, self.in_btn):
            b.setObjectName("Segment")
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setMinimumHeight(52)
            group.addButton(b)
        (self.out_btn if c.kind in OUTPUT_KINDS else self.in_btn).setChecked(True)
        direction = _row(self.out_btn, self.in_btn, stretch=False)

        self.kind = QComboBox()
        self.kind_help = _help("")
        self.pin = QComboBox()
        self.pin.setMinimumWidth(260)
        self.pin_help = _help("")
        self.name = QLineEdit(c.name)
        self.icon = SymbolButton(c.icon)
        self.color = ColorPicker(c.color)

        self.on_text = QLineEdit(c.on_text)
        self.off_text = QLineEdit(c.off_text)
        self.on_text.setPlaceholderText("Text bei AN")
        self.off_text.setPlaceholderText("Text bei AUS")

        self.pulse = QSpinBox()
        self.pulse.setRange(10, 600000)
        self.pulse.setSingleStep(100)
        self.pulse.setSuffix(" ms")
        self.pulse.setValue(c.pulse_ms)

        self.pullup = QCheckBox("Internen Pull-up einschalten")
        self.pullup.setChecked(c.pullup)

        self.smin = QDoubleSpinBox()
        self.smax = QDoubleSpinBox()
        for s, v in ((self.smin, c.scale_min), (self.smax, c.scale_max)):
            s.setRange(-1e6, 1e6)
            s.setDecimals(2)
            s.setValue(v)
            s.setFixedWidth(100)
        self.unit = QLineEdit(c.unit)
        self.unit.setFixedWidth(70)

        self.inverted = QCheckBox("Logik invertieren")
        self.inverted.setChecked(c.inverted)
        self.inv_help = _help("")

        page1, f1 = _form()
        f1.addRow(direction)
        self.kind_row = _explained(_row(self.kind), self.kind_help)
        f1.addRow("Art", self.kind_row)
        f1.addRow("Anschluss (Pin)", _explained(_row(self.pin), self.pin_help))
        f1.addRow("Name", self.name)
        f1.addRow("Symbol", _row(self.icon))
        f1.addRow("Farbe", self.color)
        self.texts_row = _row(self.on_text, self.off_text, stretch=False)
        f1.addRow("Beschriftung", self.texts_row)
        self.pulse_row = _explained(_row(self.pulse), "So lange bleibt der Ausgang nach einem Klick an. "
                                                      "1000 ms = 1 Sekunde.")
        f1.addRow("Impulsdauer", self.pulse_row)
        self.pullup_row = _explained(self.pullup, "Zieht den offenen Pin intern auf 5 V. Dann reicht ein Taster "
                                                  "zwischen Pin und GND, ohne zusätzlichen Widerstand.")
        f1.addRow("", self.pullup_row)
        self.scale_row = _explained(
            _row(self.smin, "bis", self.smax, "Einheit", self.unit),
            "Rechnet die Messung um: 0 V ergibt den ersten Wert, 5 V den zweiten. Beispiel: 0 bis 100, Einheit %.")
        f1.addRow("Anzeigebereich", self.scale_row)
        self.inv_row = _explained(self.inverted, self.inv_help)
        f1.addRow("", self.inv_row)

        # ---- Verhalten
        self.failsafe = QComboBox()
        for label, key in (("Ausschalten", "off"), ("Einschalten", "on"), ("Unverändert lassen", "keep")):
            self.failsafe.addItem(label, key)
        self.failsafe.setCurrentIndex(max(0, self.failsafe.findData(c.failsafe)))
        self.fs_help = _help("")
        self.failsafe.currentIndexChanged.connect(
            lambda _: self.fs_help.setText(FAILSAFE_HELP[self.failsafe.currentData()]))
        self.fs_help.setText(FAILSAFE_HELP[self.failsafe.currentData()])

        self.restore = QCheckBox("Letzten Zustand beim Verbinden wiederherstellen")
        self.restore.setChecked(c.restore)

        self.group = QLineEdit(c.group)
        self.group.setPlaceholderText("z. B. motor")

        self.hotkey = QKeySequenceEdit(QKeySequence(c.hotkey))
        if hasattr(self.hotkey, "setMaximumSequenceLength"):
            self.hotkey.setMaximumSequenceLength(1)
        le = self.hotkey.findChild(QLineEdit)
        if le:
            le.setPlaceholderText("Taste drücken …")
        clear = QPushButton("Entfernen")
        clear.setAutoDefault(False)
        clear.clicked.connect(self.hotkey.clear)

        self.w = QSpinBox()
        self.w.setRange(1, profile.columns)
        self.w.setValue(min(c.w, profile.columns))
        self.h = QSpinBox()
        self.h.setRange(1, 4)
        self.h.setValue(c.h)

        page2, f2 = _form()
        self.fs_row = _explained(_row(self.failsafe), self.fs_help)
        f2.addRow("Bei Verbindungsverlust\n(Failsafe)", self.fs_row)
        self.restore_row = _explained(self.restore, "War der Ausgang beim letzten Mal an, schaltet die App ihn "
                                                    "nach dem Verbinden wieder ein.")
        f2.addRow("", self.restore_row)
        self.group_row = _explained(self.group, "Verriegelung: Von allen Elementen mit demselben Gruppennamen ist "
                                                "immer nur eines an. Beispiel: Motor links und Motor rechts. "
                                                "Leer lassen, wenn nicht gebraucht.")
        f2.addRow("Verriegelungsgruppe", self.group_row)
        self.hotkey_row = _explained(_row(self.hotkey, clear, stretch=False),
                                     "Mit dieser Taste am PC bedienst du das Element ohne Maus.")
        f2.addRow("Tastenkürzel", self.hotkey_row)
        f2.addRow("Kachelgröße", _explained(_row(self.w, "breit ×", self.h, "hoch"),
                                            "So viele Felder im Raster belegt die Kachel."))
        self.f1, self.f2 = f1, f2

        tabs = QTabWidget()
        tabs.addTab(page1, "Anschluss && Aussehen")
        tabs.addTab(page2, "Verhalten")

        buttons = QHBoxLayout()
        if not is_new:
            delete = QPushButton("Löschen")
            delete.setObjectName("Danger")
            delete.setAutoDefault(False)
            delete.clicked.connect(self._delete)
            buttons.addWidget(delete)
        buttons.addStretch(1)
        cancel = QPushButton("Abbrechen")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        save = QPushButton("Speichern")
        save.setObjectName("Primary")
        save.setDefault(True)
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)

        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(12)
        v.addWidget(title)
        v.addWidget(tabs)
        v.addLayout(buttons)

        self._fill_kinds(c.kind)
        group.buttonClicked.connect(lambda _: self._fill_kinds(None))
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.pin.currentIndexChanged.connect(self._pin_changed)
        self.name.setFocus()
        self.name.selectAll()

    def _users(self) -> dict[int, str]:
        return {o.pin: o.name for o in self.profile.controls if o.id != self.orig_id}

    def _fill_kinds(self, select: str | None):
        output = self.out_btn.isChecked()
        self.kind.blockSignals(True)
        self.kind.clear()
        for k, label in KINDS.items():
            if (k in OUTPUT_KINDS) == output:
                self.kind.addItem(label, k)
        self.kind.setCurrentIndex(max(0, self.kind.findData(select)))
        self.kind.blockSignals(False)
        self._kind_changed()

    def _kind_changed(self):
        kind = self.kind.currentData()
        current = self.pin.currentData() if self.pin.count() else self.c.pin
        users = self._users()
        self.pin.blockSignals(True)
        self.pin.clear()
        for p in self.board.allowed_pins(kind):
            label = self.board.pin_label(p)
            note = self.board.pin_note(p)
            if note:
                label += f"  · {note}"
            if p in users:
                label += f"   (belegt: {users[p]})"
            self.pin.addItem(label, p)
        idx = self.pin.findData(current)
        if idx < 0:
            free = [i for i in range(self.pin.count()) if self.pin.itemData(i) not in users]
            idx = free[0] if free else 0
        self.pin.setCurrentIndex(idx)
        self.pin.blockSignals(False)

        out = kind in OUTPUT_KINDS
        self.f1.setRowVisible(self.texts_row, kind != "analog")
        self.f1.setRowVisible(self.pulse_row, kind == "pulse")
        self.f1.setRowVisible(self.pullup_row, kind == "input")
        self.f1.setRowVisible(self.scale_row, kind == "analog")
        self.f1.setRowVisible(self.inv_row, kind != "analog")
        self.f2.setRowVisible(self.fs_row, out)
        self.f2.setRowVisible(self.restore_row, kind in ("toggle", "pwm"))
        self.f2.setRowVisible(self.group_row, kind in ("toggle", "momentary", "pulse"))
        self.f2.setRowVisible(self.hotkey_row, out)
        self.kind_help.setText(KIND_HELP[kind])
        self.inv_help.setText(
            "Für Relaismodule, die bei LOW schalten (die meisten blauen Module): AN in der App = Pin LOW." if out else
            "Dreht die Anzeige um. Bei einem Taster gegen GND mit Pull-up: gedrückt = AN.")
        self._pin_changed()

    def _pin_changed(self):
        p = self.pin.currentData()
        if p is None:
            return
        label = self.board.pin_label(p)
        out = self.kind.currentData() in OUTPUT_KINDS
        text = (f"Schließe das Gerät am {self.board.name} an Pin {label} und GND an. Ein Pin liefert nur ca. 20 mA – "
                "größere Lasten über ein Relais- oder MOSFET-Modul." if out else
                f"Schließe den Sensor oder Taster am {self.board.name} an Pin {label} an (höchstens 5 V).")
        if p in (self.board.sda, self.board.scl):
            text += " Dieser Pin wird auch für I²C gebraucht."
        self.pin_help.setText(text)

    def _delete(self):
        if QMessageBox.question(self, "Löschen", f"„{self.c.name}“ wirklich löschen?") == QMessageBox.StandardButton.Yes:
            self.deleted = True
            self.accept()

    def _save(self):
        name = self.name.text().strip()
        if not name:
            QMessageBox.warning(self, "Name fehlt", "Bitte gib dem Element einen Namen.")
            return
        pin = self.pin.currentData()
        users = self._users()
        if pin in users:
            QMessageBox.warning(self, "Pin belegt",
                                f"{self.board.pin_label(pin)} wird schon von „{users[pin]}“ verwendet.\n"
                                "Bitte einen freien Pin wählen.")
            return
        c = self.c
        c.name = name
        c.icon = self.icon.symbol
        c.kind = self.kind.currentData()
        c.pin = pin
        c.color = self.color.color
        c.on_text = self.on_text.text().strip()
        c.off_text = self.off_text.text().strip()
        c.inverted = self.inverted.isChecked()
        c.pulse_ms = self.pulse.value()
        c.pullup = self.pullup.isChecked()
        c.scale_min = self.smin.value()
        c.scale_max = self.smax.value()
        c.unit = self.unit.text().strip()
        c.failsafe = self.failsafe.currentData()
        c.restore = self.restore.isChecked()
        c.group = self.group.text().strip()
        c.hotkey = self.hotkey.keySequence().toString()
        c.w = self.w.value()
        c.h = self.h.value()
        self.accept()


class SettingsDialog(QDialog):
    def __init__(self, cfg: AppConfig, profile: Profile, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.password_changed = False
        self.flash_requested = False
        self.setWindowTitle("Einstellungen")
        self.setMinimumWidth(600)
        title = QLabel("Einstellungen")
        title.setObjectName("DialogTitle")

        self.board = QComboBox()
        for key, b in boards.BOARDS.items():
            self.board.addItem(b.name, key)
        self.board.setCurrentIndex(max(0, self.board.findData(profile.board)))
        flash = QPushButton("Firmware aufspielen …")
        flash.setAutoDefault(False)
        flash.clicked.connect(self._flash)

        self.timeout = QSpinBox()
        self.timeout.setRange(0, 60000)
        self.timeout.setSingleStep(500)
        self.timeout.setSuffix(" ms")
        self.timeout.setSpecialValueText("Aus")
        self.timeout.setValue(cfg.timeout_ms)
        self.columns = QSpinBox()
        self.columns.setRange(1, 12)
        self.columns.setValue(profile.columns)
        self.tile_h = QSpinBox()
        self.tile_h.setRange(100, 320)
        self.tile_h.setSingleStep(10)
        self.tile_h.setSuffix(" px")
        self.tile_h.setValue(cfg.tile_height)
        self.autoconnect = QCheckBox("Automatisch verbinden, wenn der Arduino angesteckt ist")
        self.autoconnect.setChecked(cfg.autoconnect)

        page, form = _form()
        form.addRow("Arduino-Typ", _explained(
            _row(self.board, flash),
            "Gilt für dieses Profil. Danach richten sich die auswählbaren Pins und die Firmware."))
        form.addRow("Failsafe nach", _explained(
            _row(self.timeout),
            "Die App meldet sich alle 500 ms beim Arduino. Bleibt das länger als diese Zeit aus (Kabel gezogen, "
            "PC abgestürzt), gehen die Ausgänge in den Zustand, den du beim Element unter „Verhalten“ gewählt "
            "hast. „Aus“ schaltet diesen Schutz ab."))
        form.addRow("Spalten (Profil)", _explained(_row(self.columns), "Breite des Kachelrasters."))
        form.addRow("Kachelhöhe", _row(self.tile_h))
        form.addRow("", self.autoconnect)
        password = QPushButton("Passwort ändern …")
        password.setAutoDefault(False)
        password.clicked.connect(self._change_password)
        form.addRow("Admin", _row(password))

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Abbrechen")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Speichern")
        ok.setObjectName("Primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)

        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(12)
        v.addWidget(title)
        v.addWidget(page)
        v.addLayout(buttons)

    def _flash(self):
        # Erst die Einstellungen übernehmen, danach öffnet das Hauptfenster den Aufspiel-Dialog
        self.flash_requested = True
        self.accept()

    def _change_password(self):
        # gilt sofort, auch wenn der Dialog danach abgebrochen wird
        if NewPasswordDialog(self.cfg, self).exec() == QDialog.DialogCode.Accepted:
            self.password_changed = True
