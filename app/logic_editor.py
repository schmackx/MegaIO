"""Logik-Fenster: Funktionsplan mit Netzwerken, Bausteine ziehen und verbinden."""
import copy
import json
from datetime import datetime

from PySide6.QtCore import QByteArray, QMimeData, QPoint, QPointF, QRectF, Qt, QTime, QTimer, Signal
from PySide6.QtGui import QAction, QDrag, QFont, QFontMetrics, QKeySequence, QPainter, QPainterPath, QPainterPathStroker, QPen
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea,
                               QSpinBox, QSplitter, QTimeEdit, QToolBar, QVBoxLayout, QWidget)

from . import boards, logic
from .config import KINDS, Profile, new_id
from .theme import color, make_icon, qcolor
from .ui import is_small

W = 168          # Bausteinbreite
HEAD = 40        # Titel und Kurztext
ROW = 22         # Abstand der Anschlüsse
PORT = 7
GRID = 10
NET_HEAD = 44    # Kopfzeile eines Netzwerks
NET_MIN = 170    # Mindesthöhe der Fläche eines Netzwerks
NET_FREE = 90    # Platz unter dem untersten Baustein, damit man darunter ablegen kann
COLUMNS = {"Eingänge": 20, "Bitverknüpfung": 230, "Flipflops / Flanken": 230, "Zeiten / Zähler": 230,
           "Zuweisungen": 440}
BLOCK_MIME = "application/x-megaio-block"   # aus der Palette ziehen
CLIP_MIME = "application/x-megaio-logic"    # Zwischenablage


def height(b: dict) -> int:
    return HEAD + max(1, logic.input_count(b)) * ROW + 6


def snap(v: float) -> int:
    return int(round(v / GRID) * GRID)


def german_keys(text: str) -> str:
    for english, german in (("Ctrl", "Strg"), ("Shift", "Umschalt"), ("Del", "Entf")):
        text = text.replace(english, german)
    return text


