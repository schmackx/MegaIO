"""Hilfen für kleine Bildschirme (z. B. 7 Zoll): Fenster passend machen, Inhalte rollbar."""
from PySide6.QtCore import QEvent, QRect, QSize, Qt, QTimer
from PySide6.QtWidgets import QDialog, QFrame, QScrollArea, QScroller, QWidget


def screen_area(widget: QWidget) -> QRect:
    """Nutzbarer Bereich des Bildschirms, auf dem das Fenster (bzw. sein Eltern-Fenster) liegt."""
    parent = widget.parentWidget()
    return (parent.window() if parent else widget).screen().availableGeometry()


def is_small(area: QRect) -> bool:
    return area.width() <= 1100 or area.height() <= 660


class FitScroll(QScrollArea):
    """Rollbereich, der so groß sein möchte wie sein Inhalt und erst bei Platzmangel rollt."""

    def __init__(self, content: QWidget):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setWidget(content)
        content.installEventFilter(self)
        # auf Touchbildschirmen mit dem Finger schieben (die Maus bleibt, wie sie ist)
        QScroller.grabGesture(self.viewport(), QScroller.ScrollerGestureType.TouchGesture)

    def sizeHint(self) -> QSize:
        return self.widget().sizeHint() + QSize(2, 2)

    def minimumSizeHint(self) -> QSize:
        return QSize(200, 60)

    def eventFilter(self, obj, ev):
        if obj is self.widget() and ev.type() == QEvent.Type.LayoutRequest:
            self.updateGeometry()
            QTimer.singleShot(0, self, self._grow)  # z. B. wurden Zeilen eingeblendet
        return super().eventFilter(obj, ev)

    def _grow(self):
        window = self.window()
        if not (isinstance(window, QDialog) and self.isVisible()):
            return
        inner, view = self.widget(), self.viewport()
        need = inner.heightForWidth(view.width()) if inner.hasHeightForWidth() else inner.sizeHint().height()
        if need <= view.height():
            return
        area = screen_area(window)
        height = min(window.height() + need - view.height(), area.height() - 40)
        if height > window.height():
            window.resize(window.width(), height)
            if window.frameGeometry().bottom() > area.bottom():
                window.move(window.x(), max(area.top(), area.bottom() - window.frameGeometry().height()))


def fit_dialog(dialog: QDialog, width: int) -> None:
    """Gewünschte Breite, aber nie größer als der Bildschirm. Am Ende des Aufbaus aufrufen."""
    area = screen_area(dialog)
    max_w, max_h = area.width() - 12, area.height() - 40  # Platz für Rahmen und Titelzeile
    dialog.setMinimumWidth(min(width, max_w))
    dialog.setMaximumSize(max_w, max_h)
    hint = dialog.sizeHint()
    dialog.resize(min(max(width, hint.width()), max_w), min(hint.height(), max_h))
    dialog.setSizeGripEnabled(True)
    dialog.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
