# MegaIO – Anleitung

MegaIO schaltet, dimmt und überwacht einen Arduino (Mega 2560, Uno oder Nano) oder ein Heltec WiFi LoRa 32 (V3/V4) vom PC aus über USB. Du legst in der App fest, was an welchem Pin hängt. Programmieren musst du nichts.

![Hauptfenster](bilder/haupt.png)

## Inhalt

1. Sicherheit zuerst
2. Installieren und aktualisieren
3. Firmware aufspielen und verbinden
4. Benutzer und Admin
5. Elemente anlegen
6. Verdrahten
7. Failsafe: Was passiert ohne PC?
8. Profile und Einstellungen
9. I²C-Geräte: Displays, RFID, Uhr
10. Logik und Timer
11. Software-Eingänge
12. Treiberpakete für weitere Module
13. Heltec WiFi LoRa 32: Funk und eingebautes OLED
14. Wenn etwas nicht geht

## 1. Sicherheit zuerst

**MegaIO ist ein Hobbyprojekt ohne Gewähr und kein Sicherheitssystem.** Es ersetzt weder Not-Aus noch Schutzeinrichtungen. Verwende es nicht für Anlagen, bei denen ein Fehler Menschen, Tiere oder Sachwerte gefährdet.

- **Netzspannung (230 V) darf nur eine Elektrofachkraft anschließen.**
- Ein Pin liefert nur etwa 20 mA. Größere Lasten schaltest du über Relaismodule oder MOSFET-Module.
- Verdrahte nur bei abgezogenem USB-Kabel.
- Stelle **Ausgang** und **Eingang** richtig ein. Ist ein Pin als Ausgang eingestellt, an dem ein Taster gegen GND hängt, schließt ein Tastendruck den eingeschalteten Ausgang kurz und kann den Arduino beschädigen.
- Eine gespeicherte Logik schaltet Ausgänge direkt nach dem Einschalten des Arduino. Prüfe vor dem Umverdrahten, was gespeichert ist.

## 2. Installieren und aktualisieren

**Windows 10 oder 11 (64 Bit)**

1. Lade von der Release-Seite auf GitHub die Datei `MegaIO-Setup-x.y.z.exe`.
2. Starte sie. Python und Admin-Rechte brauchst du nicht; installiert wird nur für deinen Benutzer.
3. Zeigt Windows „Der Computer wurde durch Windows geschützt“, klicke auf **Weitere Informationen** und dann auf **Trotzdem ausführen**. Die Meldung kommt, weil der Installer noch nicht digital signiert ist. Lade ihn nur von der offiziellen Release-Seite.

**Update:** Neue Setup-Datei herunterladen, MegaIO schließen, Setup starten. Es erkennt die vorhandene Version und aktualisiert sie. Profile, Einstellungen und Admin-Passwort bleiben erhalten. Die installierte Version steht in der Titelzeile.

**Linux:** Starte MegaIO aus dem Quellcode mit `./start_linux.sh`. Damit du auf den USB-Port zugreifen darfst, führst du einmalig `sudo usermod -aG dialout $USER` aus und meldest dich neu an. avrdude kommt aus der Paketverwaltung oder der Arduino IDE.

## 3. Firmware aufspielen und verbinden

Damit der Arduino mit der App reden kann, braucht er einmal die MegaIO-Firmware.

1. Arduino mit USB anstecken und oben links den **Port** wählen.
2. **Einstellungen** (Zahnrad) öffnen. Beim ersten Mal legst du dabei dein Admin-Passwort fest.
3. **Arduino-Typ** prüfen und **Firmware aufspielen …** klicken.

> Das Programm, das vorher auf dem Arduino war, wird überschrieben. Trenne vorher gefährliche Lasten: Während des Aufspielens sind die Ausgänge kurz undefiniert.

4. Danach auf **Verbinden** klicken. Steht oben **Verbunden**, ist alles bereit. Ab dem zweiten Mal verbindet sich die App von selbst, sobald der Arduino angesteckt ist (abschaltbar).

![Einstellungen](bilder/einstellungen.png)

