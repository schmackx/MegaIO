import ctypes
import sys

from PySide6.QtWidgets import QApplication

from app.config import AppConfig
from app.theme import app_font, apply_theme
from app.window import MainWindow


def announce_running():
    """Windows: benannter Mutex, damit der Installer eine laufende App erkennt (AppMutex in MegaIO.iss)."""
    if sys.platform == "win32":
        ctypes.windll.kernel32.CreateMutexW(None, False, "MegaIOAppMutex")


def main():
    announce_running()
    app = QApplication(sys.argv)
    app.setOrganizationName("MegaIO")
    app.setApplicationName("MegaIO")
    app.setStyle("Fusion")
    app.setFont(app_font())
    cfg = AppConfig.load()
    apply_theme(cfg.theme)
    w = MainWindow(cfg)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
