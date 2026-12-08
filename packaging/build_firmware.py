"""Übersetzt firmware/MegaIO/MegaIO.ino für alle Boards zu firmware/hex/<board>.hex, kopiert avrdude
nach build/avrdude und den gekürzten Compiler nach build/toolchain (alles wird in den Installer gepackt).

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


# Heltec-Boards: Schlüssel -> arduino-cli-Board. Die V4 hat keinen USB-Seriell-Chip, ihr "Serial" muss USB-CDC sein.
ESP_TARGETS = {
    "heltec3": ("esp32:esp32:heltec_wifi_lora_32_V3", "8MB", "80m"),
    "heltec4": ("esp32:esp32:heltec_wifi_lora_32_V4:CDCOnBoot=cdc", "16MB", "80m"),
}
ESP_OUT = os.path.join(ROOT, "firmware", "esp")


def find_arduino_cli() -> str:
    """Umgebungsvariable ARDUINO_CLI, sonst PATH, sonst die der Arduino IDE 2 beiliegende."""
    exe = "arduino-cli.exe" if os.name == "nt" else "arduino-cli"
    hits = [os.environ.get("ARDUINO_CLI", ""), shutil.which("arduino-cli") or ""]
    for base in (os.environ.get("ProgramFiles", ""), os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        hits += glob.glob(os.path.join(glob.escape(base), "Arduino IDE", "resources", "app", "lib", "backend",
                                       "resources", exe))
    cli = next((h for h in hits if h and os.path.isfile(h)), "")
    if not cli:
        sys.exit("arduino-cli nicht gefunden (kommt mit der Arduino IDE 2). Pfad in ARDUINO_CLI angeben.")
    return cli


def esptool_exe() -> str:
    from app import flash
    exe = flash.find_esptool()
    if not exe:
        sys.exit("esptool nicht gefunden. Bitte in der Arduino IDE das Paket 'esp32' installieren.")
    return exe


def build_esp() -> None:
    """Die Firmware für die Heltec-Boards übersetzen und zu einem Abbild ab Adresse 0 zusammensetzen.

    Wie bei den AVR-Boards wird der Sketch als .cpp übersetzt, damit arduino-cli keine Prototypen einfügt.
    Braucht das Paket esp32 (Core 3.x) und die Bibliothek RadioLib.
    """
    cli, tool = find_arduino_cli(), esptool_exe()
    os.makedirs(ESP_OUT, exist_ok=True)
    with open(SKETCH, encoding="utf-8") as f:
        code = f.read()
    for key, (fqbn, size, freq) in ESP_TARGETS.items():
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            sketch = os.path.join(tmp, "megaio_esp")
            os.makedirs(sketch)
            with open(os.path.join(sketch, "megaio_esp.cpp"), "w", encoding="utf-8") as f:
                f.write("#include <Arduino.h>\n" + code)
            open(os.path.join(sketch, "megaio_esp.ino"), "w").close()
            out = os.path.join(tmp, "out")
            r = subprocess.run([cli, "compile", "--fqbn", fqbn, "--build-path", out, sketch],
                               capture_output=True, encoding="utf-8", errors="replace")
            if r.returncode:
                sys.exit(f"{key}: Übersetzen fehlgeschlagen\n{r.stdout}{r.stderr}")
            target = os.path.join(ESP_OUT, f"{key}.bin")
            parts = [("0x0", "megaio_esp.ino.bootloader.bin"), ("0x8000", "megaio_esp.ino.partitions.bin"),
                     ("0xe000", "boot_app0.bin"), ("0x10000", "megaio_esp.ino.bin")]
            args = [tool, "--chip", "esp32s3", "merge-bin", "-o", target, "--flash-mode", "dio", "--flash-freq", freq,
                    "--flash-size", size]
            for addr, name in parts:
                args += [addr, os.path.join(out, name)]
            r = subprocess.run(args, capture_output=True, encoding="utf-8", errors="replace")
            if r.returncode:
                sys.exit(f"{key}: Abbild zusammensetzen fehlgeschlagen\n{r.stdout}{r.stderr}")
            print(f"{key}: {os.path.getsize(target) // 1024} KB -> {os.path.relpath(target, ROOT)}")


def copy_esptool() -> None:
    src = os.path.dirname(esptool_exe())
    dst = os.path.join(ROOT, "build", "esptool")
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst)
    print(f"esptool -> {os.path.relpath(dst, ROOT)}")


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
        build_esp()
        copy_esptool()
    except fwbuild.BuildError as e:
        sys.exit(f"{e}\n{e.output}")


if __name__ == "__main__":
    main()
