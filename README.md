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
- **Kleine Bildschirme** (z. B. 7 Zoll): Reicht die Breite nicht, zeigt die Kopfleiste nur Symbole oder wird zweizeilig, und die Kacheln rutschen in weniger Spalten (das gespeicherte Raster bleibt; beim Bearbeiten siehst du es wieder). Fenster passen sich dem Bildschirm an, zu hohe lassen sich rollen.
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

In der App: **Bearbeiten** → **+** → **I²C-Gerät**. **Geräte suchen** zeigt die gefundenen Adressen (Arduino muss verbunden sein). Auf Displays kannst du Platzhalter verwenden: `{zeit}`, `{datum}`, `{karte}` und den Namen eines Elements, z. B. `{Lampe}`. Beim Bearbeiten steht neben jeder Zeile, wie lang sie höchstens wird (z. B. 23/16). Zu lange Zeilen werden abgeschnitten, außer **Lauftext** ist angehakt; dann laufen sie durch (Tempo einstellbar). Auf LCDs schiebt ab Firmware 7 der Arduino den Lauftext selbst (so viel Platz: 120 Zeichen bei 2×16, 78 bei 4×20); längere Lauftexte und Lauftexte auf dem OLED kommen von der App und laufen nur bei bestehender Verbindung. Das Bearbeitungsfenster warnt dann.

**Ohne App weiter anzeigen** (je Display, Vorgabe an, ab Firmware 6): Der Text bleibt stehen, wenn die App zu ist. `{zeit}` und `{datum}` laufen dann mit der DS3231 am Arduino weiter. Werte, die nur die App kennt (z. B. `{Lampe}`, `{karte}`), werden zu „-“, Lauftexte auf LCDs laufen weiter. Ohne gültige DS3231 erscheinen auch für die Zeit Striche. Die Einrichtung liegt im Arbeitsspeicher: Nach Stromausfall oder Neustart des Arduino bleibt das Display leer, bis die App wieder verbunden war. Ohne Haken zeigt das Display bei Verbindungsverlust „Keine Verbindung“.

Der RFID-Leser zeigt aufgelegte Karten an; Kartennummern sind kopierbar und kein sicherer Schlüssel.

## Treiberpakete für weitere I²C-Module (ohne Gewähr)
> **Achtung: Das funktioniert möglicherweise nicht.** Der Code aus einem Paket wird in die Firmware eingebaut. Sie lässt sich dann vielleicht nicht übersetzen, oder der Arduino bleibt hängen – dann wirken auch Failsafe und Logik nicht mehr. Nimm nur Pakete aus vertrauenswürdiger Quelle und teste zuerst ohne gefährliche Lasten.

Nur für den **Mega 2560**. Ein Paket liefert 1–4 **Messwerte** (nur lesen: keine Ausgänge, nicht in der Logik). Die Werte erscheinen auf einer Kachel und lassen sich mit `{Name}` auf Displays anzeigen.

1. **⚙ Einstellungen** → **Treiberpakete …** → **Paket importieren …** (oder das Beispiel DS3231 Temperatur).
2. **Firmware mit Treibern aufspielen …**. MegaIO übersetzt die Firmware selbst; den Compiler bringt der Installer mit.
3. **Bearbeiten** → **+** → **I²C-Gerät** → **Zusatzmodul**, Treiber, Messwert und Adresse wählen.

Geht etwas schief: **Treiberpakete …** → **Ohne Treiber aufspielen** bringt die normale Firmware zurück. Nach einem MegaIO-Update spielst du die Firmware neu auf; die Treiber werden dabei wieder eingebaut.

Gut zu wissen: Ohne App zeigt ein Display für Modulwerte „-“. Startet ein Treiber nicht (fehlt in der Firmware oder das Gerät antwortet nicht), versucht MegaIO es erst beim nächsten Verbinden oder nach dem Bearbeiten wieder. Pakete liegen auf diesem PC und sind nicht im Profil-Export enthalten.

### Eigenes Paket
Eine normale Arduino-Bibliothek allein reicht nicht. Ein Paket ist eine ZIP-Datei (höchstens 4 MB, 200 Dateien) mit:
- `treiber.json` – `id` (a–z, 0–9, _; höchstens 16), `name`, `version`, `info`, `adresse` (z. B. `"0x68"`), `werte`: Liste aus `name`, `einheit`, `faktor`, `stellen`
- `treiber.cpp` – die Anbindung, siehe `firmware/MegaIO/megaio_treiber.h`
- bei Bedarf die Quelltexte der Bibliothek (die Ordner `examples`, `extras`, `test`, `docs` werden nicht übersetzt)

Vorlage: `examples/treiber/ds3231_temperatur`. Verfügbar sind der Arduino-Kern, `Wire` und `SPI`. Werte sind ganze Zahlen von −32768 bis 32767 in der Displayausgabe; Nachkommastellen entstehen durch den Faktor.

