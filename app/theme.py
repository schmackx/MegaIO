from string import Template

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPalette, QPixmap
from PySide6.QtWidgets import QApplication

ACCENT = "#5b8cff"

PALETTES = {
    "dark": {
        "text": "#e8eaf0", "strong": "#ffffff", "muted": "#8a93a8", "disabled": "#5a6175",
        "window": "#0e1016", "bar": "#141720", "bar_border": "#232838", "log_bg": "#0b0d12",
        "btn": "#1c2030", "btn_hover": "#242a3c", "btn_pressed": "#171b27",
        "border": "#2a3040", "border_hover": "#3a4258", "input_bg": "#141822", "selection": "#22345f",
        "pill_bg": "#252a37", "pill_fg": "#9aa3b8", "warn_bg": "#3a3220", "warn_fg": "#f5c451",
        "ok_bg": "#143326", "ok_fg": "#4ade80", "hint_bg": "#16203a", "hint_fg": "#a9c1ff",
        "hint_border": "#2a3d6b", "danger_bg": "#2e171c", "danger_hover": "#3d1c23",
        "danger_border": "#5e2530", "danger_fg": "#ff8a95",
        "tile_bg": "#181c27", "tile_hover": "#222837", "tile_border": "#272d3c",
        "track": "#2a3040", "plus": "#3a4258", "handle_border": "#ffffff",
    },
    "light": {
        "text": "#1d2230", "strong": "#0b0e16", "muted": "#5c667d", "disabled": "#a3abbd",
        "window": "#eef0f5", "bar": "#ffffff", "bar_border": "#d9dde7", "log_bg": "#f8f9fc",
        "btn": "#ffffff", "btn_hover": "#eef2fb", "btn_pressed": "#e2e7f3",
        "border": "#cfd5e2", "border_hover": "#aab4c9", "input_bg": "#ffffff", "selection": "#d6e3ff",
        "pill_bg": "#e6e9f1", "pill_fg": "#4d566b", "warn_bg": "#fdf0cc", "warn_fg": "#8a5a00",
        "ok_bg": "#d7f5e2", "ok_fg": "#11703a", "hint_bg": "#e5edff", "hint_fg": "#23449c",
        "hint_border": "#b9ccf7", "danger_bg": "#fdecee", "danger_hover": "#fbdde1",
        "danger_border": "#f2b8bf", "danger_fg": "#b4232f",
        "tile_bg": "#ffffff", "tile_hover": "#f1f4fc", "tile_border": "#d6dbe7",
        "track": "#d5dae6", "plus": "#9aa5bb", "handle_border": "#8d97ad",
    },
}

_current = "dark"

