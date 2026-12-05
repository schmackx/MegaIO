# MegaIO – Arduino-Steuerpult

Mit dieser Desktop-App (Windows und Linux) schaltest du die Ausgänge eines Arduino (Mega 2560, Uno oder Nano) per USB. Die Bedienung geht mit Maus oder Touch. Jede Kachel lässt sich in der App frei einstellen.

## Installation unter Windows
1. Lade unter [Releases](https://github.com/schmackx/DesktopArduinoSteuerung/releases/latest) die Datei `MegaIO-Setup-x.y.z.exe` herunter.
2. Starte sie. Python und Admin-Rechte brauchst du nicht.
3. Zeigt Windows „Der Computer wurde durch Windows geschützt“, klicke auf **Weitere Informationen** und dann auf **Trotzdem ausführen**. Die Meldung kommt, weil der Installer nicht digital signiert ist.
4. Spiele einmal die Firmware auf den Arduino: Port wählen, **⚙ Einstellungen**, Arduino-Typ prüfen, **Firmware aufspielen …**. Die Arduino IDE brauchst du dafür nicht.

**Update:** Lade die neue Setup-Datei herunter, schließe MegaIO und starte das Setup. Es erkennt die vorhandene Version und aktualisiert sie. Profile, Einstellungen und Admin-Passwort bleiben erhalten. Die installierte Version steht in der Titelzeile.

## 1. Firmware aufspielen
**Aus der App (empfohlen):** Port wählen → **Einstellungen** (Zahnrad) → **Arduino-Typ** wählen → **Firmware aufspielen …**. Beim Nano probiert die App beide Bootloader (neu und alt). Das vorhandene Programm auf dem Arduino wird überschrieben.

**Mit der Arduino IDE:** Öffne `firmware/MegaIO/MegaIO.ino`, wähle Board und Port und klicke auf **Hochladen**. Test im Seriellen Monitor (115200 Baud, „Neue Zeile“): `HELLO` gibt z. B. `READY MEGAIO 4 MEGA` zurück.

## Arduino-Typen
| Typ | Digital | Analog | PWM |
|---|---|---|---|
| Mega 2560 | D2–D53, A0–A15 | A0–A15 | D2–D13, D44–D46 |
| Uno | D2–D13, A0–A5 | A0–A5 | D3, D5, D6, D9, D10, D11 |
| Nano (ATmega328P) | D2–D13, A0–A5 | A0–A7 | D3, D5, D6, D9, D10, D11 |

Der Typ gilt je Profil. Meldet der verbundene Arduino einen anderen Typ, schaltet die App nichts und trennt die Verbindung.

## 2. App aus dem Quellcode starten (für Entwickler und Linux)
```bash
pip install -r requirements.txt
python main.py
```
Unter Windows reicht auch ein Doppelklick auf `start_windows.bat`. Unter Linux startest du die App mit `./start_linux.sh`.

**Nur unter Linux:** Damit du auf den USB-Port zugreifen darfst, musst du einmalig `sudo usermod -aG dialout $USER` ausführen und dich danach neu anmelden.

## Benutzerrollen
Die App startet immer in der Rolle **Benutzer**. Zum Umstellen musst du dich als **Admin** mit Passwort anmelden.

| | Benutzer (ohne Passwort) | Admin (mit Passwort) |
|---|---|---|
| Kacheln bedienen, Tastenkürzel | ✔ | ✔ |
| Verbinden/Trennen, Port wählen, Log, F11, Hell/Dunkel | ✔ | ✔ |
| Bearbeiten (Elemente anlegen, ändern, verschieben, löschen) | – | ✔ |
| Profile wechseln und verwalten | – | ✔ |
| Einstellungen und Passwort ändern | – | ✔ |

- Beim ersten Anmelden legst du das Admin-Passwort selbst fest (mindestens 4 Zeichen). Es gibt kein Standardpasswort.
- Ein Klick auf **🔓 Admin** meldet dich wieder ab. Beim Neustart der App bist du automatisch abgemeldet.
- **Passwort vergessen:** App schließen und in der `config.json` die Werte von `admin_salt` und `admin_hash` auf `""` setzen.
- Der Schutz verhindert versehentliches oder unbefugtes Umstellen in der App. Wer die `config.json` am PC bearbeiten darf, kann ihn umgehen.

## Bedienung
- Wähle oben den Port und klicke auf **Verbinden**. Ist der Arduino angesteckt, verbindet sich die App ab dem zweiten Mal automatisch.
- Mit **Bearbeiten** wechselst du in den Bearbeitungsmodus, mit **Speichern** (derselbe Knopf) beendest du ihn. Dort gilt: Kachel antippen = Einstellungen öffnen, Kachel ziehen = verschieben oder mit einer anderen tauschen, „+“ = neues Element anlegen.
- Mit **F11** schaltest du auf Vollbild, z. B. für einen Touchscreen.
- Unter **⋯** neben dem Profil kannst du Profile anlegen, duplizieren, umbenennen, löschen, exportieren und importieren.
- **⚙** öffnet die Einstellungen: Failsafe-Zeit, Anzahl Spalten, Kachelhöhe und automatisches Verbinden.
- **Log** blendet die Kommunikation mit dem Arduino ein.
- **Sonne / Mond** wechselt zwischen hellem und dunklem Design. Die Wahl wird gespeichert.

## I²C-Geräte (Displays, RFID)
| Gerät | Übliche Adresse |
|---|---|
| LCD HD44780 mit I²C-Adapter, 4×20 oder 2×16 | 0x27 oder 0x3F |
| OLED 128×64 (SSD1306 / SSD1315) | 0x3C oder 0x3D |
| RFID/NFC-Leser PN532 (Schalter auf dem Modul auf I²C stellen) | 0x24 |

**Anschluss** (vorher USB abziehen): VCC → die auf dem Modul angegebene Versorgung (LCD meist 5V, bei OLED und PN532 oft 3,3–5 V), GND → GND, SDA → D20 (Mega) bzw. A4 (Uno/Nano), SCL → D21 bzw. A5. Alle Geräte hängen parallel an diesen vier Leitungen.

In der App: **Bearbeiten** → **+** → **I²C-Gerät**. **Geräte suchen** zeigt die gefundenen Adressen (Arduino muss verbunden sein). Auf Displays kannst du Platzhalter verwenden: `{zeit}`, `{datum}`, `{karte}` und den Namen eines Elements, z. B. `{Lampe}`. Beim Verbindungsverlust zeigen die Displays „Keine Verbindung“. Der RFID-Leser zeigt aufgelegte Karten an; Kartennummern sind kopierbar und kein sicherer Schlüssel.

## Logik und Timer (Funktionsplan)
Oben auf **Logik** (nur Admin) baust du einfache Steuerungen aus Bausteinen, ähnlich wie ein FUP-Programm. Die Logik **läuft auf dem Arduino**: auch ohne PC, nach dem Aus- und Einschalten startet sie von selbst. Mit **Übernehmen** wird sie übertragen; ist die App verbunden, leuchten aktive Signale grün.

1. Lege zuerst auf der Hauptseite die Elemente an (Eingänge, Ausgänge).
2. Wähle im Logik-Fenster eine **Vorlage** (z. B. Treppenlicht) oder einzelne Bausteine.
3. Ziehe vom Ausgang **Q** eines Bausteins auf einen Eingang. Ein Klick auf den Eingang negiert ihn, ein Rechtsklick löst die Verbindung.

| Gruppe | Bausteine |
|---|---|
| Signale | Eingang, Analogwert (Vergleich mit Hysterese), Ausgangszustand, Zeitschaltuhr |
| Verknüpfen | UND, ODER, XOR, SR- und RS-Speicher, Flanke ↑/↓, Stromstoß, Zähler |
| Zeit | Einschaltverzögerung (TON), Nachlauf (TOF), Impuls/Countdown (TP), Blinker/Takt |
| Ausgänge | Ausgang = (folgt immer der Logik), Setzen S, Rücksetzen R (Kachel bleibt bedienbar) |

- **Läuft ohne PC weiter** (je Ausgangsbaustein, Vorgabe an): Ohne Haken gilt bei getrennter Verbindung der Failsafe des Elements.
- Mega: bis zu 64 Bausteine, Uno und Nano: bis zu 20.
- Beim Verbinden vergleicht die App das Programm. Ist auf dem Arduino ein anderes gespeichert, fragt sie nach; ersetzen darf es nur ein Admin.
- Ein Profil ohne Logik löscht beim Übernehmen das Programm auf dem Arduino.
- **Zeitschaltuhr:** braucht eine Uhr **DS3231** am I²C-Bus (VCC → 5V, GND, SDA, SCL; 32K und SQW bleiben frei). Die App stellt sie beim Verbinden nach dem PC, auch nach einer Sommer-/Winterzeit-Umstellung. Ohne gültige Uhr bleibt der Baustein aus.
- **Batterie:** Viele DS3231-Module laden die Knopfzelle. Dann darf nur ein Akku (LIR2032) hinein, keine CR2032.

## Element-Typen
| Typ | Funktion |
|---|---|
| Schalter | Ein Klick schaltet ein, der nächste aus |
| Taster | Der Ausgang ist an, solange du drückst (auch per Tastenkürzel) |
| Impuls | Der Ausgang ist für X ms an, z. B. für einen Türöffner |
| Dimmer (PWM) | Schieberegler von 0 bis 100 %, nur an den Pins D2–D13 und D44–D46 |
| Eingang digital | Zeigt einen Pin an (Endschalter, Taster), mit Entprellung und optionalem Pull-up |
| Eingang analog | Zeigt A0–A15 an, frei skalierbar mit Einheit |

Für jedes Element wählst du zuerst **Ausgang** oder **Eingang**. Das Symbol ist ein mitgeliefertes Piktogramm, ein eigenes Bild (PNG, JPG, SVG …) oder ein Emoji; eigene Bilder werden beim Profil-Export mitgenommen. Außerdem stellst du ein: Name, Farbe, Beschriftung für AN und AUS, Logik invertieren (für Low-aktive Relais), Failsafe (aus, an oder unverändert), Zustand nach Neustart wiederherstellen, Verriegelungsgruppe, Tastenkürzel und Größe (1–4 × 1–4 Kacheln).

## Sicherheit
- **Failsafe:** Die App schickt alle 500 ms ein Lebenszeichen. Kommt länger als die eingestellte Zeit (Standard 2 s) keines an, schaltet der Arduino jeden Ausgang auf seinen Failsafe-Zustand. Beim Trennen und Schließen der App passiert das sofort. **Ausnahme:** Ausgänge der Logik mit „Läuft ohne PC weiter“ schalten weiter.
- Die Pins D0 und D1 sind gesperrt, weil der Mega sie für die USB-Verbindung braucht.
- Die App lässt keinen Pin doppelt vergeben.
- Ein Mega-Pin liefert nur etwa 20 mA. Größere Lasten schließt du über Relaismodule oder MOSFETs an.
- Beim Verbinden startet die App den Arduino nicht neu, damit die Logik ihren Zustand behält. Nur wenn er nicht antwortet (oder das Betriebssystem es erzwingt), startet er neu; dann sind die Pins kurz hochohmig und Speicher und Zeiten der Logik beginnen von vorn.
- Eine gespeicherte Logik schaltet Ausgänge direkt nach dem Einschalten. Prüfe vor dem Umverdrahten, was gespeichert ist.

## Ohne Hardware testen (nur Linux/macOS)
```bash
python tools/sim_mega.py              # gibt z. B. /dev/pts/3 aus
MEGAIO_PORT=/dev/pts/3 python main.py
```

## Installer bauen und veröffentlichen (Windows)
Einmalig nötig:
```powershell
py -m pip install -r requirements.txt pyinstaller
winget install JRSoftware.InnoSetup
```
Neue Version veröffentlichen:
1. Versionsnummer in `app/__init__.py` erhöhen, z. B. auf `1.1.0`. Dann committen und pushen.
2. Installer bauen (braucht auf dem Build-PC den Arduino-AVR-Core aus der Arduino IDE, um die Firmware zu übersetzen):
   ```powershell
   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
   ```
3. Release mit dem Installer auf GitHub anlegen (Version anpassen):
   ```powershell
   gh release create v1.1.0 dist\installer\MegaIO-Setup-1.1.0.exe --title "MegaIO 1.1.0" --notes "Was ist neu?"
   ```

Die `AppId` in `packaging/MegaIO.iss` darf sich nie ändern, sonst wird aus dem Update eine zweite Installation.

Der Installer enthält die fertige Firmware und das Programm `avrdude` (GPL, siehe `packaging/avrdude_HINWEIS.txt`).

Unter Linux: erst `python3 packaging/build_firmware.py`, dann `pyinstaller --noconsole --onefile --name MegaIO --add-data firmware/hex:firmware/hex main.py` (avrdude aus der Paketverwaltung).

## Wo liegen die Einstellungen?
Alles steht in einer `config.json`:
- Windows: `%LOCALAPPDATA%\MegaIO\MegaIO\`
- Linux: `~/.config/MegaIO/`

## Protokoll (falls du es erweitern willst)
Die App sendet zeilenweise Text mit 115200 Baud:
- `MODE p OUT lvl`, `MODE p IN|INPU|AIN|NONE`
- `SET p 0|1`, `PWM p 0..255`, `PULSE p ms lvl`
- `FS p -1|0|1`, `TIMEOUT ms`, `RESET`, `SAFE`, `GET`, `PING`, `HELLO`
- I²C: `I2C SCAN`, `DSP adr LCD sp z|OLED|OFF`, `TXT adr zeile text`, `NFC adr|OFF`
- Logik: `LG INFO`, `LG CLR`, `LG B nr <32 Hexzeichen>`, `LG END anzahl crc`, `LG MON 0|1` (jede Zeile erst nach der Bestätigung senden; Aufbau eines Bausteins siehe `app/logic.py`)
- Uhr: `CLK`, `CLK SET jj mm tt hh mi ss`

Der Arduino meldet zurück: `S p v` (digital), `P p v` (PWM), `IN p v`, `A p v`, `FAILSAFE`, `I2C adr` / `I2C END`, `I2COK adr 0`, `I2CERR adr 0`, `CARD uid`, `LG INFO läuft anzahl crc max`, `LG OK x`, `LG ERR text`, `LV hex`, `CLOCK datum zeit gültig` / `CLOCK NONE`, `ERR …`
