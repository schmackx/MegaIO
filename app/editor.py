import copy

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDoubleSpinBox,
                               QFormLayout, QHBoxLayout, QKeySequenceEdit, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from .config import (KINDS, OUTPUT_KINDS, PWM_PINS, SWATCHES, AppConfig, Control, Profile,
                     allowed_pins, pin_label)
from .auth import NewPasswordDialog
from .theme import color as theme_color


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
    return lab


class ColorPicker(QWidget):
    changed = Signal(str)

    def __init__(self, color: str):
        super().__init__()
        self.color = color
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(7)
        self.buttons = []
        for c in SWATCHES:
            b = QPushButton()
            b.setFixedSize(28, 28)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, c=c: self.set_color(c))
            b.setProperty("swatch", c)
            self.buttons.append(b)
            h.addWidget(b)
        self.custom = QPushButton("…")
        self.custom.setFixedSize(34, 28)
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
        for b in self.buttons:
            c = b.property("swatch")
            sel = c.lower() == self.color.lower()
            b.setStyleSheet(f"QPushButton {{ background: {c}; border-radius: 14px; padding: 0;"
                            f"border: {'3px solid ' + theme_color('strong') if sel else '1px solid ' + c}; }}")
        custom = self.color.lower() not in [s.lower() for s in SWATCHES]
        self.custom.setStyleSheet(
            f"QPushButton {{ background: {self.color if custom else theme_color('btn')}; padding: 0; border-radius: 8px;"
            f"border: {'3px solid ' + theme_color('strong') if custom else '1px solid ' + theme_color('border')}; }}")