| Arduino-Typ | Digital | Analog | PWM (Dimmen) |
|---|---|---|---|
| Mega 2560 | D2–D53, A0–A15 | A0–A15 | D2–D13, D44–D46 |
| Uno | D2–D13, A0–A5 | A0–A5 | D3, D5, D6, D9, D10, D11 |
| Nano (ATmega328P) | D2–D13, A0–A5 | A0–A7 | D3, D5, D6, D9, D10, D11 |
| Heltec WiFi LoRa 32 V3 | GPIO2–7, 19, 20, 33–35, 38–42, 47, 48 | GPIO2–7 | bis zu 8 Pins gleichzeitig |

Beim Nano probiert die App beide Bootloader (neu und alt). D0 und D1 sind gesperrt, weil sie für die USB-Verbindung gebraucht werden.

Nach einem Update von MegaIO meldet die App, wenn der Arduino noch eine ältere Firmware hat. Dann spielst du sie wie oben neu auf.

## 4. Benutzer und Admin

Die App startet immer in der Rolle **Benutzer**. Alles, was die Anlage verändert, braucht den **Admin** mit Passwort.

| Aktion | Benutzer | Admin |
|---|---|---|
| Kacheln bedienen, Tastenkürzel | ja | ja |
| Verbinden, Port wählen, Protokoll, Vollbild, Hell/Dunkel | ja | ja |
| Elemente anlegen, ändern, verschieben, löschen | nein | ja |
| Logik bearbeiten | nein | ja |
| Profile wechseln und verwalten | nein | ja |
| Einstellungen und Passwort ändern | nein | ja |

- Das Passwort legst du beim ersten Anmelden selbst fest (mindestens 4 Zeichen). Es gibt kein Standardpasswort.
- Ein Klick auf **Admin** oben rechts meldet dich ab. Nach einem Neustart der App bist du immer abgemeldet.
- **Passwort vergessen:** App schließen und in der `config.json` (siehe Kapitel 8) die Werte von `admin_salt` und `admin_hash` auf `""` setzen.
- Der Schutz verhindert versehentliches oder unbefugtes Umstellen in der App. Wer die Dateien am PC bearbeiten darf, kann ihn umgehen.

## 5. Elemente anlegen

Klicke oben auf **Bearbeiten**. Jetzt gilt:

- **+** legt ein neues Element an.
- Kachel antippen öffnet ihre Einstellungen.
- Kachel ziehen verschiebt sie oder tauscht sie mit einer anderen.
- **Speichern** (derselbe Knopf) beendet das Bearbeiten.

![Bearbeitungsmodus](bilder/bearbeiten.png)

Zuerst wählst du **Ausgang**, **Eingang** oder **I²C-Gerät**, dann die **Art**.

| Art | Was sie tut | Beispiel |
|---|---|---|
| Schalter | Ein Klick schaltet ein, der nächste aus | Licht |
| Taster | An, solange du drückst | Hupe |
| Impuls | Für eine einstellbare Zeit an | Türöffner |
| Dimmer (PWM) | Schieberegler 0–100 %, nur an PWM-Pins | LED-Streifen |
| Eingang digital | Zeigt einen Pin an, mit Entprellung | Endschalter |
| Eingang analog | Messwert 0–5 V, frei skalierbar mit Einheit | Potentiometer |
| Software-Schalter / -Taster | Eingang nur in der App, ohne Pin, für die Logik | Automatik |

![Element einstellen](bilder/element.png)

Im Reiter **Anschluss & Aussehen** stellst du Pin, Name, Symbol (mitgeliefertes Piktogramm, eigenes Bild oder Emoji), Farbe und die Beschriftung für AN und AUS ein. Außerdem:

- **Logik invertieren:** für Relaismodule, die bei LOW schalten (die meisten blauen Module).
- **Internen Pull-up einschalten** (Eingänge): Dann reicht ein Taster zwischen Pin und GND.

Im Reiter **Verhalten**:

- **Failsafe:** was der Ausgang tut, wenn die Verbindung weg ist (Kapitel 7).
- **Letzten Zustand beim Verbinden wiederherstellen**
- **Verriegelungsgruppe:** Von allen Elementen einer Gruppe ist immer nur eines an, z. B. Motor links und rechts. Das ist eine Verriegelung in der Bedienung und ersetzt keine elektrische Verriegelung.
- **Tastenkürzel** und **Kachelgröße**

## 6. Verdrahten

Vor dem Verdrahten das USB-Kabel abziehen.

| Anschluss | So geht es |
|---|---|
| LED | Pin → Vorwiderstand (z. B. 330 Ω) → LED → GND |
| Taster | zwischen Pin und GND, in der App **Pull-up** und **Invertieren** einschalten |
| Relaismodul | VCC → 5V, GND → GND, IN → Pin; bei Low-aktiven Modulen **Invertieren** |
| Potentiometer | außen 5V und GND, Mitte (Schleifer) → analoger Pin |
| I²C-Gerät | VCC, GND, SDA, SCL (Kapitel 9) |

Das Bearbeitungsfenster zeigt unter dem Pin immer an, was wohin gehört.

## 7. Failsafe: Was passiert ohne PC?

Die App schickt alle 500 ms ein Lebenszeichen. Kommt länger als die eingestellte Zeit (Standard 2 s) keines an, etwa weil das Kabel gezogen wurde oder der PC hängt, geht jeder Ausgang in seinen **Failsafe-Zustand**: aus, ein oder unverändert. Beim Trennen und beim Schließen der App passiert das sofort.

**Ausnahme:** Ausgänge der Logik mit dem Haken **Läuft ohne PC weiter** schalten weiter.

Der Failsafe ist eine Funktion der Firmware. Er wirkt nicht, wenn der Arduino selbst ausfällt.

## 8. Profile und Einstellungen

Ein **Profil** ist ein kompletter Satz Kacheln samt Logik, z. B. je Anlage eines. Unter den drei Punkten neben dem Profil kannst du Profile anlegen, duplizieren, umbenennen, löschen, exportieren und importieren. Importiere nur Profile, deren Herkunft du kennst, und prüfe vor dem Verbinden die Pins.

Unter **Einstellungen** (Zahnrad): Arduino-Typ (je Profil), Failsafe-Zeit, Spalten, Kachelhöhe, automatisches Verbinden, Passwort.

Weitere Knöpfe: **Log** zeigt die Kommunikation mit dem Arduino, **Sonne/Mond** wechselt das Design, **F11** schaltet auf Vollbild.

Alle Einstellungen stehen in `config.json`:

- Windows: `%LOCALAPPDATA%\MegaIO\MegaIO\`
- Linux: `~/.config/MegaIO/`

**Kleine Bildschirme** (z. B. 7 Zoll): Die Kopfleiste zeigt dann nur Symbole oder wird zweizeilig, die Kacheln rutschen in weniger Spalten (dein Raster bleibt gespeichert), und hohe Fenster lassen sich rollen.

![Kleiner Bildschirm](bilder/klein.png)

## 9. I²C-Geräte: Displays, RFID, Uhr

| Gerät | Übliche Adresse |
|---|---|
| LCD HD44780 mit I²C-Adapter, 4×20 oder 2×16 | 0x27 oder 0x3F |
| OLED 128×64 (SSD1306 / SSD1315) | 0x3C oder 0x3D |
| RFID/NFC-Leser PN532 (Schalter am Modul auf I²C) | 0x24 |
| Uhr DS3231 | 0x68 |

**Anschluss:** VCC → die auf dem Modul angegebene Versorgung (LCD meist 5V, OLED und PN532 oft 3,3–5 V), GND → GND, SDA → D20 (Mega) bzw. A4 (Uno/Nano), SCL → D21 bzw. A5. Alle Geräte hängen parallel an diesen vier Leitungen.

In der App: **Bearbeiten** → **+** → **I²C-Gerät**. **Geräte suchen** zeigt die gefundenen Adressen (der Arduino muss verbunden sein).

![Display einrichten](bilder/display.png)

**Platzhalter** auf Displays: `{zeit}`, `{datum}`, `{karte}` und der Name eines Elements, z. B. `{Licht}`. Neben jeder Zeile steht, wie lang sie höchstens wird (z. B. 13/20). Zu lange Zeilen werden abgeschnitten, außer **Lauftext** ist angehakt. Auf LCDs schiebt der Arduino den Lauftext selbst (Platz: 120 Zeichen bei 2×16, 78 bei 4×20). Längere Lauftexte und Lauftexte auf dem OLED kommen von der App und laufen nur bei bestehender Verbindung.

**Ohne App weiter anzeigen** (je Display, vorgegeben an): Der Text bleibt stehen, wenn die App zu ist. `{zeit}` und `{datum}` laufen mit der DS3231 weiter; ohne gültige Uhr erscheinen Striche. Werte, die nur die App kennt, werden zu „-“. Nach einem Stromausfall oder Neustart des Arduino bleibt das Display leer, bis die App wieder verbunden war. Ohne Haken zeigt das Display „Keine Verbindung“.

Der **RFID-Leser** zeigt aufgelegte Karten an. Kartennummern lassen sich kopieren und sind kein sicherer Schlüssel.

## 10. Logik und Timer

Klicke oben auf **Logik** (nur Admin). Es öffnet sich ein eigenes Fenster, in dem du Steuerungen aus Bausteinen wie in einem Funktionsplan (FUP) baust. Die Logik **läuft auf dem Arduino**, auch ohne PC, und startet nach dem Einschalten von selbst.

![Logik-Fenster](bilder/logik.png)

**So gehst du vor**

1. Lege zuerst im Hauptfenster die Elemente an (Eingänge, Ausgänge).
2. Ziehe links eine **Vorlage** (z. B. Treppenlicht) oder einen Baustein in ein Netzwerk. Ein Klick fügt ihn in das gewählte Netzwerk ein.
3. Wähle im Baustein rechts das Element und die Werte (z. B. die Zeit PT).
4. Ziehe vom Ausgang **Q** eines Bausteins auf einen Eingang.
5. **Übernehmen** (Strg+S) überträgt das Programm. Ist die App verbunden, leuchten aktive Signale grün.

**Verbindungen:** Ein verbundenes Ende am Eingang anfassen und auf einen anderen Eingang ziehen = umhängen, auf einen anderen Ausgang = andere Quelle, ins Leere = löschen. Leitung anklicken und **Entf** löscht sie ebenfalls. Ein Klick auf einen verbundenen Eingang negiert ihn. Ein Rechtsklick öffnet ein Menü.

**Netzwerke** haben Titel und Kommentar, lassen sich einklappen, verschieben, kopieren und löschen und werden von oben nach unten abgearbeitet. Leitungen bleiben innerhalb eines Netzwerks. Signale gelangen mit **Merkern** ins nächste: „Merker =“ schreibt (je Merker nur einmal), „Merker lesen“ liest.

| Gruppe | Bausteine |
|---|---|
| Eingänge | Eingang, Software-Eingang, Ausgang lesen, Merker lesen, Vergleicher (GT / LT mit Hysterese), Zeitschaltuhr |
| Bitverknüpfung | AND, OR, XOR |
| Flipflops / Flanken | SR (SET1 vorrangig), RS (RESET1 vorrangig), Stromstoß mit T, R und S (R vor S), R_TRIG, F_TRIG |
| Zeiten / Zähler | TON, TOF, TP, BLINK, CTU |
| Zuweisungen | = Zuweisung (Ausgang folgt der Logik), S Setzen, R Rücksetzen (Kachel bleibt bedienbar), Merker = |

SR und RS verhalten sich wie in TwinCAT (IEC 61131-3). In Siemens TIA ist die Benennung umgekehrt: Dort ist beim „SR“ das Rücksetzen vorrangig.

| Taste | Wirkung |
|---|---|
| Strg+Z / Strg+Y | Rückgängig / Wiederholen |
| Strg+C / Strg+X / Strg+V | Kopieren / Ausschneiden / Einfügen (ohne gewählten Baustein: ganzes Netzwerk) |
| Strg+D | Duplizieren |
| Strg+A, Strg+Klick, Rahmen ziehen | Mehrere Bausteine wählen |
| Entf, Pfeiltasten, Esc | Löschen, verschieben, Auswahl aufheben |
| Strg+N / Strg+S / Strg+W | Neues Netzwerk / Übernehmen / Fenster schließen |

**Gut zu wissen**

- **Läuft ohne PC weiter** (je Ausgangsbaustein, vorgegeben an): Ohne Haken gilt bei getrennter Verbindung der Failsafe des Elements.
- Mega: bis zu 64 Bausteine, Uno und Nano: bis zu 20.
- Beim Verbinden vergleicht die App das Programm. Ist auf dem Arduino ein anderes gespeichert, fragt sie nach; ersetzen darf es nur ein Admin.
- Ein Profil ohne Logik löscht beim Übernehmen das Programm auf dem Arduino.
- **Zeitschaltuhr:** braucht eine Uhr **DS3231** am I²C-Bus. Die App stellt sie beim Verbinden nach dem PC, auch nach einer Sommer-/Winterzeit-Umstellung. Ohne gültige Uhr bleibt der Baustein aus.
- **Batterie:** Viele DS3231-Module laden die Knopfzelle. Dann darf nur ein Akku (LIR2032) hinein, keine CR2032.

## 11. Software-Eingänge

Ein **Software-Schalter** oder **Software-Taster** (**+** → **Eingang** → Art) ist eine Kachel ohne Pin und Kabel, wie eine BOOL-Variable, die eine Visualisierung schreibt. In der Logik liest du ihn mit dem Baustein **Software-Eingang**. Je Profil sind 16 möglich.

- Der Zustand liegt auf dem Arduino. Beim Verbinden stellt die App den Schalter wieder her (abschaltbar), der Taster ist AUS.
- Ist die App weg, gilt beim Schalter sein Failsafe, der Taster ist immer FALSE.
- „Ein“ als Failsafe gilt auch, wenn der Arduino ohne PC eingeschaltet wird. „Unverändert“ hält nur, solange der Arduino Strom hat.

## 12. Treiberpakete für weitere Module

> **Achtung: Das funktioniert möglicherweise nicht.** Der Code aus einem Paket wird in die Firmware eingebaut. Sie lässt sich dann vielleicht nicht übersetzen, oder der Arduino bleibt hängen – dann wirken auch Failsafe und Logik nicht mehr. Nimm nur Pakete aus vertrauenswürdiger Quelle und teste zuerst ohne gefährliche Lasten.

Nur für den **Mega 2560**. Ein Paket liefert 1–4 **Messwerte** (nur lesen: keine Ausgänge, nicht in der Logik). Die Werte erscheinen auf einer Kachel und lassen sich mit `{Name}` auf Displays anzeigen.

1. **Einstellungen** → **Treiberpakete …** → **Paket importieren …** (oder das mitgelieferte Beispiel „DS3231 Temperatur“).
2. **Firmware mit Treibern aufspielen …**. MegaIO übersetzt die Firmware selbst; den Compiler bringt der Installer mit.
3. **Bearbeiten** → **+** → **I²C-Gerät** → **Zusatzmodul**, Treiber, Messwert und Adresse wählen.

Geht etwas schief: **Treiberpakete …** → **Ohne Treiber aufspielen** bringt die normale Firmware zurück. Nach einem MegaIO-Update spielst du die Firmware neu auf; die Treiber werden dabei wieder eingebaut. Startet ein Treiber nicht, versucht MegaIO es erst beim nächsten Verbinden oder nach dem Bearbeiten wieder. Pakete liegen auf diesem PC und sind nicht im Profil-Export enthalten.

**Eigenes Paket:** Eine normale Arduino-Bibliothek allein reicht nicht. Ein Paket ist eine ZIP-Datei (höchstens 4 MB, 200 Dateien) mit:

- `treiber.json`: `id` (a–z, 0–9, _; höchstens 16), `name`, `version`, `info`, `adresse` (z. B. `"0x68"`), `werte` (Liste aus `name`, `einheit`, `faktor`, `stellen`)
- `treiber.cpp`: die Anbindung, siehe `firmware/MegaIO/megaio_treiber.h`
- bei Bedarf die Quelltexte der Bibliothek (die Ordner `examples`, `extras`, `test`, `docs` werden nicht übersetzt)

Als Vorlage dient `examples/treiber/ds3231_temperatur`. Verfügbar sind der Arduino-Kern, `Wire` und `SPI`. Werte sind ganze Zahlen von −32768 bis 32767; Nachkommastellen entstehen durch den Faktor.

## 13. Heltec WiFi LoRa 32: Funk und eingebautes OLED

Das Heltec WiFi LoRa 32 (ESP32-S3) kann alles, was die anderen Boards können, und zusätzlich funken. Gebaut und getestet ist der **V3**. Der **V4** ist nur vorbereitet („ungetestet“) und hat in MegaIO keinen Funk.

**Einrichten.** In den Einstellungen als Arduino-Typ „Heltec WiFi LoRa 32 V3“ wählen und **Firmware aufspielen …** klicken. Meldet das Aufspielen keinen Kontakt, hältst du am Board **PRG** gedrückt, tippst **RST** an und lässt erst dann PRG los. Wechselst du Port oder Board-Typ, trennt die App die Verbindung selbst.

**Pins.** Die Pinnummer ist die GPIO-Nummer. Die App bietet nur die freien Pins der Stiftleisten an (V3: 2–7, 19, 20, 33–35, 38–42, 47, 48). Analog geht nur auf GPIO2–7, PWM auf höchstens 8 Pins gleichzeitig. GPIO35 ist die weiße LED des Boards.

**Eingebautes OLED.** Es hat die Adresse **127** und braucht keine Verkabelung. Lege ein OLED-Element mit dieser Adresse an. Wie bei jedem Display setzt du Textzeilen mit Platzhaltern wie `{zeit}`; ziehst du die Platzhalter aus der Leiste in die Zeile, geht es ohne Tippen.

> Zustände von Ein- und Ausgängen und Software-Schaltern zeigt das Heltec auch ohne App selbst an (Texte bis 8 Zeichen, höchstens 14 verschiedene Elemente). Analogwerte, Dimmer und Karten zeigen dann „-“.

### Funk (LoRa)

Der Funk arbeitet auf 868,0–868,6 MHz mit höchstens 14 dBm. Die Firmware erlaubt 1 % Sendezeit, gerechnet über eine Stunde (höchstens 36 s Funkzeit je Stunde). Die Verantwortung für die Regeln deines Landes bleibt bei dir.

> **Nie ohne Antenne senden.** Der Funkbaustein kann sonst Schaden nehmen. Deshalb sendet das Board erst nach dem Einrichten, und die App verlangt zuerst den Haken „Antenne ist angeschlossen“.

1. Auf beiden Boards eine Antenne anschließen.
2. In der Kopfleiste auf **Funk** klicken (nur bei Boards mit Funk sichtbar, nur als Admin).
3. Haken „Antenne ist angeschlossen“ setzen, auf beiden Boards **dieselben** Werte einstellen und **Einschalten** klicken. Unter jedem Feld steht, was es bewirkt.
4. Unten eine Nachricht tippen und **Senden** klicken. Gesendetes steht mit →, Empfangenes mit ← samt Signalstärke im Fenster. Zum Empfangen musst du nichts tun, solange der Funk an ist.

Beim Schließen des Fensters, bei Failsafe und beim Trennen ist der Funk aus. Ausnahme: Hat die gespeicherte Logik Funk-Bausteine, bleibt er (nur für diese Bausteine) an.

### Funk in der Logik

In der Logik gibt es die Gruppe **Funk** (nur bei Boards mit Funk):

| Baustein | Wirkung |
|---|---|
| **LoRa Senden** | Sendet bei jeder steigenden Flanke am Eingang sein Stichwort. |
| **LoRa Empfang** | Ausgang ist TRUE, wenn das Stichwort empfangen wurde, und bleibt danach für die einstellbare Haltezeit TRUE. |
| **Anzeige** | Schreibt eine Zeile eines Displays: bei TRUE den Text „wenn TRUE“, bei FALSE den Text „wenn FALSE“. |

*Beispiel: Taster am Sender, LED und Text am Empfänger.*

- **Sender:** Software-Taster „Taste“ → *Software-Eingang* → *LoRa Senden* (Stichwort `Taste1`). Dasselbe Signal kann auch eine *Anzeige* mit „Sende Taste1“ ansteuern.
- **Empfänger:** *LoRa Empfang* (Stichwort `Taste1`, Haltezeit 2 s) → *= Zuweisung* auf die LED (GPIO35) und → *Anzeige* mit „Signal empfangen!“ / „warte auf Signal“.
- Auf beiden Boards dieselbe Funkeinstellung. Sie kommt aus dem Funk-Fenster; mit **Für die Logik speichern** legst du sie auf dem Board ab. Beim Übertragen der Logik speichert die App sie ebenfalls und fragt nach der Antenne.

Wichtig zu wissen:

- Das **Stichwort** ist nicht geheim und nicht geschützt: Gesendet wird nur ein Kurzzeichen davon, und jeder, der es kennt, kann es senden. **Nicht für Sicherheitsfunktionen verwenden.** Groß-/Kleinschreibung ist egal, höchstens 40 Zeichen.
- Die Logik funkt nach dem Einschalten von selbst, auch ohne PC.
- Die **Anzeige** besitzt ihre Zeile: Lass sie im Display-Element leer, sonst meldet die App einen Fehler. Es zählen nur Zeichen ohne Umlaute, höchstens 21. Das eingebaute OLED startet dafür von selbst; andere Displays erst, wenn die App verbunden ist. Jede Anzeige belegt 5 der 64 Baustein-Plätze.
- Sind zu viele Sendungen schnell hintereinander nötig, kann die Sendezeit der Stunde aufgebraucht sein. Dann wird erst wieder gesendet, wenn das Budget nachgelaufen ist.

## 14. Wenn etwas nicht geht

| Problem | Das hilft |
|---|---|
| Kein Port in der Liste | Anderes USB-Kabel (manche laden nur), anderen USB-Anschluss. Bei Nachbau-Boards fehlt oft der Treiber für den USB-Chip (CH340). Linux: Gruppe `dialout`. |
| Verbinden schlägt fehl | Seriellen Monitor und Arduino IDE schließen (der Port kann nur einmal offen sein). Firmware aufspielen. |
| „Anderer Arduino-Typ“ | In den Einstellungen den richtigen Typ für das Profil wählen. |
| Firmware aufspielen schlägt fehl | Typ und Port prüfen, Kabel direkt am PC anstecken, nichts an D0/D1 angeschlossen haben. |
| Relais schaltet verkehrt herum | **Logik invertieren** beim Element einschalten. |
| Eingang flattert oder zeigt Zufallswerte | **Pull-up** einschalten oder einen Widerstand gegen GND verwenden. |
| Display bleibt leer | **Geräte suchen**, Adresse prüfen, Kontrastregler auf der Rückseite des LCD drehen. |
| Zeitschaltuhr schaltet nicht | DS3231 anschließen und einmal verbinden, damit die Uhr gestellt wird. |
| Heltec: Funk geht nicht | Antenne angeschlossen? Auf beiden Boards dieselbe Frequenz, Bandbreite, Spreizfaktor und Kodierrate einstellen. Stichwort in Sender und Empfänger gleich geschrieben? Bei vielen schnellen Sendungen kann die Sendezeit der Stunde aufgebraucht sein. |
| Heltec: Aufspielen meldet keinen Kontakt | PRG gedrückt halten, RST antippen, dann PRG loslassen, und noch einmal versuchen. Anderes USB-Kabel (Datenkabel). |
| Altes Symbol in der Taskleiste | Verknüpfung lösen und neu anheften; Windows merkt sich Symbole zwischen. |

Fehler und Wünsche kannst du auf GitHub unter **Issues** melden. Schreib dazu, welche Version und welchen Arduino du verwendest.