## Logik und Timer (Funktionsplan)
Oben auf **Logik** (nur Admin) öffnet sich ein eigenes, in der Größe veränderbares Fenster. Dort baust du Steuerungen aus Bausteinen wie in einem FUP-Programm. Die Logik **läuft auf dem Arduino**: auch ohne PC, nach dem Aus- und Einschalten startet sie von selbst. Mit **Übernehmen** (Strg+S) wird sie übertragen; ist die App verbunden, leuchten aktive Signale grün. Solange das Fenster offen ist, bleiben Elemente und Profile im Hauptfenster unverändert.

1. Lege zuerst im Hauptfenster die Elemente an (Eingänge, Ausgänge).
2. Ziehe links eine **Vorlage** (z. B. Treppenlicht) oder einen Baustein in ein Netzwerk. Ein Klick fügt ihn in das gewählte Netzwerk ein.
3. Ziehe vom Ausgang **Q** eines Bausteins auf einen Eingang.

**Verbindungen:** Ein verbundenes Ende am Eingang anfassen und auf einen anderen Eingang ziehen = umhängen; auf einen anderen Ausgang = andere Quelle; ins Leere = löschen. Leitung anklicken und **Entf** löscht sie ebenfalls. Ein Klick auf einen verbundenen Eingang negiert ihn. Ein Rechtsklick öffnet ein Menü.

**Netzwerke** unterteilen den Plan. Sie haben Titel und Kommentar, lassen sich einklappen, verschieben, kopieren und löschen und werden von oben nach unten abgearbeitet. Leitungen bleiben innerhalb eines Netzwerks. Signale gelangen mit **Merkern** ins nächste: „Merker =“ schreibt (je Merker nur einmal), „Merker lesen“ liest. Merker kosten keinen Platz auf dem Arduino.

| Taste | Wirkung |
|---|---|
| Strg+Z / Strg+Y | Rückgängig / Wiederholen |
| Strg+C / Strg+X / Strg+V | Kopieren / Ausschneiden / Einfügen (ohne gewählten Baustein: ganzes Netzwerk kopieren) |
| Strg+D | Duplizieren |
| Strg+A, Strg+Klick, Rahmen ziehen | Mehrere Bausteine wählen |
| Entf, Pfeiltasten, Esc | Löschen, verschieben, Auswahl aufheben |
| Strg+N / Strg+S / Strg+W | Neues Netzwerk / Übernehmen / Fenster schließen |

| Gruppe | Bausteine (Namen wie in Siemens / TwinCAT) |
|---|---|
| Eingänge | Eingang, Ausgang lesen, Merker lesen, Vergleicher (GT / LT mit Hysterese), Zeitschaltuhr |
| Bitverknüpfung | AND, OR, XOR |
| Flipflops / Flanken | SR (SET1 vorrangig), RS (RESET1 vorrangig), Stromstoß mit T, R und S (R vor S), R_TRIG, F_TRIG |
| Zeiten / Zähler | TON, TOF, TP, BLINK, CTU |
| Zuweisungen | = Zuweisung (Ausgang folgt der Logik), S Setzen, R Rücksetzen (Kachel bleibt bedienbar), Merker = |

SR und RS verhalten sich wie in TwinCAT (IEC 61131-3). In Siemens TIA ist die Benennung umgekehrt: Dort ist beim „SR“ das Rücksetzen vorrangig.

- **Läuft ohne PC weiter** (je Ausgangsbaustein, Vorgabe an): Ohne Haken gilt bei getrennter Verbindung der Failsafe des Elements.
- Mega: bis zu 64 Bausteine, Uno und Nano: bis zu 20.
- Beim Verbinden vergleicht die App das Programm. Ist auf dem Arduino ein anderes gespeichert, fragt sie nach; ersetzen darf es nur ein Admin.
- Ein Profil ohne Logik löscht beim Übernehmen das Programm auf dem Arduino.
- Der S-Eingang des Stromstoßschalters braucht **Firmware 5**, der Software-Eingang **Firmware 6**. Mit älterer Firmware überträgt die App nichts und lässt das gespeicherte Programm in Ruhe.
- **Zeitschaltuhr:** braucht eine Uhr **DS3231** am I²C-Bus (VCC → 5V, GND, SDA, SCL; 32K und SQW bleiben frei). Die App stellt sie beim Verbinden nach dem PC, auch nach einer Sommer-/Winterzeit-Umstellung. Ohne gültige Uhr bleibt der Baustein aus.
- **Batterie:** Viele DS3231-Module laden die Knopfzelle. Dann darf nur ein Akku (LIR2032) hinein, keine CR2032.

