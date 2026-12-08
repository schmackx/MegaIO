# MegaIO – Arduino-Steuerpult

**Schalte, dimme und überwache deinen Arduino am PC – ohne eine Zeile Code.**
MegaIO ist eine Desktop-App für Windows und Linux. Die Kacheln und die Pinbelegung stellst du in der App ein, die Verbindung läuft über USB. Wie bei einer SPS kannst du eine Logik aus Bausteinen bauen, die danach auf dem Arduino läuft, auch ohne PC.

![Hauptfenster mit Kacheln](docs/bilder/haupt.png)

**[⬇ Neueste Version herunterladen](https://github.com/schmackx/DesktopArduinoSteuerung/releases/latest)** · **[📘 Anleitung](docs/Anleitung.md)** (auch als PDF beim Download)

## Was kann MegaIO?

- **Kacheln für alles:** Schalter, Taster, Impuls, Dimmer (PWM), digitale und analoge Eingänge, Software-Schalter
- **Mega 2560, Uno und Nano** – die Firmware spielst du direkt aus der App auf, ohne Arduino IDE
- **Heltec WiFi LoRa 32 V3** (ESP32-S3) – Ein-/Ausgänge, PWM, Analog, Logik, das eingebaute OLED (I²C-Adresse 0x7F) und LoRa-Funk (868,0–868,6 MHz, Knopf „Funk“). Die **V4** läuft ohne Funk und ist noch ungetestet
- **Logik und Timer** im Funktionsplan: AND/OR/XOR, SR/RS, Flanken, TON/TOF/TP, Zähler, Zeitschaltuhr – Namen wie in Siemens / TwinCAT, mit Online-Ansicht
- **I²C-Geräte:** LCD (2×16, 4×20), OLED, RFID-Leser PN532, Uhr DS3231, weitere Module über Treiberpakete
- **Sicherheit:** Failsafe je Ausgang, wenn Kabel oder PC ausfallen; Benutzer- und Admin-Rolle
- **Hell und dunkel**, Touch-Bedienung, Vollbild, passt auch auf 7-Zoll-Displays

| Logik im Funktionsplan | Element einstellen |
|---|---|
| ![Logik-Fenster](docs/bilder/logik.png) | ![Element bearbeiten](docs/bilder/element.png) |

| Helles Design | Kleiner Bildschirm (7 Zoll) |
|---|---|
| ![Helles Design](docs/bilder/hell.png) | ![Kleiner Bildschirm](docs/bilder/klein.png) |

## Schnellstart (Windows 10/11, 64 Bit)

1. Lade unter [Releases](https://github.com/schmackx/DesktopArduinoSteuerung/releases/latest) die Datei `MegaIO-Setup-x.y.z.exe` herunter und starte sie. Python und Admin-Rechte brauchst du nicht.
2. Zeigt Windows **„Der Computer wurde durch Windows geschützt“**, klicke auf **Weitere Informationen** → **Trotzdem ausführen**. Die Meldung kommt, weil der Installer noch nicht digital signiert ist.
3. Arduino anstecken, in MegaIO den Port wählen, **⚙ Einstellungen** → Arduino-Typ prüfen → **Firmware aufspielen …** (überschreibt das Programm auf dem Arduino).
4. **Verbinden** klicken, dann **Bearbeiten** → **+** und die erste Kachel anlegen.

Alles Weitere erklärt die **[Anleitung](docs/Anleitung.md)**.

> **Wichtig:** MegaIO ist ein Hobbyprojekt ohne Gewähr und **kein Sicherheitssystem**. Verwende es nicht für Anlagen, bei denen ein Fehler Menschen, Tiere oder Sachwerte gefährdet. Netzspannung darf nur eine Elektrofachkraft anschließen.

## Aus dem Quellcode starten (Linux und Entwickler)

```bash
pip install -r requirements.txt
python main.py
```

Unter Windows reicht auch ein Doppelklick auf `start_windows.bat`, unter Linux startest du `./start_linux.sh`. Unter Linux brauchst du einmalig `sudo usermod -aG dialout $USER` (danach neu anmelden).

Ohne Hardware testen (Linux/macOS):

```bash
python tools/sim_mega.py              # gibt z. B. /dev/pts/3 aus
MEGAIO_PORT=/dev/pts/3 python main.py
```

## Installer bauen (Windows)

Einmalig nötig: die Arduino IDE (oder arduino-cli) mit „Arduino AVR Boards“ sowie

```powershell
py -m pip install -r requirements.txt pyinstaller
winget install JRSoftware.InnoSetup
```

Dann:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

Ergebnis: `dist\installer\MegaIO-Setup-<Version>.exe` und `MegaIO-Anleitung-<Version>.pdf`. Die Versionsnummer steht nur in `app/__init__.py`. Die `AppId` in `packaging/MegaIO.iss` darf sich nie ändern, sonst wird aus dem Update eine zweite Installation. Wie du die `.exe` signierst, steht in [docs/Signieren.md](docs/Signieren.md).

Unter Linux nutzt die App für Treiberpakete den Compiler der Arduino IDE. Bauen: erst `python3 packaging/build_firmware.py`, dann `pyinstaller --noconsole --onefile --name MegaIO --add-data firmware/hex:firmware/hex --add-data firmware/MegaIO:firmware/MegaIO --add-data examples:examples main.py` (avrdude aus der Paketverwaltung).

## Aufbau

| Ordner | Inhalt |
|---|---|
| `app/` | Die Desktop-App (Python, PySide6) |
| `firmware/MegaIO/` | Die Arduino-Firmware |
| `examples/treiber/` | Beispiel für ein Treiberpaket |
| `packaging/` | Installer und Build-Skripte |
| `tools/` | Simulator, Screenshots, Anleitung als PDF |
| `docs/` | Anleitung, Bilder, Protokoll |

Die serielle Schnittstelle ist in [docs/Protokoll.md](docs/Protokoll.md) beschrieben.

## Lizenz

Der Quelltext steht unter der [MIT-Lizenz](LICENSE). Der Installer enthält weitere Software (Qt/PySide6, Python, avrdude, avr-gcc, Arduino-Kern) mit eigenen Lizenzen, siehe [THIRD_PARTY.md](THIRD_PARTY.md).
