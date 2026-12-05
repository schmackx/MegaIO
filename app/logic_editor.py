"""Grafischer Editor für die Logik (Funktionsplan): Bausteine setzen und verbinden."""
import copy
from datetime import datetime

from PySide6.QtCore import QPointF, QRectF, Qt, QTime, QTimer, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout,
                               QLabel, QMenu, QMessageBox, QPushButton, QScrollArea, QSpinBox, QTimeEdit,
                               QVBoxLayout, QWidget)

from . import boards, logic
from .config import KINDS, Profile
from .theme import qcolor

W = 168
HEAD = 40       # Titel und Kurztext
ROW = 22        # Abstand der Anschlüsse
PORT = 7        # Fangradius ist größer, siehe Canvas.port_at
GRID = 10
GROUPS = ("Signale", "Verknüpfen", "Zeit", "Ausgänge")


def height(b: dict) -> int:
    return HEAD + max(1, logic.input_count(b)) * ROW + 6


def rect(b: dict) -> QRectF:
    return QRectF(b["x"], b["y"], W, height(b))


def in_port(b: dict, i: int) -> QPointF:
    return QPointF(b["x"], b["y"] + HEAD + ROW / 2 + i * ROW)


def out_port(b: dict) -> QPointF:
    return QPointF(b["x"] + W, b["y"] + HEAD + ROW / 2)