## Software-Eingänge
Ein **Software-Schalter** oder **Software-Taster** (**+** → **Eingang** → Art) ist eine Kachel ohne Pin und Kabel, wie eine BOOL-Variable, die eine Visualisierung schreibt. In der Logik liest du ihn mit dem Baustein **Software-Eingang**; ohne Logik bewirkt er nichts (außer als Platzhalter auf einem Display). Je Profil sind 16 möglich, nötig ist **Firmware 6**.

- Der Zustand liegt auf dem Arduino. Beim Verbinden stellt die App den Schalter wieder her (abschaltbar), der Taster ist AUS.
- Ist die App weg, gilt beim Schalter sein **Failsafe** (aus, ein, unverändert), der Taster ist immer FALSE.
- „Ein“ als Failsafe gilt auch, wenn der Arduino ohne PC eingeschaltet wird. „Unverändert“ hält nur, solange der Arduino Strom hat.

## Element-Typen
| Typ | Funktion |
|---|---|
| Schalter | Ein Klick schaltet ein, der nächste aus |
| Taster | Der Ausgang ist an, solange du drückst (auch per Tastenkürzel) |
| Impuls | Der Ausgang ist für X ms an, z. B. für einen Türöffner |
| Dimmer (PWM) | Schieberegler von 0 bis 100 %, nur an den Pins D2–D13 und D44–D46 |
| Eingang digital | Zeigt einen Pin an (Endschalter, Taster), mit Entprellung und optionalem Pull-up |
| Eingang analog | Zeigt A0–A15 an, frei skalierbar mit Einheit |
| Software-Schalter / -Taster | Eingang nur in der App, ohne Pin, für die Logik |
| Zusatzmodul | Messwert eines weiteren I²C-Moduls über ein Treiberpaket (nur Mega) |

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

Der Installer enthält die fertige Firmware, das Programm `avrdude` (GPL, siehe `packaging/avrdude_HINWEIS.txt`) und für die Treiberpakete einen gekürzten Compiler (avr-gcc GPL v3, Arduino-Kern LGPL 2.1, siehe `packaging/toolchain_HINWEIS.txt`). Wer den Installer weitergibt, muss diese Lizenzen einhalten.

Unter Linux nutzt die App für Treiberpakete den Compiler der Arduino IDE. Bauen: erst `python3 packaging/build_firmware.py`, dann `pyinstaller --noconsole --onefile --name MegaIO --add-data firmware/hex:firmware/hex --add-data firmware/MegaIO:firmware/MegaIO --add-data examples:examples main.py` (avrdude aus der Paketverwaltung).

## Wo liegen die Einstellungen?
Alles steht in einer `config.json`:
- Windows: `%LOCALAPPDATA%\MegaIO\MegaIO\`
- Linux: `~/.config/MegaIO/`

## Protokoll (falls du es erweitern willst)
Die App sendet zeilenweise Text mit 115200 Baud:
- `MODE p OUT lvl`, `MODE p IN|INPU|AIN|NONE`
- `SET p 0|1`, `PWM p 0..255`, `PULSE p ms lvl`
- `FS p -1|0|1`, `TIMEOUT ms`, `RESET`, `SAFE`, `GET`, `PING`, `HELLO`
- I²C: `I2C SCAN`, `DSP adr LCD sp z|OLED|OFF|KEEP`, `TXT adr zeile text` (ein Byte je Zeichen: 0x80–0x87 Uhrzeit, 0x88–0x91 Datum aus der DS3231, 0xA0–0xFE Zeichen eines Werts der App), `NFC adr|OFF`
- Lauftext (ab 7, nur LCD): `SCS adr ms`, `SCR adr zeile länge ab text` (in Teilstücken)
- Treiberpakete (ab 7): `DRV USE nr id adr` → `DRVOK nr` / `DRVERR nr`; Meldungen `DV nr wert zahl` oder `DV nr wert -` (nicht lesbar). `nr` 0–3; die normale Firmware antwortet immer `DRVERR`
- Software-Eingänge: `VI nr 0|1`
- Logik: `LG INFO`, `LG CLR`, `LG B nr <32 Hexzeichen>`, `LG END anzahl crc`, `LG MON 0|1` (jede Zeile erst nach der Bestätigung senden; Aufbau eines Bausteins siehe `app/logic.py`)
- Uhr: `CLK`, `CLK SET jj mm tt hh mi ss`

Der Arduino meldet zurück: `S p v` (digital), `P p v` (PWM), `IN p v`, `A p v`, `FAILSAFE`, `I2C adr` / `I2C END`, `I2COK adr 0`, `I2CERR adr 0`, `CARD uid`, `LG INFO läuft anzahl crc max`, `LG OK x`, `LG ERR text`, `LV hex`, `CLOCK datum zeit gültig` / `CLOCK NONE`, `VM maske` (Software-Eingänge), `ERR …`
