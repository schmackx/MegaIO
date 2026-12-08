# Fremde Software im Installer

Der eigene Quelltext von MegaIO steht unter der [MIT-Lizenz](LICENSE). Der Windows-Installer enthält zusätzlich die folgenden Programme und Bibliotheken. Für sie gelten ihre eigenen Lizenzen; die Texte liegen im Ordner [`licenses`](licenses) und nach der Installation im Programmordner.

| Bestandteil | Version | Lizenz | Lizenztext | Quelltext |
|---|---|---|---|---|
| Qt (über PySide6) | 6.12.1 | GNU LGPL 3.0 | [LGPL-3.0](licenses/LGPL-3.0.txt), [GPL-3.0](licenses/GPL-3.0.txt) | <https://download.qt.io/official_releases/qt/6.12/> |
| PySide6 und Shiboken6 | 6.12.1 | GNU LGPL 3.0 | wie Qt | <https://code.qt.io/cgit/pyside/pyside-setup.git/>, <https://download.qt.io/official_releases/QtForPython/> |
| Python | 3.13.5 | PSF-Lizenz (mit den Lizenzen der enthaltenen Bibliotheken) | [Python](licenses/Python-3.13.txt) | <https://www.python.org/downloads/source/> |
| avrdude | 8.0 (Arduino-Paket 8.0.0-arduino1) | GNU GPL 2.0 oder neuer | [GPL-2.0](licenses/GPL-2.0.txt) | <https://github.com/avrdudes/avrdude/tree/v8.0>, <https://github.com/arduino/avrdude-build-script> |
| avr-gcc | 7.3.0 (Arduino-Paket 7.3.0-atmel3.6.1-arduino7) | GNU GPL 3.0 mit GCC Runtime Library Exception | [GPL-3.0](licenses/GPL-3.0.txt), [Ausnahme](licenses/GCC-Runtime-Library-Exception-3.1.txt) | <https://github.com/arduino/toolchain-avr>, <https://gcc.gnu.org/releases.html> |
| GNU Binutils (avr) | 2.26 | GNU GPL 3.0 | [GPL-3.0](licenses/GPL-3.0.txt) | <https://github.com/arduino/toolchain-avr>, <https://ftp.gnu.org/gnu/binutils/> |
| avr-libc | 2.0.0 | modifizierte BSD-Lizenz | [avr-libc](licenses/avr-libc.txt) | <https://github.com/avrdudes/avr-libc> |
| esptool (nur für die Heltec-Boards) | 5.3.0 (Paket esp32 3.3.10) | GNU GPL 2.0 oder neuer | [GPL-2.0](licenses/GPL-2.0.txt) | <https://github.com/espressif/esptool> |
| arduino-esp32 und ESP-IDF (in den Heltec-`.bin`-Dateien) | 3.3.10 | GNU LGPL 2.1 oder neuer, Apache 2.0 | [LGPL-2.1](licenses/LGPL-2.1.txt), [Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0) | <https://github.com/espressif/arduino-esp32>, <https://github.com/espressif/esp-idf> |
| RadioLib (in der Heltec-V3-Firmware) | 7.7.1 | MIT | <https://github.com/jgromes/RadioLib/blob/master/LICENSE> | <https://github.com/jgromes/RadioLib> |
| Arduino AVR Boards (Kern, Wire, SPI) | 1.8.8 | GNU LGPL 2.1 oder neuer | [LGPL-2.1](licenses/LGPL-2.1.txt) | <https://github.com/arduino/ArduinoCore-avr/tree/1.8.8> |

Hinweise:

- **Qt und PySide6** sind als eigene DLL-Dateien im Ordner `_internal` abgelegt. Du darfst sie durch eigene, passende Versionen ersetzen.
- **avrdude und der Compiler** werden von MegaIO nur als eigenständige Programme aufgerufen.
- **Die Firmware** (`firmware/MegaIO`) steht unter der MIT-Lizenz. Die fertig übersetzten `.hex`-Dateien enthalten außerdem Teile des Arduino-Kerns (LGPL 2.1) und der avr-libc. Der vollständige Quelltext zum Neuübersetzen liegt in diesem Repository.
- Das Programm wurde mit [PyInstaller](https://pyinstaller.org) gepackt und der Installer mit [Inno Setup](https://jrsoftware.org/isinfo.php) gebaut.
- Arduino ist eine Marke der Arduino S.r.l. Siemens, TIA Portal, Beckhoff und TwinCAT sind Marken ihrer Inhaber. MegaIO steht mit keiner dieser Firmen in Verbindung.
