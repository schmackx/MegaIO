from PySide6.QtCore import QMimeData, QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QDrag, QFont, QFontMetrics, QLinearGradient, QPainter,
                           QPainterPath, QPen)
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QSlider, QVBoxLayout,
                               QWidget)

from .config import KINDS, Control, Profile, pin_label
from .theme import accent_text, current, qcolor

MIME = "application/x-megaio-control"
EDIT = QColor("#5b8cff")


class Tile(QWidget):
    interactive = True
    full_fill = True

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
        self.setToolTip(self.c.hotkey and f"Taste: {self.c.hotkey}")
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
        s = f"{KINDS.get(self.c.kind, self.c.kind)} · {pin_label(self.c.pin)}"
        if self.c.hotkey:
            s += f" · ⌨ {self.c.hotkey}"
        return s

    # -------------------------------------------------------------- paint
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        col = QColor(self.c.color)
        active = self.is_active()
        if not self.live and not self.edit:
            p.setOpacity(0.8 if current() == "light" else 0.55)

        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        filled = active and self.full_fill
        if filled:
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, col.lighter(118))
            g.setColorAt(1, col.darker(135))
            p.fillPath(path, g)
        else:
            hover = self._hover and ((self.live and self.interactive) or self.edit)
            bg = qcolor("tile_hover" if hover else "tile_bg")
            p.fillPath(path, bg)
            self.paint_tint(p, path, col)
            strip = QPainterPath()
            strip.addRoundedRect(QRectF(r.left() + 12, r.top() + 17, 4, 22), 2, 2)
            p.fillPath(strip, col)
        if self._pressed:
            p.fillPath(path, QColor(0, 0, 0, 55))

        if self.edit:
            pen = QPen(EDIT, 2, Qt.PenStyle.DashLine)
        elif active:
            pen = QPen(accent_text(col), 1.5)
        else:
            pen = QPen(qcolor("tile_border"), 1)
        p.setPen(pen)
        p.drawPath(path)

        fg = QColor("#ffffff") if filled else qcolor("text")
        muted = QColor(255, 255, 255, 200) if filled else qcolor("muted")
        left = r.left() + (18 if filled else 26)
        width = r.width() - (left - r.left()) - 16

        f = QFont(self.font())
        f.setPointSizeF(12.5)
        f.setBold(True)
        p.setFont(f)
        p.setPen(fg)
        title = (self.c.icon + "  " if self.c.icon else "") + self.c.name
        title = QFontMetrics(f).elidedText(title, Qt.TextElideMode.ElideRight, int(width - (22 if self.edit else 0)))
        p.drawText(QRectF(left, r.top() + 14, width, 28), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)

        f2 = QFont(self.font())
        f2.setPointSizeF(8.8)
        p.setFont(f2)
        p.setPen(muted)
        sub = QFontMetrics(f2).elidedText(self.subtitle(), Qt.TextElideMode.ElideRight, int(width))
        p.drawText(QRectF(left, r.top() + 40, width, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, sub)

        if self.edit:
            p.setPen(QColor("#ffffff") if filled else EDIT)
            p.setFont(f)
            p.drawText(QRectF(r.right() - 34, r.top() + 12, 24, 28), Qt.AlignmentFlag.AlignCenter, "✎")

        self.paint_body(p, r, filled, fg, muted)
        p.end()

    def paint_tint(self, p: QPainter, path: QPainterPath, col: QColor):
        pass

    def paint_pill(self, p: QPainter, r: QRectF, filled: bool, text: str, col: QColor | None = None):
        f = QFont(self.font())
        f.setPointSizeF(8.5)
        f.setBold(True)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
        p.setFont(f)
        w = QFontMetrics(f).horizontalAdvance(text) + 22
        pill = QRectF(r.left() + 18, r.bottom() - 40, w, 24)
        path = QPainterPath()
        path.addRoundedRect(pill, 12, 12)
        if filled:
            p.fillPath(path, QColor(255, 255, 255, 50))
            p.setPen(QColor("#ffffff"))
        elif col is not None:
            c2 = QColor(col)
            c2.setAlpha(45)
            p.fillPath(path, c2)
            p.setPen(accent_text(col))
        else:
            p.fillPath(path, qcolor("pill_bg"))
            p.setPen(qcolor("muted"))
        p.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)

    def paint_body(self, p, r, filled, fg, muted):
        self.paint_pill(p, r, filled, self.state_text())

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
    full_fill = False

    def paint_tint(self, p, path, col):
        if self.is_active():
            c2 = QColor(col)
            c2.setAlpha(28)
            p.fillPath(path, c2)

    def state_text(self):
        if self.is_active():
            return self.c.on_text or "HIGH"
        return self.c.off_text or "LOW"

    def paint_body(self, p, r, filled, fg, muted):
        col = QColor(self.c.color)
        active = self.is_active()
        self.paint_pill(p, r, False, self.state_text(), col if active else None)
        cx, cy, rad = r.right() - 34, r.bottom() - 28, 11
        if active:
            glow = QColor(col)
            for i, a in enumerate((30, 50, 80)):
                glow.setAlpha(a)
                p.setBrush(glow)
                p.setPen(Qt.PenStyle.NoPen)
                rr = rad + 9 - i * 3
                p.drawEllipse(QRectF(cx - rr, cy - rr, rr * 2, rr * 2))
            p.setBrush(col.lighter(120))
        else:
            p.setBrush(qcolor("track"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(QRectF(cx - rad, cy - rad, rad * 2, rad * 2))


class AnalogTile(Tile):
    interactive = False
    full_fill = False

    def is_active(self):
        return False

    def scaled(self) -> float:
        return self.c.scale_min + (self.c.scale_max - self.c.scale_min) * self.value / 1023.0

    def paint_body(self, p, r, filled, fg, muted):
        col = QColor(self.c.color)
        span = abs(self.c.scale_max - self.c.scale_min)
        dec = 2 if span < 10 else 1 if span < 100 else 0
        val = f"{self.scaled():.{dec}f}"
        f = QFont(self.font())
        f.setPointSizeF(20)
        f.setBold(True)
        p.setFont(f)
        p.setPen(qcolor("text"))
        fm = QFontMetrics(f)
        box = QRectF(r.left() + 18, r.bottom() - 64, r.width() - 36, 36)
        p.drawText(box, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, val)
        f2 = QFont(self.font())
        f2.setPointSizeF(10)
        p.setFont(f2)
        p.setPen(qcolor("muted"))
        ux = box.left() + fm.horizontalAdvance(val) + 6
        p.drawText(QRectF(ux, box.top() + 4, 80, 32), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   f"{self.c.unit}   ({self.value})")
        bar = QRectF(r.left() + 18, r.bottom() - 22, r.width() - 36, 6)
        bp = QPainterPath()
        bp.addRoundedRect(bar, 3, 3)
        p.fillPath(bp, qcolor("track"))
        frac = max(0.0, min(1.0, self.value / 1023.0))
        if frac > 0:
            fp = QPainterPath()
            fp.addRoundedRect(QRectF(bar.left(), bar.top(), max(6.0, bar.width() * frac), bar.height()), 3, 3)
            p.fillPath(fp, col)


class PwmTile(Tile):
    full_fill = False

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
            f"QSlider::sub-page:horizontal {{ background: {col}; border-radius: 4px; }}")
        self.slider.valueChanged.connect(self._slider_moved)
        self.slider.setEnabled(self.live)
        self.slider.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, self.edit)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 0, 20, 12)
        lay.addStretch(1)
        lay.addWidget(self.slider)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._send)

    def paint_tint(self, p, path, col):
        if self.value:
            c2 = QColor(col)
            c2.setAlpha(int(15 + 70 * self.value / 255))
            p.fillPath(path, c2)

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
        self.slider.setEnabled(b)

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

    def paint_body(self, p, r, filled, fg, muted):
        f = QFont(self.font())
        f.setPointSizeF(15)
        f.setBold(True)
        p.setFont(f)
        p.setPen(accent_text(QColor(self.c.color)) if self.value else qcolor("muted"))
        pct = round(self.value * 100 / 255)
        txt = f"{pct} %" if self.value else (self.c.off_text or "AUS")
        right = r.right() - (48 if self.edit else 18)
        p.drawText(QRectF(right - 112, r.top() + 14, 112, 28),
                   Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)