_QSS = Template("""
* { color: $text; }
QMainWindow, QDialog { background: $window; }
QWidget#TopBar { background: $bar; border-bottom: 1px solid $bar_border; }
QWidget#Board { background: transparent; }
QScrollArea, QScrollArea > QWidget > QWidget { background: $window; border: none; }
QLabel#Logo { font-size: 17pt; font-weight: 700; color: $strong; }
QLabel#Muted { color: $muted; }
QLabel#Pill { border-radius: 11px; padding: 3px 12px; font-weight: 600; background: $pill_bg; color: $pill_fg; }
QLabel#Pill[state="connecting"] { background: $warn_bg; color: $warn_fg; }
QLabel#Pill[state="on"] { background: $ok_bg; color: $ok_fg; }
QLabel#Hint { background: $hint_bg; color: $hint_fg; border: 1px solid $hint_border; border-radius: 10px; padding: 9px 14px; }
QLabel#DialogTitle { font-size: 14pt; font-weight: 700; color: $strong; }
QLabel#Error { color: $danger_fg; font-weight: 600; }
QLabel#Help { color: $muted; font-size: 8.5pt; padding-left: 2px; }

QPushButton, QToolButton {
    background: $btn; border: 1px solid $border; border-radius: 10px; padding: 7px 14px;
}
QPushButton:hover, QToolButton:hover { background: $btn_hover; border-color: $border_hover; }
QPushButton:pressed, QToolButton:pressed { background: $btn_pressed; }
QPushButton:checked { background: $selection; border-color: #5b8cff; color: $strong; }
QPushButton:disabled { color: $disabled; }
QPushButton#Primary { background: #5b8cff; border: 1px solid #5b8cff; color: #ffffff; font-weight: 600; }
QPushButton#Primary:hover { background: #7099ff; }
QPushButton#Danger { background: $danger_bg; border: 1px solid $danger_border; color: $danger_fg; }
QPushButton#Danger:hover { background: $danger_hover; }
QPushButton#Icon, QToolButton#Icon { padding-left: 0; padding-right: 0; min-width: 36px; }
QToolButton::menu-indicator { image: none; width: 0px; }

QComboBox {
    background: $btn; border: 1px solid $border; border-radius: 10px; padding: 6px 12px; min-height: 20px;
}
QComboBox:hover { border-color: $border_hover; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox QAbstractItemView {
    background: $btn; border: 1px solid $border; selection-background-color: $selection; selection-color: $strong; outline: 0; padding: 4px;
}
QLineEdit, QSpinBox, QDoubleSpinBox, QKeySequenceEdit, QPlainTextEdit {
    background: $input_bg; border: 1px solid $border; border-radius: 8px; padding: 6px 8px;
    selection-background-color: $selection; selection-color: $strong;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QKeySequenceEdit:focus { border-color: #5b8cff; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 18px; border: none; }
QCheckBox { spacing: 9px; }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 5px; border: 1px solid $border_hover; background: $input_bg; }
QCheckBox::indicator:checked { background: #5b8cff; border-color: #5b8cff; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $track; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QStatusBar { background: $bar; color: $muted; border-top: 1px solid $bar_border; }
QStatusBar::item { border: none; }
QMenu { background: $btn; border: 1px solid $border; padding: 6px; }
QMenu::item { padding: 7px 22px; border-radius: 6px; }
QMenu::item:selected { background: $selection; }
QMenu::separator { height: 1px; background: $border; margin: 5px 8px; }
QPlainTextEdit#Log {
    font-family: "Cascadia Mono", Consolas, "DejaVu Sans Mono", monospace; font-size: 9pt;
    border-radius: 0; border: none; border-top: 1px solid $bar_border; background: $log_bg; color: $pill_fg;
}
QToolTip { background: $btn; color: $text; border: 1px solid $border; padding: 5px; }
QSlider::groove:horizontal { height: 8px; background: $track; border-radius: 4px; }
QSlider::handle:horizontal { background: #ffffff; border: 1px solid $handle_border; width: 20px; height: 20px; margin: -7px 0; border-radius: 11px; }
""")


def current() -> str:
    return _current


def color(key: str) -> str:
    """Farbe aus dem aktiven Design. Erst beim Zeichnen abfragen, damit Umschalten sofort wirkt."""
    return PALETTES[_current][key]


def qcolor(key: str) -> QColor:
    return QColor(color(key))


def accent_text(c: QColor) -> QColor:
    """Kachelfarbe so abwandeln, dass sie als Schrift auf dem Hintergrund lesbar ist."""
    return c.darker(165) if _current == "light" else c.lighter(130)


def _qpalette() -> QPalette:
    # Ohne eigene Palette würde Fusion dem Hell/Dunkel-Modus des Betriebssystems folgen.
    R, G = QPalette.ColorRole, QPalette.ColorGroup
    pal = QPalette(qcolor("btn"), qcolor("window"))
    for role, key in ((R.Window, "window"), (R.WindowText, "text"), (R.Base, "input_bg"),
                      (R.AlternateBase, "btn_hover"), (R.Text, "text"), (R.Button, "btn"),
                      (R.ButtonText, "text"), (R.ToolTipBase, "btn"), (R.ToolTipText, "text"),
                      (R.Highlight, "selection"), (R.HighlightedText, "strong"),
                      (R.PlaceholderText, "muted")):
        pal.setColor(role, qcolor(key))
    for role in (R.WindowText, R.Text, R.ButtonText):
        pal.setColor(G.Disabled, role, qcolor("disabled"))
    return pal


def apply_theme(name: str) -> None:
    global _current
    _current = name if name in PALETTES else "dark"
    app = QApplication.instance()
    app.setPalette(_qpalette())
    app.setStyleSheet(_QSS.substitute(PALETTES[_current]))


def app_font() -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "Ubuntu", "Cantarell", "Sans Serif"])
    f.setPointSizeF(10)
    return f


def make_icon() -> QIcon:
    pm = QPixmap(128, 128)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(4, 4, 120, 120), 30, 30)
    p.fillPath(path, QColor(ACCENT))
    f = QFont(app_font())
    f.setPixelSize(56)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor("white"))
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "IO")
    p.end()
    return QIcon(pm)
