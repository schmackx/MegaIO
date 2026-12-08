"""Simulierter Arduino Mega (nur Linux/macOS) zum Testen der App ohne Hardware.

    python tools/sim_mega.py
Gibt einen Port wie /dev/pts/5 aus. In der App: Port-Feld ist leer -> den Pfad in
config.json bei "port" eintragen, oder die App mit  MEGAIO_PORT=/dev/pts/5  starten.
Eingang D30 wechselt alle 3 s, Analog A0 läuft als Sinus.
"""
import math
import os
import pty
import select
import time
import tty

master, slave = pty.openpty()
tty.setraw(slave)
print("Simulierter Mega auf:", os.ttyname(slave), flush=True)

mode, val, fs, pulse = {}, {}, {}, {}
soft = [0]  # Software-Eingänge als Bitmaske
program, stored = {}, [0, 0]  # Logikbausteine; Anzahl und Prüfsumme (wird nicht ausgeführt)
timeout_ms, last_rx, fs_active = 0, time.time(), False
# MEGAIO_SIM_BOARD=HELTEC3 spielt ein Heltec V3 vor (GPIO-Pins, eingebautes OLED 127, Funk)
BOARD = os.environ.get("MEGAIO_SIM_BOARD", "MEGA").upper()
lora = {"on": False, "listen": False, "cfg": "0 0 0 0 0"}


def out(s):
    os.write(master, (s + "\n").encode())


def handle(line):
    global timeout_ms
    a = line.split()
    cmd, p = a[0], int(a[1]) if len(a) > 1 and a[1].lstrip("-").isdigit() else -1
    if cmd == "PING":
        out("PONG")
    elif cmd == "HELLO":
        out(f"READY MEGAIO 8 {BOARD}")
    elif cmd == "RESET":
        mode.clear(); val.clear(); fs.clear(); pulse.clear()
    elif cmd == "TIMEOUT":
        timeout_ms = int(a[1])
    elif cmd == "SAFE":
        failsafe()
    elif cmd == "GET":
        for q, m in mode.items():
            out(f"{'S' if m == 'OUT' else 'IN' if m.startswith('IN') else 'A'} {q} {val.get(q, 0)}")
        out(f"VM {soft[0]}")
        out("END")
    elif cmd == "VI":
        soft[0] = soft[0] | 1 << p if int(a[2]) else soft[0] & ~(1 << p)
        out(f"VM {soft[0]}")
    elif cmd == "MODE":
        if a[2] == "NONE":
            mode.pop(p, None)
        else:
            mode[p] = a[2]
            val[p] = int(a[3]) if len(a) > 3 else 0
            out(f"{'S' if a[2] == 'OUT' else 'IN' if a[2].startswith('IN') else 'A'} {p} {val[p]}")
    elif cmd == "I2C":
        for adr in (36, 39, 60):
            out(f"I2C {adr}")
        if BOARD.startswith("HELTEC"):
            out("I2C 127")
        out("I2C END")
    elif cmd == "LORA" and BOARD == "HELTEC3":  # nur ein Stellvertreter: nichts wird wirklich gefunkt
        sub_cmd = a[1] if len(a) > 1 else ""
        if sub_cmd in ("CFG", "SAVE") and len(a) == 7:
            lora.update(on=True, cfg=" ".join(a[2:]))
            out("LORA OK")
        elif sub_cmd == "LISTEN":
            lora["listen"] = a[2] == "1" and lora["on"]
            out(f"LORA INFO {int(lora['on'])} {int(lora['listen'])} " + " ".join(lora["cfg"].split()))
        elif sub_cmd == "OFF":
            lora.update(on=False, listen=False)
            out(f"LORA INFO 0 0 " + " ".join(lora["cfg"].split()))
        elif sub_cmd == "TX" and lora["on"]:
            out("LORA TXOK 41")
            if lora["listen"]:
                out("LORA RX -60 95 " + line.split(None, 2)[2])  # das Echo kommt als "empfangen" zurück
        elif sub_cmd == "INFO":
            out(f"LORA INFO {int(lora['on'])} {int(lora['listen'])} " + " ".join(lora["cfg"].split()))
        else:
            out("LORA ERR nicht eingerichtet")
    elif cmd in ("DSP", "TXT", "SCR", "SCS"):
        pass
    elif cmd == "DRV":  # DRV USE <nr> <id> <adr>: der Simulator kennt nur den Beispieltreiber
        if a[3] == "ds3231temp":
            out(f"DRVOK {a[2]}")
            out(f"DV {a[2]} 0 93")
        else:
            out(f"DRVERR {a[2]}")
    elif cmd == "NFC":
        if a[1] != "OFF":
            out(f"I2COK {a[1]} 0")
            out("CARD DEADBEEF")
    elif cmd == "LG":
        if a[1] == "INFO":
            out(f"LG INFO {int(stored[0] > 0)} {stored[0]} {stored[1]} 64")
        elif a[1] == "CLR":
            program.clear(); stored[:] = [0, 0]; out("LG OK C")
        elif a[1] == "B":
            program[int(a[2])] = a[3]; out(f"LG OK {a[2]}")
        elif a[1] == "END":
            stored[:] = [int(a[2]), int(a[3])]; out("LG OK E")
    elif cmd == "CLK":
        out(time.strftime("CLOCK %Y-%m-%d %H:%M:%S 1"))
    elif cmd == "FS":
        fs[p] = int(a[2])
    elif cmd == "SET":
        val[p] = int(a[2]); pulse.pop(p, None); out(f"S {p} {val[p]}")
    elif cmd == "PWM":
        val[p] = int(a[2]); out(f"P {p} {val[p]}")
    elif cmd == "PULSE":
        val[p] = int(a[3]); out(f"S {p} {val[p]}")
        pulse[p] = (time.time() + int(a[2]) / 1000, 1 - val[p])
    else:
        out("ERR unbekannt")


def failsafe():
    for q, lvl in fs.items():
        if mode.get(q) == "OUT" and lvl >= 0:
            val[q] = lvl; out(f"S {q} {lvl}")
    out("FAILSAFE")


out(f"READY MEGAIO 8 {BOARD}")
buf, t_in, t_a = b"", time.time(), time.time()
while True:
    r, _, _ = select.select([master], [], [], 0.02)
    if r:
        buf += os.read(master, 1024)
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            if line.strip():
                last_rx, fs_active = time.time(), False
                handle(line.decode("latin-1").strip())
    now = time.time()
    for q, (end, rest) in list(pulse.items()):
        if now >= end:
            val[q] = rest; out(f"S {q} {rest}"); del pulse[q]
    if now - t_in > 3:
        t_in = now
        for q, m in mode.items():
            if m.startswith("IN"):
                val[q] = 1 - val.get(q, 0); out(f"IN {q} {val[q]}")
    if now - t_a > 0.2:
        t_a = now
        for q, m in mode.items():
            if m == "AIN":
                val[q] = int(511 + 511 * math.sin(now)); out(f"A {q} {val[q]}")
    if timeout_ms and not fs_active and (now - last_rx) * 1000 > timeout_ms:
        fs_active = True
        failsafe()
