import copy

from PySide6.QtCore import QEvent, QMimeData, QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDialog,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout,
                               QKeySequenceEdit, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QSpinBox, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from . import boards, drivers, i2c
from .auth import NewPasswordDialog
from .config import (I2C_KINDS, INPUT_KINDS, KINDS, NO_PIN_KINDS, OUTPUT_KINDS, SOFT_KINDS, SOFT_SLOTS,
                     SWATCHES, AppConfig, Control, Profile)
from .logic import uses_clock
from .icons import PICTOGRAMS, import_image, paint_symbol
from .theme import color as theme_color
from .ui import FitScroll, fit_dialog

KIND_HELP = {
    "toggle": "Ein Klick schaltet den Ausgang ein, der nächste wieder aus. Beispiel: Licht.",
    "momentary": "Der Ausgang ist nur an, solange du die Kachel gedrückt hältst. Beispiel: Hupe.",
    "pulse": "Ein Klick schaltet den Ausgang für eine feste Zeit ein, dann von selbst aus. Beispiel: Türöffner.",
    "pwm": "Stufenlos von 0 bis 100 % mit Schieberegler. Beispiel: LED-Streifen dimmen. Geht nur an PWM-Pins.",
    "input": "Zeigt an, ob an einem Pin ein Signal anliegt. Beispiel: Taster, Endschalter, Bewegungsmelder.",
    "analog": "Misst eine Spannung von 0 bis 5 V. Beispiel: Drehregler (Poti), Temperatur- oder Lichtsensor.",
    "lcd": "Zeichendisplay (HD44780) mit I²C-Adapter auf der Rückseite, 4×20 oder 2×16 Zeichen.",
    "oled": "Kleines OLED mit 128×64 Pixel (Treiber SSD1306 oder SSD1315), 8 Zeilen zu 21 Zeichen.",
    "rfid": "NFC/RFID-Modul PN532, auf I²C umgestellt. Zeigt die Nummer (UID) der aufgelegten Karte.",
    "module": "Ein anderes I²C-Modul, für das du ein Treiberpaket hinzugefügt hast. Die Kachel zeigt einen "
              "Messwert, den du auch auf Displays anzeigen kannst. Nur Mega 2560; in der Logik nicht nutzbar.",
    "vswitch": "Schalter nur in der App, ohne Pin und Kabel. Seinen Zustand liest du in der Logik mit dem "
               "Baustein „Software-Eingang“. Beispiel: „Automatik EIN“.",
    "vbutton": "Taster nur in der App, ohne Pin und Kabel: TRUE, solange du die Kachel gedrückt hältst. In der "
               "Logik mit dem Baustein „Software-Eingang“. Beispiel: „Quittieren“ oder „Start“.",
}

