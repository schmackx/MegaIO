"""Erzeugt die Bilder für README und Anleitung (docs/bilder) mit einem Beispielprofil, ohne Arduino.

Aufruf im Projektordner:  py tools/screenshots.py
Die eigene config.json wird dabei weder gelesen noch geschrieben.
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_SCALE_FACTOR", "1.25")

from PySide6.QtCore import QEventLoop, QRect, QStandardPaths, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QStandardPaths.setTestModeEnabled(True)
app = QApplication(sys.argv)
app.setOrganizationName("MegaIO")
app.setApplicationName("MegaIOBilder")
app.setStyle("Fusion")

from app import logic, ui, window  # noqa: E402
from app.config import AppConfig, Control, demo_profile  # noqa: E402
from app.editor import ControlDialog, SettingsDialog  # noqa: E402
from app.theme import app_font, apply_theme  # noqa: E402

# Immer derselbe erfundene Port, egal was an diesem PC steckt
window.SerialLink.available_ports = staticmethod(lambda: [("COM3", "Arduino Mega 2560")])
OUT = os.path.join(ROOT, "docs", "bilder")
os.makedirs(OUT, exist_ok=True)
app.setFont(app_font())
apply_theme("dark")


def wait(ms=250):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def shot(widget, name):
    wait()
    widget.grab().save(os.path.join(OUT, name + ".png"))
    print(name, widget.width(), "x", widget.height())


def connected(w):
    """So tun, als wäre ein Mega verbunden; Befehle gehen ins Leere."""
    w.link.is_ready = True
    w.link.send = lambda line, pause_ms=0: None
    w._on_ready("7", "MEGA")
    for line in ("LG INFO 0 0 0 64", "S 22 1", "S 23 0", "S 24 0", "S 25 1", "P 9 165", "IN 30 0", "A 54 668"):
        w.link._handle(line)
    w.statusBar().showMessage("Arduino bereit (Firmware v7)")


cfg = AppConfig(path=os.path.join(tempfile.mkdtemp(), "config.json"))
cfg.autoconnect = False
profile = demo_profile()
profile.controls += [
    Control("anzeige", "Anzeige", "lcd", -1, 2, 0, w=2, address=0x27,
            lines=["MegaIO bereit", "Licht: {Licht}", "Poti:  {Poti}", "Zeit:  {zeit}"]),
    Control("auto", "Automatik", "vswitch", -1, 2, 2, color="#7a5c99", slot=0),
]
cfg.profiles, cfg.active = [profile], profile.name

w = window.MainWindow(cfg)
w.resize(1240, 640)
w.show()
wait()
connected(w)
w.link._handle("VM 1")
shot(w, "haupt")

apply_theme("light")
w._update_icons()
shot(w, "hell")
apply_theme("dark")
w._update_icons()

w.is_admin = True
w._update_role()
w.edit_btn.setChecked(True)
shot(w, "bearbeiten")
w.edit_btn.setChecked(False)
wait()

d = ControlDialog(profile.controls[0], profile, w)
d.show()
shot(d, "element")
d.reject()
d = ControlDialog(next(c for c in profile.controls if c.kind == "lcd"), profile, w)
d.show()
shot(d, "display")
d.reject()
d = SettingsDialog(cfg, profile, w)
d.show()
shot(d, "einstellungen")
d.reject()


# Logik: Treppenlicht und eine Verknüpfung
def block(kind, x, y, net, ref="", **params):
    b = logic.new_block(kind, x, y, ref, net)
    b["p"].update(params)
    return b


by_name = {c.name: c.id for c in profile.controls}
n1, n2 = logic.new_network("Flurlicht mit Nachlauf"), logic.new_network("Lüfter im Automatikbetrieb")
taster = block("di", 20, 20, n1["id"], by_name["Endschalter"])
tof = block("tof", 225, 20, n1["id"], t=30.0)
licht = block("out", 430, 20, n1["id"], by_name["Licht"])
logic.connect(tof, 0, taster["id"])
logic.connect(licht, 0, tof["id"])
frei = block("vi", 20, 20, n2["id"], by_name["Automatik"])
warm = block("ai", 20, 110, n2["id"], by_name["Poti"], value=60.0)
und = block("and", 225, 40, n2["id"])
luft = block("out", 430, 40, n2["id"], by_name["Lüfter"])
logic.connect(und, 0, frei["id"])
logic.connect(und, 1, warm["id"])
logic.connect(luft, 0, und["id"])
n1["comment"] = "Nach dem Loslassen bleibt das Licht noch 30 s an."
n2["comment"] = "Läuft, wenn Automatik an ist und das Poti über 60 % steht."
profile.networks = [n1, n2]
profile.logic = [taster, tof, licht, frei, warm, und, luft]
logic.compile_logic(profile)  # bricht ab, falls das Beispiel ungültig ist
w._edit_logic()
ed = w._logic_editor
ed.resize(1240, 720)
ed.show()
shot(ed, "logik")
ed.close()
wait()

# kleiner Bildschirm (7 Zoll)
area = QRect(0, 0, 800, 440)
ui.screen_area = window.screen_area = lambda _w: area
w.setWindowState(Qt.WindowState.WindowNoState)
w.is_admin = False
w._update_role()
w.resize(800, 440)
wait()
w.statusBar().showMessage("Arduino bereit (Firmware v7)")
shot(w, "klein")
w.close()
print("Bilder in", OUT)