class Canvas(QWidget):
    selection_changed = Signal()
    changed = Signal()          # Plan geändert -> Verlauf, Prüfung
    message = Signal(str)
    add_requested = Signal(str, str, object)   # Baustein oder "tpl:Name", Netzwerk-ID, Position im Netzwerk
    network_requested = Signal()

    def __init__(self, profile: Profile, networks: list, blocks: list):
        super().__init__()
        self.profile = profile
        self.networks = networks
        self.blocks = blocks
        self.selection: set = set()     # IDs der gewählten Bausteine
        self.wire = None                # gewählte Verbindung (Ziel-ID, Eingang)
        self.net = networks[0]["id"]    # gewähltes Netzwerk (Ziel für Einfügen)
        self.error = ""
        self.active: set = set()
        self.online = False
        self.window_menu = None         # Funktion, die das Kontextmenü um Befehle ergänzt
        self._g = None                  # laufende Mausgeste
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.fit()

    # ------------------------------------------------------------ geometrie
    def get(self, bid: str) -> dict | None:
        return next((b for b in self.blocks if b["id"] == bid), None)

    def network(self, nid: str) -> dict | None:
        return next((n for n in self.networks if n["id"] == nid), None)

    def blocks_of(self, nid: str) -> list:
        return [b for b in self.blocks if b["net"] == nid]

    def layout_nets(self) -> list:
        """[(Netzwerk, Oberkante, Höhe der Fläche)]"""
        result, y = [], 0
        for n in self.networks:
            body = 0
            if not n["collapsed"]:
                body = max([NET_MIN] + [b["y"] + height(b) + NET_FREE for b in self.blocks_of(n["id"])])
            result.append((n, y, body))
            y += NET_HEAD + body + 6
        return result

    def origin(self, nid: str) -> QPointF:
        for n, top, _ in self.layout_nets():
            if n["id"] == nid:
                return QPointF(0, top + NET_HEAD)
        return QPointF(0, NET_HEAD)

    def net_at(self, y: float) -> dict:
        found = self.networks[0]
        for n, top, _ in self.layout_nets():
            if y >= top:
                found = n
        return found

    def add_button(self) -> QRectF:
        _, top, body = self.layout_nets()[-1]
        return QRectF(20, top + NET_HEAD + body + 14, 160, 30)

    def visible(self, b: dict) -> bool:
        n = self.network(b["net"])
        return bool(n) and not n["collapsed"]

    def block_pos(self, b: dict) -> QPointF:
        p = self.origin(b["net"]) + QPointF(b["x"], b["y"])
        g = self._g
        if g and g["kind"] == "move" and b["id"] in self.selection:
            p += g["offset"]
        return p

    def block_rect(self, b: dict) -> QRectF:
        p = self.block_pos(b)
        return QRectF(p.x(), p.y(), W, height(b))

    def in_port(self, b: dict, i: int) -> QPointF:
        return self.block_pos(b) + QPointF(0, HEAD + ROW / 2 + i * ROW)

    def out_port(self, b: dict) -> QPointF:
        return self.block_pos(b) + QPointF(W, HEAD + ROW / 2)

    @staticmethod
    def link_of(b: dict, i: int):
        return b["in"][i] if i < len(b["in"]) else None

    def wires(self):
        """(Ziel, Eingang, Quelle, negiert) aller sichtbaren Verbindungen."""
        for b in self.blocks:
            if not self.visible(b):
                continue
            for i in range(logic.input_count(b)):
                link = self.link_of(b, i)
                src = self.get(link[0]) if link else None
                if src and self.visible(src):
                    yield b, i, src, bool(link[1])

    @staticmethod
    def wire_path(a: QPointF, z: QPointF, negated: bool) -> QPainterPath:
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
        return path

    def block_at(self, p: QPointF) -> dict | None:
        ordered = sorted(self.blocks, key=lambda b: b["id"] in self.selection)  # gewählte liegen oben
        return next((b for b in reversed(ordered) if self.visible(b) and self.block_rect(b).contains(p)), None)

    def port_at(self, p: QPointF):
        """("in", Baustein, Nummer) oder ("out", Baustein, 0)."""
        def near(q):
            return abs(q.x() - p.x()) <= 11 and abs(q.y() - p.y()) <= ROW / 2
        for b in reversed(self.blocks):
            if not self.visible(b):
                continue
            if logic.TYPES[b["t"]].output and near(self.out_port(b)):
                return "out", b, 0
            for i in range(logic.input_count(b)):
                if near(self.in_port(b, i)):
                    return "in", b, i
        return None

    def wire_at(self, p: QPointF):
        stroker = QPainterPathStroker()
        stroker.setWidth(10)
        for b, i, src, neg in self.wires():
            if stroker.createStroke(self.wire_path(self.out_port(src), self.in_port(b, i), neg)).contains(p):
                return b["id"], i
        return None

    def fit(self):
        w = max([b["x"] + W + 40 for b in self.blocks] + [620])
        h = self.add_button().bottom() + 40
        self.setMinimumSize(int(w), int(max(420, h)))
        self.update()

    # -------------------------------------------------------------- auswahl
    def select(self, ids=(), wire=None, net: str = ""):
        self.selection = set(ids)
        self.wire = wire
        first = self.get(next(iter(self.selection))) if self.selection else self.get(wire[0]) if wire else None
        self.net = net or (first["net"] if first else self.net)
        if not self.network(self.net):
            self.net = self.networks[0]["id"]
        self.update()
        self.selection_changed.emit()

    def prune(self):
        """Nach Rückgängig/Löschen: Auswahl bereinigen."""
        self.selection &= {b["id"] for b in self.blocks}
        if self.wire:
            b = self.get(self.wire[0])
            if not b or not self.link_of(b, self.wire[1]):
                self.wire = None
        if not self.network(self.net):
            self.net = self.networks[0]["id"]
        self._g = None

    # -------------------------------------------------------------- zeichnen
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), qcolor("window"))
        bold = QFont(self.font())
        bold.setWeight(QFont.Weight.Bold)
        for number, (n, top, body) in enumerate(self.layout_nets(), 1):
            p.fillRect(QRectF(0, top, self.width(), NET_HEAD), qcolor("bar"))
            p.setPen(qcolor("text"))
            p.setFont(self.font())
            p.drawText(QRectF(12, top, 20, 24), Qt.AlignmentFlag.AlignCenter, "▸" if n["collapsed"] else "▾")
            p.setFont(bold)
            name = f"Netzwerk {number}" + (f":  {n['title']}" if n["title"] else "")
            p.drawText(QRectF(36, top + 2, self.width() - 46, 22), Qt.AlignmentFlag.AlignVCenter, name)
            p.setFont(self.font())
            p.setPen(qcolor("muted"))
            note = n["comment"] or ("Titel und Kommentar rechts eintragen" if n["id"] == self.net else "")
            if n["collapsed"]:
                note = f"{len(self.blocks_of(n['id']))} Bausteine eingeklappt" + (f"  ·  {note}" if note else "")
            p.drawText(QRectF(36, top + 22, self.width() - 46, 18), Qt.AlignmentFlag.AlignVCenter, note)
            if body:
                area = QRectF(0, top + NET_HEAD, self.width(), body)
                p.fillRect(area, qcolor("log_bg"))
                p.setPen(QPen(qcolor("track"), 1.4))
                first, last = max(int(area.top()) + 10, ev.rect().top() // 20 * 20), int(area.bottom())
                for x in range(20, self.width(), 20):
                    for y in range(first, min(last, ev.rect().bottom() + 1), 20):
                        p.drawPoint(x, y)
                if not self.blocks_of(n["id"]):
                    p.setPen(qcolor("muted"))
                    p.drawText(area, Qt.AlignmentFlag.AlignCenter,
                               "Leeres Netzwerk – ziehe Bausteine oder Vorlagen von links hierher.")
            if n["id"] == self.net:
                p.fillRect(QRectF(0, top, 4, NET_HEAD + body), qcolor("accent"))
        add = self.add_button()
        p.setPen(QPen(qcolor("border_hover"), 1.2, Qt.PenStyle.DashLine))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(add, 3, 3)
        p.setPen(qcolor("accent"))
        p.drawText(add, Qt.AlignmentFlag.AlignCenter, "+  Netzwerk")

        g = self._g
        for b, i, src, neg in self.wires():
            if g and g["kind"] == "wire" and g["moved"] and g.get("carry") == (b["id"], i):
                continue
            on = self.online and src["id"] in self.active
            selected = self.wire == (b["id"], i)
            p.setPen(QPen(qcolor("accent" if selected else "ok_fg" if on else "border_hover"),
                          3 if selected else 2.6 if on else 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(self.wire_path(self.out_port(src), self.in_port(b, i), neg))

        for b in sorted(self.blocks, key=lambda b: b["id"] in self.selection):
            if self.visible(b):
                self._draw_block(p, b)
        if g and g["kind"] == "wire" and g["moved"]:
            a, z = g["anchor"], g["to"]
            if g["mode"] == "to_dst":
                a, z = z, a
            p.setPen(QPen(qcolor("accent"), 1.8, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(self.wire_path(a, z, False))
        if g and g["kind"] == "band":
            fill = qcolor("accent")
            fill.setAlpha(35)
            p.setBrush(fill)
            p.setPen(QPen(qcolor("accent"), 1))
            p.drawRect(QRectF(g["start"], g["to"]).normalized())
        p.end()

    def _draw_block(self, p, b: dict):
        bt = logic.TYPES[b["t"]]
        r = self.block_rect(b)
        on = self.online and b["id"] in self.active
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor("tile_bg"))
        p.drawRoundedRect(r, 3, 3)
        p.setBrush(qcolor("ok_bg" if on else "selection" if not bt.output else "pill_bg"))
        p.drawRect(QRectF(r.left(), r.top(), r.width(), 21))
        if b["id"] == self.error:
            pen = QPen(qcolor("danger_fg"), 2)
        elif b["id"] in self.selection:
            pen = QPen(qcolor("accent"), 2.4)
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
        p.drawText(QRectF(r.left() + 8, r.top() + 1, W - 16, 20), Qt.AlignmentFlag.AlignVCenter, logic.title(b))
        f.setWeight(QFont.Weight.Normal)
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(qcolor("muted"))
        text = QFontMetrics(f).elidedText(logic.summary(b, self.profile), Qt.TextElideMode.ElideRight, W - 16)
        p.drawText(QRectF(r.left() + 8, r.top() + 22, W - 16, 17), Qt.AlignmentFlag.AlignVCenter, text)

        for i in range(logic.input_count(b)):
            pt = self.in_port(b, i)
            link = self.link_of(b, i)
            p.setPen(qcolor("muted"))
            label = bt.inputs[i] if i < len(bt.inputs) else ""
            p.drawText(QRectF(pt.x() + 11, pt.y() - 9, 80, 18), Qt.AlignmentFlag.AlignVCenter, label)
            if link and link[1]:  # Negation als Kringel wie im Funktionsplan
                p.setPen(QPen(qcolor("text"), 1.6))
                p.setBrush(qcolor("tile_bg"))
                p.drawEllipse(QPointF(pt.x() - 5, pt.y()), 4.5, 4.5)
            else:
                self._draw_port(p, pt, bool(link))
        if bt.output:
            pt = self.out_port(b)
            p.setPen(qcolor("muted"))
            p.drawText(QRectF(pt.x() - 40, pt.y() - 9, 29, 18),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, bt.out_name)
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
        ctrl = bool(e.modifiers() & Qt.KeyboardModifier.ControlModifier)
        port = self.port_at(pos)
        if port:
            side, b, i = port
            g = {"kind": "wire", "press": pos, "to": pos, "moved": False}
            link = self.link_of(b, i) if side == "in" else None
            src = self.get(link[0]) if link else None
            if side == "out":
                g.update(mode="from_src", src=b["id"], anchor=self.out_port(b))
            elif src:  # bestehende Verbindung anfassen: umhängen oder lösen
                g.update(mode="from_src", src=src["id"], anchor=self.out_port(src), carry=(b["id"], i),
                         negated=bool(link[1]))
            else:
                g.update(mode="to_dst", dst=(b["id"], i), anchor=self.in_port(b, i))
            self.select(wire=(b["id"], i) if src else None, net=b["net"])
            self._g = g
            return
        b = self.block_at(pos)
        if b:
            if ctrl:
                self.select(self.selection ^ {b["id"]}, net=b["net"])
                return
            ids = self.selection if b["id"] in self.selection else {b["id"]}
            self.select(ids, net=b["net"])
            self._g = {"kind": "move", "press": pos, "offset": QPointF(0, 0), "grab": b["id"]}
            return
        wire = self.wire_at(pos)
        if wire:
            self.select(wire=wire)
            return
        if self.add_button().contains(pos):
            self.network_requested.emit()
            return
        n = self.net_at(pos.y())
        top = self.origin(n["id"]).y() - NET_HEAD
        if pos.y() < top + NET_HEAD:
            if pos.x() < 34:  # Dreieck: ein-/ausklappen (nur Ansicht)
                n["collapsed"] = not n["collapsed"]
                self.select(net=n["id"])
                self.fit()
            else:
                self.select(net=n["id"])
            return
        keep = set(self.selection) if ctrl else set()
        self.select(keep, net=n["id"])
        self._g = {"kind": "band", "start": pos, "to": pos, "keep": keep}

    def mouseMoveEvent(self, e):
        pos = e.position()
        g = self._g
        if not g:
            if self.port_at(pos):
                self.setCursor(Qt.CursorShape.CrossCursor)
            else:
                self.setCursor(Qt.CursorShape.PointingHandCursor if self.wire_at(pos)
                               else Qt.CursorShape.ArrowCursor)
            return
        if g["kind"] == "wire":
            g["to"] = pos
            if (pos - g["press"]).manhattanLength() > 8:
                g["moved"] = True
        elif g["kind"] == "move":
            d = pos - g["press"]
            g["offset"] = QPointF(snap(d.x()), snap(d.y()))
        else:
            g["to"] = pos
            area = QRectF(g["start"], pos).normalized()
            hit = {b["id"] for b in self.blocks if self.visible(b) and area.intersects(self.block_rect(b))}
            self.selection = g["keep"] | hit
        self.update()

    def mouseReleaseEvent(self, e):
        g = self._g
        if not g or e.button() != Qt.MouseButton.LeftButton:
            return
        pos = e.position()
        if g["kind"] == "move":
            self._finish_move(g, pos)
        elif g["kind"] == "wire":
            self._finish_wire(g, pos)
        else:
            self._g = None
            self.select(self.selection)

    def _finish_move(self, g, pos: QPointF):
        offset = g["offset"]
        self._g = None
        if offset.isNull():
            self.update()
            return
        moved = [b for b in self.blocks if b["id"] in self.selection]
        grabbed = self.get(g["grab"])
        target = self.net_at(pos.y())
        # alle aus einem Netzwerk wandern gemeinsam in das, über dem losgelassen wird
        switch = (len({b["net"] for b in moved}) == 1 and grabbed is not None
                  and target["id"] != grabbed["net"] and not target["collapsed"])
        new = []
        for b in moved:
            p = self.origin(b["net"]) + QPointF(b["x"], b["y"]) + offset
            nid = target["id"] if switch else b["net"]
            o = self.origin(nid)
            new.append((b, nid, max(GRID, snap(p.x() - o.x())), max(GRID, snap(p.y() - o.y()))))
        for b, nid, x, y in new:
            b["net"], b["x"], b["y"] = nid, x, y
        if switch:
            self.net = target["id"]
            lost = self.drop_foreign_links()
            if lost:
                self.message.emit(f"{lost} Verbindung(en) gelöst: Zwischen Netzwerken bitte Merker verwenden "
                                  "(Strg+Z macht es rückgängig).")
        self.fit()
        self.changed.emit()
        self.selection_changed.emit()

    def drop_foreign_links(self) -> int:
        """Verbindungen zwischen verschiedenen Netzwerken lösen."""
        count = 0
        for b in self.blocks:
            for i, link in enumerate(b["in"]):
                src = self.get(link[0]) if link else None
                if link and (not src or src["net"] != b["net"]):
                    b["in"][i] = None
                    count += 1
        return count

    def can_connect(self, src: dict, dst: dict) -> bool:
        if src["id"] == dst["id"] or not logic.TYPES[src["t"]].output:
            return False
        if src["net"] != dst["net"]:
            self.message.emit("Zwischen Netzwerken bitte Merker verwenden („Merker =“ und „Merker lesen“).")
            return False
        return True

    def _finish_wire(self, g, pos: QPointF):
        self._g = None
        port = self.port_at(pos)
        carry = g.get("carry")
        if not g["moved"]:
            if carry:  # verbundenen Eingang nur angeklickt: negieren
                link = self.link_of(self.get(carry[0]), carry[1])
                link[1] = not link[1]
                self.changed.emit()
                self.selection_changed.emit()
            self.update()
            return
        done = False
        if g["mode"] == "from_src":
            src = self.get(g["src"])
            target = None
            if port and port[0] == "in":
                target = (port[1], port[2])
            elif port and carry:  # Ende auf einen anderen Ausgang gezogen: Quelle tauschen
                dst = self.get(carry[0])
                if self.can_connect(port[1], dst):
                    logic.connect(dst, carry[1], port[1]["id"], g["negated"])
                    done = True
            else:
                b = self.block_at(pos)
                if b:  # auf den Baustein gezogen: ersten freien Eingang nehmen
                    free = next((i for i in range(logic.input_count(b)) if not self.link_of(b, i)), None)
                    if free is not None:
                        target = (b, free)
                elif carry:  # ins Leere gezogen: lösen
                    logic.connect(self.get(carry[0]), carry[1], None)
                    self.wire = None
                    done = True
            if target:
                dst, index = target
                if carry != (dst["id"], index) and self.can_connect(src, dst):
                    if carry:
                        logic.connect(self.get(carry[0]), carry[1], None)
                    logic.connect(dst, index, src["id"], g.get("negated", False))
                    self.wire = (dst["id"], index)
                    done = True
        else:
            dst = self.get(g["dst"][0])
            src = port[1] if port and port[0] == "out" else self.block_at(pos)
            if src and self.can_connect(src, dst):
                logic.connect(dst, g["dst"][1], src["id"])
                done = True
        self.fit()
        if done:
            self.changed.emit()
        self.selection_changed.emit()

    def _menu(self, pos: QPointF, screen: QPoint):
        port = self.port_at(pos)
        if port:
            wire = (port[1]["id"], port[2]) if port[0] == "in" and self.link_of(port[1], port[2]) else None
        else:
            wire = self.wire_at(pos)
        b = self.block_at(pos)
        menu = QMenu(self)
        if wire:
            self.select(wire=wire)
            link = self.link_of(self.get(wire[0]), wire[1])
            menu.addAction("Negation entfernen" if link[1] else "Eingang negieren", self.toggle_negation)
            menu.addAction("Verbindung löschen", self.delete_selection)
        else:
            if b and b["id"] not in self.selection:
                self.select({b["id"]})
            elif not b:
                self.select(net=self.net_at(pos.y())["id"])
            if self.window_menu:
                local = pos - self.origin(self.net)
                self.window_menu(menu, bool(b), (max(GRID, snap(local.x())), max(GRID, snap(local.y()))))
        menu.exec(screen)

    def toggle_negation(self):
        if self.wire:
            link = self.link_of(self.get(self.wire[0]), self.wire[1])
            link[1] = not link[1]
            self.update()
            self.changed.emit()
            self.selection_changed.emit()

    def delete_selection(self):
        if self.wire:
            logic.connect(self.get(self.wire[0]), self.wire[1], None)
        elif self.selection:
            for bid in list(self.selection):
                logic.remove_block(self.blocks, bid)
        else:
            return
        self.wire = None
        self.selection = set()
        self._g = None
        self.fit()
        self.changed.emit()
        self.selection_changed.emit()

    def nudge(self, dx: int, dy: int):
        for b in self.blocks:
            if b["id"] in self.selection:
                b["x"], b["y"] = max(GRID, b["x"] + dx), max(GRID, b["y"] + dy)
        self.fit()
        self.changed.emit()

    def keyPressEvent(self, e):
        steps = {Qt.Key.Key_Left: (-GRID, 0), Qt.Key.Key_Right: (GRID, 0),
                 Qt.Key.Key_Up: (0, -GRID), Qt.Key.Key_Down: (0, GRID)}
        if e.key() in steps and self.selection:
            self.nudge(*steps[e.key()])
        elif e.key() == Qt.Key.Key_Escape:
            self._g = None
            self.select()
        else:
            super().keyPressEvent(e)

    # ---------------------------------------------------- ziehen aus der Palette
    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(BLOCK_MIME):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasFormat(BLOCK_MIME):
            n = self.net_at(e.position().y())
            if n["id"] != self.net:
                self.net = n["id"]
                self.update()
            e.acceptProposedAction()

    def dropEvent(self, e):
        kind = bytes(e.mimeData().data(BLOCK_MIME).data()).decode()
        e.acceptProposedAction()
        self.drop(kind, e.position())

    def drop(self, kind: str, pos: QPointF):
        if pos.y() >= self.add_button().top() - 8:
            self.add_requested.emit(kind, "", None)  # unter dem letzten: neues Netzwerk
            return
        n = self.net_at(pos.y())
        n["collapsed"] = False
        o = self.origin(n["id"])
        at = (max(GRID, snap(pos.x() - o.x() - W / 2)), max(GRID, snap(pos.y() - o.y() - 16)))
        self.add_requested.emit(kind, n["id"], at)


class PaletteButton(QPushButton):
    """Anklicken fügt ein, Ziehen legt den Baustein an eine bestimmte Stelle."""

    def __init__(self, text: str, kind: str, tip: str):
        super().__init__(text.replace("&", "&&"))  # sonst Tastenkürzel statt „&“
        self.kind = kind
        self._start = None
        self.setToolTip(tip)
        self.setAutoDefault(False)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("text-align: left; padding: 4px 10px;")

    def mousePressEvent(self, e):
        self._start = e.position().toPoint()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._start is not None and (e.position().toPoint() - self._start).manhattanLength() \
                >= QApplication.startDragDistance():
            self._start = None
            self.setDown(False)
            drag = QDrag(self)
            md = QMimeData()
            md.setData(BLOCK_MIME, self.kind.encode())
            drag.setMimeData(md)
            drag.setPixmap(self.grab())
            drag.exec(Qt.DropAction.CopyAction)
            return
        super().mouseMoveEvent(e)


class History:
    """Verlauf für Rückgängig/Wiederholen. Gleichartige Änderungen kurz nacheinander zählen als eine."""

    def __init__(self, state: str):
        self.states = [state]
        self.index = 0
        self._tag = ""
        self._time = 0.0

    def push(self, state: str, tag: str = ""):
        if state == self.states[self.index]:
            return
        now = datetime.now().timestamp()
        merge = bool(tag) and tag == self._tag and now - self._time < 1.5 \
            and 0 < self.index == len(self.states) - 1
        del self.states[self.index + 1:]
        if merge:
            self.states[self.index] = state
        else:
            self.states.append(state)
            del self.states[:-200]
            self.index = len(self.states) - 1
        self._tag, self._time = tag, now

    def step(self, delta: int) -> str | None:
        target = self.index + delta
        if not 0 <= target < len(self.states):
            return None
        self.index, self._tag = target, ""
        return self.states[target]


class LogicEditor(QMainWindow):
    """Eigenes Fenster neben dem Hauptfenster."""
    closed = Signal()

    def __init__(self, window, profile: Profile):
        super().__init__()
        self.window_ = window
        self.profile = profile
        self.blocks = copy.deepcopy(profile.logic)
        self.networks = logic.clean_networks(copy.deepcopy(profile.networks), self.blocks)
        self._saved = self._plan()
        self.history = History(self._state())
        self._monitoring = False
        self._closed = False
        self.setWindowTitle(f"MegaIO – Logik – Profil „{profile.name}“")
        self.setWindowIcon(make_icon())

        self.canvas = Canvas(profile, self.networks, self.blocks)
        self.canvas.window_menu = self._fill_menu
        self.canvas.selection_changed.connect(self._queue_properties)
        self.canvas.changed.connect(self._changed)
        self.canvas.message.connect(lambda m: self.statusBar().showMessage(m, 7000))
        self.canvas.add_requested.connect(self._add_dropped)
        self.canvas.network_requested.connect(self.add_network)

        central = QWidget()
        v = QVBoxLayout(central)
        v.setContentsMargins(10, 8, 10, 6)
        v.setSpacing(8)
        self.online_label = QLabel()
        self.online_label.setObjectName("Info")
        self.online_label.setWordWrap(True)
        v.addWidget(self.online_label)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self._build_palette())
        scroll = self.scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.canvas)
        split.addWidget(scroll)
        self.side = QScrollArea()
        self.side.setWidgetResizable(True)
        self.side.setMinimumWidth(250)
        split.addWidget(self.side)
        split.setStretchFactor(1, 1)
        split.setSizes([240, 700, 290])
        v.addWidget(split, 1)

        help_line = QLabel("Baustein von links in ein Netzwerk ziehen  ·  vom Ausgang auf einen Eingang ziehen = "
                           "verbinden  ·  verbundenen Eingang wegziehen = umhängen, ins Leere = löschen  ·  "
                           "Leitung anklicken + Entf = löschen  ·  Eingang anklicken = negieren")
        help_line.setObjectName("Help")
        help_line.setWordWrap(True)
        v.addWidget(help_line)
        self.setCentralWidget(central)

        self.status = QLabel()
        self.statusBar().addWidget(self.status, 1)
        self.clock_label = QLabel()
        self.clock_btn = QPushButton("Uhr nach PC stellen")
        self.clock_btn.clicked.connect(self.window_.set_clock_from_pc)
        self.statusBar().addPermanentWidget(self.clock_label)
        self.statusBar().addPermanentWidget(self.clock_btn)
        self._build_toolbar()

        window.link.lg_values.connect(self._on_values)
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self.refresh_online)
        self._timer.start()
        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(2000)
        self._clock_timer.timeout.connect(self._ask_clock)
        self._clock_timer.start()

        screen = window.screen().availableGeometry()
        self.resize(min(1280, screen.width() - 40), min(800, screen.height() - 60))
        if window.cfg.logic_geometry:
            self.restoreGeometry(QByteArray.fromBase64(window.cfg.logic_geometry.encode()))
        if is_small(screen):
            self.side.setMinimumWidth(210)
            split.setSizes([180, 500, 220])
            help_line.hide()  # der Platz wird für die Netzwerke gebraucht
            self.setWindowState(Qt.WindowState.WindowMaximized)
        self._build_properties()
        self._check()
        self.refresh_online()
        self.canvas.setFocus()

    def bring_to_front(self):
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    # ------------------------------------------------------------- befehle
    def _build_toolbar(self):
        bar = QToolBar("Befehle")
        bar.setMovable(False)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(bar)
        K = QKeySequence.StandardKey

        def action(text, keys, slot, edit=False, tool=True):
            a = QAction(text, self)
            a.setShortcuts(keys)
            shown = german_keys(a.shortcut().toString(QKeySequence.SequenceFormat.PortableText))
            a.setToolTip(f"{text} ({shown})" if shown else text)
            a.triggered.connect(lambda _=False: slot())
            if edit:  # gilt nur auf der Zeichenfläche, Eingabefelder behalten ihr eigenes Strg+C/V/Z
                a.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
                self.canvas.addAction(a)
            else:
                self.addAction(a)
            if tool:
                bar.addAction(a)
            return a

        def keys(*seqs):
            return [QKeySequence(s) for s in seqs]

        def standard(key):
            return QKeySequence.keyBindings(key)

        self.apply_action = action("Übernehmen", keys("Ctrl+S"), self.apply)
        bar.addSeparator()
        self.undo_action = action("Rückgängig", keys("Ctrl+Z"), lambda: self.undo(-1), edit=True)
        self.redo_action = action("Wiederholen", keys("Ctrl+Y", "Ctrl+Shift+Z"), lambda: self.undo(1), edit=True)
        bar.addSeparator()
        self.cut_action = action("Ausschneiden", standard(K.Cut), self.cut, edit=True)
        self.copy_action = action("Kopieren", standard(K.Copy), self.copy, edit=True)
        self.paste_action = action("Einfügen", standard(K.Paste), self.paste, edit=True)
        self.duplicate_action = action("Duplizieren", keys("Ctrl+D"), self.duplicate, edit=True)
        self.delete_action = action("Löschen", keys("Del", "Backspace"), self.canvas.delete_selection, edit=True)
        self.all_action = action("Alles auswählen", standard(K.SelectAll), self.select_all, edit=True, tool=False)
        bar.addSeparator()
        action("+ Netzwerk", keys("Ctrl+N"), self.add_network)
        bar.addSeparator()
        action("Schließen", keys("Ctrl+W"), self.close)
        bar.widgetForAction(self.apply_action).setObjectName("Primary")
        self.update_icons()

    def update_icons(self):
        """Nach einem Wechsel zwischen Hell und Dunkel."""
        self.setStyleSheet(f"QToolButton#Primary {{ background: {color('accent')}; color: {color('on_accent')}; "
                           "font-weight: 600; }")
        self.canvas.update()

    def _fill_menu(self, menu: QMenu, on_block: bool, at):
        if on_block:
            for a in (self.cut_action, self.copy_action, self.duplicate_action, self.delete_action):
                menu.addAction(a)
            return
        menu.addAction("Hier einfügen", lambda: self.paste(at))
        sub = menu.addMenu("Baustein einfügen")
        for group in self._groups():
            sub.addSection(group)
            for key, bt in logic.TYPES.items():
                if bt.group == group:
                    sub.addAction(f"{bt.title}  –  {bt.label}".replace("&", "&&"),
                                  lambda k=key: self.add(k, self.canvas.net, at))
        menu.addSeparator()
        menu.addAction("Netzwerk darunter einfügen", self.add_network)
        menu.addAction("Netzwerk kopieren", self.copy)
        menu.addAction("Netzwerk löschen", lambda: self.delete_network(self.canvas.net))

    # ------------------------------------------------------------- palette
    def _groups(self) -> tuple:
        """Die Gruppe „Funk“ gibt es nur für Boards mit LoRa."""
        return logic.GROUPS if boards.get(self.profile.board).lora else logic.GROUPS[:-1]

    def _build_palette(self) -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 8, 0)
        v.setSpacing(3)

        small = is_small(self.window_.screen().availableGeometry())  # nur die Kurznamen zeigen

        def head(text):
            lab = QLabel(text)
            lab.setObjectName("Muted")
            v.addSpacing(5)
            v.addWidget(lab)

        head("Vorlagen")
        for name, chain in logic.TEMPLATES:
            b = PaletteButton(name, f"tpl:{name}", " → ".join(logic.TYPES[k].title for k in chain))
            b.clicked.connect(lambda _=False, n=name: self.add_template(n))
            v.addWidget(b)
        for group in self._groups():
            head(group)
            for key, bt in logic.TYPES.items():
                if bt.group == group:
                    text = bt.title if small or len(bt.label) > 20 else f"{bt.title}   {bt.label}"
                    b = PaletteButton(text, key, f"<b>{bt.label}</b><p>{bt.help}</p>")
                    b.clicked.connect(lambda _=False, k=key: self.add(k))
                    v.addWidget(b)
        v.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(box.sizeHint().width() + 24)  # Platz für die Bildlaufleiste
        scroll.setWidget(box)
        return scroll

    # ------------------------------------------------------------ einfügen
    def _default_ref(self, kind: str) -> str:
        bt = logic.TYPES[kind]
        written = {b["ref"] for b in self.blocks if b["t"] in logic.SINKS}
        matching = [c for c in self.profile.controls if c.kind in bt.ref]
        if kind in logic.SINKS:
            matching = [c for c in matching if c.id not in written]
        return matching[0].id if matching else ""

    def _free_merker(self, blocks: list) -> str:
        used = {logic.merker_name(b) for b in blocks if b["t"] == "mset"}
        return next(f"M{i}" for i in range(1, 9999) if f"M{i}" not in used)

    def _new(self, kind: str, nid: str, x: int, y: int) -> dict:
        b = logic.new_block(kind, x, y, self._default_ref(kind), nid)
        if kind == "mset":
            b["p"]["name"] = self._free_merker(self.blocks)
        elif kind == "mget":
            written = [logic.merker_name(o) for o in self.blocks if o["t"] == "mset"]
            read = {logic.merker_name(o) for o in self.blocks if o["t"] == "mget"}
            b["p"]["name"] = next((n for n in written if n not in read), written[-1] if written else "M1")
        return b

    def _room(self, kinds) -> bool:
        limit = logic.max_blocks(self.profile.board)
        count = sum(1 for b in self.blocks if b["t"] not in logic.MERKER)
        more = sum(1 for k in kinds if k not in logic.MERKER)
        if not more or count + more <= limit:
            return True
        QMessageBox.information(self, "Logik", f"Mehr als {limit} Bausteine passen nicht auf den "
                                               f"{boards.get(self.profile.board).name}.")
        return False

    def add(self, kind: str, nid: str = "", at=None) -> dict | None:
        if not self._room([kind]):
            return None
        nid = nid or self.canvas.net
        if at is None:
            x = COLUMNS.get(logic.TYPES[kind].group, 20 if kind == "lrx" else 440)  # Funk: Empfang links, Senden rechts
            column = [b for b in self.canvas.blocks_of(nid) if abs(b["x"] - x) < W]
            at = (x, snap(max((b["y"] + height(b) + 20 for b in column), default=20)))
        b = self._new(kind, nid, *at)
        self.blocks.append(b)
        self._show(b)
        return b

    def add_template(self, name: str, nid: str = ""):
        chain = dict(logic.TEMPLATES)[name]
        if not self._room(chain):
            return
        nid = nid or self.canvas.net
        if self.canvas.blocks_of(nid):  # jede Vorlage bekommt ihr eigenes Netzwerk
            nid = self._insert_network(nid)["id"]
        net = self.canvas.network(nid)
        net["title"] = net["title"] or name
        net["collapsed"] = False
        xs = (20, 230, 440) if len(chain) == 3 else (20, 440)
        previous = None
        for kind, x in zip(chain, xs):
            b = self._new(kind, nid, x, 20)
            if previous:
                logic.connect(b, 0, previous["id"])
            self.blocks.append(b)
            previous = b
        self._show(previous)

    def _add_dropped(self, kind: str, nid: str, at):
        if not nid:
            nid = self._insert_network(self.networks[-1]["id"])["id"]
            at = None
        if kind.startswith("tpl:"):
            self.add_template(kind[4:], nid)
        else:
            self.add(kind, nid, at)
        self.activateWindow()
        self.canvas.setFocus()

    def _show(self, b: dict):
        self.canvas.network(b["net"])["collapsed"] = False
        self.canvas.fit()
        self.canvas.select({b["id"]}, net=b["net"])
        self._changed()
        self.canvas.setFocus()
        bid = b["id"]

        def reveal():
            block = self.canvas.get(bid)
            if block:
                r = self.canvas.block_rect(block)
                self.scroll.ensureVisible(int(r.right()), int(r.bottom()), 40, 40)
        QTimer.singleShot(0, self, reveal)

    # ---------------------------------------------------------- netzwerke
    def _insert_network(self, after: str) -> dict:
        n = logic.new_network()
        index = next((i for i, o in enumerate(self.networks) if o["id"] == after), len(self.networks) - 1)
        self.networks.insert(index + 1, n)
        return n

    def add_network(self):
        n = self._insert_network(self.canvas.net)
        self.canvas.fit()
        self.canvas.select(net=n["id"])
        self._changed()
        self.canvas.setFocus()

        def reveal():
            o = self.canvas.origin(n["id"])
            self.scroll.ensureVisible(0, int(o.y()) + NET_MIN, 0, 40)
        QTimer.singleShot(0, self, reveal)

    def move_network(self, nid: str, delta: int):
        i = next((i for i, n in enumerate(self.networks) if n["id"] == nid), None)
        if i is not None and 0 <= i + delta < len(self.networks):
            self.networks[i], self.networks[i + delta] = self.networks[i + delta], self.networks[i]
            self.canvas.fit()
            self._changed()
            self.canvas.select(net=nid)

    def delete_network(self, nid: str):
        index = next((i for i, n in enumerate(self.networks) if n["id"] == nid), None)
        if index is None:
            return
        for b in list(self.canvas.blocks_of(nid)):
            logic.remove_block(self.blocks, b["id"])
        if len(self.networks) > 1:
            del self.networks[index]
        else:
            self.networks[0].update(title="", comment="", collapsed=False)
        self.canvas.prune()
        self.canvas.fit()
        self.canvas.select(net=self.networks[min(index, len(self.networks) - 1)]["id"])
        self._changed()

    # ------------------------------------------------------ zwischenablage
    def _selected_payload(self) -> dict | None:
        """Gewählte Bausteine; ohne Auswahl das ganze gewählte Netzwerk."""
        c = self.canvas
        if c.selection:
            return {"blocks": copy.deepcopy([b for b in self.blocks if b["id"] in c.selection])}
        if c.wire:
            return None
        return {"network": copy.deepcopy(c.network(c.net)), "blocks": copy.deepcopy(c.blocks_of(c.net))}

    def copy(self) -> bool:
        payload = self._selected_payload()
        if not payload:
            return False
        md = QMimeData()
        md.setData(CLIP_MIME, json.dumps(payload).encode())
        QApplication.clipboard().setMimeData(md)
        what = "Netzwerk" if "network" in payload else f"{len(payload['blocks'])} Baustein(e)"
        self.statusBar().showMessage(f"{what} kopiert", 3000)
        return True

    def cut(self):
        if self.canvas.selection and self.copy():
            self.canvas.delete_selection()

    def duplicate(self):
        payload = self._selected_payload()
        if payload:
            self._insert_payload(payload)

    def paste(self, at=None):
        md = QApplication.clipboard().mimeData()
        if not md or not md.hasFormat(CLIP_MIME):
            self.statusBar().showMessage("Die Zwischenablage enthält keine Bausteine.", 4000)
            return
        try:
            payload = json.loads(bytes(md.data(CLIP_MIME).data()).decode())
            self._insert_payload(payload, at)
        except (ValueError, TypeError, KeyError, AttributeError):
            self.statusBar().showMessage("Die Zwischenablage ist unlesbar.", 4000)

    def _insert_payload(self, payload: dict, at=None):
        blocks = logic.clean(payload.get("blocks", []))
        if not self._room([b["t"] for b in blocks]):
            return
        source = payload.get("network")
        if source is not None:
            net = self._insert_network(self.canvas.net)
            net.update(title=str(source.get("title", "")), comment=str(source.get("comment", "")))
            nid, dx, dy = net["id"], 0, 0
        else:
            if not blocks:
                return
            nid = self.canvas.net
            left, top = min(b["x"] for b in blocks), min(b["y"] for b in blocks)
            if at:
                dx, dy = at[0] - left, at[1] - top
            else:
                taken = {(b["x"], b["y"]) for b in self.canvas.blocks_of(nid)}
                dx = dy = 0
                while any((b["x"] + dx, b["y"] + dy) in taken for b in blocks):
                    dx, dy = dx + 20, dy + 20
        ids = {b["id"]: new_id() for b in blocks}
        written = {b["ref"] for b in self.blocks if b["t"] == "out"}
        renamed = {}
        for b in blocks:  # Ausgänge und Merker dürfen nicht doppelt geschrieben werden
            if b["t"] == "mset":
                name = logic.merker_name(b)
                if name in {logic.merker_name(o) for o in self.blocks if o["t"] == "mset"}:
                    renamed[name] = b["p"]["name"] = self._free_merker(self.blocks + blocks)
            elif b["t"] == "out" and b["ref"] in written:
                b["ref"] = ""
        present = {b["id"] for b in self.canvas.blocks_of(nid)}
        for b in blocks:
            if b["t"] == "mget":
                b["p"]["name"] = renamed.get(logic.merker_name(b), logic.merker_name(b))
            b["in"] = [None if not link else [ids[link[0]], link[1]] if link[0] in ids
                       else link if link[0] in present else None for link in b["in"]]
        for b in blocks:
            b["id"], b["net"] = ids[b["id"]], nid
            b["x"], b["y"] = max(GRID, b["x"] + dx), max(GRID, b["y"] + dy)
        self.blocks.extend(blocks)
        self.canvas.network(nid)["collapsed"] = False
        self.canvas.fit()
        self.canvas.select({b["id"] for b in blocks}, net=nid)
        self._changed()

    def select_all(self):
        self.canvas.select({b["id"] for b in self.blocks if self.canvas.visible(b)})

    # -------------------------------------------------------------- verlauf
    def _state(self) -> str:
        return json.dumps([self.networks, self.blocks], sort_keys=True)

    def _plan(self) -> str:
        """Alles, was gespeichert werden muss (Einklappen ist nur Ansicht)."""
        nets = [{k: v for k, v in n.items() if k != "collapsed"} for n in self.networks]
        return json.dumps([nets, sorted(self.blocks, key=lambda b: b["id"])], sort_keys=True)

    def _changed(self, tag: str = ""):
        self.history.push(self._state(), tag)
        self._check()
        self.refresh_online()
        self.canvas.update()

    def undo(self, delta: int):
        state = self.history.step(delta)
        if state is None:
            return
        networks, blocks = json.loads(state)
        self.networks[:] = networks
        self.blocks[:] = blocks
        self.canvas.prune()
        self.canvas.fit()
        self._build_properties()
        self._check()
        self.refresh_online()

    # -------------------------------------------------------- eigenschaften
    def _queue_properties(self):
        # verzögert: die Auswahl kann sich aus einem Feld des Bereichs heraus ändern
        QTimer.singleShot(0, self, self._build_properties)

    def _build_properties(self):
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(10, 8, 10, 8)
        c = self.canvas
        heading = QLabel()
        heading.setObjectName("DialogTitle")
        v.addWidget(heading)

        def text(content, name="Help"):
            lab = QLabel(content)
            lab.setObjectName(name)
            lab.setWordWrap(True)
            v.addWidget(lab)

        def button(label, slot, danger=False, enabled=True):
            b = QPushButton(label)
            b.setAutoDefault(False)
            b.setEnabled(enabled)
            if danger:
                b.setObjectName("Danger")

            def run():
                self.canvas.setFocus()
                slot()
            b.clicked.connect(lambda _=False: QTimer.singleShot(0, self, run))
            v.addWidget(b)

        if c.wire and c.get(c.wire[0]) and c.link_of(c.get(c.wire[0]), c.wire[1]):
            heading.setText("Verbindung")
            dst = c.get(c.wire[0])
            link = c.link_of(dst, c.wire[1])
            src = c.get(link[0])
            if src:
                text(f"Von „{logic.title(src)}“ nach „{logic.title(dst)}“" + (", negiert" if link[1] else ""))
            text("Zum Umhängen das Ende am Eingang anfassen und ziehen.")
            button("Negation entfernen" if link[1] else "Eingang negieren", c.toggle_negation)
            button("Verbindung löschen  (Entf)", c.delete_selection, danger=True)
        elif len(c.selection) > 1:
            heading.setText(f"{len(c.selection)} Bausteine")
            text("Gemeinsam verschieben mit der Maus oder den Pfeiltasten.")
            button("Kopieren  (Strg+C)", self.copy)
            button("Duplizieren  (Strg+D)", self.duplicate)
            button("Löschen  (Entf)", c.delete_selection, danger=True)
        elif c.selection and c.get(next(iter(c.selection))):
            self._block_properties(c.get(next(iter(c.selection))), heading, v, text, button)
        else:
            self._network_properties(c.network(c.net), heading, v, text, button)
        v.addStretch(1)
        self.side.setWidget(box)

    def _network_properties(self, n, heading, v, text, button):
        nid = n["id"]
        number = self.networks.index(n) + 1
        heading.setText(f"Netzwerk {number}")
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        v.addLayout(form)
        for label, key, hint in (("Titel", "title", "z. B. Treppenlicht"),
                                 ("Kommentar", "comment", "Was macht dieses Netzwerk?")):
            edit = QLineEdit(n[key])
            edit.setPlaceholderText(hint)

            def put(value, k=key):
                net = self.canvas.network(nid)
                if net:
                    net[k] = value
                    self._changed(f"{nid}:{k}")
            edit.textEdited.connect(put)
            form.addRow(label, edit)
        button("▲  Nach oben", lambda: self.move_network(nid, -1), enabled=number > 1)
        button("▼  Nach unten", lambda: self.move_network(nid, 1), enabled=number < len(self.networks))
        button("+  Netzwerk darunter", self.add_network)
        button("Netzwerk löschen", lambda: self.delete_network(nid), danger=True)
        v.addSpacing(10)
        text("Netzwerke werden von oben nach unten abgearbeitet. Leitungen bleiben innerhalb eines "
             "Netzwerks; zwischen Netzwerken dienen Merker.")
        text("Die Logik läuft direkt auf dem Arduino – auch wenn die App geschlossen ist. Sie wird dort "
             "gespeichert und startet nach dem Einschalten von selbst.")

    def _block_properties(self, b, heading, v, text, button):
        bt = logic.TYPES[b["t"]]
        heading.setText(bt.title)
        text(bt.label, "Muted")
        text(bt.help)
        v.addSpacing(6)
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        v.addLayout(form)
        bid, kind, p = b["id"], b["t"], b["p"]

        def put(key, value):
            block = self.canvas.get(bid)
            if block:
                block["p"][key] = value
                self.canvas.update()
                self._changed(f"{bid}:{key}")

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
                    where = "" if c.pin < 0 else f"{board.pin_label(c.pin)}, "
                    combo.addItem(f"{c.name}  ({where}{KINDS[c.kind]})", c.id)
            combo.setCurrentIndex(max(0, combo.findData(b["ref"])))

            def choose(_):
                block = self.canvas.get(bid)
                if block:
                    block["ref"] = combo.currentData()
                    self.canvas.update()
                    self._changed()
                    self._queue_properties()
            combo.activated.connect(choose)
            form.addRow("Element", combo)
            if combo.count() == 1:
                text("Es gibt noch kein passendes Element. Lege es zuerst im Hauptfenster an (dafür dieses "
                     "Fenster schließen).", "Error")

        if kind == "mset":
            name = QLineEdit(p["name"])
            name.textEdited.connect(lambda x: put("name", x))
            form.addRow("Name des Merkers", name)
        elif kind == "mget":
            name = QComboBox()
            name.setEditable(True)
            name.addItems(sorted({logic.merker_name(o) for o in self.blocks if o["t"] == "mset"} - {""}))
            name.setCurrentText(p["name"])
            name.currentTextChanged.connect(lambda x: put("name", x))
            form.addRow("Merker", name)
        elif kind == "ai":
            op = QComboBox()
            op.addItem("GT: größer als", ">")
            op.addItem("LT: kleiner als", "<")
            op.setCurrentIndex(op.findData(p["op"]))
            op.activated.connect(lambda _: put("op", op.currentData()))
            form.addRow("Vergleich", op)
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

            def set_day(on, bit):
                block = self.canvas.get(bid)
                if block:
                    mask = int(block["p"]["days"])
                    put("days", mask | bit if on else mask & ~bit)
            for i, day in enumerate(logic.DAY_NAMES):
                d = QPushButton(day)
                d.setAutoDefault(False)
                d.setCheckable(True)
                d.setChecked(bool(int(p["days"]) >> i & 1))
                d.setStyleSheet("padding: 4px 0; min-width: 26px;")
                d.toggled.connect(lambda on, bit=1 << i: set_day(on, bit))
                h.addWidget(d)
            form.addRow("Tage", days)
        elif kind == "dsp":
            row = QSpinBox()
            row.setRange(1, 8)
            row.setValue(int(p["row"]))
            row.valueChanged.connect(lambda x: put("row", x))
            form.addRow("Zeile", row)
            for label, key in (("Text, wenn TRUE", "on"), ("Text, wenn FALSE", "off")):
                t = QLineEdit(p[key])
                t.setMaxLength(logic.DSP_TEXT)
                t.textEdited.connect(lambda x, k=key: put(k, x))
                form.addRow(label, t)
            text("Die Zeile gehört dann der Logik: Lass sie im Display-Fenster leer. Es zählen nur Zeichen, die beide "
                 "Displays darstellen (keine Umlaute). Ohne PC läuft die Anzeige nur beim eingebauten OLED; andere "
                 "Displays brauchen die verbundene App.")
        elif kind in logic.LORA_KINDS:
            word = QLineEdit(p["word"])
            word.setMaxLength(40)
            word.textEdited.connect(lambda x: put("word", x))
            form.addRow("Stichwort", word)
            if kind == "lrx":
                seconds("Haltezeit", "hold", 0.05)
            text("Sender und Empfänger müssen dasselbe Stichwort haben (Groß-/Kleinschreibung egal). Gesendet wird "
                 "nur ein Kurzzeichen des Stichworts, keine Nutzdaten. Es ist nicht geschützt – nicht für "
                 "Sicherheitsfunktionen. Die Funkeinstellungen kommen aus dem Fenster „Funk“ und werden beim "
                 "Übertragen der Logik auf dem Board gespeichert.")
        elif kind == "ctu":
            s = QSpinBox()
            s.setRange(1, 65535)
            s.setValue(int(p["n"]))
            s.valueChanged.connect(lambda x: put("n", x))
            form.addRow("PV (Zählwert)", s)
        elif kind in ("ton", "tof", "tp"):
            seconds("PT (Zeit)", "t", 0.01)
        elif kind == "blink":
            seconds("TIMEHIGH (Zeit an)", "on", 0.05)
            seconds("TIMELOW (Zeit aus)", "off", 0.05)
        elif kind in logic.SINKS:
            if kind == "out" and control and control.kind == "pwm":
                s = QSpinBox()
                s.setRange(0, 100)
                s.setSuffix(" %")
                s.setValue(int(p.get("level", 100)))
                s.valueChanged.connect(lambda x: put("level", x))
                form.addRow("Helligkeit, wenn TRUE", s)
            keep = QCheckBox("Läuft ohne PC weiter")
            keep.setChecked(bool(p.get("keep", True)))
            keep.toggled.connect(lambda on: put("keep", on))
            v.addWidget(keep)
            text("Mit Haken schaltet die Logik diesen Ausgang auch bei getrennter Verbindung. Ohne Haken "
                 "gilt dann der Failsafe des Elements.")
        v.addSpacing(10)
        button("Baustein löschen  (Entf)", self.canvas.delete_selection, danger=True)

    # -------------------------------------------------------------- prüfen
    def _check(self) -> str:
        """Fehlertext oder "". """
        try:
            program = logic.compile_logic(self.profile, self.blocks, self.networks)
        except logic.LogicError as e:
            self.canvas.error = e.block
            self.status.setObjectName("Error")
            problem = str(e)
            self.status.setText(problem)
        else:
            self.canvas.error = ""
            self.status.setObjectName("Muted")
            limit = logic.max_blocks(self.profile.board)
            changed = "  ·  noch nicht übernommen" if self._unsaved() else ""
            self.status.setText(f"{len(program)} von {limit} Bausteinen{changed}")
            problem = ""
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        if hasattr(self, "undo_action"):
            self.undo_action.setEnabled(self.history.index > 0)
            self.redo_action.setEnabled(self.history.index < len(self.history.states) - 1)
        self.canvas.update()
        return problem

    # --------------------------------------------------------------- online
    def _running(self):
        """Das laufende Programm, wenn es zum gezeigten Plan passt."""
        text, program = self.window_.logic_state()
        if program is None:
            return text, None
        try:
            mine = logic.compile_logic(self.profile, self.blocks, self.networks)
        except logic.LogicError:
            mine = None
        if mine is None or mine.records != program.records:
            return "Der Plan weicht vom Arduino ab – „Übernehmen“ (Strg+S) überträgt ihn.", None
        return text, mine

    def refresh_online(self):
        text, program = self._running()
        self.online_label.setText(text)
        online = program is not None and len(program) > 0
        if online and not self._monitoring:
            self.window_.link.send("LG MON 1")
        elif not online:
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

        def bit(i):
            return bool(i // 8 < len(data) and data[i // 8] >> (i % 8) & 1)
        active = {bid for i, bid in enumerate(program.order) if bit(i)}
        active |= {bid for bid, (i, neg) in program.aliases.items() if bit(i) != neg}
        self.canvas.active = active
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
        return self._plan() != self._saved

    def apply(self) -> bool:
        problem = self._check()
        if problem and QMessageBox.question(
                self, "Logik hat Fehler",
                f"{problem}\n\nTrotzdem speichern? Solange der Fehler besteht, läuft auf dem Arduino "
                "keine Logik.") != QMessageBox.StandardButton.Yes:
            return False
        self._monitoring = False
        self.canvas.active = set()
        if not self.window_.apply_logic(self.profile, self.blocks, self.networks):
            QMessageBox.warning(self, "Logik", "Nicht übernommen: Bitte im Hauptfenster als Admin anmelden.")
            return False
        self._saved = self._plan()
        self._check()
        self.refresh_online()
        self.statusBar().showMessage("Gespeichert", 3000)
        return True

    def closeEvent(self, ev):
        if self._closed:
            ev.accept()
            return
        if self._unsaved():
            Button = QMessageBox.StandardButton
            answer = QMessageBox.question(self, "Logik", "Änderungen übernehmen?",
                                          Button.Yes | Button.No | Button.Cancel, Button.Yes)
            if answer == Button.Cancel or (answer == Button.Yes and not self.apply()):
                ev.ignore()
                return
        self._closed = True
        collapsed = {n["id"]: n["collapsed"] for n in self.networks}
        for n in self.profile.networks:
            n["collapsed"] = collapsed.get(n["id"], n["collapsed"])
        self.window_.cfg.logic_geometry = bytes(self.saveGeometry().toBase64().data()).decode()
        self._timer.stop()
        self._clock_timer.stop()
        self.window_.link.lg_values.disconnect(self._on_values)
        ev.accept()
        self.closed.emit()
        self.deleteLater()