SOFT_FAILSAFE_HELP = {
    "off": "Reißt die Verbindung zum PC ab, sieht die Logik den Schalter als AUS.",
    "on": "Reißt die Verbindung zum PC ab, sieht die Logik den Schalter als EIN. Das gilt auch, wenn der "
          "Arduino ohne PC eingeschaltet wird.",
    "keep": "Reißt die Verbindung zum PC ab, behält der Schalter seinen Zustand, bis der Arduino stromlos wird.",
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
        symbols = QWidget()
        symbols.setLayout(grid)
        grid.setContentsMargins(0, 0, 0, 0)
        v.addWidget(FitScroll(symbols), 1)
        v.addWidget(_row(own, none))
        v.addWidget(_help("Eigene Bilder: PNG, JPG, SVG, BMP, GIF oder ICO. Am besten quadratisch mit "
                          "durchsichtigem Hintergrund."))
        v.addWidget(_row("Oder Emoji / Kurztext:", self.text, use))
        v.addWidget(_row(cancel))
        fit_dialog(self, 440)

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


class Chip(QPushButton):
    """Platzhalter zum Ziehen in eine Displayzeile (oder anklicken: kommt in die zuletzt benutzte Zeile)."""

    inserted = Signal(str)

    def __init__(self, label: str, token: str, tip: str):
        super().__init__(label)
        self.token = token
        self.setAutoDefault(False)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip(f"{tip}\nIn eine Zeile ziehen oder anklicken. Eingefügt wird {token}")
        self._press: QPoint | None = None

    def mousePressEvent(self, ev):
        self._press = ev.position().toPoint()
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        if self._press is not None and (ev.position().toPoint() - self._press).manhattanLength() > 8:
            self._press = None
            self.setDown(False)
            mime = QMimeData()
            mime.setText(self.token)
            drag = QDrag(self)
            drag.setMimeData(mime)
            drag.setPixmap(self.grab())
            drag.exec(Qt.DropAction.CopyAction)
            return
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        if self._press is not None:  # nicht gezogen = angeklickt
            self.inserted.emit(self.token)
        self._press = None
        super().mouseReleaseEvent(ev)


class DisplayLines(QWidget):
    """Eine Eingabezeile je Displayzeile mit Längenprüfung und Lauftext."""

    def __init__(self, c: Control, profile: Profile):
        super().__init__()
        self.profile = profile
        self.kind, self.lcd_size = "lcd", "20x4"
        self.cols, self.rows = 20, 4
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        examples = ("MegaIO", "Uhrzeit {zeit}", "Lampe: {Lampe}")
        self.entries = []
        self._last = None  # zuletzt benutzte Eingabezeile
        chips = QWidget()
        flow = QHBoxLayout(chips)
        flow.setContentsMargins(0, 0, 0, 4)
        flow.setSpacing(6)
        items = [("Uhrzeit", "{zeit}", "Uhrzeit der Uhr am Arduino (DS3231)"),
                 ("Datum", "{datum}", "Datum der Uhr am Arduino (DS3231)"),
                 ("Karte", "{karte}", "Zuletzt gelesene RFID-Karte")]
        items += [(o.name, "{" + o.name + "}", "Zustand dieses Elements") for o in profile.controls
                  if (o.kind not in I2C_KINDS or o.kind == "module") and o.id != c.id]
        for label, token, tip in items:
            chip = Chip(label, token, tip)
            chip.inserted.connect(self._insert)
            flow.addWidget(chip)
        flow.addStretch(1)
        v.addWidget(chips)
        for i in range(8):
            box = QWidget()
            h = QHBoxLayout(box)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(6)
            text = QLineEdit(c.lines[i] if i < len(c.lines) else "")
            text.setPlaceholderText(examples[i] if i < len(examples) else "")
            count = QLabel()
            count.setFixedWidth(52)
            count.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            run = QCheckBox("Lauftext")
            run.setChecked(i < len(c.scroll) and bool(c.scroll[i]))
            text.textChanged.connect(self.check)
            text.installEventFilter(self)
            run.toggled.connect(self.check)
            for w in (text, count, run):
                h.addWidget(w)
            v.addWidget(box)
            self.entries.append((box, text, count, run))
        self.speed = QSpinBox()
        self.speed.setRange(200, 3000)
        self.speed.setSingleStep(100)
        self.speed.setSuffix(" ms je Zeichen")
        self.speed.setValue(c.scroll_ms)
        self.speed_row = _row("Lauftext-Tempo", self.speed)
        v.addWidget(self.speed_row)
        self.warning = QLabel()
        self.warning.setObjectName("Error")
        self.warning.setWordWrap(True)
        v.addWidget(self.warning)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Type.FocusIn and isinstance(obj, QLineEdit):
            self._last = obj
        return super().eventFilter(obj, ev)

    def _insert(self, token: str):
        visible = [e[1] for e in self.entries[:self.rows]]
        target = self._last if self._last in visible else next((t for t in visible if not t.text()), visible[0])
        target.insert(token)
        target.setFocus()

    def set_display(self, kind: str, lcd_size: str):
        self.kind, self.lcd_size = kind, lcd_size
        self.cols, self.rows = cols, rows = i2c.dims(Control("", "", kind, lcd_size=lcd_size))
        for i, (box, *_) in enumerate(self.entries):
            box.setVisible(i < rows)
        self.check()

    def cut_off(self) -> list[int]:
        """Nummern der Zeilen, die abgeschnitten würden."""
        return [i + 1 for i, (_, text, _c, run) in enumerate(self.entries[:self.rows])
                if not run.isChecked() and i2c.longest(text.text(), self.profile) > self.cols]

    def check(self, *_):
        for _box, text, count, run in self.entries[:self.rows]:
            n = i2c.longest(text.text(), self.profile)
            long = n > self.cols
            count.setText(f"{n}/{self.cols}")
            count.setObjectName("Error" if long and not run.isChecked() else "Muted")
            count.style().unpolish(count)
            count.style().polish(count)
        cut = self.cut_off()
        hidden = [i + 1 for i in range(self.rows, 8) if self.entries[i][1].text()]
        notes = []
        if cut:
            notes.append(f"Zeile {', '.join(map(str, cut))} ist zu lang und wird abgeschnitten.")
        if hidden:
            notes.append(f"Dieses Display hat nur {self.rows} Zeilen; Text darunter wird nicht angezeigt.")
        probe = Control("", "", self.kind, lcd_size=self.lcd_size,
                        lines=[e[1].text() for e in self.entries], scroll=[e[3].isChecked() for e in self.entries])
        moving = i2c.device_scroll_rows(probe, self.profile)
        stuck = [i + 1 for i, (_, text, _c, run) in enumerate(self.entries[:self.rows])
                 if run.isChecked() and i not in moving and i2c.longest(text.text(), self.profile) > self.cols]
        if stuck:
            reason = ("beim OLED" if self.kind == "oled" else
                      f"weil auf dem Arduino nur {i2c.scroll_pool(probe)} Zeichen Lauftext Platz haben")
            notes.append(f"Lauftext in Zeile {', '.join(map(str, stuck))} läuft nur bei geöffneter App ({reason}).")
        self.warning.setText(" ".join(notes))
        self.warning.setVisible(bool(notes))
        self.speed_row.setVisible(any(e[3].isChecked() for e in self.entries[:self.rows]))

    def lines(self) -> list[str]:
        result = [e[1].text() for e in self.entries]
        while result and not result[-1]:
            result.pop()
        return result

    def scroll(self) -> list[bool]:
        result = [e[3].isChecked() for e in self.entries]
        while result and not result[-1]:
            result.pop()
        return result


class ControlDialog(QDialog):
    def __init__(self, control: Control, profile: Profile, parent=None, is_new=False, link=None):
        super().__init__(parent)
        self.link = link
        heading = "Neues Element" if is_new else "Element bearbeiten"
        self.setWindowTitle(heading)
        self.c = copy.deepcopy(control)
        self.profile = profile
        self.board = boards.get(profile.board)
        self.orig_id = control.id
        self.deleted = False
        c = self.c

        title = QLabel(heading)
        title.setObjectName("DialogTitle")

        # ---- Richtung: das Wichtigste zuerst
        self.out_btn = QPushButton("AUSGANG  →\nschaltet LED, Relais, Motor")
        self.in_btn = QPushButton("←  EINGANG\nTaster, Sensor, Software")
        self.i2c_btn = QPushButton("I²C-GERÄT\nDisplay, RFID-Leser")
        group = QButtonGroup(self)
        for b in (self.out_btn, self.in_btn, self.i2c_btn):
            b.setObjectName("Segment")
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setMinimumHeight(52)
            group.addButton(b)
        (self.out_btn if c.kind in OUTPUT_KINDS else
         self.i2c_btn if c.kind in I2C_KINDS else self.in_btn).setChecked(True)  # auch Software-Eingänge
        direction = _row(self.out_btn, self.in_btn, self.i2c_btn, stretch=False)

        self.kind = QComboBox()
        self.kind.setMinimumWidth(260)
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
        self.pin_row = _explained(_row(self.pin), self.pin_help)
        f1.addRow("Anschluss (Pin)", self.pin_row)

        # ---- nur für I²C-Geräte
        self.address = QComboBox()
        self.address.setEditable(True)
        self.address.setFixedWidth(110)
        self.scan_btn = QPushButton("Geräte suchen")
        self.scan_btn.setAutoDefault(False)
        self.scan_btn.clicked.connect(self._scan)
        self.scan_help = _help("")
        self.wiring_help = _help(
            f"Anschluss: VCC → Versorgung laut Aufdruck des Moduls (LCD meist 5V), GND → GND, SDA → {self.board.pin_label(self.board.sda)}, "
            f"SCL → {self.board.pin_label(self.board.scl)}. Mehrere I²C-Geräte hängen parallel an denselben "
            "vier Leitungen. Vor dem Anstecken USB abziehen.")
        address_box = _explained(_row(self.address, self.scan_btn), self.scan_help)
        address_box.layout().addWidget(self.wiring_help)
        self.address_row = address_box
        self.packages = drivers.installed()
        self.driver = QComboBox()
        self.driver.setMinimumWidth(260)
        for pkg in self.packages:
            self.driver.addItem(f"{pkg.name}  (Version {pkg.version})", pkg.id)
        if c.driver and self.driver.findData(c.driver) < 0:
            self.driver.addItem(f"{c.driver}  (nicht installiert)", c.driver)
        self.driver.setCurrentIndex(max(0, self.driver.findData(c.driver)))
        self.driver_help = _help("")
        self.driver_row = _explained(_row(self.driver), self.driver_help)
        f1.addRow("Treiber", self.driver_row)
        self.channel = QComboBox()
        self.channel.setMinimumWidth(260)
        self.channel_row = _row(self.channel)
        f1.addRow("Messwert", self.channel_row)
        self.driver.currentIndexChanged.connect(lambda _: self._driver_changed(True))
        f1.addRow("I²C-Adresse", self.address_row)
        self.lcd_size = QComboBox()
        for key, (cols, rows) in i2c.LCD_SIZES.items():
            self.lcd_size.addItem(f"{rows} Zeilen × {cols} Zeichen", key)
        self.lcd_size.setCurrentIndex(max(0, self.lcd_size.findData(c.lcd_size)))
        self.size_row = _row(self.lcd_size)
        f1.addRow("Displaygröße", self.size_row)
        self.lines = DisplayLines(c, profile)
        self.lcd_size.currentIndexChanged.connect(lambda _: self._update_lines())
        names = ", ".join("{" + o.name + "}" for o in profile.controls
                          if (o.kind not in I2C_KINDS or o.kind == "module") and o.id != c.id)
        self.lines_row = _explained(self.lines, "Eine Zeile je Displayzeile. Platzhalter: {zeit}, {datum}, {karte}"
                                    + (f" und Zustände: {names}" if names else "") +
                                    ". Die Zahl rechts zeigt, wie lang die Zeile höchstens wird. Längere Sätze "
                                    "laufen mit „Lauftext“ durch.")
        f1.addRow("Anzeigetext", self.lines_row)
        self.keep_text = QCheckBox("Ohne App weiter anzeigen")
        self.keep_text.setChecked(c.keep_text)
        self.keep_row = _explained(
            self.keep_text,
            "Mit Haken bleibt der Text stehen, wenn die App zu ist. {zeit} und {datum} laufen dann mit der Uhr "
            "DS3231 weiter; Werte, die nur die App kennt, werden zu „-“, Lauftexte laufen auf LCDs weiter. Nach einem "
            "Stromausfall bleibt das Display leer, bis die App wieder verbunden war. Ohne Haken erscheint "
            "„Keine Verbindung“.")
        f1.addRow("", self.keep_row)
        self.cards = QPlainTextEdit("\n".join(f"{u} = {n}" for u, n in c.cards.items()))
        self.cards.setFixedHeight(90)
        self.cards.setPlaceholderText("04A1B2C3 = Chip Werkstatt")
        self.card_help = _help("Eine Karte je Zeile: Nummer = Name. Ist der Arduino verbunden und der Leser "
                               "eingerichtet, wird eine aufgelegte Karte hier automatisch ergänzt. "
                               "Hinweis: Kartennummern lassen sich kopieren, sie sind kein sicherer Schlüssel.")
        self.cards_row = _explained(self.cards, self.card_help)
        f1.addRow("Bekannte Karten", self.cards_row)
        if link is not None:
            link.card.connect(self._card_read)
            link.i2c_found.connect(self._found)
            link.i2c_done.connect(self._scan_done)
        self._scan_hits: list[int] | None = None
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
        self.failsafe.currentIndexChanged.connect(lambda _: self._update_fs_help())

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
        tabs.addTab(FitScroll(page1), "Anschluss && Aussehen")
        tabs.addTab(FitScroll(page2), "Verhalten")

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
        v.addWidget(tabs, 1)
        v.addLayout(buttons)

        self._fill_kinds(c.kind)
        group.buttonClicked.connect(lambda _: self._fill_kinds(None))
        self.kind.currentIndexChanged.connect(self._kind_changed)
        self.pin.currentIndexChanged.connect(self._pin_changed)
        self.name.setFocus()
        self.name.selectAll()
        fit_dialog(self, 640)

    def _users(self) -> dict[int, str]:
        """Belegte Pins. Gibt es I²C-Geräte, sind auch SDA und SCL vergeben."""
        others = [o for o in self.profile.controls if o.id != self.orig_id]
        users = {o.pin: o.name for o in others if o.kind not in NO_PIN_KINDS}
        if any(i2c.on_bus(o) for o in others) or uses_clock(self.profile):
            users.setdefault(self.board.sda, "I²C-Bus")
            users.setdefault(self.board.scl, "I²C-Bus")
        return users

    def done(self, result):
        if self.link is not None:  # Signale lösen, der Dialog lebt sonst weiter mit
            self.link.card.disconnect(self._card_read)
            self.link.i2c_found.disconnect(self._found)
            self.link.i2c_done.disconnect(self._scan_done)
            self.link = None
        super().done(result)

    def _scan(self):
        if self.link is None or not self.link.is_ready:
            self.scan_help.setText("Zum Suchen muss der Arduino verbunden sein.")
            return
        self._scan_hits = []
        self.scan_help.setText("Suche läuft …")
        self.link.send("I2C SCAN", 150)
        hits = self._scan_hits
        QTimer.singleShot(3000, self, lambda: self._scan_timeout(hits))

    def _scan_timeout(self, hits):
        if self._scan_hits is hits:
            self._scan_hits = None
            self.scan_help.setText("Keine Antwort. Vermutlich ist die Firmware zu alt: Einstellungen → "
                                   "Firmware aufspielen.")

    def _found(self, address: int):
        if self._scan_hits is not None:
            self._scan_hits.append(address)

    def _scan_done(self):
        if self._scan_hits is None:
            return
        hits, self._scan_hits = self._scan_hits, None
        if not hits:
            self.scan_help.setText("Kein Gerät gefunden. Verkabelung, Spannung und ggf. die I²C-Schalter prüfen.")
            return
        self.scan_help.setText("Gefunden: " + ", ".join(f"0x{a:02X}" for a in hits))
        pkg = self._package() if self.kind.currentData() == "module" else None
        known = (pkg.address,) if pkg else i2c.ADDRESSES.get(self.kind.currentData(), ())
        usual = [a for a in hits if a in known]
        if usual:
            self.address.setCurrentText(f"0x{usual[0]:02X}")

    def _package(self):
        return next((p for p in self.packages if p.id == self.driver.currentData()), None)

    def _driver_changed(self, by_user=False):
        """Werte und übliche Adresse des gewählten Treibers anbieten."""
        pkg = self._package()
        self.channel.clear()
        if pkg:
            for i, value in enumerate(pkg.values):
                self.channel.addItem(value.name + (f" ({value.unit})" if value.unit else ""), i)
            self.driver_help.setText(pkg.info)
        elif self.driver.currentData():
            self.channel.addItem(f"Wert {self.c.channel + 1}", self.c.channel)
            self.driver_help.setText("Dieser Treiber ist auf diesem PC nicht installiert.")
        else:
            self.driver_help.setText("Noch kein Treiberpaket vorhanden: Einstellungen → Treiberpakete.")
        same = self.driver.currentData() == self.c.driver
        self.channel.setCurrentIndex(max(0, self.channel.findData(self.c.channel if same else 0)))
        if self.kind.currentData() != "module":
            return
        usual = pkg.address if pkg else self.c.address
        keep = self.c.address if same and self.c.kind == "module" and self.c.address and not by_user else usual
        self.address.clear()
        if usual:
            self.address.addItem(f"0x{usual:02X}")
        self.address.setCurrentText(f"0x{keep:02X}" if keep else "")

    def _card_read(self, uid: str):
        if self.kind.currentData() != "rfid" or uid in i2c.parse_cards(self.cards.toPlainText()):
            return
        self.cards.appendPlainText(f"{uid} = ")

    def _fill_kinds(self, select: str | None):
        wanted = (OUTPUT_KINDS if self.out_btn.isChecked() else
                  I2C_KINDS if self.i2c_btn.isChecked() else INPUT_KINDS | SOFT_KINDS)
        self.kind.blockSignals(True)
        self.kind.clear()
        for k, label in KINDS.items():
            if k in wanted:
                self.kind.addItem(label, k)
        self.kind.setCurrentIndex(max(0, self.kind.findData(select)))
        self.kind.blockSignals(False)
        self._kind_changed()

    def _kind_changed(self):
        kind = self.kind.currentData()
        is_i2c = kind in I2C_KINDS
        self.f1.setRowVisible(self.pin_row, kind not in NO_PIN_KINDS)
        self.f1.setRowVisible(self.address_row, is_i2c)
        self.f1.setRowVisible(self.size_row, kind == "lcd")
        self.f1.setRowVisible(self.lines_row, kind in ("lcd", "oled"))
        self.f1.setRowVisible(self.keep_row, kind in ("lcd", "oled"))
        self.f1.setRowVisible(self.cards_row, kind == "rfid")
        self.f1.setRowVisible(self.driver_row, kind == "module")
        self.f1.setRowVisible(self.channel_row, kind == "module")
        self._update_lines()
        if is_i2c:
            if kind == "module":
                self._driver_changed()
            else:
                usual = i2c.ADDRESSES[kind] + ((i2c.ONBOARD,) if kind == "oled" and self.board.onboard_oled else ())
                keep = self.c.address if kind == self.c.kind and self.c.address else usual[0]
                self.address.clear()
                self.address.addItems([f"0x{a:02X}" for a in usual])
                self.address.setCurrentText(f"0x{keep:02X}")
            self.address.setEnabled(kind != "rfid")  # der PN532 hat eine feste Adresse
            if kind == "oled" and kind != self.c.kind:
                self.h.setValue(2)
            self.f1.setRowVisible(self.texts_row, False)
            for row in (self.pulse_row, self.pullup_row, self.scale_row, self.inv_row):
                self.f1.setRowVisible(row, False)
            for row in (self.fs_row, self.restore_row, self.group_row, self.hotkey_row):
                self.f2.setRowVisible(row, False)
            self.kind_help.setText(KIND_HELP[kind])
            return
        if kind in SOFT_KINDS:
            switch = kind == "vswitch"
            self.f1.setRowVisible(self.texts_row, True)
            for row in (self.pulse_row, self.pullup_row, self.scale_row, self.inv_row):
                self.f1.setRowVisible(row, False)
            self.f2.setRowVisible(self.fs_row, switch)
            self.f2.setRowVisible(self.restore_row, switch)
            self.f2.setRowVisible(self.group_row, False)
            self.f2.setRowVisible(self.hotkey_row, True)
            self.kind_help.setText(KIND_HELP[kind])
            self._update_fs_help()
            return
        self._update_fs_help()
        current = self.pin.currentData() if self.pin.count() else self.c.pin
        if current is not None and current < 0:
            current = None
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
        idx = -1 if current is None else self.pin.findData(current)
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

    def _update_fs_help(self):
        texts = SOFT_FAILSAFE_HELP if self.kind.currentData() in SOFT_KINDS else FAILSAFE_HELP
        self.fs_help.setText(texts[self.failsafe.currentData()])

    def _free_slot(self) -> int:
        """Nummer für einen Software-Eingang; eine schon vergebene bleibt."""
        used = {o.slot for o in self.profile.controls if o.id != self.orig_id and o.kind in SOFT_KINDS}
        if 0 <= self.c.slot < SOFT_SLOTS and self.c.slot not in used:
            return self.c.slot
        return next((n for n in range(SOFT_SLOTS) if n not in used), -1)

    def _update_lines(self):
        kind = self.kind.currentData()
        if kind in ("lcd", "oled"):
            self.lines.set_display(kind, self.lcd_size.currentData())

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
        kind = self.kind.currentData()
        users = self._users()
        pin, address, slot = self.pin.currentData(), 0, -1
        if kind in SOFT_KINDS:
            pin, slot = -1, self._free_slot()
            if slot < 0:
                QMessageBox.warning(self, "Nicht möglich",
                                    f"Mehr als {SOFT_SLOTS} Software-Eingänge je Profil gehen nicht.")
                return
        elif kind in I2C_KINDS:
            pin = -1
            try:
                address = int(self.address.currentText().strip(), 0)
            except ValueError:
                address = 0
            onboard = kind == "oled" and address == i2c.ONBOARD and self.board.onboard_oled
            if not (8 <= address <= 119 or onboard):
                QMessageBox.warning(self, "Adresse ungültig", "Bitte eine Adresse wie 0x27 eingeben "
                                    "(0x7F = eingebautes OLED der Heltec-Boards).")
                return
            others = [o for o in self.profile.controls if o.id != self.orig_id]
            driver = self.driver.currentData() if kind == "module" else ""
            if kind == "module":
                problem = ""
                if not driver:
                    problem = "Es ist kein Treiberpaket gewählt: Einstellungen → Treiberpakete."
                elif self.board.key != "mega":
                    problem = "Zusatzmodule gehen nur mit dem Mega 2560."
                elif len({(o.driver, o.address) for o in others if o.kind == "module"} | {(driver, address)}) \
                        > i2c.MODULE_SLOTS:
                    problem = f"Mehr als {i2c.MODULE_SLOTS} Zusatzmodule je Profil gehen nicht."
                if problem:
                    QMessageBox.warning(self, "Nicht möglich", problem)
                    return
            # mehrere Messwerte desselben Moduls teilen sich die Adresse
            twin = next((o.name for o in others if o.kind in I2C_KINDS and o.address == address
                         and not (driver and o.kind == "module" and o.driver == driver)), None)
            blocker = None if onboard else next((o.name for o in others if o.kind not in NO_PIN_KINDS
                                                 and o.pin in (self.board.sda, self.board.scl)), None)
            if twin or blocker:
                QMessageBox.warning(self, "Nicht möglich",
                                    f"Die Adresse benutzt schon „{twin}“." if twin else
                                    f"„{blocker}“ belegt einen I²C-Pin (SDA/SCL). Lege es zuerst auf einen "
                                    "anderen Pin.")
                return
        elif pin in users:
            QMessageBox.warning(self, "Pin belegt",
                                f"{self.board.pin_label(pin)} wird schon von „{users[pin]}“ verwendet.\n"
                                "Bitte einen freien Pin wählen.")
            return
        c = self.c
        c.name = name
        c.icon = self.icon.symbol
        c.kind = kind
        c.pin = pin
        c.address = address
        c.slot = slot
        if kind == "module":
            c.driver = self.driver.currentData()
            c.channel = self.channel.currentData() or 0
            pkg = self._package()
            if pkg:  # in die Config übernehmen: Anzeige geht auch ohne das Paket
                value = pkg.values[c.channel]
                c.factor, c.decimals = value.factor, value.decimals
        c.keep_text = self.keep_text.isChecked()
        c.lcd_size = self.lcd_size.currentData()
        if kind in ("lcd", "oled"):
            cut = self.lines.cut_off()
            if cut and QMessageBox.question(
                    self, "Text zu lang",
                    f"Zeile {', '.join(map(str, cut))} passt nicht auf das Display und wird abgeschnitten.\n"
                    "Mit dem Haken „Lauftext“ läuft sie stattdessen durch.\n\nTrotzdem speichern?"
            ) != QMessageBox.StandardButton.Yes:
                return
        c.lines, c.scroll = self.lines.lines(), self.lines.scroll()
        c.scroll_ms = self.lines.speed.value()
        c.cards = i2c.parse_cards(self.cards.toPlainText())
        c.color = self.color.color
        c.on_text = self.on_text.text().strip()
        c.off_text = self.off_text.text().strip()
        c.inverted = self.inverted.isChecked()
        c.pulse_ms = self.pulse.value()
        c.pullup = self.pullup.isChecked()
        c.scale_min = self.smin.value()
        c.scale_max = self.smax.value()
        c.unit = self.unit.text().strip()
        if kind == "module" and self._package():
            c.unit = self._package().values[c.channel].unit
        c.failsafe = self.failsafe.currentData()
        c.restore = self.restore.isChecked()
        c.group = "" if kind in NO_PIN_KINDS else self.group.text().strip()
        c.hotkey = "" if kind in I2C_KINDS else self.hotkey.keySequence().toString()
        c.w = self.w.value()
        c.h = self.h.value()
        self.accept()


class SettingsDialog(QDialog):
    def __init__(self, cfg: AppConfig, profile: Profile, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.password_changed = False
        self.flash_requested = False
        self.drivers_requested = False
        self.setWindowTitle("Einstellungen")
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
        packages = QPushButton("Treiberpakete …")
        packages.setAutoDefault(False)
        packages.clicked.connect(self._drivers)
        form.addRow("Zusatzmodule", _explained(
            _row(packages), "Eigene Treiber für weitere I²C-Module (nur Mega 2560, ohne Gewähr)."))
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
        v.addWidget(FitScroll(page), 1)
        v.addLayout(buttons)
        fit_dialog(self, 600)

    def _flash(self):
        # Erst die Einstellungen übernehmen, danach öffnet das Hauptfenster den Aufspiel-Dialog
        self.flash_requested = True
        self.accept()

    def _drivers(self):
        self.drivers_requested = True
        self.accept()

    def _change_password(self):
        # gilt sofort, auch wenn der Dialog danach abgebrochen wird
        if NewPasswordDialog(self.cfg, self).exec() == QDialog.DialogCode.Accepted:
            self.password_changed = True