class Canvas(QWidget):
    selected = Signal()
    changed = Signal()

    def __init__(self, profile: Profile, blocks: list):
        super().__init__()
        self.profile = profile
        self.blocks = blocks
        self.current = ""       # ID des gewählten Bausteins
        self.error = ""         # ID des fehlerhaften Bausteins
        self.active: set = set()  # IDs der Bausteine mit Ausgang AN (Online-Ansicht)
        self.online = False
        self._move = None       # (Baustein, Versatz)
        self._wire = None       # {"src" | "dst", Startpunkt, aktueller Punkt, bewegt}
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.fit()

    def get(self, bid: str) -> dict | None:
        return next((b for b in self.blocks if b["id"] == bid), None)

    def fit(self):
        w = max((b["x"] + W + 40 for b in self.blocks), default=0)
        h = max((b["y"] + height(b) + 160 for b in self.blocks), default=0)
        self.setMinimumSize(max(620, w), max(480, h))
        self.update()

    def select(self, bid: str):
        self.current = bid
        self.update()
        self.selected.emit()

    def block_at(self, pos: QPointF) -> dict | None:
        return next((b for b in reversed(self.blocks) if rect(b).contains(pos)), None)

    def port_at(self, pos: QPointF):
        """("in", Baustein, Nummer) oder ("out", Baustein, 0)."""
        def near(p):
            return abs(p.x() - pos.x()) <= 12 and abs(p.y() - pos.y()) <= ROW / 2
        for b in reversed(self.blocks):
            if logic.TYPES[b["t"]].output and near(out_port(b)):
                return "out", b, 0
            for i in range(logic.input_count(b)):
                if near(in_port(b, i)):
                    return "in", b, i
        return None

    @staticmethod
    def link_of(b: dict, i: int):
        return b["in"][i] if i < len(b["in"]) else None

    # -------------------------------------------------------------- zeichnen
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), qcolor("log_bg"))
        p.setPen(QPen(qcolor("track"), 1.4))
        area = ev.rect()
        for x in range(area.left() // 20 * 20, area.right() + 1, 20):
            for y in range(area.top() // 20 * 20, area.bottom() + 1, 20):
                p.drawPoint(x, y)

        for b in self.blocks:
            for i in range(logic.input_count(b)):
                link = self.link_of(b, i)
                src = self.get(link[0]) if link else None
                if src:
                    on = self.online and src["id"] in self.active
                    self._draw_wire(p, out_port(src), in_port(b, i), on, bool(link[1]))
        if self._wire and self._wire["moved"]:
            a, z = self._wire["from"], self._wire["to"]
            if "dst" in self._wire:
                a, z = z, a
            self._draw_wire(p, a, z, False, False, dashed=True)

        for b in self.blocks:
            self._draw_block(p, b)
        if not self.blocks:
            p.setPen(qcolor("muted"))
            p.drawText(QRectF(self.rect()).adjusted(40, 40, -40, -40), Qt.AlignmentFlag.AlignCenter,
                       "Noch keine Logik.\n\nWähle links eine Vorlage (z. B. „Treppenlicht“)\n"
                       "oder füge einzelne Bausteine ein.")
        p.end()

    def _draw_wire(self, p, a: QPointF, z: QPointF, on: bool, negated: bool, dashed=False):
        end = QPointF(z.x() - (9 if negated else 0), z.y())
        path = QPainterPath(a)
        if end.x() >= a.x() + 16:
            mid = (a.x() + end.x()) / 2
            path.lineTo(mid, a.y())
            path.lineTo(mid, end.y())
        else:  # Rückführung außen herum
            low = max(a.y(), end.y()) + 46
            path.lineTo(a.x() + 12, a.y())
            path.lineTo(a.x() + 12, low)
            path.lineTo(end.x() - 14, low)
            path.lineTo(end.x() - 14, end.y())
        path.lineTo(end)
        pen = QPen(qcolor("ok_fg" if on else "border_hover"), 2.6 if on else 1.6)
        if dashed:
            pen = QPen(qcolor("accent"), 1.6, Qt.PenStyle.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    def _draw_block(self, p, b: dict):
        bt = logic.TYPES[b["t"]]
        r = rect(b)
        on = self.online and b["id"] in self.active
        sink = not bt.output
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor("tile_bg"))
        p.drawRoundedRect(r, 3, 3)
        p.setBrush(qcolor("ok_bg" if on else "selection" if sink else "pill_bg"))
        p.drawRect(QRectF(r.left(), r.top(), r.width(), 21))
        if b["id"] == self.error:
            pen = QPen(qcolor("danger_fg"), 2)
        elif b["id"] == self.current:
            pen = QPen(qcolor("accent"), 2)
        elif on:
            pen = QPen(qcolor("ok_fg"), 1.4)
        else:
            pen = QPen(qcolor("tile_border"), 1)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 3, 3)

        f = QFont(self.font())
        f.setPointSizeF(9)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(qcolor("text"))
        p.drawText(QRectF(r.left() + 8, r.top() + 1, W - 16, 20), Qt.AlignmentFlag.AlignVCenter, bt.title)
        f.setWeight(QFont.Weight.Normal)
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(qcolor("muted"))
        text = QFontMetrics(f).elidedText(logic.summary(b, self.profile), Qt.TextElideMode.ElideRight, W - 16)
        p.drawText(QRectF(r.left() + 8, r.top() + 22, W - 16, 17), Qt.AlignmentFlag.AlignVCenter, text)

        for i in range(logic.input_count(b)):
            pt = in_port(b, i)
            link = self.link_of(b, i)
            p.setPen(qcolor("muted"))
            label = bt.inputs[i] if i < len(bt.inputs) else ""
            p.drawText(QRectF(pt.x() + 11, pt.y() - 9, 60, 18), Qt.AlignmentFlag.AlignVCenter, label)
            if link and link[1]:  # Negation als Kringel wie im Funktionsplan
                p.setPen(QPen(qcolor("text"), 1.6))
                p.setBrush(qcolor("tile_bg"))
                p.drawEllipse(QPointF(pt.x() - 5, pt.y()), 4.5, 4.5)
            else:
                self._draw_port(p, pt, bool(link))
        if bt.output:
            pt = out_port(b)
            p.setPen(qcolor("muted"))
            p.drawText(QRectF(pt.x() - 40, pt.y() - 9, 29, 18),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, "Q")
            self._draw_port(p, pt, True, on)

    @staticmethod
    def _draw_port(p, pt: QPointF, used: bool, on=False):
        p.setPen(QPen(qcolor("ok_fg" if on else "border_hover"), 1.4))
        p.setBrush(qcolor("ok_fg" if on else "border_hover" if used else "tile_bg"))
        p.drawRect(QRectF(pt.x() - PORT / 2, pt.y() - PORT / 2, PORT, PORT))

    # ----------------------------------------------------------------- maus
    def mousePressEvent(self, e):
        self.setFocus()
        pos = e.position()
        if e.button() == Qt.MouseButton.RightButton:
            self._menu(pos, e.globalPosition().toPoint())
            return
        if e.button() != Qt.MouseButton.LeftButton:
            return
        port = self.port_at(pos)
        if port:
            side, b, i = port
            start = out_port(b) if side == "out" else in_port(b, i)
            self._wire = {("src" if side == "out" else "dst"): (b["id"], i), "from": start, "to": pos,
                          "moved": False}
            self.select(b["id"])
            return
        b = self.block_at(pos)
        self.select(b["id"] if b else "")
        if b:
            self.blocks.remove(b)  # nach oben holen
            self.blocks.append(b)
            self._move = (b, pos - QPointF(b["x"], b["y"]))

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._wire:
            self._wire["to"] = pos
            if (pos - self._wire["from"]).manhattanLength() > 8:
                self._wire["moved"] = True
            self.update()
        elif self._move:
            b, off = self._move
            x = max(GRID, round((pos.x() - off.x()) / GRID) * GRID)
            y = max(GRID, round((pos.y() - off.y()) / GRID) * GRID)
            if (x, y) != (b["x"], b["y"]):
                b["x"], b["y"] = int(x), int(y)
                self.fit()
                self.changed.emit()
        else:
            self.setCursor(Qt.CursorShape.CrossCursor if self.port_at(pos) else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, e):
        self._move = None
        wire, self._wire = self._wire, None
        if not wire:
            return
        pos = e.position()
        port = self.port_at(pos)
        if not wire["moved"]:  # nur angeklickt: Eingang negieren
            if "dst" in wire:
                bid, i = wire["dst"]
                b = self.get(bid)
                link = self.link_of(b, i)
                if link:
                    link[1] = not link[1]
                    self.changed.emit()
        elif "src" in wire:
            target = None
            if port and port[0] == "in":
                target = (port[1], port[2])
            else:  # auf den Baustein gezogen: ersten freien Eingang nehmen
                b = self.block_at(pos)
                if b:
                    free = next((i for i in range(logic.input_count(b)) if not self.link_of(b, i)), None)
                    if free is not None:
                        target = (b, free)
            if target and target[0]["id"] != wire["src"][0]:
                logic.connect(target[0], target[1], wire["src"][0])
                self.changed.emit()
        else:
            bid, i = wire["dst"]
            src = port[1] if port and port[0] == "out" else self.block_at(pos)
            if src and logic.TYPES[src["t"]].output and src["id"] != bid:
                logic.connect(self.get(bid), i, src["id"])
                self.changed.emit()
        self.fit()

    def _menu(self, pos: QPointF, screen):
        port = self.port_at(pos)
        menu = QMenu(self)
        if port and port[0] == "in" and self.link_of(port[1], port[2]):
            b, i = port[1], port[2]
            link = self.link_of(b, i)
            menu.addAction("Negation entfernen" if link[1] else "Eingang negieren",
                           lambda: (link.__setitem__(1, not link[1]), self.changed.emit(), self.update()))
            menu.addAction("Verbindung lösen",
                           lambda: (logic.connect(b, i, None), self.changed.emit(), self.fit()))
        else:
            b = self.block_at(pos)
            if not b:
                return
            self.select(b["id"])
            menu.addAction("Baustein löschen", self.delete_current)
        menu.exec(screen)

    def delete_current(self):
        if not self.get(self.current):
            return
        logic.remove_block(self.blocks, self.current)
        self.select("")
        self.fit()
        self.changed.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_current()
        else:
            super().keyPressEvent(e)


class LogicEditor(QDialog):
    def __init__(self, window, profile: Profile):
        super().__init__(window)
        self.window_ = window
        self.profile = profile
        self.blocks = copy.deepcopy(profile.logic)
        self._saved = copy.deepcopy(profile.logic)
        self._monitoring = False
        self.setWindowTitle(f"Logik – Profil „{profile.name}“")
        screen = self.screen().availableGeometry()
        self.resize(min(1220, screen.width() - 40), min(760, screen.height() - 60))

        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        v.setSpacing(8)
        self.online_label = QLabel()
        self.online_label.setObjectName("Info")
        v.addWidget(self.online_label)

        row = QHBoxLayout()
        row.setSpacing(8)
        v.addLayout(row, 1)
        row.addWidget(self._build_palette())

        self.canvas = Canvas(profile, self.blocks)
        scroll = self.scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.canvas)
        row.addWidget(scroll, 1)

        side = QScrollArea()
        side.setWidgetResizable(True)
        side.setFixedWidth(290)
        self.side = side
        row.addWidget(side)

        help_line = QLabel("Verbinden: vom Ausgang (Q) zu einem Eingang ziehen  ·  Eingang anklicken = negieren  ·  "
                           "Rechtsklick = lösen/löschen  ·  Entf = Baustein löschen")
        help_line.setObjectName("Help")
        help_line.setWordWrap(True)
        v.addWidget(help_line)

        bottom = QHBoxLayout()
        self.status = QLabel()
        self.status.setWordWrap(True)
        bottom.addWidget(self.status, 1)
        self.clock_label = QLabel()
        self.clock_label.setObjectName("Muted")
        self.clock_btn = QPushButton("Uhr nach PC stellen")
        self.clock_btn.setAutoDefault(False)
        self.clock_btn.clicked.connect(self.window_.set_clock_from_pc)
        self.apply_btn = QPushButton("Übernehmen")
        self.apply_btn.setObjectName("Primary")
        self.apply_btn.setToolTip("Speichern und auf den Arduino übertragen")
        self.apply_btn.clicked.connect(self.apply)
        close = QPushButton("Schließen")
        close.clicked.connect(self.reject)
        for b in (self.apply_btn, close):
            b.setAutoDefault(False)
        for w in (self.clock_label, self.clock_btn, self.apply_btn, close):
            bottom.addWidget(w)
        v.addLayout(bottom)

        self.canvas.selected.connect(self._build_properties)
        self.canvas.changed.connect(self._on_changed)
        link = window.link
        link.lg_values.connect(self._on_values)

        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self.refresh_online)
        self._timer.start()
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(2000)
        self._clock_timer.timeout.connect(self._ask_clock)
        self._clock_timer.start()

        self._build_properties()
        self._check()
        self.refresh_online()

    # ------------------------------------------------------------- palette
    def _build_palette(self) -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 8, 0)
        v.setSpacing(3)

        def head(text):
            lab = QLabel(text)
            lab.setObjectName("Muted")
            v.addSpacing(5)
            v.addWidget(lab)

        def button(text, tip, action):
            b = QPushButton(text.replace("&", "&&"))  # sonst Tastenkürzel statt „&“
            b.setAutoDefault(False)
            b.setToolTip(tip)
            b.setStyleSheet("text-align: left; padding: 4px 10px;")
            b.clicked.connect(action)
            v.addWidget(b)

        head("Vorlagen")
        for name, chain in logic.TEMPLATES:
            button(name, " → ".join(logic.TYPES[k].title for k in chain),
                   lambda _=False, c=chain: self.add_chain(c))
        for group in GROUPS:
            head(group)
            for key, bt in logic.TYPES.items():
                if bt.group == group:
                    button(bt.title, bt.help, lambda _=False, k=key: self.add(k))
        v.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedWidth(196)
        scroll.setWidget(box)
        return scroll

    def _default_ref(self, kind: str) -> str:
        bt = logic.TYPES[kind]
        written = {b["ref"] for b in self.blocks if b["t"] in logic.SINKS}
        matching = [c for c in self.profile.controls if c.kind in bt.ref]
        if kind in logic.SINKS:
            matching = [c for c in matching if c.id not in written]
        return matching[0].id if matching else ""

    def _room(self) -> bool:
        limit = logic.max_blocks(self.profile.board)
        if len(self.blocks) < limit:
            return True
        QMessageBox.information(self, "Logik", f"Mehr als {limit} Bausteine passen nicht auf den "
                                               f"{boards.get(self.profile.board).name}.")
        return False

    def add(self, kind: str) -> dict | None:
        if not self._room():
            return None
        group = logic.TYPES[kind].group
        x = {"Signale": 20, "Verknüpfen": 230, "Zeit": 230, "Ausgänge": 440}[group]
        column = [b for b in self.blocks if abs(b["x"] - x) < W]
        y = max((b["y"] + height(b) + 20 for b in column), default=30)
        b = logic.new_block(kind, x, int(round(y / GRID) * GRID), self._default_ref(kind))
        self.blocks.append(b)
        self._show(b)
        return b

    def add_chain(self, chain):
        if len(self.blocks) + len(chain) > logic.max_blocks(self.profile.board):
            self._room()
            return
        y = max((b["y"] + height(b) + 30 for b in self.blocks), default=30)
        y = int(round(y / GRID) * GRID)
        xs = (20, 230, 440) if len(chain) == 3 else (20, 440)
        previous = None
        for kind, x in zip(chain, xs):
            b = logic.new_block(kind, x, y, self._default_ref(kind))
            if previous:
                logic.connect(b, 0, previous["id"])
            self.blocks.append(b)
            previous = b
        self._show(previous)

    def _show(self, b: dict):
        self.canvas.fit()
        self.canvas.select(b["id"])
        self._on_changed()
        QTimer.singleShot(0, lambda: self.scroll.ensureVisible(b["x"] + W, b["y"] + height(b), 40, 40))

    # -------------------------------------------------------- eigenschaften
    def _build_properties(self):
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(10, 8, 10, 8)
        b = self.canvas.get(self.canvas.current)
        title = QLabel(logic.TYPES[b["t"]].title if b else "Baustein")
        title.setObjectName("DialogTitle")
        v.addWidget(title)

        def text(content, name="Help"):
            lab = QLabel(content)
            lab.setObjectName(name)
            lab.setWordWrap(True)
            v.addWidget(lab)

        if not b:
            text("Klicke einen Baustein an, um ihn einzustellen.")
            text("Die Logik läuft direkt auf dem Arduino – auch wenn die App geschlossen ist oder die "
                 "Verbindung abreißt. Sie wird im Arduino gespeichert und startet nach dem Einschalten "
                 "von selbst.")
            v.addStretch(1)
            self.side.setWidget(box)
            return
        bt = logic.TYPES[b["t"]]
        text(bt.help)
        v.addSpacing(6)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        v.addLayout(form)
        p = b["p"]

        def put(key, value):
            p[key] = value
            self.canvas.update()
            self._on_changed()

        def seconds(label, key, least):
            s = QDoubleSpinBox()
            s.setRange(least, 360000)
            s.setDecimals(2)
            s.setSuffix(" s")
            s.setValue(float(p[key]))
            s.valueChanged.connect(lambda x: put(key, x))
            form.addRow(label, s)

        control = next((c for c in self.profile.controls if c.id == b["ref"]), None)
        if bt.ref:
            combo = QComboBox()
            combo.addItem("– wählen –", "")
            board = boards.get(self.profile.board)
            for c in self.profile.controls:
                if c.kind in bt.ref:
                    combo.addItem(f"{c.name}  ({board.pin_label(c.pin)}, {KINDS[c.kind]})", c.id)
            combo.setCurrentIndex(max(0, combo.findData(b["ref"])))

            def choose(_):
                b["ref"] = combo.currentData()
                self.canvas.update()
                self._on_changed()
                QTimer.singleShot(0, self._build_properties)
            combo.activated.connect(choose)
            form.addRow("Element", combo)
            if combo.count() == 1:
                text("Es gibt noch kein passendes Element. Lege es zuerst auf der Hauptseite an "
                     "(„Bearbeiten“ → „+“).", "Error")

        kind = b["t"]
        if kind == "ai":
            op = QComboBox()
            op.addItem("größer als", ">")
            op.addItem("kleiner als", "<")
            op.setCurrentIndex(op.findData(p["op"]))
            op.activated.connect(lambda _: put("op", op.currentData()))
            form.addRow("AN, wenn der Wert", op)
            for label, key in (("Grenzwert", "value"), ("Hysterese", "hyst")):
                s = QDoubleSpinBox()
                s.setRange(-1_000_000, 1_000_000)
                s.setDecimals(2)
                if control:
                    s.setSuffix(f" {control.unit}")
                s.setValue(float(p[key]))
                s.valueChanged.connect(lambda x, k=key: put(k, x))
                form.addRow(label, s)
        elif kind == "clock":
            for label, key in (("Einschalten um", "on"), ("Ausschalten um", "off")):
                t = QTimeEdit(QTime.fromString(p[key], "HH:mm"))
                t.setDisplayFormat("HH:mm")
                t.timeChanged.connect(lambda x, k=key: put(k, x.toString("HH:mm")))
                form.addRow(label, t)
            days = QWidget()
            h = QHBoxLayout(days)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(2)
            for i, name in enumerate(logic.DAY_NAMES):
                d = QPushButton(name)
                d.setAutoDefault(False)
                d.setCheckable(True)
                d.setChecked(bool(int(p["days"]) >> i & 1))
                d.setStyleSheet("padding: 4px 0; min-width: 30px;")
                d.toggled.connect(lambda on, bit=1 << i: put(
                    "days", int(p["days"]) | bit if on else int(p["days"]) & ~bit))
                h.addWidget(d)
            form.addRow("Tage", days)
        elif kind == "ctu":
            s = QSpinBox()
            s.setRange(1, 65535)
            s.setValue(int(p["n"]))
            s.valueChanged.connect(lambda x: put("n", x))
            form.addRow("Anzahl Impulse", s)
        elif kind in ("ton", "tof", "tp"):
            seconds("Zeit", "t", 0.01)
        elif kind == "blink":
            seconds("Zeit AN", "on", 0.05)
            seconds("Zeit AUS", "off", 0.05)
        elif kind in logic.SINKS:
            if kind == "out" and control and control.kind == "pwm":
                s = QSpinBox()
                s.setRange(0, 100)
                s.setSuffix(" %")
                s.setValue(int(p.get("level", 100)))
                s.valueChanged.connect(lambda x: put("level", x))
                form.addRow("Helligkeit, wenn AN", s)
            keep = QCheckBox("Läuft ohne PC weiter")
            keep.setChecked(bool(p.get("keep", True)))
            keep.toggled.connect(lambda on: put("keep", on))
            v.addWidget(keep)
            text("Mit Haken schaltet die Logik diesen Ausgang auch bei getrennter Verbindung. Ohne Haken "
                 "gilt dann der Failsafe des Elements.")

        v.addSpacing(10)
        delete = QPushButton("Baustein löschen")
        delete.setObjectName("Danger")
        delete.setAutoDefault(False)
        delete.clicked.connect(self.canvas.delete_current)
        v.addWidget(delete)
        v.addStretch(1)
        self.side.setWidget(box)

    # -------------------------------------------------------------- prüfen
    def _on_changed(self):
        self._check()
        self.refresh_online()
        self.canvas.update()

    def _check(self) -> str:
        """Fehlertext oder "". """
        try:
            program = logic.compile_logic(self.profile, self.blocks)
        except logic.LogicError as e:
            self.canvas.error = e.block
            self.status.setObjectName("Error")
            self.status.setText(str(e))
            problem = str(e)
        else:
            self.canvas.error = ""
            self.status.setObjectName("Muted")
            limit = logic.max_blocks(self.profile.board)
            changed = "  ·  noch nicht übernommen" if self._unsaved() else ""
            self.status.setText(f"{len(program)} von {limit} Bausteinen{changed}")
            problem = ""
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        return problem

    # --------------------------------------------------------------- online
    def _running(self):
        """Das laufende Programm, wenn es zum gezeigten Plan passt."""
        text, program = self.window_.logic_state()
        if program is None:
            return text, None
        try:
            mine = logic.compile_logic(self.profile, self.blocks)
        except logic.LogicError:
            mine = None
        if mine is None or mine.records != program.records:
            return "Der Plan weicht vom Arduino ab – „Übernehmen“ überträgt ihn.", None
        return text, mine

    def refresh_online(self):
        text, program = self._running()
        self.online_label.setText(text)
        online = program is not None and len(program) > 0
        if online and not self._monitoring:
            self.window_.link.send("LG MON 1")
        elif not online and self._monitoring:
            self.canvas.active = set()
        self._monitoring = online
        self.canvas.online = online
        connected = self.window_.link.is_ready and self.window_.logic_supported
        clock = connected and any(b["t"] == "clock" for b in self.blocks)
        self.clock_btn.setVisible(clock)
        self.clock_label.setVisible(clock)
        self.canvas.update()

    def _on_values(self, hexbits: str):
        _, program = self._running()
        if program is None:
            return
        try:
            data = bytes.fromhex(hexbits)
        except ValueError:
            return
        self.canvas.active = {bid for i, bid in enumerate(program.order)
                              if i // 8 < len(data) and data[i // 8] >> (i % 8) & 1}
        self.canvas.update()

    def _ask_clock(self):
        if self.clock_btn.isVisible() and not self.window_.sync.busy:
            self.window_.link.send("CLK")

    def show_clock(self, day: str, clock: str, valid: bool):
        if not day:
            self.clock_label.setText("Keine Uhr gefunden")
        elif not valid:
            self.clock_label.setText("Uhr nicht gestellt")
        else:
            try:
                shown = datetime.fromisoformat(f"{day} {clock}").strftime("%d.%m.%Y %H:%M:%S")
            except ValueError:
                shown = clock
            self.clock_label.setText(f"Uhr am Arduino: {shown}")

    # -------------------------------------------------------------- ende
    def _unsaved(self) -> bool:
        # die Reihenfolge zählt nicht: Anklicken holt einen Baustein nur nach oben
        key = lambda b: b["id"]
        return sorted(self.blocks, key=key) != sorted(self._saved, key=key)

    def apply(self) -> bool:
        problem = self._check()
        if problem and QMessageBox.question(
                self, "Logik hat Fehler",
                f"{problem}\n\nTrotzdem speichern? Solange der Fehler besteht, läuft auf dem Arduino "
                "keine Logik.") != QMessageBox.StandardButton.Yes:
            return False
        self._monitoring = False
        self.canvas.active = set()
        self.window_.apply_logic(self.blocks)
        self._saved = copy.deepcopy(self.blocks)
        self._check()
        self.refresh_online()
        return True

    def reject(self):
        if self._unsaved():
            Button = QMessageBox.StandardButton
            answer = QMessageBox.question(self, "Logik", "Änderungen übernehmen?",
                                          Button.Yes | Button.No | Button.Cancel, Button.Yes)
            if answer == Button.Cancel or (answer == Button.Yes and not self.apply()):
                return
        super().reject()

    def done(self, result):
        self._timer.stop()
        self._clock_timer.stop()
        self.window_.link.lg_values.disconnect(self._on_values)
        super().done(result)
