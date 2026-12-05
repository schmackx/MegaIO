from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPixmap

ACCENT = "#5b8cff"

QSS = """
* { color: #e8eaf0; }
QMainWindow, QDialog { background: #0e1016; }
QWidget#TopBar { background: #141720; border-bottom: 1px solid #232838; }
QWidget#Board { background: transparent; }
QScrollArea, QScrollArea > QWidget > QWidget { background: #0e1016; border: none; }
QLabel#Logo { font-size: 17pt; font-weight: 700; color: #ffffff; }
QLabel#Muted { color: #8a93a8; }
QLabel#Pill { border-radius: 11px; padding: 3px 12px; font-weight: 600; background: #252a37; color: #9aa3b8; }
QLabel#Pill[state="connecting"] { background: #3a3220; color: #f5c451; }
QLabel#Pill[state="on"] { background: #143326; color: #4ade80; }
QLabel#Hint { background: #16203a; color: #a9c1ff; border: 1px solid #2a3d6b; border-radius: 10px; padding: 9px 14px; }
QLabel#DialogTitle { font-size: 14pt; font-weight: 700; color: #ffffff; }
QLabel#Help { color: #7d869b; font-size: 8.5pt; padding-left: 2px; }

QPushButton, QToolButton {
    background: #1c2030; border: 1px solid #2a3040; border-radius: 10px; padding: 7px 14px;
}
QPushButton:hover, QToolButton:hover { background: #242a3c; border-color: #3a4258; }
QPushButton:pressed, QToolButton:pressed { background: #171b27; }
QPushButton:checked { background: #22345f; border-color: #5b8cff; color: #ffffff; }
QPushButton:disabled { color: #5a6175; }
QPushButton#Primary { background: #5b8cff; border: 1px solid #5b8cff; color: #ffffff; font-weight: 600; }
QPushButton#Primary:hover { background: #7099ff; }
QPushButton#Danger { background: #2e171c; border: 1px solid #5e2530; color: #ff8a95; }
QPushButton#Danger:hover { background: #3d1c23; }
QToolButton::menu-indicator { image: none; width: 0px; }

QComboBox {
    background: #1c2030; border: 1px solid #2a3040; border-radius: 10px; padding: 6px 12px; min-height: 20px;
}
QComboBox:hover { border-color: #3a4258; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox QAbstractItemView {
    background: #1c2030; border: 1px solid #2a3040; selection-background-color: #22345f; outline: 0; padding: 4px;
}
QLineEdit, QSpinBox, QDoubleSpinBox, QKeySequenceEdit, QPlainTextEdit {
    background: #141822; border: 1px solid #2a3040; border-radius: 8px; padding: 6px 8px;
    selection-background-color: #22345f;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QKeySequenceEdit:focus { border-color: #5b8cff; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 18px; border: none; }
QCheckBox { spacing: 9px; }
QCheckBox::indicator { width: 18px; height: 18px; border-radius: 5px; border: 1px solid #3a4258; background: #141822; }
QCheckBox::indicator:checked { background: #5b8cff; border-color: #5b8cff; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #2a3040; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QStatusBar { background: #141720; color: #8a93a8; border-top: 1px solid #232838; }
QStatusBar::item { border: none; }
QMenu { background: #1c2030; border: 1px solid #2a3040; padding: 6px; }
QMenu::item { padding: 7px 22px; border-radius: 6px; }
QMenu::item:selected { background: #22345f; }
QMenu::separator { height: 1px; background: #2a3040; margin: 5px 8px; }
QPlainTextEdit#Log {
    font-family: "Cascadia Mono", Consolas, "DejaVu Sans Mono", monospace; font-size: 9pt;
    border-radius: 0; border: none; border-top: 1px solid #232838; background: #0b0d12; color: #9aa3b8;
}
QToolTip { background: #1c2030; color: #e8eaf0; border: 1px solid #2a3040; padding: 5px; }
QSlider::groove:horizontal { height: 8px; background: #2a3040; border-radius: 4px; }
QSlider::handle:horizontal { background: #ffffff; width: 22px; height: 22px; margin: -7px 0; border-radius: 11px; }
"""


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
