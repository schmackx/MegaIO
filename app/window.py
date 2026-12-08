import copy
import json
import time
from datetime import datetime
from dataclasses import fields

from PySide6.QtCore import QByteArray, QEvent, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut, QWindow
from PySide6.QtWidgets import (QAbstractSpinBox, QApplication, QBoxLayout, QComboBox, QFileDialog,
                               QHBoxLayout, QInputDialog, QKeySequenceEdit, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QPushButton,
                               QScrollArea, QStyledItemDelegate, QToolButton, QVBoxLayout, QWidget)

from . import __version__, boards, drivers, i2c, logic, lora_dialog
from .auth import LoginDialog, NewPasswordDialog, has_password
from .config import (I2C_KINDS, NO_PIN_KINDS, OUTPUT_KINDS, SOFT_KINDS, AppConfig, Control, Profile,
                     new_id)
from .driver_dialog import BuildDialog, DriverDialog
from .editor import ControlDialog, SettingsDialog
from .flash import FlashDialog
from .icons import export_images, icon, import_images
from .logic_editor import LogicEditor
from .lora_dialog import LoraDialog
from .logic_sync import LogicSync
from .serial_link import FIRMWARE_VERSION, SerialLink
from .theme import apply_theme, color, current as current_theme, make_icon
from .ui import is_small, screen_area
from .tiles import Board


LONG_TEXT = Qt.ItemDataRole.UserRole + 1


class PortDelegate(QStyledItemDelegate):
    """In der aufgeklappten Liste steht immer die Beschreibung dabei, auch wenn das Feld schmal ist."""

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.text = index.data(LONG_TEXT) or option.text


