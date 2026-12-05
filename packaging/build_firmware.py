"""Übersetzt firmware/MegaIO/MegaIO.ino für alle Boards zu firmware/hex/<board>.hex
und kopiert avrdude nach build/avrdude (beides wird in den Installer gepackt).

Braucht auf dem Build-PC den Arduino-AVR-Core (kommt mit der Arduino IDE oder arduino-cli).
Anwender brauchen davon nichts.
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKETCH = os.path.join(ROOT, "firmware", "MegaIO", "MegaIO.ino")
OUT = os.path.join(ROOT, "firmware", "hex")

# Board-Schlüssel (app/boards.py) -> (mcu, Makro, Variante, maximale Programmgröße)
TARGETS = {
    "mega": ("atmega2560", "AVR_MEGA2560", "mega", 253952),
    "uno": ("atmega328p", "AVR_UNO", "standard", 32256),
    "nano": ("atmega328p", "AVR_NANO", "eightanaloginputs", 30720),  # passt auch in den alten Bootloader
}


def newest(pattern: str) -> str:
    hits = sorted(glob.glob(pattern))
    if not hits:
        sys.exit(f"Nicht gefunden: {pattern}\nBitte die Arduino IDE mit dem Paket 'Arduino AVR Boards' installieren.")
    return hits[-1]


def arduino_root() -> str:
    if os.name == "nt":
        return os.path.join(os.environ["LOCALAPPDATA"], "Arduino15", "packages", "arduino")
    return os.path.expanduser("~/.arduino15/packages/arduino")


def run(*cmd: str) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"Fehler bei: {' '.join(cmd)}\n{r.stdout}{r.stderr}")
    if r.stderr.strip():
        print(r.stderr.strip())
    return r.stdout


def build(board: str, core: str, gcc: str) -> None:
    mcu, macro, variant, max_size = TARGETS[board]
    tool = lambda name: os.path.join(gcc, "bin", name)
    common = ["-c", "-g", "-Os", "-w", "-ffunction-sections", "-fdata-sections", "-flto", f"-mmcu={mcu}",
              "-DF_CPU=16000000L", "-DARDUINO=10819", f"-DARDUINO_{macro}", "-DARDUINO_ARCH_AVR",
              "-I", os.path.join(core, "cores", "arduino"), "-I", os.path.join(core, "variants", variant)]
    cxx = ["-std=gnu++11", "-fpermissive", "-fno-exceptions", "-fno-threadsafe-statics"]
    with tempfile.TemporaryDirectory() as tmp:
        wire = os.path.join(core, "libraries", "Wire", "src")
        common += ["-I", wire, "-I", os.path.join(wire, "utility")]
        sources = [os.path.join(wire, "Wire.cpp"), os.path.join(wire, "utility", "twi.c")]
        for ext in ("*.c", "*.cpp", "*.S"):
            sources += glob.glob(os.path.join(core, "cores", "arduino", ext))
        objects = []
        for i, src in enumerate(sources):
            obj = os.path.join(tmp, f"core{i}.o")
            if src.endswith(".cpp"):
                run(tool("avr-g++"), *common, *cxx, src, "-o", obj)
            elif src.endswith(".S"):
                run(tool("avr-gcc"), *common, "-x", "assembler-with-cpp", src, "-o", obj)
            else:
                run(tool("avr-gcc"), *common, "-std=gnu11", "-fno-fat-lto-objects", src, "-o", obj)
            objects.append(obj)
        wire_objects, objects = objects[:2], objects[2:]
        archive = os.path.join(tmp, "core.a")
        run(tool("avr-gcc-ar"), "rcs", archive, *objects)

        sketch = os.path.join(tmp, "sketch.cpp")
        with open(SKETCH, encoding="utf-8") as f:
            code = f.read()
        with open(sketch, "w", encoding="utf-8") as f:
            f.write("#include <Arduino.h>\n" + code)
        obj = os.path.join(tmp, "sketch.o")
        # Warnungen für den eigenen Code anzeigen
        run(tool("avr-g++"), *[a for a in common if a != "-w"], "-Wall", *cxx, sketch, "-o", obj)

        elf = os.path.join(tmp, "firmware.elf")
        run(tool("avr-gcc"), "-Os", "-flto", "-fuse-linker-plugin", "-Wl,--gc-sections", f"-mmcu={mcu}",
            "-o", elf, obj, *wire_objects, archive, "-lm")
        sizes = run(tool("avr-size"), "-A", elf)
        section = {p[0]: int(p[1]) for p in (l.split() for l in sizes.splitlines()) if len(p) >= 2 and p[1].isdigit()}
        flash = section.get(".text", 0) + section.get(".data", 0)
        ram = section.get(".data", 0) + section.get(".bss", 0)
        if flash > max_size:
            sys.exit(f"{board}: Firmware zu groß ({flash} von {max_size} Byte)")
        max_ram = 6000 if mcu == "atmega2560" else 1600  # Rest bleibt für den Stack
        if ram > max_ram:
            sys.exit(f"{board}: zu wenig RAM frei ({ram} Byte belegt, höchstens {max_ram})")
        target = os.path.join(OUT, f"{board}.hex")
        run(tool("avr-objcopy"), "-O", "ihex", "-R", ".eeprom", elf, target)
        print(f"{board}: {flash} Byte Flash, {ram} Byte RAM -> {os.path.relpath(target, ROOT)}")


def copy_avrdude(root: str) -> None:
    src = newest(os.path.join(root, "tools", "avrdude", "*"))
    dst = os.path.join(ROOT, "build", "avrdude")
    os.makedirs(dst, exist_ok=True)
    for f in glob.glob(os.path.join(src, "bin", "*")):
        shutil.copy2(f, dst)
    shutil.copy2(os.path.join(src, "etc", "avrdude.conf"), dst)
    shutil.copy2(os.path.join(ROOT, "packaging", "avrdude_HINWEIS.txt"), dst)
    print(f"avrdude {os.path.basename(src)} -> {os.path.relpath(dst, ROOT)}")


def main():
    root = arduino_root()
    core = newest(os.path.join(root, "hardware", "avr", "*"))
    gcc = newest(os.path.join(root, "tools", "avr-gcc", "*"))
    os.makedirs(OUT, exist_ok=True)
    for board in TARGETS:
        build(board, core, gcc)
    copy_avrdude(root)


if __name__ == "__main__":
    main()
