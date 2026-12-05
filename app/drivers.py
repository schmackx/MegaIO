"""Treiberpakete für zusätzliche I²C-Module.

Ein Paket ist eine ZIP-Datei mit
    treiber.json   Beschreibung (siehe examples/treiber)
    treiber.cpp    Anbindung an MegaIO (siehe firmware/MegaIO/megaio_treiber.h)
    …              optional die Quelltexte einer Arduino-Bibliothek
Der Code wird in die Firmware übersetzt. Aus dem Paket stammen nur Quelltexte, keine Compiler-Optionen.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field

from .config import config_dir

MANIFEST = "treiber.json"
GLUE = "treiber.cpp"
MAX_PACKAGES = 4
MAX_VALUES = 4
_MAX_FILES = 200
_MAX_BYTES = 4 * 1024 * 1024
_ALLOWED = (".c", ".cpp", ".h", ".hpp", ".json", ".txt", ".md", ".properties", "")
_SKIPPED_DIRS = ("examples", "extras", "test", "tests", "docs")  # gehören nicht in die Firmware
PACKAGE_ID = re.compile(r"[a-z][a-z0-9_]{0,15}")
_WINDOWS_NAMES = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)


class PackageError(Exception):
    pass


@dataclass
class Value:
    name: str
    unit: str = ""
    factor: float = 1.0
    decimals: int = 0


@dataclass
class Package:
    id: str
    name: str
    version: str
    info: str
    address: int
    values: list[Value] = field(default_factory=list)
    path: str = ""

    def _walk(self):
        for folder, dirs, files in os.walk(self.path):
            dirs[:] = sorted(d for d in dirs if d.lower() not in _SKIPPED_DIRS)
            yield folder, sorted(files)

    def sources(self) -> list[str]:
        return [os.path.join(d, f) for d, files in self._walk() for f in files if f.lower().endswith((".c", ".cpp"))]

    def include_dirs(self) -> list[str]:
        return [d for d, files in self._walk() if d == self.path or any(f.lower().endswith((".h", ".hpp"))
                                                                          for f in files)]


def packages_dir() -> str:
    return os.path.join(config_dir(), "treiber")


def load(path: str) -> Package:
    """Paketordner einlesen und prüfen."""
    try:
        with open(os.path.join(path, MANIFEST), encoding="utf-8-sig") as f:
            d = json.load(f)
        values = [Value(str(v["name"])[:24], str(v.get("einheit", ""))[:8], float(v.get("faktor", 1)),
                        min(4, max(0, int(v.get("stellen", 0))))) for v in d["werte"]]
        address = d.get("adresse", 0)
        address = int(address, 0) if isinstance(address, str) else int(address)
        package = Package(str(d["id"]), str(d.get("name") or d["id"])[:40], str(d.get("version", "1"))[:12],
                          str(d.get("info", ""))[:600], address, values, path)
    except FileNotFoundError:
        raise PackageError(f"Im Paket fehlt die Datei „{MANIFEST}“. Eine normale Arduino-Bibliothek allein "
                           "reicht nicht, es braucht auch die Beschreibung und die Anbindung.") from None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise PackageError(f"„{MANIFEST}“ ist fehlerhaft: {e!r}") from None
    if not PACKAGE_ID.fullmatch(package.id):
        raise PackageError("Die „id“ darf nur aus a–z, 0–9 und _ bestehen (höchstens 16 Zeichen).")
    if not 1 <= len(package.values) <= MAX_VALUES:
        raise PackageError(f"Ein Treiber braucht 1 bis {MAX_VALUES} Werte.")
    if not 8 <= package.address <= 119:
        raise PackageError("Die „adresse“ muss zwischen 8 und 119 (0x08–0x77) liegen.")
    if not os.path.isfile(os.path.join(path, GLUE)):
        raise PackageError(f"Im Paket fehlt die Anbindung „{GLUE}“.")
    return package


def installed(root: str | None = None) -> list[Package]:
    root = root or packages_dir()
    result = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return result
    for name in names:
        if PACKAGE_ID.fullmatch(name):
            try:
                package = load(os.path.join(root, name))
            except PackageError:
                continue
            if package.id == name:
                result.append(package)
    return result[:MAX_PACKAGES]


def _safe_parts(name: str) -> list[str]:
    """Pfad aus der ZIP-Datei prüfen: nichts darf außerhalb des Paketordners landen."""
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".")]
    for p in parts:
        if p == ".." or ":" in p or p.endswith((" ", ".")) or _WINDOWS_NAMES.fullmatch(p) \
                or any(ord(ch) < 32 or ch in '<>"|?*' for ch in p):
            raise PackageError(f"Unzulässiger Dateiname im Paket: {name!r}")
    if name.startswith(("/", "\\")):
        raise PackageError(f"Unzulässiger Dateiname im Paket: {name!r}")
    return parts


def import_zip(archive: str, root: str | None = None) -> Package:
    """Paket aus einer ZIP-Datei übernehmen; ein vorhandenes mit gleicher id wird ersetzt."""
    root = root or packages_dir()
    try:
        with zipfile.ZipFile(archive) as z:
            entries = [(i, _safe_parts(i.filename)) for i in z.infolist() if not i.is_dir()]
            if len(entries) > _MAX_FILES or sum(i.file_size for i, _ in entries) > _MAX_BYTES:
                raise PackageError("Das Paket ist zu groß.")
            manifests = [p for _, p in entries if p and p[-1] == MANIFEST]
            if not manifests:
                raise PackageError(f"Das ist kein MegaIO-Treiberpaket: Die Datei „{MANIFEST}“ fehlt. Eine normale "
                                   "Arduino-Bibliothek allein reicht nicht.")
            base = min(manifests, key=len)[:-1]  # die ZIP darf alles in einem Unterordner haben
            os.makedirs(root, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=root, prefix=".neu-") as tmp:
                written = 0
                for info, parts in entries:
                    if parts[:len(base)] != base or os.path.splitext(parts[-1])[1].lower() not in _ALLOWED:
                        continue
                    target = os.path.join(tmp, *parts[len(base):])
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with z.open(info) as src, open(target, "wb") as dst:
                        data = src.read(_MAX_BYTES + 1)
                        written += len(data)
                        if written > _MAX_BYTES:  # die Größenangabe der ZIP kann lügen
                            raise PackageError("Das Paket ist zu groß.")
                        dst.write(data)
                package = load(tmp)
                others = [p for p in installed(root) if p.id != package.id]
                if len(others) >= MAX_PACKAGES:
                    raise PackageError(f"Mehr als {MAX_PACKAGES} Treiber gehen nicht. Entferne zuerst einen.")
                final = os.path.join(root, package.id)
                shutil.rmtree(final, ignore_errors=True)
                shutil.copytree(tmp, final)
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as e:
        raise PackageError(f"Die Datei lässt sich nicht lesen: {e}") from None
    return load(final)


def remove(package: Package) -> None:
    shutil.rmtree(package.path, ignore_errors=True)
