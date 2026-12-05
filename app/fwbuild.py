"""Firmware übersetzen – beim Bauen des Installers und in der App (mit Treiberpaketen).

Ohne Qt, damit packaging/build_firmware.py dieses Modul mitbenutzen kann.
"""
from __future__ import annotations

import glob
import os
import subprocess
import tempfile
from dataclasses import dataclass

from .resources import resource

EXE = ".exe" if os.name == "nt" else ""

# Board-Schlüssel (app/boards.py) -> (mcu, Makro, Variante, maximale Programmgröße)
TARGETS = {
    "mega": ("atmega2560", "AVR_MEGA2560", "mega", 253952),
    "uno": ("atmega328p", "AVR_UNO", "standard", 32256),
    "nano": ("atmega328p", "AVR_NANO", "eightanaloginputs", 30720),  # passt auch in den alten Bootloader
}
DRIVER_BOARDS = ("mega",)  # Uno und Nano haben dafür kein RAM frei


class BuildError(Exception):
    def __init__(self, message: str, output: str = ""):
        super().__init__(message)
        self.output = output


@dataclass
class Toolchain:
    gcc: str   # Ordner mit bin/avr-gcc
    core: str  # Arduino-AVR-Core mit cores/, variants/, libraries/


def arduino_root() -> str:
    if os.name == "nt":
        return os.path.join(os.environ.get("LOCALAPPDATA", ""), "Arduino15", "packages", "arduino")
    return os.path.expanduser("~/.arduino15/packages/arduino")


def _newest(pattern: str) -> str:
    hits = sorted(glob.glob(pattern))
    return hits[-1] if hits else ""


def installed_toolchain() -> Toolchain | None:
    """Aus einer vorhandenen Arduino-Installation."""
    root = glob.escape(arduino_root())
    found = Toolchain(_newest(os.path.join(root, "tools", "avr-gcc", "*")),
                      _newest(os.path.join(root, "hardware", "avr", "*")))
    return found if found.gcc and found.core else None


def find_toolchain() -> Toolchain | None:
    """Mitgeliefert, sonst aus der Arduino IDE."""
    bundled = Toolchain(resource("toolchain", "gcc"), resource("toolchain", "core"))
    if os.path.isfile(os.path.join(bundled.gcc, "bin", "avr-gcc" + EXE)) and os.path.isdir(bundled.core):
        return bundled
    return installed_toolchain()


def sketch_path() -> str:
    return resource("firmware", "MegaIO", "MegaIO.ino")


def _run(args: list[str], cwd: str, what: str) -> tuple[str, str]:
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0  # sonst blitzen Konsolenfenster auf
    try:
        r = subprocess.run(args, cwd=cwd, capture_output=True, encoding="utf-8", errors="replace",
                           timeout=180, creationflags=flags)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise BuildError(f"Der Compiler lässt sich nicht ausführen: {e}") from None
    if r.returncode:
        raise BuildError(f"Übersetzen fehlgeschlagen: {what}", r.stdout + r.stderr)
    return r.stdout, r.stderr


