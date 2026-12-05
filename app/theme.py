import os
import tempfile
from string import Template

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QApplication, QComboBox, QMenu, QStyledItemDelegate

# Ruhiger Werkzeug-Look: Grautöne, ein zurückhaltendes Petrol als Akzent, kantige Elemente.
ICON_ACCENT = "#14696d"

PALETTES = {
    "dark": {
        "text": "#e4e4e0", "strong": "#ffffff", "muted": "#9b9e9c", "disabled": "#66696a",
        "window": "#1d1e1f", "bar": "#262829", "bar_border": "#3b3e3f", "log_bg": "#161718",
        "btn": "#303233", "btn_hover": "#393c3d", "btn_pressed": "#282a2b",
        "border": "#46494a", "border_hover": "#686c6d", "input_bg": "#202223", "selection": "#1f4a4d",
        "accent": "#3a9a9e", "accent_hover": "#4aadb1", "on_accent": "#0c1415",
        "pill_bg": "#333536", "pill_fg": "#b0b3b1", "warn_bg": "#463a17", "warn_fg": "#f0c556",
        "ok_bg": "#1d4430", "ok_fg": "#7fdca4", "hint_bg": "#1c3436", "hint_fg": "#b4e0e2",
        "hint_border": "#2f6063", "danger_bg": "#3a2321", "danger_hover": "#4a2b28",
        "danger_border": "#74403b", "danger_fg": "#f29c93",
        "tile_bg": "#2a2c2d", "tile_hover": "#333637", "tile_border": "#434647", "input_tile": "#222425",
        "track": "#46494a", "plus": "#6a6e6f", "handle": "#e4e4e0", "handle_border": "#111213",
    },
    "light": {
        "text": "#1f2223", "strong": "#000000", "muted": "#5d6263", "disabled": "#a2a6a5",
        "window": "#e6e6e2", "bar": "#f4f4f1", "bar_border": "#c4c5bf", "log_bg": "#f8f8f5",
        "btn": "#fdfdfb", "btn_hover": "#eeeee9", "btn_pressed": "#dfdfd9",
        "border": "#b9bbb4", "border_hover": "#83867f", "input_bg": "#ffffff", "selection": "#c4e0e1",
        "accent": "#14696d", "accent_hover": "#0f5659", "on_accent": "#ffffff",
        "pill_bg": "#dcdcd6", "pill_fg": "#45494a", "warn_bg": "#f7e8b8", "warn_fg": "#6e5200",
        "ok_bg": "#cde8d6", "ok_fg": "#17603a", "hint_bg": "#d9ecec", "hint_fg": "#0f4f52",
        "hint_border": "#8fc0c2", "danger_bg": "#f7e0dd", "danger_hover": "#f0cfcb",
        "danger_border": "#d49a93", "danger_fg": "#97291f",
        "tile_bg": "#fbfbf9", "tile_hover": "#ffffff", "tile_border": "#bfc1ba", "input_tile": "#efefeb",
        "track": "#cccdc7", "plus": "#85887f", "handle": "#ffffff", "handle_border": "#6c6f69",
    },
}

_current = "dark"

