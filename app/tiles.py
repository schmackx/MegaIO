from PySide6.QtCore import QMimeData, QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QSlider, QVBoxLayout,
                               QWidget)

from . import boards, i2c
from .config import I2C_KINDS, INPUT_KINDS, KINDS, OUTPUT_KINDS, SOFT_KINDS, Control, Profile
from .icons import paint_symbol, pixmap
from .logic import LogicError, compile_logic
from .theme import accent_text, color, current, on_color, qcolor

MIME = "application/x-megaio-control"
RADIUS = 3


class Tile(QWidget):
    interactive = True

    def __init__(self, control: Control, board: "Board"):
        super().__init__()
        self.c = control
        self.board = board
        self.value = board.values.get(control.id, 0)
        self.live = board.live
        self.edit = board.edit
        self._hover = False
        self._pressed = False
        self._drag_start: QPoint | None = None
        self.setAcceptDrops(True)
        self.role = board.logic_roles.get(control.id, "")
        if self.role == "assign":
            self.interactive = False  # die Logik bestimmt den Zustand
        self.setToolTip(self.c.hotkey and f"Taste: {self.c.hotkey}")
        if self.role == "assign":
            self.setToolTip("Wird von der Logik geschaltet")
        self._update_cursor()

    # --------------------------------------------------------------- state
    def set_value(self, v: int):
        if v != self.value:
            self.value = v
            self.update()

    def set_live(self, b: bool):
        self.live = b
        if not b:
            self._pressed = False
        self._update_cursor()
        self.update()

    def _update_cursor(self):
        if self.edit:
            cur = Qt.CursorShape.OpenHandCursor
        elif self.interactive and self.live:
            cur = Qt.CursorShape.PointingHandCursor
        else:
            cur = Qt.CursorShape.ArrowCursor
        self.setCursor(cur)

    def is_active(self) -> bool:
        return bool(self.value)

    def state_text(self) -> str:
        if self.is_active():
            return self.c.on_text or "AN"
        return self.c.off_text or "AUS"

    def subtitle(self) -> str:
        if self.c.kind in I2C_KINDS:
            return f"I²C 0x{self.c.address:02X} · {KINDS[self.c.kind]}"
        if self.c.kind in SOFT_KINDS:
            s = f"Software-Eingang · {KINDS[self.c.kind].replace('Software-', '')}"
            return s + (f" · Taste {self.c.hotkey}" if self.c.hotkey else "")
        direction = "Ausgang" if self.c.kind in OUTPUT_KINDS else "Eingang"
        pin = boards.get(self.board.profile.board).pin_label(self.c.pin)
        s = f"{direction} {pin} · {KINDS.get(self.c.kind, self.c.kind).replace('Eingang ', '')}"
        if self.role in ("assign", "setreset"):
            s += " · Logik"
        elif self.c.hotkey:
            s += f" · Taste {self.c.hotkey}"
        return s

    # -------------------------------------------------------------- paint
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        col = QColor(self.c.color)
        active = self.is_active()
        is_input = self.c.kind in INPUT_KINDS or self.c.kind in ("rfid", "module")
        if not self.live and not self.edit:
            p.setOpacity(0.85 if current() == "light" else 0.65)

        hover = self._hover and ((self.live and self.interactive) or self.edit)
        bg = qcolor("tile_hover" if hover else "input_tile" if is_input else "tile_bg")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(r, RADIUS, RADIUS)
        if self._pressed:
            p.setBrush(QColor(0, 0, 0, 45))
            p.drawRoundedRect(r, RADIUS, RADIUS)
        # Farbstreifen zur Wiedererkennung: Ausgänge links, Eingänge rechts
        p.fillRect(QRectF(r.right() - 5 if is_input else r.left(), r.top(), 5, r.height()), col)

        if self.edit:
            p.setPen(QPen(qcolor("accent"), 1.5, Qt.PenStyle.DashLine))
        elif active and not is_input:
            p.setPen(QPen(col, 2))
        else:
            p.setPen(QPen(qcolor("tile_border"), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, RADIUS, RADIUS)

        left = r.left() + 17
        right = r.right() - 17
        text_left = left
        if self.c.icon:
            box = QRectF(left, r.top() + 14, 40, 40)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col if active else qcolor("pill_bg"))
            p.drawRoundedRect(box, RADIUS, RADIUS)
            paint_symbol(p, box.adjusted(7, 7, -7, -7), self.c.icon,
                         (on_color(col) if active else qcolor("text")).name())
            text_left = box.right() + 11
        width = right - text_left - (22 if self.edit else 0)

        f = QFont(self.font())
        f.setPointSizeF(11.5)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(qcolor("text"))
        title = QFontMetrics(f).elidedText(self.c.name, Qt.TextElideMode.ElideRight, int(width - self.title_reserve()))
        p.drawText(QRectF(text_left, r.top() + 14, width, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)

        f2 = QFont(self.font())
        f2.setPointSizeF(8.5)
        p.setFont(f2)
        p.setPen(qcolor("muted"))
        sub = QFontMetrics(f2).elidedText(self.subtitle(), Qt.TextElideMode.ElideRight, int(right - text_left))
        p.drawText(QRectF(text_left, r.top() + 36, right - text_left, 18),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, sub)

        if self.edit:
            p.drawPixmap(int(r.right() - 32), int(r.top() + 14), pixmap("stift", color("accent"), 18))

        self.paint_body(p, QRectF(left, r.top(), right - left, r.height()), col, active)
        p.end()

    def title_reserve(self) -> int:
        return 0

    def paint_state(self, p: QPainter, r: QRectF, text: str, col: QColor, active: bool):
        """Zustandsfeld am unteren Rand: gefüllt = an, umrandet = aus."""
        field = QRectF(r.left(), r.bottom() - 40, r.width(), 28)
        p.setPen(Qt.PenStyle.NoPen if active else QPen(qcolor("tile_border"), 1))
        p.setBrush(col if active else Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(field, 2, 2)
        fg = on_color(col) if active else qcolor("muted")
        f = QFont(self.font())
        f.setPointSizeF(9)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(fg)
        p.drawText(field, Qt.AlignmentFlag.AlignCenter, text)

    def paint_body(self, p, r, col, active):
        self.paint_state(p, r, self.state_text(), col, active)

    # -------------------------------------------------------------- input
    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if self.edit:
            self._drag_start = e.position().toPoint()
            return
        if self.live and self.interactive:
            self._pressed = True
            self.update()
            self.on_press()

    def mouseMoveEvent(self, e):
        if self.edit and self._drag_start is not None:
            if (e.position().toPoint() - self._drag_start).manhattanLength() >= QApplication.startDragDistance():
                self._drag_start = None
                self._start_drag()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if self.edit:
            if self._drag_start is not None:
                self._drag_start = None
                self.board.edit_requested.emit(self.c)
            return
        if self._pressed:
            self._pressed = False
            self.update()
            self.on_release()

    def hotkey_press(self):
        if self.live and self.interactive and not self._pressed:
            self._pressed = True
            self.update()
            self.on_press()

    def hotkey_release(self):
        if self._pressed:
            self._pressed = False
            self.update()
            self.on_release()

    def on_press(self):
        pass

    def on_release(self):
        pass

    # ---------------------------------------------------------- drag&drop
    def _start_drag(self):
        drag = QDrag(self)
        md = QMimeData()
        md.setData(MIME, self.c.id.encode())
        drag.setMimeData(md)
        pm = self.grab()
        if pm.width() > 240:
            pm = pm.scaledToWidth(240, Qt.TransformationMode.SmoothTransformation)
        drag.setPixmap(pm)
        drag.setHotSpot(QPoint(pm.width() // 2, pm.height() // 2))
        drag.exec(Qt.DropAction.MoveAction)

    def dragEnterEvent(self, e):
        if self.edit and e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()

    def dropEvent(self, e):
        cid = bytes(e.mimeData().data(MIME).data()).decode()
        if cid != self.c.id:
            self.board.swap(cid, self.c.id)
        e.acceptProposedAction()


class ToggleTile(Tile):
    def on_press(self):
        self.board.action.emit(self.c, "set", 0 if self.value else 1)


class MomentaryTile(Tile):
    def on_press(self):
        self.board.action.emit(self.c, "set", 1)

    def on_release(self):
        self.board.action.emit(self.c, "set", 0)

    def state_text(self):
        if self.is_active():
            return self.c.on_text or "AN"
        return self.c.off_text or "HALTEN"


class PulseTile(Tile):
    def on_press(self):
        if not self.value:
            self.board.action.emit(self.c, "pulse", 1)

    def state_text(self):
        if self.is_active():
            return self.c.on_text or "AKTIV"
        return self.c.off_text or f"{self.c.pulse_ms} ms"


class InputTile(Tile):
    interactive = False

    def state_text(self):
        if self.is_active():
            return self.c.on_text or "HIGH"
        return self.c.off_text or "LOW"

    def paint_body(self, p, r, col, active):
        # Meldeleuchte mit Klartext, bewusst anders als das Schaltfeld der Ausgänge
        lamp = QRectF(r.left(), r.bottom() - 35, 18, 18)
        p.setPen(QPen(qcolor("border_hover"), 1))
        p.setBrush(col.lighter(125) if active else qcolor("track"))
        p.drawEllipse(lamp)
        f = QFont(self.font())
        f.setPointSizeF(10.5)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(accent_text(col) if active else qcolor("muted"))
        p.drawText(QRectF(lamp.right() + 10, lamp.top() - 3, r.width() - 30, 24),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.state_text())


class AnalogTile(Tile):
    interactive = False

    def is_active(self):
        return False

    def scaled(self) -> float:
        return self.c.scale_min + (self.c.scale_max - self.c.scale_min) * self.value / 1023.0

    def paint_body(self, p, r, col, active):
        span = abs(self.c.scale_max - self.c.scale_min)
        dec = 2 if span < 10 else 1 if span < 100 else 0
        val = f"{self.scaled():.{dec}f}"
        f = QFont(self.font())
        f.setPointSizeF(18)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(qcolor("text"))
        fm = QFontMetrics(f)
        box = QRectF(r.left(), r.bottom() - 60, r.width(), 34)
        p.drawText(box, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, val)
        f2 = QFont(self.font())
        f2.setPointSizeF(9.5)
        p.setFont(f2)
        p.setPen(qcolor("muted"))
        ux = box.left() + fm.horizontalAdvance(val) + 6
        p.drawText(QRectF(ux, box.top() + 3, 90, 30), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self.c.unit)
        p.drawText(box.adjusted(0, 3, 0, 3), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   f"roh {self.value}")
        bar = QRectF(r.left(), r.bottom() - 21, r.width(), 8)
        p.fillRect(bar, qcolor("track"))
        frac = max(0.0, min(1.0, self.value / 1023.0))
        if frac > 0:
            p.fillRect(QRectF(bar.left(), bar.top(), bar.width() * frac, bar.height()), col)


class PwmTile(Tile):
    def __init__(self, control, board):
        super().__init__(control, board)
        self._last_on = self.value or 255
        self._pending = None
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setValue(round(self.value * 100 / 255))
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        col = QColor(self.c.color).name()
        self.slider.setStyleSheet(
            "QSlider { background: transparent; min-height: 28px; }"
            f"QSlider::sub-page:horizontal {{ background: {col}; border-radius: 1px; }}")
        self.slider.valueChanged.connect(self._slider_moved)
        self.slider.setEnabled(self.live and self.interactive)
        self.slider.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, self.edit)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 0, 18, 12)
        lay.addStretch(1)
        lay.addWidget(self.slider)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._send)

    def set_value(self, v):
        super().set_value(v)
        if v:
            self._last_on = v
        if not self.slider.isSliderDown() and self._pending is None:
            self.slider.blockSignals(True)
            self.slider.setValue(round(v * 100 / 255))
            self.slider.blockSignals(False)

    def set_live(self, b):
        super().set_live(b)
        self.slider.setEnabled(b and self.interactive)

    def _slider_moved(self, pct):
        self._pending = round(pct * 255 / 100)
        if not self._timer.isActive():
            self._timer.start()

    def _send(self):
        if self._pending is not None:
            v, self._pending = self._pending, None
            self.board.action.emit(self.c, "pwm", v)

    def on_press(self):
        self.board.action.emit(self.c, "pwm", 0 if self.value else (self._last_on or 255))

    def title_reserve(self) -> int:
        return 52

    def paint_body(self, p, r, col, active):
        f = QFont(self.font())
        f.setPointSizeF(12)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(accent_text(col) if self.value else qcolor("muted"))
        pct = round(self.value * 100 / 255)
        txt = f"{pct} %" if self.value else (self.c.off_text or "AUS")
        right = r.right() - (24 if self.edit else 0)
        p.drawText(QRectF(right - 80, r.top() + 14, 80, 22),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)


class DisplayTile(Tile):
    """Vorschau dessen, was auf dem Display steht."""
    interactive = False

    def is_active(self):
        return False

    def paint_body(self, p, r, col, active):
        cols, rows = i2c.dims(self.c)
        area = QRectF(r.left(), r.top() + 60, r.width(), r.height() - 70)
        p.fillRect(area, qcolor("log_bg"))
        f = QFont("Consolas")
        f.setStyleHint(QFont.StyleHint.Monospace)
        line_h = min(15.0, max(9.0, (area.height() - 6) / rows))
        f.setPixelSize(int(line_h - 1))
        p.setFont(f)
        p.setPen(qcolor("text"))
        p.save()
        p.setClipRect(area)
        for i, text in enumerate(i2c.render(self.c, self.board.profile, self.board.values, self.board.last_card)):
            p.drawText(QRectF(area.left() + 6, area.top() + 3 + i * line_h, area.width() - 12, line_h),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        p.restore()


class RfidTile(Tile):
    interactive = False

    def is_active(self):
        return False

    def paint_body(self, p, r, col, active):
        card = self.board.cards.get(self.c.id)
        if card:
            uid, when = card
            main = self.c.cards.get(uid) or ("Unbekannte Karte" if self.c.cards else uid)
            detail = f"{uid} · {when}"
        else:
            main, detail = "Keine Karte", "Karte an den Leser halten"
        f = QFont(self.font())
        f.setPointSizeF(12)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(accent_text(col) if card else qcolor("muted"))
        p.drawText(QRectF(r.left(), r.bottom() - 58, r.width(), 24),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(f).elidedText(main, Qt.TextElideMode.ElideRight, int(r.width())))
        f.setPointSizeF(8.5)
        f.setWeight(QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(qcolor("muted"))
        p.drawText(QRectF(r.left(), r.bottom() - 32, r.width(), 20),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, detail)


class ModuleTile(Tile):
    """Messwert eines Zusatzmoduls (Treiberpaket)."""
    interactive = False

    def is_active(self):
        return False

    def paint_body(self, p, r, col, active):
        value = self.board.values.get(self.c.id)
        text = "keine Daten" if value is None else i2c.value_text(self.c, value)
        f = QFont(self.font())
        f.setPointSizeF(12 if value is None else 20)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(qcolor("muted") if value is None else accent_text(col))
        p.drawText(QRectF(r.left(), r.bottom() - 54, r.width(), 40),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(f).elidedText(text, Qt.TextElideMode.ElideRight, int(r.width())))


TILE_CLASSES = {
    "lcd": DisplayTile, "oled": DisplayTile, "rfid": RfidTile, "module": ModuleTile,
    "toggle": ToggleTile, "momentary": MomentaryTile, "pulse": PulseTile,
    "pwm": PwmTile, "input": InputTile, "analog": AnalogTile,
    "vswitch": ToggleTile, "vbutton": MomentaryTile,
}


class DropCell(QWidget):
    def __init__(self, board: "Board", row: int, col: int):
        super().__init__()
        self.board, self.row, self.col = board, row, col
        self._hover = False
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Neues Element hier anlegen")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self._hover:
            tint = qcolor("accent")
            tint.setAlpha(30)
            p.setBrush(tint)
        p.setPen(QPen(qcolor("accent" if self._hover else "track"), 1.5, Qt.PenStyle.DashLine))
        p.drawRoundedRect(r, RADIUS, RADIUS)
        f = QFont(self.font())
        f.setPointSizeF(20)
        p.setFont(f)
        p.setPen(qcolor("accent" if self._hover else "plus"))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "+")

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.board.add_requested.emit(self.row, self.col)

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME):
            self._hover = True
            self.update()
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._hover = False
        self.update()

    def dropEvent(self, e):
        cid = bytes(e.mimeData().data(MIME).data()).decode()
        self.board.move_to(cid, self.row, self.col)
        e.acceptProposedAction()


class Board(QWidget):
    action = Signal(object, str, int)
    edit_requested = Signal(object)
    add_requested = Signal(int, int)
    changed = Signal()
    message = Signal(str)

    MAX_COLS = 16
    MIN_TILE = 165  # schmaler werden Kacheln nicht, dann rutschen sie untereinander

    def __init__(self):
        super().__init__()
        self.setObjectName("Board")
        self.profile: Profile | None = None
        self.values: dict[str, int] = {}
        self.cards: dict[str, tuple[str, str]] = {}  # RFID-Element -> (UID, Uhrzeit)
        self.last_card = ""  # Name bzw. UID, für den Platzhalter {karte}
        self.logic_roles: dict[str, str] = {}  # Element-ID -> Rolle in der Logik
        self.live = False
        self.edit = False
        self.tile_h = 130
        self.tiles: dict[str, Tile] = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 20)
        self.grid = QGridLayout()
        self.grid.setSpacing(10)
        outer.addLayout(self.grid)
        outer.addStretch(1)
        self._rows_used = 0
        self._shown_cols = 0

    def set_profile(self, profile: Profile):
        self.profile = profile
        self.values = {}
        self.cards = {}
        self.last_card = ""
        self.rebuild()

    # -------------------------------------------------------------- layout
    @staticmethod
    def cells(c: Control) -> set:
        return {(r, k) for r in range(c.row, c.row + c.h) for k in range(c.col, c.col + c.w)}

    def _find_free(self, w: int, h: int, occupied: set) -> tuple[int, int]:
        cols = self.profile.columns
        for r in range(1000):
            for k in range(cols - w + 1):
                if not ({(rr, kk) for rr in range(r, r + h) for kk in range(k, k + w)} & occupied):
                    return r, k
        return 0, 0

    def normalize(self):
        cols = self.profile.columns
        occ: set = set()
        for c in self.profile.controls:
            c.w = max(1, min(c.w, cols))
            c.h = max(1, min(c.h, 4))
            c.col = max(0, min(c.col, cols - c.w))
            c.row = max(0, c.row)
            if self.cells(c) & occ:
                c.row, c.col = self._find_free(c.w, c.h, occ)
            occ |= self.cells(c)

    def rebuild(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self.tiles = {}
        if not self.profile:
            return
        try:
            self.logic_roles = compile_logic(self.profile).roles
        except LogicError:
            self.logic_roles = {}  # fehlerhafte Logik läuft nicht
        self.normalize()
        cols, places = self._layout()
        self._shown_cols = cols
        rows = max((r + h for r, _, h, _w in places.values()), default=0)
        if self.edit or rows == 0:
            rows += 1
        occ: set = set()
        for c in self.profile.controls:
            cls = TILE_CLASSES.get(c.kind, ToggleTile)
            t = cls(c, self)
            t.setMinimumHeight(max(100, self.tile_h) * c.h + self.grid.spacing() * (c.h - 1))
            self.tiles[c.id] = t
            row, col, h, w = places[c.id]
            self.grid.addWidget(t, row, col, h, w)
            occ |= {(rr, kk) for rr in range(row, row + h) for kk in range(col, col + w)}
        for r in range(rows):
            for k in range(cols):
                if (r, k) not in occ:
                    w = DropCell(self, r, k) if self.edit else QWidget()
                    w.setMinimumHeight(self.tile_h)
                    self.grid.addWidget(w, r, k)
        for k in range(self.MAX_COLS):
            self.grid.setColumnStretch(k, 1 if k < cols else 0)
        for r in range(max(rows, self._rows_used)):
            self.grid.setRowMinimumHeight(r, self.tile_h if r < rows else 0)
        self._rows_used = rows

    def _fitting_columns(self) -> int:
        if self.edit:  # beim Bearbeiten gilt das echte Raster, sonst stimmen die Plätze nicht
            return self.profile.columns
        margins = self.layout().contentsMargins()
        free = self.width() - margins.left() - margins.right() + self.grid.spacing()
        return max(1, min(self.profile.columns, free // (self.MIN_TILE + self.grid.spacing())))

    def _layout(self) -> tuple[int, dict]:
        """(Spalten, {Element-ID: (Zeile, Spalte, Höhe, Breite)}).

        Passen nicht alle Spalten nebeneinander, werden die Kacheln in Lesereihenfolge neu verteilt;
        das gespeicherte Raster bleibt unverändert.
        """
        cols = self._fitting_columns()
        if cols >= self.profile.columns:
            return cols, {c.id: (c.row, c.col, c.h, c.w) for c in self.profile.controls}
        places, occupied, start = {}, set(), 0
        for c in sorted(self.profile.controls, key=lambda c: (c.row, c.col)):
            w = min(c.w, cols)
            n = start
            while True:
                row, col = divmod(n, cols)
                cells = {(rr, kk) for rr in range(row, row + c.h) for kk in range(col, col + w)}
                if col + w <= cols and not cells & occupied:
                    break
                n += 1
            places[c.id] = (row, col, c.h, w)
            occupied |= cells
            start = n
        return cols, places

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.profile and self._fitting_columns() != self._shown_cols:
            QTimer.singleShot(0, self, self._reflow)

    def _reflow(self):
        if self.profile and self._fitting_columns() != self._shown_cols:
            self.release_all()  # gedrückte Taster nicht „hängen“ lassen
            self.rebuild()

    def fits(self, c: Control) -> bool:
        if c.col < 0 or c.row < 0 or c.col + c.w > self.profile.columns:
            return False
        mine = self.cells(c)
        return not any(self.cells(o) & mine for o in self.profile.controls if o is not c)

    def _get(self, cid: str) -> Control | None:
        return next((c for c in self.profile.controls if c.id == cid), None)

    def move_to(self, cid: str, row: int, col: int):
        c = self._get(cid)
        if not c:
            return
        old = (c.row, c.col)
        c.row, c.col = row, col
        if not self.fits(c):
            c.row, c.col = old
            self.message.emit("Passt dort nicht hin – zu wenig Platz.")
            return
        self.changed.emit()
        QTimer.singleShot(0, self.rebuild)

    def swap(self, a: str, b: str):
        ca, cb = self._get(a), self._get(b)
        if not ca or not cb:
            return
        pa, pb = (ca.row, ca.col), (cb.row, cb.col)
        ca.row, ca.col = pb
        cb.row, cb.col = pa
        if not (self.fits(ca) and self.fits(cb)):
            ca.row, ca.col = pa
            cb.row, cb.col = pb
            self.message.emit("Tauschen geht nicht – die Größen passen nicht zusammen.")
            return
        self.changed.emit()
        QTimer.singleShot(0, self.rebuild)

    # ---------------------------------------------------------------- live
    def set_value(self, cid: str, v: int):
        self.values[cid] = v
        t = self.tiles.get(cid)
        if t:
            t.set_value(v)

    def set_live(self, b: bool):
        self.live = b
        for t in self.tiles.values():
            t.set_live(b)

    def set_edit(self, b: bool):
        self.release_all()
        self.edit = b
        self.rebuild()

    def release_all(self):
        for t in self.tiles.values():
            t.hotkey_release()