class MainWindow(QMainWindow):
    def __init__(self, cfg: AppConfig):
        super().__init__()
        self.cfg = cfg
        self.is_admin = False  # Start immer als Benutzer, die Rolle wird nie gespeichert
        self.setWindowTitle(f"MegaIO {__version__}")
        self.setWindowIcon(make_icon())
        self._compact = False  # schmale Kopfleiste: kurze Texte
        self._icons_only = False
        self._ready_ui = False
        area = screen_area(self)
        self.setMinimumSize(min(480, area.width()), min(320, area.height()))  # sonst bremst die Kopfleiste
        self.resize(min(1120, area.width() - 20), min(740, area.height() - 50))
        self.link = SerialLink(self)
        self._fw_board: boards.BoardType | None = None  # was der verbundene Arduino meldet
        self._flashing = False
        self._i2c_ok = False  # Firmware kann I²C
        self._logic_ok = False  # Firmware kann Logik
        self._fw_version = 0
        self._program = logic.Program()  # Logik des aktiven Profils
        self._dval_sent: list = []
        self._on_device = False  # genau dieses Programm läuft auf dem Arduino
        self._clock_wanted = False
        self._rtc_ok = False  # die Uhr am Arduino stimmt, Displays dürfen sie selbst anzeigen
        self._logic_editor: LogicEditor | None = None
        self.sync = LogicSync(self.link, self)
        self._outdated = False  # Logik braucht neuere Firmware als die auf dem Arduino
        self._shown: dict[tuple[int, int], str] = {}  # (Adresse, Zeile) -> zuletzt gesendeter Text
        self._modules: list[tuple[str, int]] = []  # auf dem Arduino eingerichtete Zusatzmodule
        self._held: dict[int, Control] = {}
        self._ports: list[tuple[str, str]] = []

        self.save_timer = QTimer(self)
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(800)
        self.save_timer.timeout.connect(self._save_now)

        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(self._build_topbar())

        self.hint = QLabel("Bearbeitungsmodus  ·  Kachel antippen = bearbeiten  ·  ziehen = verschieben/tauschen"
                           "  ·  „+“ = neues Element  ·  fertig? Oben auf „Speichern“")
        self.hint.setObjectName("Hint")
        self.hint.setWordWrap(True)
        hint_wrap = QWidget()
        hw = QHBoxLayout(hint_wrap)
        hw.setContentsMargins(20, 14, 20, 0)
        hw.addWidget(self.hint)
        hint_wrap.hide()
        self.hint_wrap = hint_wrap

        self.board = Board()
        self.board.tile_h = cfg.tile_height
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.board)

        self.log = QPlainTextEdit()
        self.log.setObjectName("Log")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(1000)
        self.log.setFixedHeight(170)
        self.log.hide()

        v.addWidget(hint_wrap)
        v.addWidget(scroll, 1)
        v.addWidget(self.log)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Bereit")

        self.display_timer = QTimer(self)
        self.display_timer.setInterval(100)  # fein genug für Lauftexte
        self.display_timer.timeout.connect(self._update_displays)
        self.display_timer.start()

        # läuft die App lange: Uhr am Arduino ab und zu nachstellen (Sommer-/Winterzeit)
        self.clock_timer = QTimer(self)
        self.clock_timer.setInterval(10 * 60 * 1000)
        self.clock_timer.timeout.connect(self._check_display_clock)
        self.clock_timer.start()

        # Signale
        self.board.action.connect(self._on_action)
        self.board.edit_requested.connect(self._edit_control)
        self.board.add_requested.connect(self._add_control)
        self.board.changed.connect(self._schedule_save)
        self.board.message.connect(lambda m: self.statusBar().showMessage(m, 4000))
        L = self.link
        L.opened.connect(lambda n: self._log("•", f"Port {n} geöffnet, warte auf Arduino …"))
        L.ready.connect(self._on_ready)
        L.closed.connect(self._on_closed)
        L.rx.connect(lambda s: self._log("←", s))
        L.tx.connect(lambda s: self._log("→", s))
        L.output_state.connect(self._on_output)
        L.pwm_state.connect(self._on_pwm)
        L.input_state.connect(self._on_input)
        L.analog_state.connect(self._on_analog)
        L.soft_state.connect(self._on_soft)
        L.device_error.connect(self._on_device_error)
        L.card.connect(self._on_card)
        L.driver_status.connect(self._on_driver_status)
        L.driver_value.connect(self._on_driver_value)
        L.i2c_status.connect(self._on_i2c_status)
        L.clock.connect(self._on_clock)
        self.sync.compared.connect(self._on_logic_compared)
        self.sync.failed.connect(self._on_logic_failed)
        self.sync.progress.connect(
            lambda i, n: self.statusBar().showMessage(f"Logik wird übertragen … {i}/{n}", 4000))
        L.failsafe.connect(lambda: self.statusBar().showMessage("Arduino hat den Failsafe ausgelöst", 6000))
        L.failsafe.connect(self._shown.clear)  # Displays danach neu beschreiben

        self.board.set_profile(cfg.profile())
        self._refresh_profiles()
        self._set_pill("off", "Getrennt")
        self._update_role()
        self._update_icons()
        self._refresh_ports()

        self.port_timer = QTimer(self)
        self.port_timer.setInterval(2000)
        self.port_timer.timeout.connect(self._poll_ports)
        self.port_timer.start()

        if cfg.geometry:
            self.restoreGeometry(QByteArray.fromBase64(cfg.geometry.encode()))
            if self.width() > area.width() or self.height() > area.height():  # anderer Bildschirm
                self.resize(min(self.width(), area.width() - 20), min(self.height(), area.height() - 50))
                self.move(area.topLeft())
        elif is_small(area):
            self.setWindowState(Qt.WindowState.WindowMaximized)
        self._ready_ui = True
        self._adapt()
        QShortcut(QKeySequence("F11"), self, activated=self._toggle_fullscreen)
        QApplication.instance().installEventFilter(self)

        if cfg.autoconnect and cfg.port and any(p[0] == cfg.port for p in self._ports):
            QTimer.singleShot(300, self._connect)

    # ================================================================== UI
    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        bar.setObjectName("TopBar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.topbar = bar
        self.bar_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight, bar)
        self.bar_layout.setContentsMargins(16, 12, 16, 12)
        self.bar_layout.setSpacing(8)
        h, right = QHBoxLayout(), QHBoxLayout()
        for row in (h, right):
            row.setSpacing(8)
            self.bar_layout.addLayout(row)
        self.bar_layout.insertStretch(1, 1)

        logo = self.logo = QLabel("MegaIO")
        logo.setObjectName("Logo")
        self.port_combo = QComboBox()
        self.port_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.port_combo.setMinimumContentsLength(1)
        self.port_combo.setProperty("eigene_liste", True)
        self.port_combo.setItemDelegate(PortDelegate(self.port_combo))
        self.port_combo.setToolTip("USB-Port des Arduino")
        refresh = self.refresh_btn = QToolButton()
        refresh.setToolTip("Ports neu suchen")
        refresh.clicked.connect(self._refresh_ports)
        self.connect_btn = QPushButton("Verbinden")
        self.connect_btn.setObjectName("Primary")
        self.connect_btn.setMinimumWidth(110)
        self.connect_btn.clicked.connect(self._toggle_connect)
        self.port_combo.activated.connect(self._port_chosen)
        self.pill = QLabel()
        self.pill.setObjectName("Pill")
        self.pill.setMinimumWidth(96)
        self.pill.setAlignment(Qt.AlignmentFlag.AlignCenter)

        h.addWidget(logo)
        h.addSpacing(6)
        h.addWidget(self.port_combo)
        h.addWidget(refresh)
        h.addWidget(self.connect_btn)
        h.addWidget(self.pill)

        lab = self.profile_label = QLabel("Profil")
        lab.setObjectName("Muted")
        self.profile_combo = QComboBox()
        self.profile_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.profile_combo.setMinimumContentsLength(1)
        self.profile_combo.activated.connect(lambda _: self._choose_profile(self.profile_combo.currentText()))
        pbtn = self.profile_btn = QToolButton()
        pbtn.setToolTip("Profile verwalten")
        menu = QMenu(pbtn)
        menu.addAction("Neues Profil …", self._profile_new)
        menu.addAction("Duplizieren …", self._profile_duplicate)
        menu.addAction("Umbenennen …", self._profile_rename)
        menu.addAction("Löschen", self._profile_delete)
        menu.addSeparator()
        menu.addAction("Exportieren …", self._profile_export)
        menu.addAction("Importieren …", self._profile_import)
        # kein pbtn.setMenu(): das Menü öffnet sich erst nach der Admin-Prüfung
        pbtn.clicked.connect(lambda: self._require_admin() and
                             menu.popup(pbtn.mapToGlobal(pbtn.rect().bottomLeft())))

        self.logic_btn = QPushButton("Logik")
        self.logic_btn.setToolTip("Logik und Timer, die auf dem Arduino laufen")
        self.logic_btn.clicked.connect(self._edit_logic)
        self.lora_btn = QPushButton("Funk")
        self.lora_btn.setToolTip("LoRa-Funk des Heltec-Boards")
        self.lora_btn.clicked.connect(self._open_lora)
        self.edit_btn = QPushButton("Bearbeiten")
        self.edit_btn.setCheckable(True)
        self.edit_btn.toggled.connect(self._toggle_edit)
        self.log_btn = QPushButton("Log")
        self.log_btn.setCheckable(True)
        self.log_btn.toggled.connect(lambda b: self.log.setVisible(b))
        settings = self.settings_btn = QPushButton()
        settings.setToolTip("Einstellungen")
        settings.clicked.connect(self._settings)
        self.theme_btn = QPushButton()
        self.theme_btn.clicked.connect(self._toggle_theme)
        self.role_btn = QPushButton()
        self.role_btn.clicked.connect(self._toggle_role)
        for b in (refresh, pbtn, settings, self.theme_btn):
            b.setObjectName("Icon")

        right.addWidget(lab)
        right.addWidget(self.profile_combo, 1)
        right.addWidget(pbtn)
        right.addSpacing(2)
        for w in (self.logic_btn, self.lora_btn, self.edit_btn, self.log_btn, settings, self.theme_btn, self.role_btn):
            right.addWidget(w)
        return bar

    def _bar_mode(self, mode: int):
        """0 = breit, 1 = knapper, 2 = nur Symbole, 3 = zwei Zeilen."""
        self._compact = mode > 0
        self._icons_only = mode > 1
        two = mode == 3
        self.bar_layout.setDirection(QBoxLayout.Direction.TopToBottom if two else QBoxLayout.Direction.LeftToRight)
        self.bar_layout.setStretch(1, 0 if two else 1)
        margin = 8 if self._compact else 16
        self.bar_layout.setContentsMargins(margin, 8 if self._compact else 12, margin, 8 if self._compact else 12)
        self.logo.setVisible(not self._compact)
        self.profile_label.setVisible(not self._compact)
        self.port_combo.setMinimumWidth(105 if self._compact else 180)
        self.profile_combo.setMinimumWidth(100 if self._compact else 130)
        self.profile_combo.setMaximumWidth(16777215 if two else 240)
        self.port_combo.setMaximumWidth(16777215 if two else 280)
        self.pill.setMinimumWidth(0 if self._compact else 96)
        self.connect_btn.setMinimumWidth(0 if self._compact else 110)
        self._port_texts()
        self._button_texts()

    def _button_texts(self):
        editing = self.edit_btn.isChecked()
        self.lora_btn.setVisible(boards.get(self.profile.board).lora)
        for b, text, short in ((self.logic_btn, "Logik", self._icons_only),
                               (self.lora_btn, "Funk", False),
                               (self.edit_btn, "Speichern" if editing else "Bearbeiten", self._icons_only),
                               (self.log_btn, "Log", self._compact),
                               (self.role_btn, "Admin" if self.is_admin else "Benutzer", self._compact)):
            b.setText("" if short else text)
            b.setProperty("compact", short)
            b.style().unpolish(b)
            b.style().polish(b)

    def _adapt(self):
        """Kopfleiste und Protokoll an die Fenstergröße anpassen."""
        if not self._ready_ui:
            return
        for mode in (0, 1, 2, 3):
            self._bar_mode(mode)
            self.edit_btn.setMinimumWidth(0 if self._icons_only else 112)
            self.bar_layout.activate()
            if self.bar_layout.totalMinimumSize().width() <= self.width():
                break
        # freien Platz nutzen, damit der Profilname ganz zu lesen ist
        combo = self.profile_combo
        wanted = min(combo.fontMetrics().horizontalAdvance(combo.currentText()) + 72, 210)
        free = self.width() - self.bar_layout.totalMinimumSize().width()
        if mode < 3 and wanted > combo.minimumWidth() and free > 0:
            combo.setMinimumWidth(min(wanted, combo.minimumWidth() + free))
        self.log.setFixedHeight(max(70, min(170, self.height() // 4)))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._adapt()

    def _update_icons(self):
        """Symbole der Topbar passend zum Design neu zeichnen."""
        text = color("text")
        self.refresh_btn.setIcon(icon("neu_laden", text))
        self.profile_btn.setIcon(icon("mehr", text))
        self.settings_btn.setIcon(icon("zahnrad", text))
        self.logic_btn.setIcon(icon("logik", text))
        self.log_btn.setIcon(icon("protokoll", text))
        dark = current_theme() == "dark"
        self.theme_btn.setIcon(icon("sonne" if dark else "mond", text))
        self.theme_btn.setToolTip("Helles Design" if dark else "Dunkles Design")
        self._update_edit_button()
        self._update_role()
        if getattr(self, "_logic_editor", None):
            self._logic_editor.update_icons()

    def _update_edit_button(self):
        on = self.edit_btn.isChecked()
        self.edit_btn.setIcon(icon("haken" if on else "stift", color("on_accent" if on else "text")))
        self.edit_btn.setToolTip("Änderungen speichern und Bearbeiten beenden" if on else "Kacheln ändern")
        self.edit_btn.setObjectName("Save" if on else "")
        self._button_texts()
        QTimer.singleShot(0, self, self._adapt)

    def _set_pill(self, state: str, text: str):
        self.pill.setText(text)
        QTimer.singleShot(0, self, self._adapt)  # andere Textlängen: Kopfleiste neu einteilen
        self.pill.setProperty("state", state)
        self.pill.style().unpolish(self.pill)
        self.pill.style().polish(self.pill)

    def _log(self, direction: str, text: str):
        self.log.appendPlainText(f"{time.strftime('%H:%M:%S')}  {direction}  {text}")

    def _toggle_fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    # =============================================================== rollen
    def _require_admin(self) -> bool:
        """True, wenn Admin. Sonst wird nach dem Passwort gefragt."""
        if self.is_admin:
            return True
        self._release_held()
        first = not has_password(self.cfg)
        dlg = NewPasswordDialog(self.cfg, self) if first else LoginDialog(self.cfg, self)
        if dlg.exec() != dlg.DialogCode.Accepted:
            return False
        if first:
            self._save_now()
        self.is_admin = True
        self._update_role()
        self.statusBar().showMessage("Als Admin angemeldet", 4000)
        return True

    def _logout(self):
        if self._logic_editor and not self._logic_editor.close():
            return  # ungespeicherte Logik: Abmelden abgebrochen
        self.edit_btn.setChecked(False)
        self.is_admin = False
        self._update_role()
        self.statusBar().showMessage("Abgemeldet – jetzt als Benutzer", 4000)

    def _toggle_role(self):
        if self.is_admin:
            self._logout()
        else:
            self._require_admin()

    def _update_role(self):
        self._button_texts()
        QTimer.singleShot(0, self, self._adapt)
        self.role_btn.setIcon(icon("admin" if self.is_admin else "benutzer", color("text")))
        self.role_btn.setToolTip("Klicken zum Abmelden" if self.is_admin else "Klicken, um dich als Admin anzumelden")

    # =============================================================== design
    def _toggle_theme(self):
        self.cfg.theme = "light" if current_theme() == "dark" else "dark"
        apply_theme(self.cfg.theme)
        self._update_icons()
        self._release_held()
        self.board.rebuild()
        self._schedule_save()

    def _toggle_edit(self, on: bool):
        if on and (self._logic_open() or not self._require_admin()):
            self.edit_btn.setChecked(False)
            return
        self._release_held()
        was_editing = self.board.edit
        self.board.set_edit(on)
        self.hint_wrap.setVisible(on)
        self._update_edit_button()
        if was_editing and not on:
            self.save_timer.stop()
            if self._save_now():
                self.statusBar().showMessage("Gespeichert", 4000)

    @property
    def profile(self) -> Profile:
        return self.cfg.profile()

    def _schedule_save(self):
        self.save_timer.start()

    def _save_now(self) -> bool:
        try:
            self.cfg.save()
            return True
        except OSError as e:
            self.statusBar().showMessage(f"Speichern fehlgeschlagen: {e}", 6000)
            return False

    # =============================================================== ports
    def _refresh_ports(self):
        self._ports = SerialLink.available_ports()
        cur = self.port_combo.currentData() or self.cfg.port
        self.port_combo.clear()
        for name, _ in self._ports:
            self.port_combo.addItem(name, name)
        if not self._ports:
            self.port_combo.addItem("Kein Arduino gefunden", "")
        self._port_texts()
        idx = self.port_combo.findData(cur)
        if idx >= 0:
            self.port_combo.setCurrentIndex(idx)

    def _port_texts(self):
        """Schmal nur der Anschluss, sonst mit Beschreibung."""
        for i, (name, desc) in enumerate(getattr(self, "_ports", [])):
            long = f"{name}  –  {desc}" if desc else name
            self.port_combo.setItemText(i, name if self._compact else long)
            self.port_combo.setItemData(i, long, LONG_TEXT)
            self.port_combo.setItemData(i, long, Qt.ItemDataRole.ToolTipRole)

    def _poll_ports(self):
        if self.link.is_open or self._flashing:
            return
        old = {p[0] for p in self._ports}
        new = SerialLink.available_ports()
        names = {p[0] for p in new}
        if names != old:
            self._refresh_ports()
            if self.cfg.autoconnect and self.cfg.port in names - old:
                self._connect()

    def _toggle_connect(self):
        if self.link.is_open:
            self._disconnect("Getrennt")
        else:
            self._connect()

    def _port_chosen(self, _index: int):
        """Anderen Port gewählt: die alte Verbindung wird getrennt, verbunden wird neu."""
        if self.link.is_open and self.port_combo.currentData() != self.link.port.portName():
            self._disconnect("Anderer Port gewählt – getrennt. Zum Verbinden „Verbinden“ klicken.")

    def _disconnect(self, reason: str):
        """Sauber trennen: Displays vorher so beschreiben, wie sie ohne App stehen bleiben sollen."""
        if self.link.is_ready and self._i2c_ok:
            for c in self.profile.controls:
                if c.kind in ("lcd", "oled") and self._keeps(c):
                    self._send_display(c, now=0.0)  # Lauftexte vom Anfang an
            self.link.drain()
        self.link.close(reason, safe=True)

    def _connect(self):
        port = self.port_combo.currentData()
        if not port:
            self.statusBar().showMessage("Kein Port ausgewählt – ist der Arduino angesteckt?", 5000)
            return
        self.cfg.port = port
        self._schedule_save()
        self._set_pill("connecting", "Verbinde …")
        self.connect_btn.setText("Abbrechen")
        if not self.link.open(port):
            self._set_pill("off", "Getrennt")
            self.connect_btn.setText("Verbinden")

    def _on_ready(self, ver: str, fw_board: str):
        self._fw_board = boards.by_fw_name(fw_board)
        self._i2c_ok = ver.isdigit() and int(ver) >= i2c.MIN_FIRMWARE
        self._fw_version = int(ver) if ver.isdigit() else 0
        self._logic_ok = self._fw_version >= logic.MIN_FIRMWARE
        self._on_device = False
        self._rtc_ok = False
        self._clock_wanted = False
        self._set_pill("on", "Verbunden")
        self.connect_btn.setText("Trennen")
        self.board.set_live(True)
        if not self._configure_all(trusted=False):
            return
        if ver != FIRMWARE_VERSION:
            self.statusBar().showMessage(
                f"Der Arduino hat eine andere Firmware (v{ver}). Aktualisieren: Einstellungen → Firmware aufspielen.")
        else:
            self.statusBar().showMessage(f"Arduino bereit (Firmware v{ver})", 5000)

    def _on_closed(self, reason: str):
        self._release_held()
        self._on_device = False
        self._set_pill("off", "Getrennt")
        self.connect_btn.setText("Verbinden")
        self.board.set_live(False)
        if reason:
            self.statusBar().showMessage(reason, 8000)
            self._log("•", reason)

    def _on_device_error(self, msg: str):
        self.statusBar().showMessage(msg, 6000)
        self._log("!", msg)

    # ========================================================= pin config
    def _fs_level(self, c: Control) -> int:
        if c.failsafe == "keep":
            return -1
        on = 1 if c.failsafe == "on" else 0
        return on ^ int(c.inverted)

    def _configure_control(self, c: Control):
        if self._logic_ok and c.id in self._program.roles:
            return  # den Pin richtet die Logik selbst ein
        send = self.link.send
        inv = int(c.inverted)
        if c.kind in I2C_KINDS:
            self._configure_i2c(c)
        elif c.kind in SOFT_KINDS:
            if self._soft_ok(c):
                start = int(bool(c.state)) if c.kind == "vswitch" and c.restore else 0
                send(f"VI {c.slot} {start}")
        elif c.kind in OUTPUT_KINDS:
            start = c.state if (c.restore and c.kind in ("toggle", "pwm")) else 0
            if c.kind == "pwm":
                send(f"MODE {c.pin} OUT {inv}")
                send(f"FS {c.pin} {self._fs_level(c)}")
                if start:
                    send(f"PWM {c.pin} {255 - start if inv else start}")
            else:
                send(f"MODE {c.pin} OUT {int(bool(start)) ^ inv}")
                send(f"FS {c.pin} {self._fs_level(c)}")
        elif c.kind == "input":
            send(f"MODE {c.pin} {'INPU' if c.pullup else 'IN'}")
        elif c.kind == "analog":
            send(f"MODE {c.pin} AIN")

    def _configure_i2c(self, c: Control):
        if not self._i2c_ok:
            self.statusBar().showMessage("I²C braucht neue Firmware: Einstellungen → Firmware aufspielen.", 8000)
            return
        if c.kind == "module":
            self._configure_modules()
            return
        if c.kind == "rfid":
            self.link.send(f"NFC {c.address}", 20)
            return
        cols, rows = i2c.dims(c)
        kind = f"LCD {cols} {rows}" if c.kind == "lcd" else "OLED"
        self.link.send(f"DSP {c.address} {kind}", 60)  # Einrichten dauert ein paar Millisekunden
        if self._keeps(c):
            self.link.send(f"DSP {c.address} KEEP")
            if i2c.uses_time(c):
                self._check_display_clock()
        for key in [k for k in self._shown if k[0] == c.address]:
            del self._shown[key]

    def _release_control(self, c: Control):
        """Gerät bzw. Pin eines entfernten oder geänderten Elements freigeben."""
        if not self.link.is_ready or c.id in self._program.roles:
            return
        if c.kind in SOFT_KINDS:
            if self._fw_version >= 6 and c.slot >= 0:
                self.link.send(f"VI {c.slot} 0")
        elif c.kind not in I2C_KINDS:
            self.link.send(f"MODE {c.pin} NONE")
        elif c.kind == "module":
            self._configure_modules()
        elif self._i2c_ok:
            self.link.send("NFC OFF" if c.kind == "rfid" else f"DSP {c.address} OFF")

    def _configure_modules(self):
        """Zusatzmodule einrichten; gesendet wird nur, was sich geändert hat."""
        if self._fw_version < i2c.DRIVER_FIRMWARE:
            self.statusBar().showMessage("Zusatzmodule brauchen neue Firmware: Einstellungen → Treiberpakete.", 8000)
            return
        wanted, old = i2c.module_slots(self.profile), self._modules
        for n in range(max(len(wanted), len(old))):
            new = wanted[n] if n < len(wanted) else None
            if new != (old[n] if n < len(old) else None):
                driver, address = new or ("-", 0)  # "-" kennt kein Paket: Platz wird frei
                self.link.send(f"DRV USE {n} {driver} {address}", 30)
        self._modules = wanted

    def _module_controls(self, n: int) -> list[Control]:
        if not 0 <= n < len(self._modules):
            return []
        return [c for c in self.profile.controls if c.kind == "module" and (c.driver, c.address) == self._modules[n]]

    def _on_driver_status(self, n: int, ok: bool):
        controls = self._module_controls(n)
        if not controls:
            return  # Antwort auf das Freigeben eines Platzes
        c = controls[0]
        if ok:
            self.statusBar().showMessage(f"Zusatzmodul „{c.name}“ bereit", 4000)
            return
        for other in controls:
            self._set_module_value(other, None)
        self._on_device_error(
            f"Zusatzmodul „{c.name}“ läuft nicht: Der Treiber „{c.driver}“ ist nicht in der Firmware "
            f"(Einstellungen → Treiberpakete) oder das Gerät 0x{c.address:02X} antwortet nicht.")

    def _on_driver_value(self, n: int, channel: int, value):
        for c in self._module_controls(n):
            if c.channel == channel:
                self._set_module_value(c, value)

    def _set_module_value(self, c: Control, value):
        if value is None:
            self.board.values.pop(c.id, None)
        else:
            self.board.values[c.id] = value
        tile = self.board.tiles.get(c.id)
        if tile:
            tile.update()

    def _update_displays(self):
        for c in self.profile.controls:
            if c.kind not in ("lcd", "oled"):
                continue
            tile = self.board.tiles.get(c.id)
            if tile:
                tile.update()
            if not (self.link.is_ready and self._i2c_ok):
                continue
            self._send_display(c)

    def _dval_slots(self) -> dict:
        return i2c.dval_slots(self.profile) if self._fw_version >= i2c.DVAL_FIRMWARE else {}

    def _keeps(self, c: Control) -> bool:
        return c.keep_text and self._fw_version >= i2c.OFFLINE_FIRMWARE

    def _send_display(self, c: Control, now: float | None = None):
        """Geänderte Zeilen eines Displays senden."""
        moving = i2c.device_scroll_rows(c, self.profile) if self._fw_version >= i2c.SCROLL_FIRMWARE else {}
        slots = self._dval_slots()
        rows = i2c.render(c, self.profile, self.board.values, self.board.last_card, now,
                          offline=self._keeps(c), rtc=self._rtc_ok, whole=moving, slots=slots)
        table = i2c.dval_commands(self.profile, slots)
        if table != self._dval_sent:  # Tabelle der selbst angezeigten Zustände (nur Heltec)
            self._dval_sent = table
            for line in table:
                self.link.send(line)
        if moving and self._shown.get((c.address, "ms")) != c.scroll_ms:
            self._shown[(c.address, "ms")] = c.scroll_ms
            self.link.send(f"SCS {c.address} {c.scroll_ms}")
        for row, text in enumerate(rows):
            if self._shown.get((c.address, row)) != text:
                self._shown[(c.address, row)] = text
                if row in moving and text:  # nur bei Änderungen: der Arduino schiebt selbst weiter
                    for line in i2c.scroll_commands(c.address, row, text):
                        self.link.send(line)
                else:
                    self.link.send(f"TXT {c.address} {row} {text}")

    def _display_clock_used(self) -> bool:
        return any(c.kind in ("lcd", "oled") and self._keeps(c) and i2c.uses_time(c) for c in self.profile.controls)

    def _check_display_clock(self):
        """Uhr am Arduino abfragen, wenn ein Display sie ohne App anzeigen soll."""
        if self.link.is_ready and not self._clock_wanted and self._display_clock_used():
            self._clock_wanted = True
            self.link.send("CLK")

    def _soft_ok(self, c: Control) -> bool:
        if self._fw_version >= 6 and c.slot >= 0:
            return True
        self.statusBar().showMessage("Software-Eingänge brauchen neue Firmware: Einstellungen → Firmware aufspielen.",
                                     8000)
        return False

    def _on_card(self, uid: str):
        for c in self.profile.controls:
            if c.kind == "rfid":
                self.board.cards[c.id] = (uid, time.strftime("%H:%M:%S"))
                self.board.last_card = c.cards.get(uid) or uid
                tile = self.board.tiles.get(c.id)
                if tile:
                    tile.update()

    def _on_i2c_status(self, address: int, ok: bool):
        if ok:
            self.statusBar().showMessage(f"I²C-Gerät 0x{address:02X} bereit", 4000)
        else:
            self._on_device_error(f"I²C-Gerät 0x{address:02X} antwortet nicht – Verkabelung und Adresse prüfen.")

    def _configure_all(self, trusted: bool = True) -> bool:
        """Arduino passend zum Profil einrichten.

        trusted: Die Änderung kommt von einem Admin in dieser App; ein anderes Logikprogramm auf dem
        Arduino darf dann ohne Rückfrage ersetzt werden.
        """
        if not self.link.is_ready:
            return False
        wanted = boards.get(self.profile.board)
        found = self._fw_board
        if found is None or found.key != wanted.key:
            # Bei falschem Typ bedeuten die Pinnummern etwas anderes -> nichts schalten
            name = found.name if found else "ein unbekanntes Board"
            message = (f"Das Profil „{self.profile.name}“ ist für den {wanted.name}, verbunden ist aber {name}.\n\n"
                       "Ändere in den Einstellungen den Arduino-Typ oder spiele die passende Firmware auf.")
            self.link.close("Falscher Arduino-Typ", safe=True)
            QTimer.singleShot(0, lambda: QMessageBox.warning(self, "Falscher Arduino-Typ", message))
            return False
        self._on_device = False
        self._program, problem = self._compile()
        if not self._logic_ok:
            self.sync.cancel()
            self._apply_config()
            if self.profile.logic:
                self.statusBar().showMessage("Logik braucht neue Firmware: Einstellungen → Firmware aufspielen.", 8000)
            return True
        if problem:
            self._on_device_error(f"Logik ist nicht aktiv: {problem}")
        self._outdated = self._program.needs > self._fw_version
        if self._outdated:
            # nichts löschen: was auf dem Arduino gespeichert ist, läuft bis zum Firmware-Update weiter
            self.sync.cancel()
            self._program = logic.Program()
            self._apply_config()
            self._on_device_error("Diese Logik braucht neuere Firmware: Einstellungen → Firmware aufspielen.")
            return True
        self._trusted = trusted
        self.sync.query(self._program)
        return True

    def _compile(self) -> tuple[logic.Program, str]:
        try:
            return logic.compile_logic(self.profile), ""
        except logic.LogicError as e:
            return logic.Program(), str(e)

    def _apply_config(self):
        """Pins und Geräte einrichten. Pins einer laufenden Logik lässt RESET unangetastet."""
        self._shown.clear()
        self._modules = []
        for c in self.profile.controls:
            if c.kind == "module":
                self.board.values.pop(c.id, None)
        self.link.send("RESET")
        self._dval_sent = []  # RESET leert die Tabelle der Anzeigewerte
        self.link.send(f"TIMEOUT {self.cfg.timeout_ms}")
        for c in self.profile.controls:
            self._configure_control(c)
        self.link.send("GET")

    # =============================================================== logik
    def _on_logic_compared(self, same: bool, device_count: int):
        if same:
            self._apply_config()
            self._logic_ready()
            return
        if device_count and not self._trusted:
            # erst nach dem Signal fragen, sonst läuft der Dialog mitten im Lesen der Schnittstelle
            QTimer.singleShot(0, self._ask_replace_logic)
            return
        self._replace_logic()

    def _ask_replace_logic(self):
        if not self.link.is_ready:
            return
        self._release_held()
        box = QMessageBox(QMessageBox.Icon.Question, "Logik auf dem Arduino",
                          "Auf dem Arduino läuft ein anderes Logikprogramm als im Profil "
                          f"„{self.profile.name}“.\n\nErsetzen darf es nur ein Admin.", parent=self)
        replace = box.addButton("Ersetzen", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Trennen", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if not self.link.is_ready:
            return
        if box.clickedButton() is replace and self._require_admin():
            if self.link.is_ready:
                self._replace_logic()
        else:
            self.link.close("Getrennt – die Logik auf dem Arduino läuft unverändert weiter", safe=True)

    def _replace_logic(self):
        program = self._program
        if program.uses_lora and not self._antenna_ok():
            self.link.close("Getrennt – ohne Antenne wird keine Funk-Logik übertragen", safe=True)
            return

        def cleared():
            self._apply_config()
            if program.uses_lora:  # die Funk-Einstellung muss auf dem Board stehen, bevor die Logik startet
                s = lora_dialog.settings(self.profile)
                self.link.send(f"LORA SAVE {s['khz']} {s['bw']} {s['sf']} {s['cr']} {s['dbm']}")
            if len(program):
                self.sync.upload(program, uploaded)
            else:
                self._logic_ready()

        def uploaded():
            self.link.send("GET")
            self.statusBar().showMessage("Logik läuft auf dem Arduino", 5000)
            self._logic_ready()

        self.sync.clear(cleared)

    def _antenna_ok(self) -> bool:
        """Die Logik funkt von selbst, auch ohne PC: vorher bestätigen lassen, dass eine Antenne dran ist."""
        self._release_held()
        s = lora_dialog.settings(self.profile)
        answer = QMessageBox.question(
            self, "Funk in der Logik",
            "Die Logik dieses Profils nutzt Funk und sendet danach von selbst, auch ohne PC.\n\n"
            f"Funkeinstellung: {s['khz'] / 1000:.3f} MHz, {s['bw']} kHz, SF {s['sf']}, 4/{s['cr']}, {s['dbm']} dBm "
            "(zu ändern im Fenster „Funk“).\n\nIst am Board eine passende Antenne angeschlossen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        return answer == QMessageBox.StandardButton.Yes and self.link.is_ready

    def _logic_ready(self):
        self._on_device = True
        if self._program.uses_clock:
            self._clock_wanted = True
            self.link.send("CLK")
        if self._logic_editor:
            self._logic_editor.refresh_online()

    def _on_logic_failed(self, message: str):
        self._on_device_error(message)
        self._program = logic.Program()
        self._apply_config()

    def _set_clock(self):
        now = datetime.now()
        self.link.send(f"CLK SET {now.year % 100} {now.month} {now.day} {now.hour} {now.minute} {now.second}", 20)

    def _on_clock(self, day: str, clock: str, valid: bool):
        wanted, self._clock_wanted = self._clock_wanted, False
        if self._logic_editor:
            self._logic_editor.show_clock(day, clock, valid)
        if not day:
            self._rtc_ok = False
        elif valid:
            self._rtc_ok = True
        if not wanted:
            return
        if not day:
            self._on_device_error("Keine Uhr DS3231 gefunden – die Zeitschaltuhr bleibt aus."
                                  if self._program.uses_clock else
                                  "Keine Uhr DS3231 gefunden – ohne App kann das Display keine Uhrzeit zeigen.")
            return
        try:
            off = abs((datetime.fromisoformat(f"{day} {clock}") - datetime.now()).total_seconds())
        except ValueError:
            off = None
        # zeigt ein Display die Uhr selbst an, fällt schon eine kleine Abweichung auf
        if not valid or off is None or off > (2 if self._display_clock_used() else 30):
            self._set_clock()  # auch nach Sommer-/Winterzeit
            self.statusBar().showMessage("Uhr am Arduino wurde nach dem PC gestellt", 6000)

    def _open_lora(self):
        if not self._require_admin():
            return
        if self._fw_board is None or self._fw_board.key != self.profile.board or not self._fw_board.lora:
            QMessageBox.information(self, "Funk", "Verbinde zuerst das Heltec WiFi LoRa 32 V3 (Profil und Board "
                                    "müssen übereinstimmen).")
            return
        dlg = LoraDialog(self.link, self.profile, self._schedule_save, self)
        dlg.exec()

    def _edit_logic(self):
        if self._logic_editor:
            self._logic_editor.bring_to_front()
            return
        if not self._require_admin():
            return
        self._release_held()
        self.edit_btn.setChecked(False)
        self._logic_editor = LogicEditor(self, self.profile)
        self._logic_editor.closed.connect(self._logic_closed)
        self._logic_editor.show()

    def _logic_closed(self):
        self._logic_editor = None
        if self.link.is_ready and self._logic_ok:
            self.link.send("LG MON 0")
        self._schedule_save()  # Fenstergröße

    def _logic_open(self) -> bool:
        """Solange das Logik-Fenster offen ist, bleiben Elemente und Profile unverändert."""
        if not self._logic_editor:
            return False
        self.statusBar().showMessage("Schließe zuerst das Logik-Fenster.", 5000)
        self._logic_editor.bring_to_front()
        return True

    def apply_logic(self, profile: Profile, blocks: list, networks: list) -> bool:
        """Aus dem Logik-Editor: speichern und auf den Arduino übertragen."""
        if not self.is_admin or profile is not self.profile:
            return False
        profile.logic = copy.deepcopy(blocks)
        profile.networks = copy.deepcopy(networks)
        self._save_now()
        self.board.rebuild()
        # nur neu einrichten, wenn sich das Programm geändert hat – sonst bleiben alle Ausgänge ruhig
        if self.link.is_ready and (not self._on_device or self._logic_changed()):
            self._configure_all()
        return True

    @property
    def logic_supported(self) -> bool:
        return self._logic_ok

    def logic_state(self) -> tuple[str, logic.Program | None]:
        """(Hinweis, laufendes Programm) für den Logik-Editor."""
        if not self.link.is_ready:
            return "Nicht verbunden – Änderungen werden beim nächsten Verbinden übertragen.", None
        if not self._logic_ok:
            return "Der Arduino braucht neue Firmware: Einstellungen → Firmware aufspielen.", None
        if self._outdated:
            return "Diese Logik braucht neuere Firmware: Einstellungen → Firmware aufspielen.", None
        if self.sync.busy:
            return "Übertrage …", None
        if not self._on_device:
            return "Auf dem Arduino läuft die Logik nicht.", None
        if not len(self._program):
            return "Verbunden – keine Logik auf dem Arduino.", self._program
        return "Online: Die Logik läuft auf dem Arduino. Grün = AN.", self._program

    def set_clock_from_pc(self):
        if self.link.is_ready and self._logic_ok:
            self._set_clock()

    def _logic_changed(self) -> bool:
        """Passt das Programm auf dem Arduino noch zum Profil? Wenn nicht, alles neu einrichten."""
        program, _ = self._compile()
        return program.records != self._program.records or program.roles != self._program.roles

    # ============================================================= actions
    def _on_action(self, c: Control, kind: str, value: int):
        if not self.link.is_ready:
            return
        if c.kind in SOFT_KINDS:
            if self._soft_ok(c):
                # nach dem Drücken kurz warten, damit die Logik auch einen sehr kurzen Klick sieht
                self.link.send(f"VI {c.slot} {int(bool(value))}", 30 if value else 0)
            return
        inv = int(c.inverted)
        if kind == "set":
            if value and c.group:
                for o in self.profile.controls:
                    if o is not c and o.group == c.group and o.kind in OUTPUT_KINDS and self.board.values.get(o.id) \
                            and self.board.logic_roles.get(o.id) != "assign":
                        if o.kind == "pwm":
                            self.link.send(f"PWM {o.pin} {255 if o.inverted else 0}")
                        else:
                            self.link.send(f"SET {o.pin} {int(o.inverted)}")
            self.link.send(f"SET {c.pin} {int(bool(value)) ^ inv}")
        elif kind == "pulse":
            if c.group:
                for o in self.profile.controls:
                    if o is not c and o.group == c.group and o.kind in ("toggle", "momentary") and self.board.values.get(o.id) \
                            and self.board.logic_roles.get(o.id) != "assign":
                        self.link.send(f"SET {o.pin} {int(o.inverted)}")
            self.link.send(f"PULSE {c.pin} {c.pulse_ms} {1 ^ inv}")
        elif kind == "pwm":
            self.link.send(f"PWM {c.pin} {255 - value if inv else value}")

    def _controls_on(self, pin: int, kinds) -> list[Control]:
        return [c for c in self.profile.controls if c.pin == pin and c.kind in kinds]

    def _remember(self, c: Control, v: int):
        if c.kind in ("toggle", "pwm", "vswitch") and c.state != v:
            c.state = v
            self._schedule_save()

    def _on_output(self, pin: int, v: int):
        for c in self._controls_on(pin, OUTPUT_KINDS):
            if c.kind == "pwm":
                logical = (0 if v else 255) if c.inverted else (255 if v else 0)
            else:
                logical = v ^ int(c.inverted)
            self.board.set_value(c.id, logical)
            self._remember(c, logical)

    def _on_pwm(self, pin: int, v: int):
        for c in self._controls_on(pin, OUTPUT_KINDS):
            if c.kind == "pwm":
                logical = 255 - v if c.inverted else v
            else:
                logical = int(v > 0) ^ int(c.inverted)
            self.board.set_value(c.id, logical)
            self._remember(c, logical)

    def _on_input(self, pin: int, v: int):
        for c in self._controls_on(pin, {"input"}):
            self.board.set_value(c.id, v ^ int(c.inverted))

    def _on_soft(self, mask: int):
        for c in self.profile.controls:
            if c.kind in SOFT_KINDS and c.slot >= 0:
                v = mask >> c.slot & 1
                self.board.set_value(c.id, v)
                self._remember(c, v)

    def _on_analog(self, pin: int, v: int):
        for c in self._controls_on(pin, {"analog"}):
            self.board.set_value(c.id, v)

    # ============================================================= editing
    def _apply_edit(self, target: Control, src: Control):
        for f in fields(Control):
            if f.name not in ("id", "row", "col", "state"):
                setattr(target, f.name, getattr(src, f.name))

    def _edit_control(self, c: Control):
        if not self._require_admin():
            return
        old = copy.copy(c)
        dlg = ControlDialog(c, self.profile, self, link=self.link)
        if dlg.exec() != ControlDialog.DialogCode.Accepted:
            return
        if dlg.deleted:
            using = [b for b in self.profile.logic if b["ref"] == c.id]
            if using and QMessageBox.question(
                    self, "Element löschen",
                    f"„{c.name}“ wird in der Logik verwendet. Die {len(using)} betroffenen Bausteine werden "
                    "mit gelöscht. Fortfahren?") != QMessageBox.StandardButton.Yes:
                return
            for b in using:
                logic.remove_block(self.profile.logic, b["id"])
            self.profile.controls.remove(c)
            self.board.values.pop(c.id, None)
            self._release_control(old)
            if self.link.is_ready and self._logic_changed():
                self._configure_all()
        else:
            kind_changed = dlg.c.kind != c.kind
            if "module" in (c.kind, dlg.c.kind):
                self.board.values.pop(c.id, None)
            self._apply_edit(c, dlg.c)
            if kind_changed:
                c.state = 0
                self.board.values.pop(c.id, None)
            if self.link.is_ready:
                if self.profile.logic and self._logic_changed():
                    self._configure_all()
                else:
                    if (old.pin, old.address, old.kind, old.slot) != (c.pin, c.address, c.kind, c.slot):
                        self._release_control(old)
                    self._configure_control(c)
                    if c.kind == "module":
                        self.link.send("GET")  # Werte neu melden lassen
        self._schedule_save()
        self.board.rebuild()

    def _add_control(self, row: int, col: int):
        if not self._require_admin():
            return
        used = {c.pin for c in self.profile.controls}
        board = boards.get(self.profile.board)
        preferred = [p for p in board.digital_pins if board.key != "mega" or 22 <= p < 54]
        pin = next((p for p in preferred if p not in used),
                   next((p for p in board.digital_pins if p not in used), 2))
        c = Control(new_id(), "Neues Element", "toggle", pin, row, col)
        if any(i2c.on_bus(o) for o in self.profile.controls):
            used |= {board.sda, board.scl}
            c.pin = next((p for p in preferred if p not in used), c.pin)
        dlg = ControlDialog(c, self.profile, self, is_new=True, link=self.link)
        if dlg.exec() != ControlDialog.DialogCode.Accepted:
            return
        new = dlg.c
        self.profile.controls.append(new)
        if not self.board.fits(new):
            new.w, new.h = 1, 1
        if self.link.is_ready:
            if self.profile.logic and self._logic_changed():
                self._configure_all()
            else:
                self._configure_control(new)
                if new.kind == "module":
                    self.link.send("GET")
        self._schedule_save()
        self.board.rebuild()

    def _settings(self):
        if self._logic_open() or not self._require_admin():
            return
        dlg = SettingsDialog(self.cfg, self.profile, self)
        accepted = dlg.exec() == SettingsDialog.DialogCode.Accepted
        if dlg.password_changed:
            self._save_now()
        if not accepted:
            return
        self.cfg.timeout_ms = dlg.timeout.value()
        self.cfg.autoconnect = dlg.autoconnect.isChecked()
        self.cfg.tile_height = dlg.tile_h.value()
        self.profile.columns = dlg.columns.value()
        self.board.tile_h = self.cfg.tile_height
        board_changed = self._change_board(dlg.board.currentData())
        self.board.rebuild()
        if self.link.is_open and board_changed:
            self._disconnect("Arduino-Typ geändert – getrennt. Zum Verbinden „Verbinden“ klicken.")
        elif self.link.is_ready:
            if board_changed:
                self._configure_all()
            else:
                self.link.send(f"TIMEOUT {self.cfg.timeout_ms}")
        self._schedule_save()
        # nicht aufspielen, wenn der gewünschte Arduino-Typ abgelehnt wurde
        if dlg.flash_requested and self.profile.board == dlg.board.currentData():
            self._flash_firmware()
        elif dlg.drivers_requested:
            packages = DriverDialog(self.profile, self)
            if packages.exec() == DriverDialog.DialogCode.Accepted:
                self._flash_firmware(packages.with_drivers)

    def _change_board(self, key: str) -> bool:
        """Arduino-Typ des Profils wechseln, Pins übernehmen. False, wenn nichts geändert wurde."""
        old, new = boards.get(self.profile.board), boards.get(key)
        if old.key == new.key:
            return False
        bus = {new.sda, new.scl} if any(i2c.on_bus(c) for c in self.profile.controls) else set()
        moved = {}
        for c in self.profile.controls:
            if c.kind in NO_PIN_KINDS:
                moved[c.id] = -1  # I²C-Adresse bzw. Software-Eingang statt eines Pins
            else:
                pin = boards.remap_pin(c.pin, old, new, c.kind)
                moved[c.id] = None if pin in bus else pin
        problems = [f"• {c.name} ({old.pin_label(c.pin)})" for c in self.profile.controls if moved[c.id] is None]
        if problems:
            QMessageBox.warning(
                self, "Arduino-Typ nicht geändert",
                f"Diese Elemente benutzen Pins, die es beim {new.name} so nicht gibt:\n\n" +
                "\n".join(problems) + "\n\nLege sie zuerst auf andere Pins oder lege für den anderen Arduino "
                "ein eigenes Profil an.")
            return False
        self._release_held()
        if self.link.is_ready:
            self.link.send("RESET")  # solange die alten Pinnummern noch gelten
        for c in self.profile.controls:
            c.pin = moved[c.id]
        self.profile.board = new.key
        self._button_texts()
        return True

    # ============================================================ firmware
    def _flash_firmware(self, with_drivers: bool | None = None):
        """with_drivers None: auf dem Mega die installierten Treiberpakete mit einbauen."""
        if not self._require_admin():
            return
        port = self.port_combo.currentData()
        if not port:
            QMessageBox.information(self, "Firmware aufspielen",
                                    "Kein Port ausgewählt. Stecke den Arduino an und wähle oben den Port.")
            return
        self._release_held()
        board = boards.get(self.profile.board)
        packages = drivers.installed() if with_drivers is not False and board.key == "mega" else []
        hexfile = None
        if packages:  # erst bauen, dann trennen: schlägt es fehl, läuft alles weiter
            build = BuildDialog(board, packages, self)
            if build.exec() != BuildDialog.DialogCode.Accepted:
                return
            hexfile = build.hexfile  # None: der Nutzer will doch ohne Treiber
        if self.link.is_open:
            self._disconnect("Getrennt")
        self._flashing = True
        try:
            note = "Mit Treibern: " + ", ".join(p.name for p in packages) if hexfile else ""
            dlg = FlashDialog(board, port, self, hexfile=hexfile, note=note)
            dlg.exec()
        finally:
            self._flashing = False
        if dlg.success:
            self._refresh_ports()
            self._connect()

    # ============================================================ profiles
    def _refresh_profiles(self):
        self.profile_combo.clear()
        for p in self.cfg.profiles:
            self.profile_combo.addItem(p.name)
        self.profile_combo.setCurrentText(self.cfg.active)
        QTimer.singleShot(0, self, self._adapt)

    def _choose_profile(self, name: str):
        """Auswahl in der Topbar – ein Profilwechsel stellt alle Pins um."""
        if name != self.cfg.active and (self._logic_open() or not self._require_admin()):
            self.profile_combo.setCurrentText(self.cfg.active)
            return
        self._switch_profile(name)

    def _switch_profile(self, name: str):
        if name == self.cfg.active and self.board.profile is self.profile:
            return
        self._release_held()
        self.cfg.active = name
        self.board.set_profile(self.profile)
        self._button_texts()
        self._refresh_profiles()
        self._configure_all()
        self._schedule_save()

    def _ask_name(self, title: str, default: str) -> str | None:
        name, ok = QInputDialog.getText(self, title, "Name:", text=default)
        name = name.strip()
        return name if ok and name else None

    def _profile_new(self):
        if self._logic_open() or not self._require_admin():
            return
        name = self._ask_name("Neues Profil", self.cfg.unique_name("Profil"))
        if not name:
            return
        types = list(boards.BOARDS.values())
        choice, ok = QInputDialog.getItem(self, "Neues Profil", "Arduino-Typ:", [b.name for b in types],
                                          types.index(boards.get(self.profile.board)), False)
        if ok:
            board = next(b.key for b in types if b.name == choice)
            self.cfg.profiles.append(Profile(self.cfg.unique_name(name), board=board))
            self._switch_profile(self.cfg.profiles[-1].name)

    def _profile_duplicate(self):
        if self._logic_open() or not self._require_admin():
            return
        name = self._ask_name("Profil duplizieren", self.cfg.unique_name(self.profile.name + " Kopie"))
        if name:
            p = copy.deepcopy(self.profile)
            p.name = self.cfg.unique_name(name)
            self.cfg.profiles.append(p)
            self._switch_profile(p.name)

    def _profile_rename(self):
        if self._logic_open() or not self._require_admin():
            return
        name = self._ask_name("Profil umbenennen", self.profile.name)
        if name and name != self.profile.name:
            name = self.cfg.unique_name(name)
            self.profile.name = name
            self.cfg.active = name
            self._refresh_profiles()
            self._schedule_save()

    def _profile_delete(self):
        if self._logic_open() or not self._require_admin():
            return
        if len(self.cfg.profiles) < 2:
            QMessageBox.information(self, "Profil löschen", "Das letzte Profil kann nicht gelöscht werden.")
            return
        if QMessageBox.question(self, "Profil löschen",
                                f"Profil „{self.profile.name}“ wirklich löschen?") != QMessageBox.StandardButton.Yes:
            return
        self.cfg.profiles.remove(self.profile)
        self._switch_profile(self.cfg.profiles[0].name)

    def _profile_export(self):
        path, _ = QFileDialog.getSaveFileName(self, "Profil exportieren", f"{self.profile.name}.json", "JSON (*.json)")
        if path:
            data = self.profile.to_dict()
            images = export_images(c.icon for c in self.profile.controls)
            if images:
                data["images"] = images
            try:
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            except OSError as e:
                QMessageBox.warning(self, "Export fehlgeschlagen", str(e))
                return
            self.statusBar().showMessage(f"Exportiert: {path}", 4000)

    def _profile_import(self):
        if self._logic_open() or not self._require_admin():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Profil importieren", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            p = Profile.from_dict(data)
            mapping = import_images(data.get("images", {}))
        except Exception as e:
            QMessageBox.warning(self, "Import fehlgeschlagen", str(e))
            return
        p.name = self.cfg.unique_name(p.name)
        renamed = {}
        for c in p.controls:
            old_id, c.id = c.id, new_id()
            renamed[old_id] = c.id
            c.icon = mapping.get(c.icon, c.icon)
        for b in p.logic:
            b["ref"] = renamed.get(b["ref"], "")
        self.cfg.profiles.append(p)
        self._switch_profile(p.name)

    # ============================================================= hotkeys
    def _release_held(self):
        for c in list(self._held.values()):
            t = self.board.tiles.get(c.id)
            if t:
                t.hotkey_release()
        self._held.clear()
        self.board.release_all()

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease) and isinstance(obj, QWindow) \
                and obj is self.windowHandle() and not self.board.edit and QApplication.activeModalWidget() is None:
            fw = QApplication.focusWidget()
            if isinstance(fw, (QLineEdit, QAbstractSpinBox, QKeySequenceEdit)) or \
                    (isinstance(fw, QPlainTextEdit) and not fw.isReadOnly()):
                return False
            key = ev.key()
            if t == QEvent.Type.KeyPress:
                if ev.isAutoRepeat():
                    return key in self._held
                seq = QKeySequence(ev.keyCombination()).toString()
                c = next((c for c in self.profile.controls if c.hotkey and c.hotkey == seq), None)
                if c and c.id in self.board.tiles:
                    self._held[key] = c
                    self.board.tiles[c.id].hotkey_press()
                    return True
            else:
                if ev.isAutoRepeat():
                    return key in self._held
                c = self._held.pop(key, None)
                if c:
                    tile = self.board.tiles.get(c.id)
                    if tile:
                        tile.hotkey_release()
                    return True
        return super().eventFilter(obj, ev)

    def changeEvent(self, ev):
        if ev.type() == QEvent.Type.ActivationChange and not self.isActiveWindow():
            self._release_held()  # Taster nie "hängen" lassen
        super().changeEvent(ev)

    def closeEvent(self, ev):
        if self._logic_editor and not self._logic_editor.close():
            ev.ignore()
            return
        self.cfg.geometry = bytes(self.saveGeometry().toBase64().data()).decode()
        self._disconnect("")
        self._save_now()
        super().closeEvent(ev)