_QSS = Template("""
* { color: $text; }
QMainWindow, QDialog { background: $window; }
QWidget#TopBar { background: $bar; border-bottom: 1px solid $bar_border; }
QWidget#Board { background: transparent; }
QScrollArea, QScrollArea > QWidget > QWidget { background: $window; border: none; }
QLabel#Logo { font-size: 13pt; font-weight: 700; color: $strong; }
QLabel#Muted { color: $muted; }
QLabel#Pill { border-radius: 2px; padding: 4px 10px; font-weight: 600; background: $pill_bg; color: $pill_fg; }
QLabel#Pill[state="connecting"] { background: $warn_bg; color: $warn_fg; }
QLabel#Pill[state="on"] { background: $ok_bg; color: $ok_fg; }
QLabel#Hint { background: $hint_bg; color: $hint_fg; border: 1px solid $hint_border; border-radius: 2px; padding: 8px 12px; }
QLabel#DialogTitle { font-size: 13pt; font-weight: 600; color: $strong; }
QLabel#Error { color: $danger_fg; font-weight: 600; }
QLabel#Help { color: $muted; font-size: 8.5pt; }
QLabel#Info { background: $hint_bg; color: $hint_fg; border-left: 3px solid $accent; padding: 8px 10px; }

QPushButton, QToolButton {
    background: $btn; border: 1px solid $border; border-radius: 3px; padding: 6px 12px; min-height: 18px;
}
QPushButton:hover, QToolButton:hover { background: $btn_hover; border-color: $border_hover; }
QPushButton:pressed, QToolButton:pressed { background: $btn_pressed; }
QPushButton:checked { background: $selection; border-color: $accent; color: $strong; }
QPushButton:disabled { color: $disabled; }
QPushButton#Primary:disabled { background: $btn; border-color: $border; color: $disabled; }
QPushButton#Primary, QPushButton#Save { background: $accent; border: 1px solid $accent; color: $on_accent; font-weight: 600; }
QPushButton#Primary:hover, QPushButton#Save:hover { background: $accent_hover; border-color: $accent_hover; }
QPushButton#Danger { background: $danger_bg; border: 1px solid $danger_border; color: $danger_fg; }
QPushButton#Danger:hover { background: $danger_hover; }
QPushButton#Icon, QToolButton#Icon { padding-left: 0; padding-right: 0; min-width: 32px; }
QPushButton[compact="true"] { padding-left: 8px; padding-right: 8px; min-width: 18px; }
QPushButton#Segment { padding: 8px 12px; text-align: left; }
QPushButton#Segment:checked { background: $selection; border: 2px solid $accent; }
QToolButton::menu-indicator { image: none; width: 0px; }

QComboBox {
    combobox-popup: 0;
    background: $btn; border: 1px solid $border; border-radius: 6px; padding: 5px 28px 5px 11px; min-height: 20px;
    selection-background-color: $selection; selection-color: $strong;
}
QComboBox:hover { background: $btn_hover; border-color: $accent; }
QComboBox:focus, QComboBox:on { border-color: $accent; }
QComboBox:disabled { color: $disabled; border-color: $border; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; border: none; width: 26px; }
QComboBox::down-arrow { image: url("$arrow"); width: 12px; height: 8px; }
QComboBox::down-arrow:on { image: url("$arrow_up"); }
QComboBox QLineEdit { background: transparent; border: none; padding: 0; }
QComboBoxPrivateContainer { background: transparent; border: none; }
QComboBox QAbstractItemView {
    background: $bar; border: 1px solid $border_hover; border-radius: 8px; padding: 5px; outline: 0;
}
QComboBox QAbstractItemView::item { min-height: 30px; padding: 0 10px; border-radius: 5px; color: $text; }
QComboBox QAbstractItemView::item:hover { background: $btn_hover; }
QComboBox QAbstractItemView::item:selected { background: $selection; color: $strong; }
QLineEdit, QSpinBox, QDoubleSpinBox, QKeySequenceEdit, QPlainTextEdit, QTimeEdit {
    background: $input_bg; border: 1px solid $border; border-radius: 3px; padding: 5px 7px;
    selection-background-color: $selection; selection-color: $strong;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QKeySequenceEdit:focus, QTimeEdit:focus { border-color: $accent; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 18px; border: none; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 2px; border: 1px solid $border_hover; background: $input_bg; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }

QTabWidget::pane { border: none; border-top: 1px solid $bar_border; }
QTabBar::tab { background: transparent; color: $muted; padding: 7px 16px; border: none; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: $strong; border-bottom: 2px solid $accent; font-weight: 600; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $track; border-radius: 2px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QStatusBar { background: $bar; color: $muted; border-top: 1px solid $bar_border; }
QStatusBar::item { border: none; }
QMenu { background: $bar; border: 1px solid $border_hover; border-radius: 8px; padding: 5px; }
QMenu::item { padding: 7px 22px; border-radius: 5px; }
QMenu::item:selected { background: $selection; color: $strong; }
QMenu::separator { height: 1px; background: $border; margin: 4px 8px; }
QPlainTextEdit#Log {
    font-family: "Cascadia Mono", Consolas, "DejaVu Sans Mono", monospace; font-size: 9pt;
    border-radius: 0; border: none; border-top: 1px solid $bar_border; background: $log_bg; color: $pill_fg;
}
QToolBar { background: $bar; border: none; border-bottom: 1px solid $bar_border; padding: 5px 8px; spacing: 6px; }
QToolBar::separator { width: 1px; background: $bar_border; margin: 4px 4px; }
QSplitter::handle { background: $bar_border; }
QSplitter::handle:horizontal { width: 3px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: $track; border-radius: 2px; min-width: 30px; }
QToolTip { background: $btn; color: $text; border: 1px solid $border; padding: 5px; }
QSlider::groove:horizontal { height: 6px; background: $track; border-radius: 1px; }
QSlider::handle:horizontal { background: $handle; border: 1px solid $handle_border; width: 10px; height: 20px; margin: -8px 0; border-radius: 2px; }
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
    return c.darker(140) if _current == "light" else c.lighter(150)


def on_color(c: QColor) -> QColor:
    """Schwarz oder Weiß, je nachdem was auf der Farbe besser lesbar ist."""
    lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    return QColor("#111213") if lum > 160 else QColor("#ffffff")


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


def _arrow(up: bool) -> str:
    """Pfeil der Auswahlfelder als Bilddatei in der Farbe des Designs (QSS braucht eine Datei)."""
    folder = os.path.join(tempfile.gettempdir(), "megaio_design")
    os.makedirs(folder, exist_ok=True)
    name = os.path.join(folder, f"pfeil_{_current}_{'auf' if up else 'ab'}")
    for scale, suffix in ((1, ""), (2, "@2x")):
        pm = QPixmap(12 * scale, 8 * scale)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(scale, scale)
        pen = QPen(qcolor("accent" if up else "muted"), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        ends, tip = (5.8, 2.2) if up else (2.2, 5.8)
        p.drawPolyline([QPointF(2, ends), QPointF(6, tip), QPointF(10, ends)])
        p.end()
        pm.save(name + suffix + ".png")
    return (name + ".png").replace("\\", "/")


class _Popups(QObject):
    """Aufklapplisten und Menüs: runde Ecken, luftige Zeilen, Liste so breit wie der längste Eintrag."""

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.Type.Polish:
            if isinstance(obj, QComboBox) and not obj.property("schick"):
                obj.setProperty("schick", True)
                if not obj.property("eigene_liste"):
                    obj.setItemDelegate(QStyledItemDelegate(obj))  # sonst wirken die ::item-Regeln nicht
                obj.setMaxVisibleItems(12)
                _round(obj.view().window())
            elif isinstance(obj, QMenu) and not obj.property("schick"):
                obj.setProperty("schick", True)
                _round(obj)
        elif t == QEvent.Type.Show and obj.isWidgetType() and obj.inherits("QComboBoxPrivateContainer"):
            view = obj.findChild(QAbstractItemView)
            if view:
                screen = obj.screen().availableGeometry()
                width = min(max(obj.width(), view.sizeHintForColumn(0) + 36), screen.width())
                obj.resize(width, obj.height())
                if obj.x() + width > screen.right():
                    obj.move(screen.right() - width + 1, obj.y())
        return False


def _round(popup) -> None:
    popup.setWindowFlags(popup.windowFlags() | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
    popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)


_popups: _Popups | None = None


def apply_theme(name: str) -> None:
    global _current
    _current = name if name in PALETTES else "dark"
    app = QApplication.instance()
    app.setPalette(_qpalette())
    global _popups
    if _popups is None:
        _popups = _Popups(app)
        app.installEventFilter(_popups)
    app.setStyleSheet(_QSS.substitute(PALETTES[_current], arrow=_arrow(False), arrow_up=_arrow(True)))


def app_font() -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI", "Noto Sans", "Ubuntu", "Cantarell", "Sans Serif"])
    f.setPointSizeF(9.75)
    return f


def make_icon() -> QIcon:
    """App-Symbol: ein Mikrocontroller mit Beinchen."""
    pm = QPixmap(128, 128)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.fillRect(QRectF(0, 0, 128, 128), QColor(ICON_ACCENT))
    p.setPen(QPen(QColor("white"), 8))
    for x in (48, 80):
        p.drawLine(x, 16, x, 34)
        p.drawLine(x, 94, x, 112)
        p.drawLine(16, x, 34, x)
        p.drawLine(94, x, 112, x)
    p.drawRect(QRectF(34, 34, 60, 60))
    p.fillRect(QRectF(52, 52, 24, 24), QColor("white"))
    p.end()
    return QIcon(pm)