class ControlDialog(QDialog):
    def __init__(self, control: Control, profile: Profile, parent=None, is_new=False):
        super().__init__(parent)
        self.setWindowTitle("Neues Element" if is_new else "Element bearbeiten")
        self.setMinimumWidth(520)
        self.c = copy.deepcopy(control)
        self.profile = profile
        self.orig_id = control.id
        self.deleted = False
        c = self.c

        title = QLabel("Neues Element" if is_new else "Element bearbeiten")
        title.setObjectName("DialogTitle")

        self.name = QLineEdit(c.name)
        self.icon = QLineEdit(c.icon)
        self.icon.setMaxLength(4)
        self.icon.setFixedWidth(70)
        self.icon.setPlaceholderText("💡")
        self.kind = QComboBox()
        for k, v in KINDS.items():
            self.kind.addItem(v, k)
        self.kind.setCurrentIndex(list(KINDS).index(c.kind) if c.kind in KINDS else 0)
        self.pin = QComboBox()
        self.pin.setMinimumWidth(240)
        self.color = ColorPicker(c.color)

        self.on_text = QLineEdit(c.on_text)
        self.off_text = QLineEdit(c.off_text)
        self.on_text.setPlaceholderText("Text bei AN")
        self.off_text.setPlaceholderText("Text bei AUS")

        self.inverted = QCheckBox("Logik invertieren")
        self.inverted.setChecked(c.inverted)
        self.inv_help = _help("")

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
            s.setFixedWidth(110)
        self.unit = QLineEdit(c.unit)
        self.unit.setFixedWidth(70)

        self.failsafe = QComboBox()
        for label, key in (("Ausschalten", "off"), ("Einschalten", "on"), ("Unverändert lassen", "keep")):
            self.failsafe.addItem(label, key)
        self.failsafe.setCurrentIndex(max(0, self.failsafe.findData(c.failsafe)))

        self.restore = QCheckBox("Letzten Zustand beim Start wiederherstellen")
        self.restore.setChecked(c.restore)

        self.group = QLineEdit(c.group)
        self.group.setPlaceholderText("z. B. motor")

        self.hotkey = QKeySequenceEdit(QKeySequence(c.hotkey))
        if hasattr(self.hotkey, "setMaximumSequenceLength"):
            self.hotkey.setMaximumSequenceLength(1)
        le = self.hotkey.findChild(QLineEdit)
        if le:
            le.setPlaceholderText("Taste drücken …")
        clear = QPushButton("✕")
        clear.setFixedWidth(36)
        clear.setToolTip("Taste entfernen")
        clear.clicked.connect(self.hotkey.clear)

        self.w = QSpinBox()
        self.w.setRange(1, profile.columns)
        self.w.setValue(min(c.w, profile.columns))
        self.h = QSpinBox()
        self.h.setRange(1, 4)
        self.h.setValue(c.h)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        form.addRow("Name", _row(self.name, "Symbol", self.icon, stretch=False))
        form.addRow("Typ", _row(self.kind))
        form.addRow("Pin", _row(self.pin))
        form.addRow("Farbe", self.color)
        self.texts_row = _row(self.on_text, self.off_text, stretch=False)
        form.addRow("Beschriftung", self.texts_row)
        self.pulse_row = _row(self.pulse)
        form.addRow("Impulsdauer", self.pulse_row)
        self.pullup_row = self.pullup
        form.addRow("", self.pullup)
        self.scale_row = _row(self.smin, "bis", self.smax, "Einheit", self.unit)
        form.addRow("Skalierung", self.scale_row)
        inv_box = QWidget()
        iv = QVBoxLayout(inv_box)
        iv.setContentsMargins(0, 0, 0, 0)
        iv.setSpacing(2)
        iv.addWidget(self.inverted)
        iv.addWidget(self.inv_help)
        form.addRow("", inv_box)
        self.fs_row = _row(self.failsafe)
        form.addRow("Failsafe", self.fs_row)
        form.addRow("", self.restore)
        self.group_box = QWidget()
        gv = QVBoxLayout(self.group_box)
        gv.setContentsMargins(0, 0, 0, 0)
        gv.setSpacing(2)
        gv.addWidget(self.group)
        gv.addWidget(_help("Gleiche Gruppe = verriegelt, es ist immer nur eines an."))
        form.addRow("Verriegelung", self.group_box)
        self.hotkey_row = _row(self.hotkey, clear, stretch=False)
        form.addRow("Tastenkürzel", self.hotkey_row)
        form.addRow("Größe", _row(self.w, "×", self.h, "Kacheln"))
        self.form = form

        buttons = QHBoxLayout()
        if not is_new:
            delete = QPushButton("Löschen")
            delete.setObjectName("Danger")
            delete.clicked.connect(self._delete)
            buttons.addWidget(delete)
        buttons.addStretch(1)
        cancel = QPushButton("Abbrechen")
        cancel.clicked.connect(self.reject)
        save = QPushButton("Speichern")
        save.setObjectName("Primary")
        save.setDefault(True)
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)

        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(16)
        v.addWidget(title)
        v.addLayout(form)
        v.addLayout(buttons)

        self.kind.currentIndexChanged.connect(self._kind_changed)
        self._kind_changed()
        self.name.setFocus()
        self.name.selectAll()

    def _users(self) -> dict[int, str]:
        return {o.pin: o.name for o in self.profile.controls if o.id != self.orig_id}

    def _kind_changed(self):
        kind = self.kind.currentData()
        current = self.pin.currentData() if self.pin.count() else self.c.pin
        users = self._users()
        self.pin.blockSignals(True)
        self.pin.clear()
        for p in allowed_pins(kind):
            label = pin_label(p)
            if p in PWM_PINS:
                label += "  · PWM"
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
        f = self.form
        f.setRowVisible(self.texts_row, kind != "analog")
        f.setRowVisible(self.pulse_row, kind == "pulse")
        f.setRowVisible(self.pullup_row, kind == "input")
        f.setRowVisible(self.scale_row, kind == "analog")
        f.setRowVisible(self.inverted.parentWidget(), kind != "analog")
        f.setRowVisible(self.fs_row, out)
        f.setRowVisible(self.restore, kind in ("toggle", "pwm"))
        f.setRowVisible(self.group_box, kind in ("toggle", "momentary", "pulse"))
        f.setRowVisible(self.hotkey_row, out)
        self.inv_help.setText(
            "Für Low-aktive Relaismodule: AN = Pin LOW." if out else
            "Für Taster gegen GND mit Pull-up: gedrückt (LOW) = AN.")
        self.adjustSize()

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
                                f"{pin_label(pin)} wird schon von „{users[pin]}“ verwendet.\n"
                                "Bitte einen freien Pin wählen.")
            return
        c = self.c
        c.name = name
        c.icon = self.icon.text().strip()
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
        self.setWindowTitle("Einstellungen")
        self.setMinimumWidth(480)
        title = QLabel("Einstellungen")
        title.setObjectName("DialogTitle")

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
        self.tile_h.setRange(80, 320)
        self.tile_h.setSingleStep(10)
        self.tile_h.setSuffix(" px")
        self.tile_h.setValue(cfg.tile_height)
        self.autoconnect = QCheckBox("Automatisch verbinden, wenn der Arduino angesteckt ist")
        self.autoconnect.setChecked(cfg.autoconnect)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        fs = QWidget()
        fv = QVBoxLayout(fs)
        fv.setContentsMargins(0, 0, 0, 0)
        fv.addWidget(self.timeout)
        fv.addWidget(_help("Ohne Lebenszeichen der App gehen alle Ausgänge\nin ihren Failsafe-Zustand (pro Element einstellbar)."))
        form.addRow("Failsafe nach", fs)
        form.addRow("Spalten (Profil)", _row(self.columns))
        form.addRow("Kachelhöhe", _row(self.tile_h))
        form.addRow("", self.autoconnect)
        password = QPushButton("Passwort ändern …")
        password.setAutoDefault(False)
        password.clicked.connect(self._change_password)
        form.addRow("Admin", _row(password))

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Abbrechen")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("Übernehmen")
        ok.setObjectName("Primary")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)

        v = QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(16)
        v.addWidget(title)
        v.addLayout(form)
        v.addLayout(buttons)

    def _change_password(self):
        # gilt sofort, auch wenn der Dialog danach abgebrochen wird
        if NewPasswordDialog(self.cfg, self).exec() == QDialog.DialogCode.Accepted:
            self.password_changed = True
