# MegaIO – Arduino-Mega-Steuerpult

Mit dieser Desktop-App (Windows und Linux) schaltest du die Ausgänge eines Arduino Mega per USB. Die Bedienung geht mit Maus oder Touch. Jede Kachel lässt sich in der App frei einstellen.

## Installation unter Windows
1. Lade unter [Releases](https://github.com/schmackx/DesktopArduinoSteuerung/releases/latest) die Datei `MegaIO-Setup-x.y.z.exe` herunter.
2. Starte sie. Python und Admin-Rechte brauchst du nicht.
3. Zeigt Windows „Der Computer wurde durch Windows geschützt“, klicke auf **Weitere Informationen** und dann auf **Trotzdem ausführen**. Die Meldung kommt, weil der Installer nicht digital signiert ist.
4. Spiele einmal die Firmware auf den Arduino (nächster Abschnitt). Nach der Installation findest du sie im Startmenü unter **MegaIO Firmware (Arduino)**.

**Update:** Lade die neue Setup-Datei herunter, schließe MegaIO und starte das Setup. Es erkennt die vorhandene Version und aktualisiert sie. Profile, Einstellungen und Admin-Passwort bleiben erhalten. Die installierte Version steht in der Titelzeile.

## 1. Firmware aufspielen
1. Öffne `firmware/MegaIO/MegaIO.ino` in der Arduino IDE.
2. Wähle **Board: Arduino Mega or Mega 2560** und den richtigen Port, dann klicke auf **Hochladen**.
3. Optionaler Test im Seriellen Monitor (115200 Baud, Zeilenende „Neue Zeile“): `HELLO` muss `READY MEGAIO 1` zurückgeben.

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
- Mit **✎ Bearbeiten** wechselst du in den Bearbeitungsmodus. Dort gilt: Kachel antippen = Einstellungen öffnen, Kachel ziehen = verschieben oder mit einer anderen tauschen, „+“ = neues Element anlegen.
- Mit **F11** schaltest du auf Vollbild, z. B. für einen Touchscreen.
- Unter **⋯** neben dem Profil kannst du Profile anlegen, duplizieren, umbenennen, löschen, exportieren und importieren.
- **⚙** öffnet die Einstellungen: Failsafe-Zeit, Anzahl Spalten, Kachelhöhe und automatisches Verbinden.
- **Log** blendet die Kommunikation mit dem Arduino ein.
- **☀ / 🌙** wechselt zwischen hellem und dunklem Design. Die Wahl wird gespeichert.

## Element-Typen
| Typ | Funktion |
|---|---|
| Schalter | Ein Klick schaltet ein, der nächste aus |
| Taster | Der Ausgang ist an, solange du drückst (auch per Tastenkürzel) |
| Impuls | Der Ausgang ist für X ms an, z. B. für einen Türöffner |
| Dimmer (PWM) | Schieberegler von 0 bis 100 %, nur an den Pins D2–D13 und D44–D46 |
| Eingang digital | Zeigt einen Pin an (Endschalter, Taster), mit Entprellung und optionalem Pull-up |
| Eingang analog | Zeigt A0–A15 an, frei skalierbar mit Einheit |

Für jedes Element stellst du ein: Name, Symbol (Emoji), Farbe, Beschriftung für AN und AUS, Logik invertieren (für Low-aktive Relais), Failsafe (aus, an oder unverändert), Zustand nach Neustart wiederherstellen, Verriegelungsgruppe, Tastenkürzel und Größe (1–4 × 1–4 Kacheln).

## Sicherheit
- **Failsafe:** Die App schickt alle 500 ms ein Lebenszeichen. Kommt länger als die eingestellte Zeit (Standard 2 s) keines an, schaltet der Arduino jeden Ausgang auf seinen Failsafe-Zustand. Beim Trennen und Schließen der App passiert das sofort.
- Die Pins D0 und D1 sind gesperrt, weil der Mega sie für die USB-Verbindung braucht.
- Die App lässt keinen Pin doppelt vergeben.
- Ein Mega-Pin liefert nur etwa 20 mA. Größere Lasten schließt du über Relaismodule oder MOSFETs an.
- Beim Verbinden startet der Mega neu. Für einen kurzen Moment sind die Pins dann hochohmig, bis die App sie konfiguriert. Die meisten Relaismodule bleiben dabei aus.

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
2. Installer bauen:
   ```powershell
   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
   ```
3. Release mit dem Installer auf GitHub anlegen (Version anpassen):
   ```powershell
   gh release create v1.1.0 dist\installer\MegaIO-Setup-1.1.0.exe --title "MegaIO 1.1.0" --notes "Was ist neu?"
   ```

Die `AppId` in `packaging/MegaIO.iss` darf sich nie ändern, sonst wird aus dem Update eine zweite Installation.

Unter Linux baust du das Programm mit `pyinstaller --noconsole --onefile --name MegaIO main.py`.

## Wo liegen die Einstellungen?
Alles steht in einer `config.json`:
- Windows: `%LOCALAPPDATA%\MegaIO\MegaIO\`
- Linux: `~/.config/MegaIO/`

## Protokoll (falls du es erweitern willst)
Die App sendet zeilenweise Text mit 115200 Baud:
- `MODE p OUT lvl`, `MODE p IN|INPU|AIN|NONE`
- `SET p 0|1`, `PWM p 0..255`, `PULSE p ms lvl`
- `FS p -1|0|1`, `TIMEOUT ms`, `RESET`, `SAFE`, `GET`, `PING`, `HELLO`

Der Arduino meldet zurück: `S p v` (digital), `P p v` (PWM), `IN p v`, `A p v`, `FAILSAFE`, `ERR …`