TILE_CLASSES = {
    "toggle": ToggleTile, "momentary": MomentaryTile, "pulse": PulseTile,
    "pwm": PwmTile, "input": InputTile, "analog": AnalogTile,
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
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        if self._hover:
            p.fillPath(path, QColor(91, 140, 255, 25))
        p.setPen(QPen(EDIT if self._hover else qcolor("track"), 1.5, Qt.PenStyle.DashLine))
        p.drawPath(path)
        f = QFont(self.font())
        f.setPointSizeF(20)
        p.setFont(f)
        p.setPen(EDIT if self._hover else qcolor("plus"))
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

    def __init__(self):
        super().__init__()
        self.setObjectName("Board")
        self.profile: Profile | None = None
        self.values: dict[str, int] = {}
        self.live = False
        self.edit = False
        self.tile_h = 130
        self.tiles: dict[str, Tile] = {}
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 20)
        self.grid = QGridLayout()
        self.grid.setSpacing(14)
        outer.addLayout(self.grid)
        outer.addStretch(1)
        self._rows_used = 0

    def set_profile(self, profile: Profile):
        self.profile = profile
        self.values = {}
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
        self.normalize()
        cols = self.profile.columns
        rows = max((c.row + c.h for c in self.profile.controls), default=0)
        if self.edit or rows == 0:
            rows += 1
        occ: set = set()
        for c in self.profile.controls:
            cls = TILE_CLASSES.get(c.kind, ToggleTile)
            t = cls(c, self)
            t.setMinimumHeight(self.tile_h * c.h + self.grid.spacing() * (c.h - 1))
            self.tiles[c.id] = t
            self.grid.addWidget(t, c.row, c.col, c.h, c.w)
            occ |= self.cells(c)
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
