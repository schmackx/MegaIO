"""Übersetzt firmware/MegaIO/MegaIO.ino für alle Boards zu firmware/hex/<board>.hex, kopiert avrdude
nach build/avrdude und den gekürzten Compiler nach build/toolchain (alles wird in den Installer gepackt).

Braucht auf dem Build-PC den Arduino-AVR-Core (kommt mit der Arduino IDE oder arduino-cli).
Anwender brauchen davon nichts.
"""
import glob
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from app import fwbuild  # noqa: E402

SKETCH = os.path.join(ROOT, "firmware", "MegaIO", "MegaIO.ino")
OUT = os.path.join(ROOT, "firmware", "hex")


def newest(pattern: str) -> str:
    hits = sorted(glob.glob(pattern))
    if not hits:
        sys.exit(f"Nicht gefunden: {pattern}")
    return hits[-1]


def copy_avrdude() -> None:
    src = newest(os.path.join(fwbuild.arduino_root(), "tools", "avrdude", "*"))
    dst = os.path.join(ROOT, "build", "avrdude")
    os.makedirs(dst, exist_ok=True)
    for f in glob.glob(os.path.join(src, "bin", "*")):
        shutil.copy2(f, dst)
    shutil.copy2(os.path.join(src, "etc", "avrdude.conf"), dst)
    shutil.copy2(os.path.join(ROOT, "packaging", "avrdude_HINWEIS.txt"), dst)
    print(f"avrdude {os.path.basename(src)} -> {os.path.relpath(dst, ROOT)}")


# Nur was zum Übersetzen für den Mega 2560 (avr6) gebraucht wird; Treiberpakete gibt es nur dort
GCC_FILES = (
    "bin/avr-g++*", "bin/avr-gcc*", "bin/avr-ar*", "bin/avr-objcopy*", "bin/avr-size*", "bin/*.dll",
    "avr/bin", "avr/include", "avr/lib/avr6", "avr/lib/ldscripts/avr6.*",
    "lib/gcc/avr/*/include", "lib/gcc/avr/*/include-fixed", "lib/gcc/avr/*/avr6",
    "lib/gcc/avr/*/device-specs", "libexec/gcc/avr",
)
CORE_FILES = ("cores/arduino", "variants/mega", "libraries/Wire/src", "libraries/SPI/src", "platform.txt")


def copy_selected(source: str, patterns, target: str) -> None:
    for pattern in patterns:
        hits = glob.glob(os.path.join(glob.escape(source), *pattern.split("/")))
        if not hits:
            sys.exit(f"Im Compiler fehlt: {pattern}")
        for hit in hits:
            dst = os.path.join(target, os.path.relpath(hit, source))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if os.path.isdir(hit):
                shutil.copytree(hit, dst, dirs_exist_ok=True)
            else:
                shutil.copy2(hit, dst)


def copy_toolchain(tools: fwbuild.Toolchain) -> fwbuild.Toolchain:
    base = os.path.join(ROOT, "build", "toolchain")
    shutil.rmtree(base, ignore_errors=True)
    copy_selected(tools.gcc, GCC_FILES, os.path.join(base, "gcc"))
    copy_selected(tools.core, CORE_FILES, os.path.join(base, "core"))
    shutil.copy2(os.path.join(ROOT, "packaging", "toolchain_HINWEIS.txt"), base)
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, files in os.walk(base) for f in files)
    print(f"Compiler ({size / 1e6:.0f} MB) -> {os.path.relpath(base, ROOT)}")
    return fwbuild.Toolchain(os.path.join(base, "gcc"), os.path.join(base, "core"))


def main():
    tools = fwbuild.installed_toolchain()
    if tools is None:
        sys.exit("Arduino-Core nicht gefunden. Bitte die Arduino IDE mit dem Paket 'Arduino AVR Boards' "
                 "installieren.")
    os.makedirs(OUT, exist_ok=True)
    try:
        for board in fwbuild.TARGETS:
            target = os.path.join(OUT, f"{board}.hex")
            flash, ram = fwbuild.build(board, tools, SKETCH, target, log=lambda _: None)
            print(f"{board}: {flash} Byte Flash, {ram} Byte RAM -> {os.path.relpath(target, ROOT)}")
        copy_avrdude()
        small = copy_toolchain(tools)
        # Probe: Mit dem gekürzten Compiler und dem Beispieltreiber muss sich die Firmware bauen lassen
        from app import drivers
        example = drivers.load(os.path.join(ROOT, "examples", "treiber", "ds3231_temperatur"))
        probe = os.path.join(ROOT, "build", "probe.hex")
        flash, ram = fwbuild.build("mega", small, SKETCH, probe, [example], log=lambda _: None)
        print(f"Probe mit Beispieltreiber: {flash} Byte Flash, {ram} Byte RAM")
    except fwbuild.BuildError as e:
        sys.exit(f"{e}\n{e.output}")


if __name__ == "__main__":
    main()
