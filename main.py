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


def build_test(args):
    """Ohne Fenster: Firmware mit allen Paketen aus einem Ordner bauen (Prüfung der fertigen EXE).

    Aufruf: MegaIO.exe --firmware-bauen <Paketordner> <Ziel.hex> <Protokoll.txt>
    """
    from app import drivers, fwbuild
    root, target, report = args
    with open(report, "w", encoding="utf-8") as out:
        try:
            tools = fwbuild.find_toolchain()
            print("Compiler:", tools, file=out)
            sizes = fwbuild.build("mega", tools, fwbuild.sketch_path(), target, drivers.installed(root),
                                  log=lambda s: print(s, file=out))
            print("OK", *sizes, file=out)
            return 0
        except Exception as e:
            print("FEHLER", e, getattr(e, "output", ""), file=out)
            return 1


def main():
    if len(sys.argv) == 5 and sys.argv[1] == "--firmware-bauen":
        sys.exit(build_test(sys.argv[2:]))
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
