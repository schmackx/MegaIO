# Serielles Protokoll

Zeilenweise Text mit 115200 Baud. Die App wartet auf `READY MEGAIO <Firmware> <MEGA|UNO|NANO>` (Antwort auf `HELLO`).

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
| `ERR text` | Fehler |

Wer das Protokoll ändert, passt Firmware, `app/serial_link.py`, `tools/sim_mega.py` und diese Datei gemeinsam an und erhöht `FW_VERSION` und `FIRMWARE_VERSION`.