def build(board: str, tools: Toolchain, sketch: str, target: str, packages=(), log=print) -> tuple[int, int]:
    """Firmware übersetzen und als .hex speichern. Gibt (Flash, RAM) in Byte zurück.

    packages: Treiberpakete (drivers.Package). Ohne Pakete entsteht die normale Firmware.
    """
    mcu, macro, variant, max_size = TARGETS[board]
    sketch, target = os.path.abspath(sketch), os.path.abspath(target)  # der Compiler läuft in einem anderen Ordner
    if packages and board not in DRIVER_BOARDS:
        raise BuildError("Treiberpakete gehen nur mit dem Mega 2560.")
    core = tools.core
    tool = lambda name: os.path.join(tools.gcc, "bin", name + EXE)
    common = ["-c", "-g", "-Os", "-w", "-ffunction-sections", "-fdata-sections", "-flto", f"-mmcu={mcu}",
              "-DF_CPU=16000000L", "-DARDUINO=10819", f"-DARDUINO_{macro}", "-DARDUINO_ARCH_AVR",
              "-I", os.path.join(core, "cores", "arduino"), "-I", os.path.join(core, "variants", variant)]
    cxx = ["-std=gnu++11", "-fpermissive", "-fno-exceptions", "-fno-threadsafe-statics"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        wire = os.path.join(core, "libraries", "Wire", "src")
        common += ["-I", wire, "-I", os.path.join(wire, "utility")]
        counter = [0]

        def compile_file(src: str, extra=(), what: str = "") -> str:
            counter[0] += 1
            obj = os.path.join(tmp, f"o{counter[0]}.o")
            what = what or os.path.basename(src)
            if src.endswith(".cpp"):
                _run([tool("avr-g++"), *common, *cxx, *extra, src, "-o", obj], tmp, what)
            elif src.endswith(".S"):
                _run([tool("avr-gcc"), *common, *extra, "-x", "assembler-with-cpp", src, "-o", obj], tmp, what)
            else:
                _run([tool("avr-gcc"), *common, "-std=gnu11", "-fno-fat-lto-objects", *extra, src, "-o", obj],
                     tmp, what)
            return obj

        log("Übersetze den Arduino-Kern …")
        linked = [compile_file(os.path.join(wire, "Wire.cpp")),
                  compile_file(os.path.join(wire, "utility", "twi.c"))]
        core_objects = []
        for ext in ("*.c", "*.cpp", "*.S"):
            pattern = os.path.join(glob.escape(os.path.join(core, "cores", "arduino")), ext)
            core_objects += [compile_file(src) for src in sorted(glob.glob(pattern))]
        archive = os.path.join(tmp, "core.a")
        _run([tool("avr-gcc-ar"), "rcs", archive, *core_objects], tmp, "Arduino-Kern")

        sketch_extra = []
        if packages:
            sketch_dir = os.path.dirname(sketch)
            spi = os.path.join(core, "libraries", "SPI", "src")
            shared = ["-I", sketch_dir, "-I", spi]
            linked.append(compile_file(os.path.join(spi, "SPI.cpp"), shared))
            table = []
            for p in packages:
                log(f"Übersetze Treiber „{p.name}“ …")
                includes = list(shared)
                for d in p.include_dirs():
                    includes += ["-I", d]
                for src in p.sources():
                    linked.append(compile_file(src, [*includes, f"-DTREIBER_NAME=drv_{p.id}"],
                                               f"Treiber „{p.name}“, {os.path.relpath(src, p.path)}"))
                table.append(f'  {{ "{p.id}", &drv_{p.id} }},')
            registry = os.path.join(tmp, "treiber_liste.cpp")
            with open(registry, "w", encoding="utf-8") as f:
                f.write('#include "megaio_treiber.h"\n')
                f.write("".join(f"extern const MegaIoTreiber drv_{p.id};\n" for p in packages))
                f.write("extern const DrvEntry DRV_TABLE[] = {\n" + "\n".join(table) + "\n};\n")
                f.write(f"extern const uint8_t DRV_COUNT = {len(packages)};\n")
            linked.append(compile_file(registry, shared))
            sketch_extra = ["-DMEGAIO_DRIVERS", *shared]

        log("Übersetze MegaIO …")
        source = os.path.join(tmp, "sketch.cpp")
        with open(sketch, encoding="utf-8") as f:
            code = f.read()
        with open(source, "w", encoding="utf-8") as f:
            f.write("#include <Arduino.h>\n" + code)
        obj = os.path.join(tmp, "sketch.o")
        # Warnungen für den eigenen Code anzeigen
        _, warnings = _run([tool("avr-g++"), *[a for a in common if a != "-w"], "-Wall", *cxx, *sketch_extra,
                            source, "-o", obj], tmp, "MegaIO.ino")
        if warnings.strip():
            log(warnings.strip())

        log("Binde alles zusammen …")
        elf = os.path.join(tmp, "firmware.elf")
        _run([tool("avr-gcc"), "-Os", "-flto", "-fuse-linker-plugin", "-Wl,--gc-sections", f"-mmcu={mcu}",
              "-o", elf, obj, *linked, archive, "-lm"], tmp, "Zusammenbinden")
        sizes, _ = _run([tool("avr-size"), "-A", elf], tmp, "Größe bestimmen")
        section = {p[0]: int(p[1]) for p in (l.split() for l in sizes.splitlines()) if len(p) >= 2 and p[1].isdigit()}
        flash = section.get(".text", 0) + section.get(".data", 0)
        ram = section.get(".data", 0) + section.get(".bss", 0)
        if flash > max_size:
            raise BuildError(f"Die Firmware ist zu groß ({flash} von {max_size} Byte).")
        max_ram = 6000 if mcu == "atmega2560" else 1600  # Rest bleibt für den Stack
        if ram > max_ram:
            raise BuildError(f"Zu wenig Arbeitsspeicher frei ({ram} Byte belegt, höchstens {max_ram}).")
        _run([tool("avr-objcopy"), "-O", "ihex", "-R", ".eeprom", elf, target], tmp, "HEX-Datei schreiben")
    return flash, ram
