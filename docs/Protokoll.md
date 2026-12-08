# Serielles Protokoll

Zeilenweise Text mit 115200 Baud. Die App wartet auf `READY MEGAIO <Firmware> <MEGA|UNO|NANO|HELTEC3|HELTEC4>` (Antwort auf `HELLO`).

Test im Seriellen Monitor der Arduino IDE (115200 Baud, „Neue Zeile“): `HELLO` gibt z. B. `READY MEGAIO 7 MEGA` zurück.

## App → Arduino

| Befehl | Bedeutung |
|---|---|
| `HELLO`, `PING`, `GET` | Anmelden, Lebenszeichen, alle Zustände melden |
| `TIMEOUT ms`, `RESET`, `SAFE` | Failsafe-Zeit, Pins freigeben, in den Failsafe schalten |
| `MODE p OUT lvl`, `MODE p IN\|INPU\|AIN\|NONE` | Pin einrichten |
| `SET p 0\|1`, `PWM p 0..255`, `PULSE p ms lvl` | Ausgang schalten |
| `FS p -1\|0\|1` | Failsafe eines Pins (-1 = unverändert) |
| `I2C SCAN` | I²C-Adressen suchen |
| `DSP adr LCD sp z\|OLED\|OFF\|KEEP` | Display einrichten |
| `TXT adr zeile text` | Displayzeile, ein Byte je Zeichen: 0x80–0x87 Uhrzeit, 0x88–0x91 Datum aus der DS3231, 0xA0–0xFE Zeichen eines Werts der App |
| `SCS adr ms`, `SCR adr zeile länge ab text` | Lauftext (ab Firmware 7, nur LCD), in Teilstücken |
| `NFC adr\|OFF` | RFID-Leser |
| `DRV USE nr id adr` | Treiberpaket starten (ab 7), `nr` 0–3 |
| `VI nr 0\|1` | Software-Eingang (ab 6) |
| `LG INFO`, `LG CLR`, `LG B nr <32 Hexzeichen>`, `LG END anzahl crc`, `LG MON 0\|1` | Logik übertragen; jede Zeile erst nach der Bestätigung senden. Aufbau eines Bausteins: `app/logic.py` |
| `CLK`, `CLK SET jj mm tt hh mi ss` | Uhr DS3231 lesen und stellen |
| `LORA CFG kHz bw sf cr dBm` | Funk einrichten (nur Heltec V3, ab 8): 868000–868600 kHz, bw 125/250/500 kHz, sf 5–12, cr 5–8, höchstens 14 dBm. Vorher wird nie gesendet |
| `LORA SAVE kHz bw sf cr dBm` | (ab 9) wie `CFG`, speichert die Werte zusätzlich im EEPROM-Ersatz hinter den Bausteinen (10 Byte). Nur das benutzt die Logik zum Starten des Funks |
| `LORA LISTEN 0\|1`, `LORA TX text`, `LORA OFF`, `LORA INFO` | Empfang an/aus, Text senden (1–120 Zeichen; 1 % Sendezeit, gerechnet über eine Stunde: höchstens 36 s Funkzeit je Stunde, ab 12), Funk aus, Zustand abfragen |

## Arduino → App

| Meldung | Bedeutung |
|---|---|
| `READY MEGAIO ver board`, `PONG` | Anmeldung, Lebenszeichen |
| `S p v`, `P p v` | Zustand eines Ausgangs (digital, PWM) |
| `IN p v`, `A p v` | Eingang digital, analog |
| `FAILSAFE`, `END` | Failsafe ausgelöst, Ende der Zustandsliste |
| `I2C adr`, `I2C END`, `I2COK adr 0`, `I2CERR adr 0` | I²C-Suche und -Geräte |
| `CARD uid` | RFID-Karte |
| `DRVOK nr`, `DRVERR nr`, `DV nr wert zahl\|-` | Treiberpakete; die normale Firmware antwortet immer `DRVERR` |
| `VM maske` | Software-Eingänge |
| `LG INFO läuft anzahl crc max`, `LG OK x`, `LG ERR text`, `LV hex` | Logik |
| `CLOCK datum zeit gültig`, `CLOCK NONE` | Uhr |
| `LORA OK`, `LORA ERR text`, `LORA INFO bereit hört kHz bw sf cr dBm` | Funk eingerichtet, Fehler, Zustand |
| `LORA RX rssi snr10 text`, `LORA TXOK ms`, `LORA WAIT ms` | Empfangen (SNR in Zehntel dB), gesendet (Sendezeit), Sendepause läuft noch |
| `ERR text` | Fehler |

## Heltec WiFi LoRa 32 (ESP32-S3)

- Pinnummer = GPIO-Nummer; die Firmware lässt nur die freien Pins der Stiftleisten zu (Liste in `app/boards.py` und `MegaIO.ino`, beide gleich halten). Analog nur auf ADC1-Pins, Werte 0..1023; PWM höchstens 8 Pins gleichzeitig.
- Das eingebaute OLED hat die I²C-Adresse **127** (eigener Bus, Vext wird eingeschaltet); `I2C SCAN` meldet sie immer. `DSP 127 OLED` und `TXT` wie bei jedem OLED.
- Der Funk (`LORA …`) gibt es nur beim V3. Nach `RESET`, `SAFE`/Failsafe und Trennen ist er aus – **außer** die laufende Logik hat Funk-Bausteine: dann geht er mit der gespeicherten Einstellung (`LORA SAVE`) wieder an (nur Empfang; gesendet wird nur von den Bausteinen).
- Anzeige-Baustein (ab 10, nur Heltec): Code 25 `Anzeige` (`pin` = Display-Adresse, `flags` = Zeile 0..7, ein Eingang, `a` = Nummer des ersten Textdatensatzes) und Code 26 Textdaten (15 Byte Text ab Byte 1, mit 0 aufgefüllt). Je Anzeige 4 Textdatensätze am Ende des Programms: Text TRUE = `a`,`a+1`, Text FALSE = `a+2`,`a+3`. Die Firmware schreibt die Zeile bei jedem Durchlauf neu, wenn sie abweicht; die Zeile gehört dann der Logik. Das eingebaute OLED (127) wird beim Start der Logik selbst eingerichtet (mit `keep`).
- Funk-Bausteine (ab 9, nur V3, sonst `LG ERR Baustein`): Code 23 `LoRa Empfang` (`a` = Stichwort-Hash, `b` = Haltezeit in ms, 50..3 600 000, kein Eingang) und Code 24 `LoRa Senden` (`a` = Hash, ein Eingang, steigende Flanke sendet). Das Stichwort geht als Text `#` + 8 Hex-Ziffern (FNV-1a 32 Bit, kleingeschrieben, `app/logic.py: lora_hash`) über die Luft; es gibt keine Authentifizierung. Ohne gespeicherte Funk-Einstellung bleibt der Funk aus.
- Die Logik liegt im Flash (EEPROM-Ersatz) und wird erst bei `LG CLR` und `LG END` geschrieben.

Wer das Protokoll ändert, passt Firmware, `app/serial_link.py`, `tools/sim_mega.py` und diese Datei gemeinsam an und erhöht `FW_VERSION` und `FIRMWARE_VERSION`.
