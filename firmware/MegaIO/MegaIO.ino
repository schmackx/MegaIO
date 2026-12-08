/*
  MegaIO Firmware – Arduino Mega 2560, Uno, Nano und Heltec WiFi LoRa 32 V3/V4 (ESP32-S3)
  Wird von der MegaIO-Desktop-App per USB (115200 Baud) gesteuert.
  Die Pin-Belegung kommt komplett aus der App, hier ist nichts fest verdrahtet.

  Protokoll (eine Zeile pro Befehl, '\n' am Ende):
    HELLO                 -> READY MEGAIO <version> <MEGA|UNO|NANO|HELTEC3|HELTEC4>
    PING                  -> PONG          (Heartbeat)
    RESET                 alle Pins freigeben (hochohmig)
    SAFE                  Failsafe sofort anwenden
    TIMEOUT <ms>          Failsafe-Zeit, 0 = aus
    MODE <p> OUT <lvl>    Ausgang, Startpegel 0/1 (glitchfrei)
    MODE <p> IN|INPU|AIN  Eingang / Eingang mit Pull-up / Analogeingang
    MODE <p> NONE         Pin freigeben
    SET <p> <0|1>         Ausgang schalten
    PWM <p> <0..255>      PWM-Wert (nur PWM-Pins des Boards)
    PULSE <p> <ms> <lvl>  Pegel lvl für ms, danach Gegenpegel
    FS <p> <-1|0|1>       Failsafe-Pegel (-1 = unverändert)
    GET                   alle Zustände melden, dann END
    VI <nr 0..15> <0|1>   Software-Eingang setzen -> VM <maske>  (bleibt bei RESET erhalten)

  I2C (SDA/SCL, Adressen dezimal):
    I2C SCAN              Geräte suchen -> I2C <adr> ..., I2C END
    DSP <adr> LCD <sp> <z>  HD44780-Display mit PCF8574 einrichten
    DSP <adr> OLED        OLED 128x64 (SSD1306/SSD1315), 21 Zeichen x 8 Zeilen
    DSP <adr> OFF         Display nicht mehr beschreiben
    DSP <adr> KEEP        bei Verbindungsverlust den Text stehen lassen
    TXT <adr> <zeile> <text>   Sonderzeichen: 0x80..0x87 Uhrzeit, 0x88..0x91 Datum (aus der DS3231),
                          0xA0..0xFE Teil eines Werts der App (ohne App "-")
    NFC <adr>|OFF         PN532-Leser abfragen

  Logik (Funktionsbausteine, laufen ohne PC weiter, gespeichert im EEPROM):
    LG INFO               -> LG INFO <läuft> <anzahl> <crc> <maximal>
    LG CLR                Programm löschen, seine Pins freigeben -> LG OK C
    LG B <nr> <32 hex>    Baustein speichern -> LG OK <nr>   (erst nach CLR, auf Antwort warten)
    LG END <anzahl> <crc> prüfen, speichern, starten -> LG OK E
    LG MON <0|1>          Zustände der Bausteine melden -> LV <hex>

  Uhr (DS3231 auf Adresse 104):
    CLK                   -> CLOCK <jjjj-mm-tt> <hh:mm:ss> <gültig>  bzw. CLOCK NONE
    CLK SET <jj> <mm> <tt> <hh> <mi> <ss>

  Funk (nur Heltec V3; sendet erst nach CFG, nur 868,0..868,6 MHz, <= 14 dBm, 1 % Sendezeit):
    LORA CFG <kHz> <bw kHz> <sf> <cr 5..8> <dBm>  -> LORA OK
    LORA LISTEN <0|1> | LORA TX <text> | LORA OFF | LORA INFO
    Meldungen: LORA RX <rssi> <snr*10> <text>, LORA TXOK <ms>, LORA WAIT <ms>, LORA ERR <text>, LORA INFO ...

  Meldungen an die App:
    S <p> <0|1>   digitaler Ausgangszustand
    P <p> <v>     PWM-Wert
    IN <p> <0|1>  digitaler Eingang (entprellt)
    A <p> <v>     Analogwert 0..1023
    FAILSAFE      Failsafe wurde ausgelöst
    VM <maske>    Software-Eingänge (Bit je Eingang)
  Treiberpakete (nur in einer Firmware, die die App mit Paketen übersetzt hat):
    DRV USE <nr 0..3> <id> <adr>         Gerät einrichten -> DRVOK nr / DRVERR nr
    Meldungen: DV <nr> <wert> <zahl> (Messwert) bzw. DV <nr> <wert> - (nicht lesbar)
  Lauftext (nur LCD, der Arduino schiebt selbst, auch ohne App):
    SCS <adr> <ms>                       Zeit je Schritt
    SCR <adr> <zeile> <länge> <ab> <text>  Teilstück eines Lauftextes; "TXT" beendet ihn
    CARD <uid>    RFID-Karte gelesen (Hex)
    I2COK <adr> 0     Gerät antwortet
    I2CERR <adr> 0    Gerät antwortet nicht
    LG OK <x> / LG ERR <text>
    ERR <text>
*/

#include <Wire.h>
#ifdef MEGAIO_DRIVERS
  #include "megaio_treiber.h"  // zusätzliche I²C-Module aus Treiberpaketen
#endif
#ifdef ARDUINO_ARCH_ESP32
  // Helltec WiFi LoRa 32 (ESP32-S3): kein EEPROM und keine AVR-Header, dafür eigene Ersatzfunktionen unten
  #include <EEPROM.h>
  #include <SPI.h>
#else
  #include <avr/eeprom.h>
  #include <util/crc16.h>
#endif

#define FW_VERSION "12"

#ifdef ARDUINO_ARCH_ESP32
  #if defined(ARDUINO_HELTEC_WIFI_LORA_32_V4)
    #define BOARD_NAME "HELTEC4"
    #define BOARD_ID 4
  #else
    #define BOARD_NAME "HELTEC3"
    #define BOARD_ID 3
    #define MEGAIO_LORA 1  // V4 hat einen Sendeverstärker mit eigener Ansteuerung: dort bleibt Funk aus
  #endif
  #define LG_MAX 64
  #ifdef MEGAIO_LORA
    #include <RadioLib.h>
  #endif
#elif defined(ARDUINO_AVR_MEGA2560) || defined(ARDUINO_AVR_MEGA)
  #define BOARD_NAME "MEGA"
  #define BOARD_ID 0
  #define LG_MAX 64
#elif defined(ARDUINO_AVR_NANO)
  #define BOARD_NAME "NANO"
  #define BOARD_ID 2
  #define LG_MAX 20
#else
  #define BOARD_NAME "UNO"
  #define BOARD_ID 1
  #define LG_MAX 20
#endif
#define READY_LINE "READY MEGAIO " FW_VERSION " " BOARD_NAME

#ifdef ARDUINO_ARCH_ESP32
// Pinnummer = GPIO-Nummer. Nur die Pins der Stiftleisten, die frei sind (Stand: Heltec-Datenblätter V3.2 / V4 Rev 1.4).
// Gesperrt: GPIO0 (PRG, Boot), 1 (Akku), 36/37 (Vext, Akku-Schalter), 43/44 (USB-Seriell), 8..14 (LoRa),
// 15..18/21 (OLED, Quarz), 26, 45, 46 (Strapping/Flash) und beim V4 zusätzlich 2, 7 (Funkverstärker), 19/20 (USB), 38..42 (GNSS).
#ifdef ARDUINO_HELTEC_WIFI_LORA_32_V4
const uint8_t USABLE[] = { 3, 4, 5, 6, 33, 34, 35, 47, 48 };
const uint8_t ADC_PINS[] = { 3, 4, 5, 6 };
#else
const uint8_t USABLE[] = { 2, 3, 4, 5, 6, 7, 19, 20, 33, 34, 35, 38, 39, 40, 41, 42, 47, 48 };
const uint8_t ADC_PINS[] = { 2, 3, 4, 5, 6, 7 };
#endif
const uint8_t FIRST_ANALOG = 0;  // Analogkanal = GPIO-Nummer
const uint8_t NPINS = 49;
bool inList(const uint8_t *list, uint8_t n, int p) { for (uint8_t i = 0; i < n; i++) if (list[i] == p) return true; return false; }
const uint8_t PWM_MAX = 8;       // der ESP32-S3 hat 8 LEDC-Kanäle
#else
const uint8_t FIRST_ANALOG = A0;                        // Mega 54, Uno/Nano 14
const uint8_t NPINS = FIRST_ANALOG + NUM_ANALOG_INPUTS;  // Mega 70, Uno 20, Nano 22
#endif
enum : uint8_t { M_NONE = 0, M_OUT, M_IN, M_INPU, M_AIN };

uint8_t mode_[NPINS];
int8_t fs_[NPINS];
uint8_t val_[NPINS];
bool isPwm_[NPINS];
bool pulseOn_[NPINS];
uint8_t pulseRest_[NPINS];
unsigned long pulseStart_[NPINS];
unsigned long pulseDur_[NPINS];
uint8_t inRaw_[NPINS];
uint8_t inStable_[NPINS];
unsigned long inSince_[NPINS];
int aLast_[NPINS - FIRST_ANALOG];

unsigned long lastRx = 0;
unsigned long timeoutMs = 0;
unsigned long lastAnalog = 0;
bool fsActive = false;

#ifdef ARDUINO_ARCH_ESP32
char line_[192];  // Platz für Funknachrichten
#else
char line_[64];
#endif
uint8_t len_ = 0;

// Logik: Merkmale je Pin
const uint8_t PF_IN = 1, PF_SINK = 2, PF_ASSIGN = 4, PF_KEEP = 8, PF_REPORT = 64;  // Bit 4/5: Failsafe-Art
uint8_t lg_[NPINS];
bool pcPresent = false;  // false nach dem Start und nach einem Failsafe
uint16_t vin = 0;        // Software-Eingänge aus der App
const uint8_t VIN_COUNT = 16;

void reportVin() { Serial.print(F("VM ")); Serial.println(vin); }

#ifdef ARDUINO_ARCH_ESP32
bool validPin(int p) { return p >= 2 && p < NPINS && inList(USABLE, sizeof(USABLE), p); }
bool pwmPin(int p) { return validPin(p); }  // jeder freie GPIO kann PWM (LEDC)
bool digitalCapable(int p) { return true; }
bool isAnalogPin(int p) { return inList(ADC_PINS, sizeof(ADC_PINS), p); }
#else
bool validPin(int p) { return p >= 2 && p < NPINS; }  // 0/1 = USB-Seriell
bool pwmPin(int p) { return digitalPinHasPWM(p); }
// A6/A7 des Nano haben keinen digitalen Teil
bool digitalCapable(int p) { return p < NUM_DIGITAL_PINS; }
#define isAnalogPin(p) ((p) >= FIRST_ANALOG)
#endif

void report(const char *t, int p, int v) {
  Serial.print(t); Serial.print(' ');
  Serial.print(p); Serial.print(' ');
  Serial.println(v);
}

void err(const __FlashStringHelper *msg) { Serial.print(F("ERR ")); Serial.println(msg); }

// ================================================================== I2C
// Alles hier läuft in kleinen Häppchen: pro Durchlauf von loop() höchstens eine kurze
// Übertragung, damit Befehle, Impulse und Failsafe nie warten müssen.

// Schrift 5x7 für das OLED (ASCII 32..126)
const uint8_t FONT5X7[95 * 5] PROGMEM = {
  0x00,0x00,0x00,0x00,0x00, 0x00,0x00,0x5F,0x00,0x00, 0x00,0x07,0x00,0x07,0x00, 0x14,0x7F,0x14,0x7F,0x14,
  0x24,0x2A,0x7F,0x2A,0x12, 0x23,0x13,0x08,0x64,0x62, 0x36,0x49,0x55,0x22,0x50, 0x00,0x05,0x03,0x00,0x00,
  0x00,0x1C,0x22,0x41,0x00, 0x00,0x41,0x22,0x1C,0x00, 0x08,0x2A,0x1C,0x2A,0x08, 0x08,0x08,0x3E,0x08,0x08,
  0x00,0x50,0x30,0x00,0x00, 0x08,0x08,0x08,0x08,0x08, 0x00,0x60,0x60,0x00,0x00, 0x20,0x10,0x08,0x04,0x02,
  0x3E,0x51,0x49,0x45,0x3E, 0x00,0x42,0x7F,0x40,0x00, 0x42,0x61,0x51,0x49,0x46, 0x21,0x41,0x45,0x4B,0x31,
  0x18,0x14,0x12,0x7F,0x10, 0x27,0x45,0x45,0x45,0x39, 0x3C,0x4A,0x49,0x49,0x30, 0x01,0x71,0x09,0x05,0x03,
  0x36,0x49,0x49,0x49,0x36, 0x06,0x49,0x49,0x29,0x1E, 0x00,0x36,0x36,0x00,0x00, 0x00,0x56,0x36,0x00,0x00,
  0x00,0x08,0x14,0x22,0x41, 0x14,0x14,0x14,0x14,0x14, 0x41,0x22,0x14,0x08,0x00, 0x02,0x01,0x51,0x09,0x06,
  0x32,0x49,0x79,0x41,0x3E, 0x7E,0x11,0x11,0x11,0x7E, 0x7F,0x49,0x49,0x49,0x36, 0x3E,0x41,0x41,0x41,0x22,
  0x7F,0x41,0x41,0x22,0x1C, 0x7F,0x49,0x49,0x49,0x41, 0x7F,0x09,0x09,0x01,0x01, 0x3E,0x41,0x41,0x51,0x32,
  0x7F,0x08,0x08,0x08,0x7F, 0x00,0x41,0x7F,0x41,0x00, 0x20,0x40,0x41,0x3F,0x01, 0x7F,0x08,0x14,0x22,0x41,
  0x7F,0x40,0x40,0x40,0x40, 0x7F,0x02,0x04,0x02,0x7F, 0x7F,0x04,0x08,0x10,0x7F, 0x3E,0x41,0x41,0x41,0x3E,
  0x7F,0x09,0x09,0x09,0x06, 0x3E,0x41,0x51,0x21,0x5E, 0x7F,0x09,0x19,0x29,0x46, 0x46,0x49,0x49,0x49,0x31,
  0x01,0x01,0x7F,0x01,0x01, 0x3F,0x40,0x40,0x40,0x3F, 0x1F,0x20,0x40,0x20,0x1F, 0x7F,0x20,0x18,0x20,0x7F,
  0x63,0x14,0x08,0x14,0x63, 0x03,0x04,0x78,0x04,0x03, 0x61,0x51,0x49,0x45,0x43, 0x00,0x00,0x7F,0x41,0x41,
  0x02,0x04,0x08,0x10,0x20, 0x41,0x41,0x7F,0x00,0x00, 0x04,0x02,0x01,0x02,0x04, 0x40,0x40,0x40,0x40,0x40,
  0x00,0x01,0x02,0x04,0x00, 0x20,0x54,0x54,0x54,0x78, 0x7F,0x48,0x44,0x44,0x38, 0x38,0x44,0x44,0x44,0x20,
  0x38,0x44,0x44,0x48,0x7F, 0x38,0x54,0x54,0x54,0x18, 0x08,0x7E,0x09,0x01,0x02, 0x08,0x14,0x54,0x54,0x3C,
  0x7F,0x08,0x04,0x04,0x78, 0x00,0x44,0x7D,0x40,0x00, 0x20,0x40,0x44,0x3D,0x00, 0x00,0x7F,0x10,0x28,0x44,
  0x00,0x41,0x7F,0x40,0x00, 0x7C,0x04,0x18,0x04,0x78, 0x7C,0x08,0x04,0x04,0x78, 0x38,0x44,0x44,0x44,0x38,
  0x7C,0x14,0x14,0x14,0x08, 0x08,0x14,0x14,0x18,0x7C, 0x7C,0x08,0x04,0x04,0x08, 0x48,0x54,0x54,0x54,0x20,
  0x04,0x3F,0x44,0x40,0x20, 0x3C,0x40,0x40,0x20,0x7C, 0x1C,0x20,0x40,0x20,0x1C, 0x3C,0x40,0x30,0x40,0x3C,
  0x44,0x28,0x10,0x28,0x44, 0x0C,0x50,0x50,0x50,0x3C, 0x44,0x64,0x54,0x4C,0x44, 0x00,0x08,0x36,0x41,0x00,
  0x00,0x00,0x7F,0x00,0x00, 0x00,0x41,0x36,0x08,0x00, 0x08,0x04,0x08,0x10,0x08,
};

#if defined(ARDUINO_AVR_MEGA2560) || defined(ARDUINO_AVR_MEGA) || defined(ARDUINO_ARCH_ESP32)
  const uint8_t MAX_DISP = 4;
#else
  const uint8_t MAX_DISP = 2;
#endif
const uint8_t DISP_COLS = 21;
const uint8_t DISP_ROWS = 8;
enum : uint8_t { D_NONE = 0, D_LCD, D_OLED };

struct Display {
  uint8_t addr, type, cols, rows;
  uint8_t dirty;      // Bit je Zeile
  uint8_t row, col;   // Zeile, die gerade geschrieben wird
  bool busy;
  bool keep;          // ohne App den Text stehen lassen
  char text[DISP_ROWS][DISP_COLS];
};
Display disp_[MAX_DISP];

bool i2cOn = false;
uint8_t scanAddr = 0;  // 0 = keine Suche aktiv

// Zuletzt gelesene Zeit der DS3231: Sekunde, Minute, Stunde, Tag, Monat, Jahr (2-stellig)
uint8_t rtcNow[6];
bool clockValid = false;

bool isClockChar(char c) { return (uint8_t)c >= 0x80 && (uint8_t)c <= 0x91; }

// Zeichen i aus "hh:mm:ss" (0..7) bzw. "tt.mm.20jj" (8..17)
char clockChar(uint8_t i) {
  static const uint8_t field[18] PROGMEM = { 2, 2, 9, 1, 1, 9, 0, 0, 3, 3, 8, 4, 4, 8, 6, 7, 5, 5 };
  uint8_t f = pgm_read_byte(field + i);
  if (f == 9) return ':';
  if (f == 8) return '.';
  if (f == 6) return '2';
  if (f == 7) return '0';
  if (!clockValid) return '-';
  bool tens = i + 1 < 18 && pgm_read_byte(field + i + 1) == f;
  return (char)('0' + (tens ? rtcNow[f] / 10 : rtcNow[f] % 10));
}

char shownChar(char c) {
  if ((uint8_t)c >= 0xA0) return (char)(c & 0x7F);
  return isClockChar(c) ? clockChar((uint8_t)c - 0x80) : c;
}

#ifdef ARDUINO_ARCH_ESP32
// Zustände, die der Arduino selbst anzeigt (auch ohne App): Zeichen 0x92..0x9F im Displaytext stehen für Eintrag 0..13.
// Ein Eintrag belegt so viele Zeichen nebeneinander, wie sein längster Text hat; "DVT n art pin inv an|aus" richtet ihn ein.
const uint8_t DV_MAX = 14, DV_LEN = 8;
struct DVal { uint8_t kind, pin, inv; char on[DV_LEN + 1], off[DV_LEN + 1]; };  // kind 0 = frei, 1 = Pin, 2 = Software-Eingang
DVal dval_[DV_MAX];
uint8_t dvPrev[DV_MAX];

bool isDvChar(char c) { return (uint8_t)c >= 0x92 && (uint8_t)c <= 0x9F; }

// 0 = aus, 1 = an, 2 = unbekannt
uint8_t dvState(const DVal &e) {
  if (e.kind == 2) return ((vin >> e.pin) & 1) ^ e.inv;
  if (e.kind != 1 || e.pin >= NPINS) return 2;
  if (mode_[e.pin] == M_OUT) return (val_[e.pin] > 0) ^ e.inv;
  if (mode_[e.pin] == M_IN || mode_[e.pin] == M_INPU) return (inStable_[e.pin] ? 1 : 0) ^ e.inv;
  return 2;
}

// Zeichen von Eintrag n an der Stelle (Zeile, Spalte); idx = wievieltes Zeichen des Eintrags
char dvChar(const char *row, uint8_t col) {
  uint8_t n = (uint8_t)row[col] - 0x92, idx = 0;
  while (idx < col && row[col - 1 - idx] == row[col]) idx++;
  const DVal &e = dval_[n];
  uint8_t st = dvState(e);
  if (st == 2) return '-';
  size_t w = max(strlen(e.on), strlen(e.off));
  if (!w) return ' ';
  const char *t = st ? e.on : e.off;
  idx %= w;
  return idx < strlen(t) ? t[idx] : ' ';
}

void dvalClear() { memset(dval_, 0, sizeof(dval_)); memset(dvPrev, 0, sizeof(dvPrev)); }

char cellChar(const Display &d) {
  const char *row = d.text[d.row];
  return isDvChar(row[d.col]) ? dvChar(row, d.col) : shownChar(row[d.col]);
}
#endif

#ifdef ARDUINO_ARCH_ESP32
// Das eingebaute OLED hängt an einem eigenen Bus (GPIO17/18, Reset 21, Strom über Vext = GPIO36, LOW = an).
// Es hat in der App die Adresse 127 und wird wie jedes andere Display mit "DSP 127 OLED" eingerichtet.
const uint8_t OB_ADDR = 127, OB_SDA = 17, OB_SCL = 18, OB_RST = 21, OB_VEXT = 36;
bool obOn = false;
#define I2C_ACTIVE (i2cOn || obOn)
inline TwoWire &busOf(uint8_t a) { return a == OB_ADDR ? Wire1 : Wire; }
inline uint8_t realAddr(uint8_t a) { return a == OB_ADDR ? 0x3C : a; }

bool obStart() {
  if (obOn) return true;
  pinMode(OB_VEXT, OUTPUT); digitalWrite(OB_VEXT, LOW);  // Strom für das OLED
  pinMode(OB_RST, OUTPUT); digitalWrite(OB_RST, LOW); delay(20);
  digitalWrite(OB_RST, HIGH); delay(20);
  Wire1.begin(OB_SDA, OB_SCL);
  Wire1.setClock(400000);
  Wire1.setTimeOut(3);
  obOn = true;
  return true;
}
#else
#define I2C_ACTIVE i2cOn
#define busOf(a) Wire
#define realAddr(a) (a)
#endif

bool i2cStart() {
  if (i2cOn) return true;
  if (mode_[SDA] != M_NONE || mode_[SCL] != M_NONE) { err(F("I2C-Pins sind belegt")); return false; }
  Wire.begin();
  Wire.setClock(100000);
#ifdef ARDUINO_ARCH_ESP32
  Wire.setTimeOut(3);
#else
  Wire.setWireTimeout(3000, true);  // ein hängender Bus darf den Failsafe nicht blockieren
#endif
  i2cOn = true;
  return true;
}

bool i2cSend(uint8_t addr, const uint8_t *data, uint8_t n) {
  busOf(addr).beginTransmission(realAddr(addr));
  busOf(addr).write(data, n);
  return busOf(addr).endTransmission() == 0;
}

// ---- HD44780 am PCF8574: P0=RS P2=E P3=Licht P4..P7=Daten
bool lcdByte(uint8_t addr, uint8_t value, bool isData) {
  uint8_t base = 0x08 | (isData ? 0x01 : 0x00);
  uint8_t hi = (value & 0xF0) | base, lo = (uint8_t)(value << 4) | base;
  uint8_t b[4] = { (uint8_t)(hi | 0x04), hi, (uint8_t)(lo | 0x04), lo };
  return i2cSend(addr, b, 4);
}

bool lcdNibble(uint8_t addr, uint8_t nibble) {
  uint8_t v = (uint8_t)(nibble << 4) | 0x08;
  uint8_t b[2] = { (uint8_t)(v | 0x04), v };
  return i2cSend(addr, b, 2);
}

bool lcdInit(uint8_t addr) {
  if (!lcdNibble(addr, 3)) return false;
  delay(5);
  lcdNibble(addr, 3); delayMicroseconds(200);
  lcdNibble(addr, 3); delayMicroseconds(200);
  lcdNibble(addr, 2); delayMicroseconds(200);
  lcdByte(addr, 0x28, false);            // 4 Bit, 2 Zeilen
  lcdByte(addr, 0x08, false);            // aus
  lcdByte(addr, 0x01, false); delay(2);  // löschen
  lcdByte(addr, 0x06, false);
  return lcdByte(addr, 0x0C, false);     // an, ohne Cursor
}

// ---- OLED 128x64 (SSD1306 / SSD1315)
bool oledInit(uint8_t addr) {
  static const uint8_t init[] PROGMEM = {
    0x00, 0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14, 0x20, 0x02,
    0xA1, 0xC8, 0xDA, 0x12, 0x81, 0xCF, 0xD9, 0xF1, 0xDB, 0x40, 0xA4, 0xA6, 0xAF
  };
  uint8_t b[sizeof(init)];
  memcpy_P(b, init, sizeof(init));
  return i2cSend(addr, b, sizeof(b));
}

bool oledChar(uint8_t addr, uint8_t row, uint8_t col, char c) {
  if (col == 0) {
    uint8_t pos[4] = { 0x00, (uint8_t)(0xB0 | row), 0x00, 0x10 };
    if (!i2cSend(addr, pos, 4)) return false;
  }
  uint8_t b[9] = { 0x40, 0, 0, 0, 0, 0, 0, 0, 0 };
  if (c >= 32 && c <= 126) memcpy_P(b + 1, FONT5X7 + (c - 32) * 5, 5);
  // letzte Spalte füllt auch die zwei übrigen Pixel bis zum Rand
  return i2cSend(addr, b, col == DISP_COLS - 1 ? 9 : 7);
}

Display *findDisplay(uint8_t addr) {
  for (uint8_t i = 0; i < MAX_DISP; i++)
    if (disp_[i].type != D_NONE && disp_[i].addr == addr) return &disp_[i];
  return NULL;
}

void setRow(Display &d, uint8_t row, const char *text) {
  if (row >= d.rows) return;
  uint8_t n = 0;
  while (n < d.cols && text[n]) { d.text[row][n] = text[n]; n++; }
  while (n < DISP_COLS) d.text[row][n++] = ' ';
  d.dirty |= (uint8_t)(1 << row);
}

// ---- Lauftext: liegt in den Textzeilen, die ein LCD nicht braucht (kostet kein zusätzliches RAM)
// Aufbau: 4 Längen (je Zeile, 0 = kein Lauftext), Schrittzeit/20 ms, letzter Schritt, dann die Texte
const uint8_t SC_HDR = 6;

uint8_t scPool(const Display &d) { return d.rows <= 4 ? (DISP_ROWS - d.rows) * DISP_COLS - SC_HDR : 0; }
uint8_t *scBase(Display &d) { return (uint8_t *)d.text[d.rows]; }

uint8_t scOffset(Display &d, uint8_t row) {
  uint8_t n = 0;
  for (uint8_t r = 0; r < row; r++) n += scBase(d)[r];
  return n;
}

// Länge des Lauftextes einer Zeile ändern, die folgenden Texte rücken nach
bool scResize(Display &d, uint8_t row, uint8_t len) {
  uint8_t *b = scBase(d);
  uint8_t total = scOffset(d, 4), off = scOffset(d, row), old = b[row];
  if ((uint16_t)total - old + len > scPool(d)) return false;
  uint8_t *at = b + SC_HDR + off;
  memmove(at + len, at + old, total - off - old);
  if (len > old) memset(at + old, ' ', len - old);
  b[row] = len;
  return true;
}

// Sichtbaren Ausschnitt in die Displayzeilen kopieren; am Anfang bleibt der Text drei Schritte stehen
void scDraw(Display &d, unsigned long now) {
  uint8_t *b = scBase(d);
  unsigned long step = now / (b[4] * 20UL);
  b[5] = (uint8_t)step;
  const char *text = (const char *)b + SC_HDR;
  for (uint8_t r = 0; r < d.rows; r++) {
    uint8_t len = b[r];
    if (!len) continue;
    uint8_t loop = len + 3, start = 0;
    if (len > d.cols) {
      uint8_t k = step % (loop + 3);
      if (k > 3) start = k - 3;
    }
    for (uint8_t c = 0; c < d.cols; c++) {
      uint8_t i = (uint8_t)((start + c) % loop);
      d.text[r][c] = i < len ? text[i] : ' ';
    }
    d.dirty |= (uint8_t)(1 << r);
    text += len;
  }
}

void scrollTask(unsigned long now) {
  for (uint8_t i = 0; i < MAX_DISP; i++) {
    Display &d = disp_[i];
    if (d.type == D_NONE || !scPool(d) || !scOffset(d, 4)) continue;
    if ((uint8_t)(now / (scBase(d)[4] * 20UL)) != scBase(d)[5]) scDraw(d, now);
  }
}

// "SCS <adr> <ms>" bzw. "SCR <adr> <zeile> <länge> <ab> <text>" (s zeigt hinter "SC")
void handleScroll(const char *s) {
  char kind = *s;
  char *end;
  uint8_t addr = strtoul(s + 1, &end, 10);
  Display *d = findDisplay(addr);
  if (!d || !scPool(*d)) return;
  if (kind == 'S') {
    unsigned long ms = strtoul(end, &end, 10);  // erst lesen: constrain() wertet sein Argument mehrfach aus
    scBase(*d)[4] = constrain(ms / 20, 10UL, 250UL);
    return;
  }
  uint8_t row = strtoul(end, &end, 10), len = strtoul(end, &end, 10), from = strtoul(end, &end, 10);
  if (*end == ' ') end++;
  if (row >= d->rows) return;
  if (scBase(*d)[row] != len && !scResize(*d, row, len)) { err(F("Lauftext zu lang")); return; }
  char *at = (char *)scBase(*d) + SC_HDR + scOffset(*d, row);
  for (uint8_t i = from; i < len && *end; i++) at[i] = *end++;
  scDraw(*d, millis());
}

void addDisplay(uint8_t addr, uint8_t type, uint8_t cols, uint8_t rows) {
#ifdef ARDUINO_ARCH_ESP32
  if (addr == OB_ADDR) { if (type != D_OLED || !obStart()) return; }
  else
#endif
  if (!i2cStart()) return;
  Display *d = findDisplay(addr);
  for (uint8_t i = 0; !d && i < MAX_DISP; i++)
    if (disp_[i].type == D_NONE) d = &disp_[i];
  if (!d) { err(F("zu viele Displays")); return; }
  d->type = D_NONE;
  if (!(type == D_LCD ? lcdInit(addr) : oledInit(addr))) { report("I2CERR", addr, 0); return; }
  d->addr = addr;
  d->type = type;
  d->cols = constrain(cols, 1, DISP_COLS);
  d->rows = constrain(rows, 1, DISP_ROWS);
  d->dirty = 0;
  d->busy = false;
  d->keep = false;
  d->row = 0;
  if (scPool(*d)) {
    memset(scBase(*d), 0, SC_HDR);
    scBase(*d)[4] = 20;  // 400 ms
  }
  for (uint8_t r = 0; r < d->rows; r++) setRow(*d, r, "");
}

bool dropAppChar(char &c) {
  if ((uint8_t)c < 0xA0) return false;
  c = (uint8_t)c == 0xA0 ? ' ' : '-';
  return true;
}

void displaysFailsafe() {
  for (uint8_t i = 0; i < MAX_DISP; i++) {
    Display &d = disp_[i];
    if (d.type == D_NONE) continue;
    if (!d.keep) {
      if (scPool(d)) memset(scBase(d), 0, 4);
      setRow(d, 0, "Keine Verbindung");
      for (uint8_t r = 1; r < d.rows; r++) setRow(d, r, "");
      continue;
    }
    for (uint8_t r = 0; r < d.rows; r++)  // Werte der App wären ab jetzt veraltet
      for (uint8_t c = 0; c < DISP_COLS; c++)
        if (dropAppChar(d.text[r][c])) d.dirty |= (uint8_t)(1 << r);
    if (scPool(d))
      for (uint8_t n = 0, total = scOffset(d, 4); n < total; n++) dropAppChar(((char *)scBase(d))[SC_HDR + n]);
  }
}

// Ein Zeichen eines Displays schreiben. true = es gab etwas zu tun
bool displayStep(Display &d) {
  static const uint8_t offset[4] = { 0x00, 0x40, 0x00, 0x40 };
  if (d.type == D_NONE) return false;
  if (!d.busy) {
    if (!d.dirty) return false;
    do { d.row = (d.row + 1) % d.rows; } while (!(d.dirty & (1 << d.row)));
    d.dirty &= (uint8_t)~(1 << d.row);
    d.col = 0;
    d.busy = true;
    if (d.type == D_LCD) {
      uint8_t pos = offset[d.row & 3] + (d.row >= 2 ? d.cols : 0);
      if (!lcdByte(d.addr, 0x80 | pos, false)) { report("I2CERR", d.addr, 0); d.type = D_NONE; }
      return true;
    }
  }
#ifdef ARDUINO_ARCH_ESP32
  char c = cellChar(d);
#else
  char c = shownChar(d.text[d.row][d.col]);
#endif
  bool ok = d.type == D_LCD ? lcdByte(d.addr, c, true) : oledChar(d.addr, d.row, d.col, c);
  if (!ok) { report("I2CERR", d.addr, 0); d.type = D_NONE; return true; }
  if (++d.col >= (d.type == D_LCD ? d.cols : DISP_COLS)) d.busy = false;
  return true;
}

// ---- RFID/NFC-Leser PN532
enum : uint8_t { N_OFF = 0, N_SAM, N_SAM_ACK, N_SAM_RESP, N_POLL, N_POLL_ACK, N_CARD, N_PAUSE };
uint8_t nfcState = N_OFF;
uint8_t nfcAddr = 0x24;
bool nfcErrorSent = false, nfcOkSent = false;
unsigned long nfcSince = 0, nfcLastCheck = 0, nfcLastSeen = 0;
uint8_t nfcUid[10], nfcUidLen = 0;

bool nfcCommand(const uint8_t *cmd, uint8_t n) {
  uint8_t f[16] = { 0x00, 0x00, 0xFF, (uint8_t)(n + 1), (uint8_t)(0x100 - (n + 1)), 0xD4 };
  uint8_t sum = 0xD4, k = 6;
  for (uint8_t i = 0; i < n; i++) { f[k++] = cmd[i]; sum += cmd[i]; }
  f[k++] = (uint8_t)(0x100 - sum);
  f[k++] = 0x00;
  return i2cSend(nfcAddr, f, k);
}

bool nfcReady() {
  if (Wire.requestFrom(nfcAddr, (uint8_t)1) != 1) return false;
  return Wire.read() & 0x01;
}

uint8_t nfcRead(uint8_t *buf, uint8_t n) {
  uint8_t got = Wire.requestFrom(nfcAddr, n);
  for (uint8_t i = 0; i < got; i++) buf[i] = Wire.read();
  return got;
}

void nfcTo(uint8_t state) { nfcState = state; nfcSince = millis(); }

void nfcFail() {
  if (!nfcErrorSent) { report("I2CERR", nfcAddr, 0); nfcErrorSent = true; }
  nfcOkSent = false;
  nfcTo(N_PAUSE);
  nfcSince += 1000;  // längere Pause nach Fehlern
}

void nfcCard(const uint8_t *buf, unsigned long now) {
  // 01 | 00 00 FF LEN LCS D5 4B Anzahl Nr ATQA ATQA SAK UID-Länge UID...
  if (buf[7] != 0x4B || buf[8] < 1) return;
  uint8_t n = min(buf[13], (uint8_t)10);
  bool same = n == nfcUidLen && !memcmp(nfcUid, buf + 14, n) && now - nfcLastSeen < 2000;
  nfcLastSeen = now;
  if (same) return;  // Karte liegt noch auf
  nfcUidLen = n;
  memcpy(nfcUid, buf + 14, n);
  Serial.print(F("CARD "));
  for (uint8_t i = 0; i < n; i++) {
    if (nfcUid[i] < 16) Serial.print('0');
    Serial.print(nfcUid[i], HEX);
  }
  Serial.println();
}

void nfcStep(unsigned long now) {
  static const uint8_t sam[] = { 0x14, 0x01, 0x14, 0x01 };
  static const uint8_t poll[] = { 0x4A, 0x01, 0x00 };  // eine Karte ISO14443A suchen
  uint8_t buf[26];
  if (nfcState == N_OFF) return;
  if (nfcState == N_PAUSE) { if ((long)(now - nfcSince) >= 700) nfcTo(nfcErrorSent ? N_SAM : N_POLL); return; }
  if (now - nfcLastCheck < 15) return;
  nfcLastCheck = now;
  switch (nfcState) {
    case N_SAM:  if (nfcCommand(sam, sizeof(sam))) nfcTo(N_SAM_ACK); else nfcFail(); break;
    case N_POLL: if (nfcCommand(poll, sizeof(poll))) nfcTo(N_POLL_ACK); else nfcFail(); break;
    case N_SAM_ACK:
    case N_POLL_ACK:
      if (nfcReady()) { nfcRead(buf, 7); nfcTo(nfcState == N_SAM_ACK ? N_SAM_RESP : N_CARD); }
      else if (now - nfcSince > 200) nfcFail();
      break;
    case N_SAM_RESP:
      if (nfcReady()) {
        nfcRead(buf, 10);
        nfcErrorSent = false;
        if (!nfcOkSent) { report("I2COK", nfcAddr, 0); nfcOkSent = true; }
        nfcTo(N_POLL);
      } else if (now - nfcSince > 300) nfcFail();
      break;
    case N_CARD:  // wartet ohne Zeitlimit, bis eine Karte kommt
      if (nfcReady()) {
        if (nfcRead(buf, sizeof(buf)) == sizeof(buf)) nfcCard(buf, now);
        nfcTo(N_PAUSE);
      } else if (now - nfcSince > 5000) nfcTo(N_SAM);  // gelegentlich neu anstoßen, falls neu gesteckt
      break;
  }
}

void nfcStart(uint8_t addr) {
  if (!i2cStart()) return;
  nfcAddr = addr;
  nfcErrorSent = false;
  nfcOkSent = false;
  nfcUidLen = 0;
  nfcTo(N_SAM);
}

// ---- Treiberpakete
#ifdef MEGAIO_DRIVERS
const uint8_t DRV_SLOTS = 4;
const uint8_t DRV_VALUES = 4;
struct DrvSlot {
  const MegaIoTreiber *treiber;  // NULL = frei
  uint8_t addr;
  uint8_t known, failed;         // Bit je Wert: schon gemeldet / zuletzt nicht lesbar
  long last[DRV_VALUES];
};
DrvSlot drv[DRV_SLOTS];

void drvReply(const __FlashStringHelper *what, uint8_t slot) {  // Texte im Flash lassen
  Serial.print(what); Serial.println(slot);
}

void drvReset() {
  for (uint8_t i = 0; i < DRV_SLOTS; i++) drv[i].treiber = NULL;
}

void drvForget() {  // alle Werte beim nächsten Durchlauf neu melden
  for (uint8_t i = 0; i < DRV_SLOTS; i++) drv[i].known = drv[i].failed = 0;
}

void drvUse(uint8_t slot, const char *id, uint8_t addr) {
  if (slot >= DRV_SLOTS || !i2cStart()) { drvReply(F("DRVERR "), slot); return; }
  drv[slot].treiber = NULL;
  for (uint8_t i = 0; i < DRV_COUNT; i++) {
    if (strcmp(DRV_TABLE[i].id, id)) continue;
    const MegaIoTreiber *t = DRV_TABLE[i].treiber;
    if (t->start && !t->start(addr)) break;
    drv[slot].treiber = t;
    drv[slot].addr = addr;
    drv[slot].known = drv[slot].failed = 0;
    drvReply(F("DRVOK "), slot);
    return;
  }
  drvReply(F("DRVERR "), slot);
}

void drvTask(unsigned long now) {
  static unsigned long lastRead = 0;
  static uint8_t next = 0;  // je Aufruf höchstens ein Wert, damit die Schleife flott bleibt
  for (uint8_t i = 0; i < DRV_SLOTS; i++)
    if (drv[i].treiber && drv[i].treiber->takt) drv[i].treiber->takt(drv[i].addr, now);
  if (!i2cOn || now - lastRead < 500 / (DRV_SLOTS * DRV_VALUES)) return;
  lastRead = now;
  next = (next + 1) % (DRV_SLOTS * DRV_VALUES);
  uint8_t s = next / DRV_VALUES, n = next % DRV_VALUES, bit = (uint8_t)(1 << n);
  DrvSlot &d = drv[s];
  if (!d.treiber || !d.treiber->lesen || n >= d.treiber->werte) return;
  long v = 0;
  if (!d.treiber->lesen(d.addr, n, &v)) {
    if (d.failed & bit) return;
    d.failed |= bit;
    d.known &= (uint8_t)~bit;
    Serial.print(F("DV ")); Serial.print(s); Serial.print(' '); Serial.print(n); Serial.println(F(" -"));
    return;
  }
  d.failed &= (uint8_t)~bit;
  if ((d.known & bit) && v == d.last[n]) return;
  d.known |= bit;
  d.last[n] = v;
  Serial.print(F("DV ")); Serial.print(s); Serial.print(' '); Serial.print(n); Serial.print(' '); Serial.println(v);
}
#endif

void i2cReset() {
#ifdef MEGAIO_DRIVERS
  drvReset();
#endif
  for (uint8_t i = 0; i < MAX_DISP; i++) disp_[i].type = D_NONE;
#ifdef ARDUINO_ARCH_ESP32
  dvalClear();
#endif
  nfcState = N_OFF;
  scanAddr = 0;
  if (i2cOn) { Wire.end(); i2cOn = false; }
}

void i2cTask(unsigned long now) {
  if (!I2C_ACTIVE) return;
  if (scanAddr) {
    Wire.beginTransmission(scanAddr);
    if (Wire.endTransmission() == 0) { Serial.print(F("I2C ")); Serial.println(scanAddr); }
    if (++scanAddr > 119) {
      scanAddr = 0;
#ifdef ARDUINO_ARCH_ESP32
      Serial.println(F("I2C 127"));  // das eingebaute OLED gibt es immer
#endif
      Serial.println(F("I2C END"));
    }
    return;
  }
  nfcStep(now);
  static uint8_t next = 0;
  for (uint8_t i = 0; i < MAX_DISP; i++) {
    next = (next + 1) % MAX_DISP;
    if (displayStep(disp_[next])) break;
  }
}

// Befehle für I2C-Geräte. true = erkannt
bool handleI2c(const char *cmd, const char *a1, const char *a2, const char *a3, const char *a4) {
  if (!strcmp_P(cmd, PSTR("I2C"))) {
    if (i2cStart()) scanAddr = 8; else Serial.println(F("I2C END"));
    return true;
  }
  if (!strcmp_P(cmd, PSTR("DSP"))) {
    uint8_t addr = a1 ? atoi(a1) : 0;
    if (a2 && !strcmp_P(a2, PSTR("LCD"))) addDisplay(addr, D_LCD, a3 ? atoi(a3) : 20, a4 ? atoi(a4) : 4);
    else if (a2 && !strcmp_P(a2, PSTR("OLED"))) addDisplay(addr, D_OLED, DISP_COLS, DISP_ROWS);
    else {
      Display *d = findDisplay(addr);
      if (d && a2 && !strcmp_P(a2, PSTR("KEEP"))) d->keep = true;
      else if (d) d->type = D_NONE;
    }
    return true;
  }
  if (!strcmp_P(cmd, PSTR("DRV"))) {
    uint8_t slot = a2 ? atoi(a2) : 0;
#ifdef MEGAIO_DRIVERS
    if (a1 && !strcmp_P(a1, PSTR("USE")) && a3 && a4) drvUse(slot, a3, atoi(a4));
#else
    Serial.print(F("DRVERR ")); Serial.println(slot);  // diese Firmware enthält keine Treiber
#endif
    return true;
  }
  if (!strcmp_P(cmd, PSTR("NFC"))) {
    if (a1 && strcmp_P(a1, PSTR("OFF"))) nfcStart(atoi(a1)); else nfcState = N_OFF;
    return true;
  }
  return false;
}

// "TXT <adresse> <zeile> <Text mit Leerzeichen>"
void handleText(const char *s) {
  char *end;
  uint8_t addr = strtoul(s, &end, 10);
  uint8_t row = strtoul(end, &end, 10);
  if (*end == ' ') end++;
  Display *d = findDisplay(addr);
  if (!d) return;
  if (scPool(*d) && row < d->rows) scResize(*d, row, 0);
  setRow(*d, row, end);
}

// ================================================================== Pins
#ifdef ARDUINO_ARCH_ESP32
// PWM belegt einen von 8 LEDC-Kanälen; pinMode() gibt ihn wieder frei und macht den Pin wieder zum normalen Ausgang
void leavePwm(int p) { if (isPwm_[p]) pinMode(p, OUTPUT); }
bool pwmFree(int p) {
  if (isPwm_[p]) return true;
  uint8_t n = 0;
  for (int i = 2; i < NPINS; i++) if (isPwm_[i]) n++;
  return n < PWM_MAX;
}
#endif

void setOut(int p, uint8_t v) {
  pulseOn_[p] = false;
#ifdef ARDUINO_ARCH_ESP32
  leavePwm(p);
#endif
  isPwm_[p] = false;
  digitalWrite(p, v ? HIGH : LOW);
  val_[p] = v ? 1 : 0;
  report("S", p, val_[p]);
}

void setPwm(int p, int v) {
  pulseOn_[p] = false;
#ifdef ARDUINO_ARCH_ESP32
  if (!pwmFree(p)) { err(F("zu viele PWM-Pins")); return; }
#endif
  v = constrain(v, 0, 255);
  analogWrite(p, v);
  isPwm_[p] = true;
  val_[p] = v;
  report("P", p, v);
}

void releasePin(int p) {
  if (mode_[p] == M_NONE) return;
  pulseOn_[p] = false;
  isPwm_[p] = false;
  if (digitalCapable(p)) {  // sonst läse digitalWrite hinter das Ende der Pin-Tabellen
    digitalWrite(p, LOW);
    pinMode(p, INPUT);
  }
  mode_[p] = M_NONE;
  fs_[p] = -1;
}

void reportPin(int p) {
  switch (mode_[p]) {
    case M_OUT: report(isPwm_[p] ? "P" : "S", p, val_[p]); break;
    case M_IN:
    case M_INPU: report("IN", p, inStable_[p]); break;
    case M_AIN: report("A", p, aLast_[p - FIRST_ANALOG]); break;
  }
}

// ================================================================== Logik
// Das Programm liegt im EEPROM und wird von dort ausgeführt; im RAM stehen nur die Zustände.
// Die Bausteine werden der Reihe nach berechnet (die App sortiert sie), eine Rückkopplung
// sieht den Wert aus dem letzten Durchlauf.

enum : uint8_t {
  B_DI = 1, B_AI, B_QS, B_CLK,
  B_AND, B_OR, B_XOR, B_SR, B_RS, B_RTRIG, B_FTRIG, B_TOG, B_CTU,
  B_TON, B_TOF, B_TP, B_BLINK,
  B_Q, B_QSET, B_QRST, B_QPWM, B_VIN,
#ifdef ARDUINO_ARCH_ESP32
  // Funk empfangen / senden (nur Heltec V3, sonst ungültig), Anzeige und deren Textdaten (alle Heltec)
  B_LRX, B_LTX, B_DSP, B_TXT, B_LAST = B_TXT
#else
  B_LAST = B_VIN
#endif
};

struct LBlock { uint8_t type, flags, pin, neg, in[4]; uint32_t a, b; };  // 16 Byte, wie in app/logic.py
struct LState { uint8_t f; uint32_t t0; uint16_t cnt; };
const uint8_t S_OUT = 1, S_PREV = 2, S_RUN = 4;

const uint16_t EE_MAGIC = 0x4C47;
const uint8_t EE_FORMAT = 1;
struct LHeader { uint16_t magic; uint8_t format, board, count; uint16_t crc; };

#ifdef ARDUINO_ARCH_ESP32
// EEPROM-Ersatz: die Arduino-EEPROM-Klasse hält ein Abbild im RAM, commit() schreibt es ins Flash.
// Die Adressen kommen als Zeiger-Zahlen (Versatz ab 0) wie beim AVR.
bool eeDirty = false;
void eeprom_read_block(void *dst, const void *src, size_t n) {
  for (size_t i = 0; i < n; i++) ((uint8_t *)dst)[i] = EEPROM.read((size_t)src + i);
}
uint8_t eeprom_read_byte(const uint8_t *a) { return EEPROM.read((size_t)a); }
void eeprom_update_byte(uint8_t *a, uint8_t v) {
  if (EEPROM.read((size_t)a) != v) { EEPROM.write((size_t)a, v); eeDirty = true; }
}
bool eeprom_is_ready() { return true; }
void eeFlush() { if (eeDirty) { EEPROM.commit(); eeDirty = false; } }  // Flash löschen/schreiben dauert einige 10 ms
uint16_t _crc_xmodem_update(uint16_t crc, uint8_t data) {
  crc ^= (uint16_t)data << 8;
  for (uint8_t i = 0; i < 8; i++) crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : (crc << 1);
  return crc;
}
#else
#define eeFlush()
#endif
#define EE_HEADER ((uint8_t *)0)
#define EE_BLOCK(i) ((uint8_t *)(8 + (uint16_t)(i) * sizeof(LBlock)))

LState lstate[LG_MAX];
uint8_t lgCount = 0;
uint16_t lgCrc = 0;
bool lgRunning = false, lgUsesClock = false, lgMon = false;
#ifdef MEGAIO_LORA
bool lgLora = false;                  // das Programm hat Funk-Bausteine
uint32_t loraHash = 0;                // zuletzt empfangenes Stichwort ("#" + 8 Hex-Ziffern)
bool loraHashNew = false;
void loraLogicStart();
void loraOff();
bool loraPush(const char *text);
#endif
unsigned long lgLast = 0, lgLastReport = 0, lgLastMon = 0, lgLastClock = 0;
uint8_t lgMonLast[(LG_MAX + 7) / 8];

// EEPROM-Schreiben dauert ~3 ms je Byte: ein Byte pro loop()
uint8_t eeBuf[sizeof(LBlock)];
uint8_t *eeDst;
uint8_t eeLen = 0, eePos = 0;
enum : uint8_t { W_NONE = 0, W_CLEAR, W_BLOCK, W_HEADER };
uint8_t eeJob = W_NONE, eeArg = 0;

void eeWrite(uint8_t *dst, const void *data, uint8_t n, uint8_t job, uint8_t arg) {
  memcpy(eeBuf, data, n);
  eeDst = dst; eeLen = n; eePos = 0; eeJob = job; eeArg = arg;
}

// ---- Uhr DS3231
const uint8_t RTC_ADDR = 0x68;

uint8_t bcd(uint8_t v) { return (v >> 4) * 10 + (v & 0x0F); }
uint8_t toBcd(uint8_t v) { return (uint8_t)((v / 10) << 4 | (v % 10)); }

uint8_t weekday(uint16_t y, uint8_t m, uint8_t d) {  // 0 = Montag
  static const uint8_t t[12] PROGMEM = { 0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4 };
  if (m < 3) y--;
  return (uint8_t)((y + y / 4 - y / 100 + y / 400 + pgm_read_byte(t + m - 1) + d + 6) % 7);
}

bool rtcRegs(uint8_t first, uint8_t *buf, uint8_t n) {
  Wire.beginTransmission(RTC_ADDR);
  Wire.write(first);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(RTC_ADDR, n) != n) return false;
  for (uint8_t i = 0; i < n; i++) buf[i] = Wire.read();
  return true;
}

// t: Sekunde, Minute, Stunde, Tag, Monat, Jahr(2-stellig). false = keine Uhr
bool rtcRead(uint8_t *t, bool *valid) {
  uint8_t r[7], status;
  if (!rtcRegs(0, r, 7) || !rtcRegs(0x0F, &status, 1)) { clockValid = false; return false; }
  t[0] = bcd(r[0] & 0x7F);
  t[1] = bcd(r[1] & 0x7F);
  if (r[2] & 0x40) t[2] = (bcd(r[2] & 0x1F) % 12) + ((r[2] & 0x20) ? 12 : 0);  // 12-Stunden-Modus
  else t[2] = bcd(r[2] & 0x3F);
  t[3] = bcd(r[4] & 0x3F);
  t[4] = bcd(r[5] & 0x1F);
  t[5] = bcd(r[6]);
  // Bit 7 im Status: die Uhr stand still (Batterie leer oder neu)
  *valid = !(status & 0x80) && t[1] < 60 && t[2] < 24 && t[3] >= 1 && t[3] <= 31 && t[4] >= 1 && t[4] <= 12;
  clockValid = *valid;
  if (*valid) memcpy(rtcNow, t, sizeof(rtcNow));
  return true;
}

void print2(uint8_t v) { if (v < 10) Serial.print('0'); Serial.print(v); }

void rtcReport() {
  uint8_t t[6];
  bool valid;
  if (!i2cStart() || !rtcRead(t, &valid)) { Serial.println(F("CLOCK NONE")); return; }
  Serial.print(F("CLOCK 20")); print2(t[5]); Serial.print('-'); print2(t[4]); Serial.print('-'); print2(t[3]);
  Serial.print(' '); print2(t[2]); Serial.print(':'); print2(t[1]); Serial.print(':'); print2(t[0]);
  Serial.print(' '); Serial.println(valid ? 1 : 0);
}

void rtcSet(const uint8_t *v) {  // jj mm tt hh mi ss
  if (!i2cStart()) { Serial.println(F("CLOCK NONE")); return; }
  uint8_t b[8] = { 0, toBcd(v[5]), toBcd(v[4]), toBcd(v[3]), (uint8_t)(weekday(2000 + v[0], v[1], v[2]) + 1),
                   toBcd(v[2]), toBcd(v[1]), toBcd(v[0]) };
  uint8_t status;
  if (i2cSend(RTC_ADDR, b, 8) && rtcRegs(0x0F, &status, 1)) {
    uint8_t s[2] = { 0x0F, (uint8_t)(status & 0x7F) };
    i2cSend(RTC_ADDR, s, 2);
  }
  rtcReport();
}

bool clockActive(const LBlock &k) {
  if (!clockValid || k.a == k.b) return false;
  uint16_t on = k.a, off = k.b;
  uint16_t clockMinute = rtcNow[2] * 60 + rtcNow[1];
  uint8_t clockDay = weekday(2000 + rtcNow[5], rtcNow[4], rtcNow[3]);  // 0 = Montag
  bool today = k.flags & (1 << clockDay);
  if (on < off) return today && clockMinute >= on && clockMinute < off;
  bool yesterday = k.flags & (1 << ((clockDay + 6) % 7));  // über Mitternacht
  return (clockMinute >= on && today) || (clockMinute < off && yesterday);
}

// ---- Ausführung
void lgBlock(uint8_t i, LBlock &k) { eeprom_read_block(&k, EE_BLOCK(i), sizeof(LBlock)); }

uint16_t lgChecksum(uint8_t n) {
  uint16_t crc = 0xFFFF;
  for (uint16_t i = 0; i < (uint16_t)n * sizeof(LBlock); i++)
    crc = _crc_xmodem_update(crc, eeprom_read_byte(EE_BLOCK(0) + i));
  return crc;
}

bool isSink(uint8_t type) { return type >= B_Q && type <= B_QPWM; }

bool lgValid(const LBlock &k, uint8_t n) {
  if (k.type < B_DI || k.type > B_LAST) return false;
#ifdef ARDUINO_ARCH_ESP32
  if (k.type == B_TXT) return true;  // reine Textdaten, die Bytes sind beliebig
#ifndef MEGAIO_LORA
  if (k.type == B_LRX || k.type == B_LTX) return false;
#endif
#endif
  for (uint8_t j = 0; j < 4; j++)
    if (k.in[j] != 255 && k.in[j] >= n) return false;
  if (k.type == B_DI || k.type == B_QS || isSink(k.type)) {
    if (!validPin(k.pin) || !digitalCapable(k.pin)) return false;
  }
  if (k.type == B_AI && (!isAnalogPin(k.pin) || k.pin >= NPINS)) return false;
  if (k.type == B_VIN && k.pin >= VIN_COUNT) return false;
  if (k.type == B_QPWM && !pwmPin(k.pin)) return false;
#ifdef MEGAIO_LORA
  if (k.type == B_LRX && (k.b < 50 || k.b > 3600000UL)) return false;
#endif
#ifdef ARDUINO_ARCH_ESP32
  if (k.type == B_DSP && (k.flags >= DISP_ROWS || k.a + 3 >= n || k.a + 3 < k.a)) return false;  // Text an/aus: je 2 Datensätze
#endif
  return true;
}

void lgWritePin(uint8_t p, uint8_t v, bool pwm) {
  if (isPwm_[p] == pwm && val_[p] == v) return;
  pulseOn_[p] = false;
#ifdef ARDUINO_ARCH_ESP32
  if (pwm && !pwmFree(p)) return;
  if (!pwm) leavePwm(p);
#endif
  if (pwm) analogWrite(p, v); else digitalWrite(p, v ? HIGH : LOW);
  isPwm_[p] = pwm;
  val_[p] = v;
  lg_[p] |= PF_REPORT;
}

void lgStop() {
  lgRunning = false;
  lgUsesClock = false;
#ifdef MEGAIO_LORA
  if (lgLora) { lgLora = false; loraOff(); }
#endif
  for (int p = 2; p < NPINS; p++) {
    if (!lg_[p]) continue;
    lg_[p] = 0;
    releasePin(p);
  }
}

void lgStart(uint8_t n) {
  LBlock k;
  lgStop();
  for (uint8_t i = 0; i < n; i++) {
    lgBlock(i, k);
    if (!lgValid(k, n)) { Serial.println(F("LG ERR Baustein")); return; }
  }
  for (uint8_t i = 0; i < n; i++) {
    lgBlock(i, k);
    lstate[i].f = 0; lstate[i].t0 = 0; lstate[i].cnt = 0;
    uint8_t p = k.pin;
    if (k.type == B_DI) {
      uint8_t m = (k.flags & 1) ? M_INPU : M_IN;
      lg_[p] |= PF_IN;
      if (mode_[p] != m) {
        releasePin(p);
        pinMode(p, m == M_INPU ? INPUT_PULLUP : INPUT);
        mode_[p] = m;
        delayMicroseconds(20);  // Pull-up braucht einen Moment
        inRaw_[p] = inStable_[p] = digitalRead(p);
        inSince_[p] = millis();
        reportPin(p);
      }
    } else if (k.type == B_AI) {
      lg_[p] |= PF_IN;
      if (mode_[p] != M_AIN) {
        releasePin(p);
        if (digitalCapable(p)) pinMode(p, INPUT);
        mode_[p] = M_AIN;
        aLast_[p - FIRST_ANALOG] = analogRead(p - FIRST_ANALOG);
        reportPin(p);
      }
    } else if (isSink(k.type)) {
      // Flags: Bit 1 invertiert, Bit 2 läuft ohne PC weiter, Bit 3/4 Failsafe (0 aus, 1 an, 2 so lassen)
      lg_[p] |= PF_SINK | ((k.type == B_Q || k.type == B_QPWM) ? PF_ASSIGN : 0) |
                ((k.flags & 4) ? PF_KEEP : 0) | (uint8_t)(((k.flags >> 3) & 3) << 4);
      fs_[p] = -1;
      if (mode_[p] != M_OUT) {
        releasePin(p);
        uint8_t off = (k.flags >> 1) & 1;
        if (!(k.flags & 4)) {  // ohne PC gleich in den Failsafe-Zustand
          uint8_t kind = (k.flags >> 3) & 3;
          if (kind == 1 && !pcPresent) off ^= 1;
        }
        digitalWrite(p, off);
        pinMode(p, OUTPUT);
        mode_[p] = M_OUT;
        val_[p] = off;
        isPwm_[p] = false;
        reportPin(p);
      }
    }
    if (k.type == B_CLK) lgUsesClock = true;
#ifdef ARDUINO_ARCH_ESP32
    if (k.type == B_DSP && k.pin == OB_ADDR && !findDisplay(OB_ADDR)) {  // das eingebaute OLED startet von selbst
      addDisplay(OB_ADDR, D_OLED, DISP_COLS, DISP_ROWS);
      Display *d = findDisplay(OB_ADDR);
      if (d) d->keep = true;
    }
#endif
#ifdef MEGAIO_LORA
    if (k.type == B_LRX || k.type == B_LTX) lgLora = true;
#endif
    // Software-Eingang mit "Einschalten": nach dem Start ohne PC gleich an
    if (k.type == B_VIN && ((k.flags >> 3) & 3) == 1 && !pcPresent) vin |= (uint16_t)1 << p;
  }
  lgCount = n;
  lgRunning = n > 0;
  if (lgUsesClock && i2cStart()) { uint8_t t[6]; bool v; rtcRead(t, &v); }
  memset(lgMonLast, 0, sizeof(lgMonLast));
  lgLast = millis();
#ifdef MEGAIO_LORA
  loraHashNew = false;
  if (lgRunning && lgLora) loraLogicStart();  // gespeicherte Funk-Einstellung, sonst bleibt der Funk aus
#endif
}

void lgScan(unsigned long now) {
  LBlock k;
  for (uint8_t i = 0; i < lgCount; i++) {
    lgBlock(i, k);
#ifdef ARDUINO_ARCH_ESP32
    if (k.type == B_TXT) continue;
#endif
    LState &s = lstate[i];
    bool in[4], used[4];
    for (uint8_t j = 0; j < 4; j++) {
      used[j] = k.in[j] != 255;
      in[j] = used[j] && (((lstate[k.in[j]].f & S_OUT) != 0) != ((k.neg >> j) & 1));
    }
    bool q = s.f & S_OUT, prev = s.f & S_PREV, run = s.f & S_RUN;
    uint8_t p = k.pin;
    switch (k.type) {
      case B_DI:
        q = (mode_[p] == M_IN || mode_[p] == M_INPU) && (inStable_[p] ^ ((k.flags >> 1) & 1));
        break;
      case B_AI: {
        if (mode_[p] != M_AIN) { q = false; break; }
        long v = analogRead(p - FIRST_ANALOG);
        if (k.flags & 1) q = q ? v <= (long)(k.a + k.b) : v < (long)k.a;      // darunter
        else q = q ? v >= (long)k.a - (long)k.b : v > (long)k.a;             // darüber
        break;
      }
      case B_QS:
        // während die App neu einrichtet (RESET ... MODE), bleibt der letzte Wert stehen
        if (mode_[p] == M_OUT) q = (val_[p] > 0) != (bool)((k.flags >> 1) & 1);
        break;
      case B_CLK: q = clockActive(k); break;
      case B_VIN: q = (vin >> p) & 1; break;
#ifdef ARDUINO_ARCH_ESP32
      case B_DSP: {  // Zeile p/flags zeigt den Text "an" (a) oder "aus" (a+2); sie gehört dann der Logik
        q = in[0];
        Display *d = findDisplay(p);
        if (!d || k.flags >= d->rows) break;
        char want[2 * (sizeof(LBlock) - 1) + 1];
        LBlock t;
        for (uint8_t h = 0; h < 2; h++) {
          lgBlock(k.a + (q ? 0 : 2) + h, t);
          memcpy(want + h * (sizeof(LBlock) - 1), (uint8_t *)&t + 1, sizeof(LBlock) - 1);
        }
        want[sizeof(want) - 1] = 0;
        char row[DISP_COLS];
        uint8_t n = 0;
        while (n < d->cols && want[n]) { row[n] = want[n]; n++; }
        while (n < DISP_COLS) row[n++] = ' ';
        if (memcmp(d->text[k.flags], row, DISP_COLS)) {
          if (scPool(*d)) scResize(*d, k.flags, 0);
          setRow(*d, k.flags, want);
        }
        break;
      }
#endif
#ifdef MEGAIO_LORA
      case B_LRX:  // an, solange das Stichwort (a) vor weniger als b ms empfangen wurde
        if (loraHashNew && loraHash == k.a) { run = true; s.t0 = now; }
        if (run && now - s.t0 >= k.b) run = false;
        q = run;
        break;
      case B_LTX:  // steigende Flanke: Stichwort senden; bei Sendepause bis zu 10 s weiter versuchen
        if (in[0] && !prev) { run = true; s.t0 = now; }
        prev = in[0];
        if (run) {
          char msg[10];
          snprintf(msg, sizeof(msg), "#%08lX", (unsigned long)k.a);
          if (loraPush(msg) || now - s.t0 > 10000) run = false;
        }
        q = run;
        break;
#endif
      case B_AND: {
        bool any = false, all = true;
        for (uint8_t j = 0; j < 4; j++) if (used[j]) { any = true; all = all && in[j]; }
        q = any && all;
        break;
      }
      case B_OR: q = in[0] || in[1] || in[2] || in[3]; break;
      case B_XOR: q = in[0] != in[1]; break;
      case B_SR: if (in[0]) q = true; else if (in[1]) q = false; break;
      case B_RS: if (in[1]) q = false; else if (in[0]) q = true; break;
      case B_RTRIG: q = in[0] && !prev; prev = in[0]; break;
      case B_FTRIG: q = !in[0] && prev; prev = in[0]; break;
      case B_TOG:
        if (in[1]) q = false; else if (in[2]) q = true; else if (in[0] && !prev) q = !q;  // T, R, S
        prev = in[0];
        break;
      case B_CTU:
        if (in[1]) s.cnt = 0; else if (in[0] && !prev && s.cnt < 65535) s.cnt++;
        prev = in[0];
        q = !in[1] && s.cnt >= k.a;
        break;
      case B_TON:
        if (!in[0]) q = false;
        else { if (!prev) s.t0 = now; if (!q && now - s.t0 >= k.a) q = true; }
        prev = in[0];
        break;
      case B_TOF:
        if (in[0]) { q = true; run = false; }
        else if (q) {
          if (!run) { run = true; s.t0 = now; }
          if (now - s.t0 >= k.a) { q = false; run = false; }
        }
        break;
      case B_TP:
        if (!run && in[0] && !prev) { run = true; s.t0 = now; }
        if (run && now - s.t0 >= k.a) run = false;
        prev = in[0];
        q = run;
        break;
      case B_BLINK:
        if (!in[0]) { q = false; run = false; }
        else if (!run) { run = true; q = true; s.t0 = now; }
        else if (now - s.t0 >= (q ? k.a : k.b)) { q = !q; s.t0 = now; }
        break;
      default: {  // Ausgänge
        q = in[0];
        if (!(k.flags & 4) && !pcPresent) break;  // ohne PC nicht schreiben
        uint8_t inv = (k.flags >> 1) & 1;
        if (k.type == B_Q) lgWritePin(p, q ^ inv, false);
        else if (k.type == B_QSET) { if (q) lgWritePin(p, 1 ^ inv, false); }
        else if (k.type == B_QRST) { if (q) lgWritePin(p, inv, false); }
        else lgWritePin(p, q ? k.a : k.b, true);
        break;
      }
    }
    s.f = (q ? S_OUT : 0) | (prev ? S_PREV : 0) | (run ? S_RUN : 0);
  }
#ifdef MEGAIO_LORA
  loraHashNew = false;  // jedes Paket gilt nur für einen Durchlauf
#endif
}

void lgMonitor() {
  uint8_t bits[sizeof(lgMonLast)] = { 0 };
  for (uint8_t i = 0; i < lgCount; i++)
    if (lstate[i].f & S_OUT) bits[i >> 3] |= (uint8_t)(1 << (i & 7));
  if (!memcmp(bits, lgMonLast, sizeof(bits))) return;
  memcpy(lgMonLast, bits, sizeof(bits));
  Serial.print(F("LV "));
  for (uint8_t i = 0; i < (lgCount + 7) / 8; i++) {
    if (bits[i] < 16) Serial.print('0');
    Serial.print(bits[i], HEX);
  }
  Serial.println();
}

void lgTask(unsigned long now) {
  if (eeJob != W_NONE) {
    if (!eeprom_is_ready()) return;
    if (eePos < eeLen) { eeprom_update_byte(eeDst + eePos, eeBuf[eePos]); eePos++; return; }
    uint8_t job = eeJob;
    eeJob = W_NONE;
    if (job != W_BLOCK) eeFlush();  // Blöcke bleiben im RAM-Abbild, bis der Kopf sie gültig macht
    if (job == W_CLEAR) Serial.println(F("LG OK C"));
    else if (job == W_BLOCK) { Serial.print(F("LG OK ")); Serial.println(eeArg); }
    else { lgStart(eeArg); if (lgRunning || !eeArg) Serial.println(F("LG OK E")); }
    return;
  }
  if (!lgRunning) return;
  if (now - lgLast >= 10) { lgLast = now; lgScan(now); }
  if (now - lgLastReport >= 50) {  // Meldungen bündeln, damit ein schneller Takt die Leitung nicht flutet
    lgLastReport = now;
    for (int p = 2; p < NPINS; p++)
      if (lg_[p] & PF_REPORT) { lg_[p] &= (uint8_t)~PF_REPORT; reportPin(p); }
  }
  if (lgMon && now - lgLastMon >= 200) { lgLastMon = now; lgMonitor(); }
}

// Uhr lesen, wenn die Logik oder ein Display sie braucht; Displayzeilen mit Uhrzeit neu schreiben
#ifdef ARDUINO_ARCH_ESP32
// Hat sich ein angezeigter Zustand geändert, werden die Zeilen mit seinem Zeichen neu geschrieben
void dvalTask(unsigned long now) {
  static unsigned long last = 0;
  if (now - last < 100) return;
  last = now;
  for (uint8_t n = 0; n < DV_MAX; n++) {
    if (!dval_[n].kind) continue;
    uint8_t st = dvState(dval_[n]);
    if (st == dvPrev[n]) continue;
    dvPrev[n] = st;
    for (uint8_t i = 0; i < MAX_DISP; i++) {
      Display &d = disp_[i];
      for (uint8_t r = 0; d.type != D_NONE && r < d.rows; r++)
        for (uint8_t c = 0; c < d.cols; c++)
          if (d.text[r][c] == (char)(0x92 + n)) { d.dirty |= (uint8_t)(1 << r); break; }
    }
  }
}

// "DVT <n> <art 1|2> <pin> <invertiert> <Text an>|<Text aus>"
void handleDval(char *s) {
  char *end;
  uint8_t n = strtoul(s, &end, 10), kind = strtoul(end, &end, 10), pin = strtoul(end, &end, 10), inv = strtoul(end, &end, 10);
  if (*end == ' ') end++;
  if (n >= DV_MAX || kind < 1 || kind > 2 || (kind == 1 && pin >= NPINS) || (kind == 2 && pin >= 16)) { err(F("Anzeigewert")); return; }
  char *bar = strchr(end, '|');
  if (!bar) { err(F("Anzeigewert")); return; }
  *bar = 0;
  DVal &e = dval_[n];
  e.kind = kind; e.pin = pin; e.inv = inv & 1;
  strlcpy(e.on, end, sizeof(e.on));
  strlcpy(e.off, bar + 1, sizeof(e.off));
  dvPrev[n] = 3;  // zeigt beim nächsten Durchlauf sicher neu an
}
#endif

void clockTask(unsigned long now) {
  if (now - lgLastClock < 250) return;
  lgLastClock = now;
  bool shown = false;
  for (uint8_t i = 0; i < MAX_DISP; i++) {
    Display &d = disp_[i];
    if (d.type == D_NONE) continue;
    for (uint8_t r = 0; r < d.rows; r++)
      for (uint8_t c = 0; c < d.cols; c++)
        if (isClockChar(d.text[r][c])) shown = true;
    if (scPool(d))  // auch gerade nicht sichtbare Teile eines Lauftextes
      for (uint8_t n = 0, total = scOffset(d, 4); n < total; n++)
        if (isClockChar(((char *)scBase(d))[SC_HDR + n])) shown = true;
  }
  if (!shown && !(lgRunning && lgUsesClock)) return;
  uint8_t second = rtcNow[0], t[6];
  bool before = clockValid, v;
  if (!i2cStart()) return;
  rtcRead(t, &v);
  if (!shown || (second == rtcNow[0] && before == clockValid)) return;
  for (uint8_t i = 0; i < MAX_DISP; i++) {
    Display &d = disp_[i];
    for (uint8_t r = 0; d.type != D_NONE && r < d.rows; r++)
      for (uint8_t c = 0; c < d.cols; c++)
        if (isClockChar(d.text[r][c])) { d.dirty |= (uint8_t)(1 << r); break; }
  }
}

// Gespeichertes Programm nach dem Einschalten starten
void lgBoot() {
  LHeader h;
  eeprom_read_block(&h, EE_HEADER, sizeof(h));
  if (h.magic != EE_MAGIC || h.format != EE_FORMAT || h.board != BOARD_ID || h.count > LG_MAX) return;
  if (lgChecksum(h.count) != h.crc) return;
  lgCrc = h.crc;
  lgStart(h.count);
}

uint8_t hexNibble(char c) { return c <= '9' ? c - '0' : (c & 0x4F) - 'A' + 10; }

// "LG ..." (s zeigt hinter "LG ")
void handleLogic(char *s) {
  if (!strncmp_P(s, PSTR("INFO"), 4)) {
    Serial.print(F("LG INFO "));
    Serial.print(lgRunning ? 1 : 0); Serial.print(' ');
    Serial.print(lgRunning ? lgCount : 0); Serial.print(' ');
    Serial.print(lgRunning ? lgCrc : 0); Serial.print(' ');
    Serial.println(LG_MAX);
    return;
  }
  if (!strncmp_P(s, PSTR("MON "), 4)) {
    lgMon = s[4] == '1';
    memset(lgMonLast, 0, sizeof(lgMonLast));
    if (lgMon && lgRunning) { lgMonLast[0] = 255; lgMonitor(); }
    return;
  }
  if (eeJob != W_NONE) { Serial.println(F("LG ERR beschaeftigt")); return; }
  if (!strncmp_P(s, PSTR("CLR"), 3)) {
    lgStop();
    LHeader h = { 0, 0, 0, 0, 0 };
    eeWrite(EE_HEADER, &h, sizeof(h), W_CLEAR, 0);
    return;
  }
  if (!strncmp_P(s, PSTR("B "), 2)) {
    char *end;
    uint8_t i = strtoul(s + 2, &end, 10);
    if (*end == ' ') end++;
    if (lgRunning || i >= LG_MAX || strlen(end) != 2 * sizeof(LBlock)) { Serial.println(F("LG ERR Zeile")); return; }
    uint8_t b[sizeof(LBlock)];
    for (uint8_t j = 0; j < sizeof(LBlock); j++) b[j] = (uint8_t)(hexNibble(end[2 * j]) << 4 | hexNibble(end[2 * j + 1]));
    eeWrite(EE_BLOCK(i), b, sizeof(b), W_BLOCK, i);
    return;
  }
  if (!strncmp_P(s, PSTR("END "), 4)) {
    char *end;
    uint8_t n = strtoul(s + 4, &end, 10);
    uint16_t crc = strtoul(end, NULL, 10);
    if (lgRunning || n > LG_MAX || lgChecksum(n) != crc) { Serial.println(F("LG ERR Pruefsumme")); return; }
    lgCrc = crc;
    LHeader h = { (uint16_t)(n ? EE_MAGIC : 0), EE_FORMAT, BOARD_ID, n, crc };
    eeWrite(EE_HEADER, &h, sizeof(h), W_HEADER, n);
    return;
  }
  Serial.println(F("LG ERR unbekannt"));
}

// "CLK" oder "CLK SET jj mm tt hh mi ss" (s zeigt hinter "CLK")
void handleClock(char *s) {
  if (strncmp_P(s, PSTR(" SET "), 5)) { rtcReport(); return; }
  uint8_t v[6];
  char *end = s + 5;
  for (uint8_t i = 0; i < 6; i++) v[i] = strtoul(end, &end, 10);
  if (v[0] > 99 || v[1] < 1 || v[1] > 12 || v[2] < 1 || v[2] > 31 || v[3] > 23 || v[4] > 59 || v[5] > 59) {
    err(F("Uhrzeit"));
    return;
  }
  rtcSet(v);
}

// ================================================================== LoRa (nur Heltec V3, SX1262)
// Gesendet wird erst nach "LORA CFG": nur 868,0..868,6 MHz (EU-Unterband mit 14 dBm ERP und 1 % Sendezeit).
// Nie ohne Antenne senden – der Funkbaustein kann sonst Schaden nehmen.
#ifdef MEGAIO_LORA
SX1262 radio = new Module(8, 14, 12, 13);  // NSS, DIO1, RESET, BUSY
bool loraReady = false, loraListen = false, loraTxBusy = false, loraSpi = false;
volatile bool loraFlag = false;
unsigned long loraTxStart = 0, loraAirUs = 0, loraBudgetAt = 0;
float loraUsedMs = 0;  // Sendezeit der letzten Stunde (läuft mit 1 % ab)
const float LORA_HOUR_MS = 36000;  // 1 % einer Stunde
long loraKhz = 0;
uint8_t loraSf = 0, loraCr = 0;
float loraBw = 0;
int8_t loraDbm = 0;

void IRAM_ATTR loraIsr() { loraFlag = true; }

// 1 % Sendezeit gerechnet über eine Stunde: Eine Sendung ist erlaubt, solange die Summe der letzten Stunde
// unter 36 s bleibt. waitMs = so lange müsste man sonst warten.
bool loraMayTx(unsigned long airMs, unsigned long *waitMs) {
  unsigned long now = millis();
  loraUsedMs -= (now - loraBudgetAt) * 0.01f;
  if (loraUsedMs < 0) loraUsedMs = 0;
  loraBudgetAt = now;
  float over = loraUsedMs + airMs - LORA_HOUR_MS;
  if (over <= 0) return true;
  *waitMs = (unsigned long)(over * 100);
  return false;
}

void loraErr(const __FlashStringHelper *msg) { Serial.print(F("LORA ERR ")); Serial.println(msg); }

void loraRx() {  // Empfang (neu) starten
  if (loraReady && loraListen && !loraTxBusy && radio.startReceive() != RADIOLIB_ERR_NONE) loraErr(F("Empfang"));
}

void loraOff() {
  loraReady = loraListen = loraTxBusy = false;
  if (loraSpi) radio.sleep();
}

void loraInfo() {
  Serial.print(F("LORA INFO ")); Serial.print(loraReady ? 1 : 0); Serial.print(' '); Serial.print(loraListen ? 1 : 0);
  Serial.print(' '); Serial.print(loraKhz); Serial.print(' '); Serial.print(loraBw, 0); Serial.print(' ');
  Serial.print(loraSf); Serial.print(' '); Serial.print(loraCr); Serial.print(' '); Serial.println(loraDbm);
}

// Prüft die Werte und richtet den Funkbaustein ein (Fehler werden gemeldet, bei Erfolg wird der Empfang gestartet)
bool loraApply(long khz, float bw, long sf, long cr, long dbm) {
  if (khz < 868000 || khz > 868600) { loraErr(F("Band 868.0-868.6 MHz")); return false; }
  if (dbm < -9 || dbm > 14) { loraErr(F("Leistung -9..14 dBm")); return false; }
  if (sf < 5 || sf > 12 || cr < 5 || cr > 8 || (bw != 125 && bw != 250 && bw != 500)) { loraErr(F("Parameter")); return false; }
  if (loraTxBusy) { loraErr(F("sendet gerade")); return false; }
  if (!loraSpi) { SPI.begin(9, 11, 10, 8); loraSpi = true; }  // SCK, MISO, MOSI, NSS
  // Sync-Wort privat (0x12), TCXO 1,8 V, DIO2 schaltet den Antennenschalter (wie beim Heltec V3 vorgesehen)
  int st = radio.begin(khz / 1000.0, bw, sf, cr, RADIOLIB_SX126X_SYNC_WORD_PRIVATE, dbm, 8, 1.8);
  if (st == RADIOLIB_ERR_NONE) st = radio.setDio2AsRfSwitch(true);
  if (st != RADIOLIB_ERR_NONE) { loraReady = false; loraErr(F("Funkbaustein antwortet nicht")); return false; }
  radio.setDio1Action(loraIsr);
  loraKhz = khz; loraBw = bw; loraSf = sf; loraCr = cr; loraDbm = dbm;
  loraReady = true;
  loraRx();
  return true;
}

// "CFG <kHz> <Bandbreite kHz> <SF> <CR 5..8> <dBm>"; SAVE = dieselben Werte, zusätzlich fürs Starten der Logik merken
struct LoraCfgRec { uint8_t magic, sf, cr; int8_t dbm; uint16_t bw; uint32_t khz; };  // 10 Byte hinter den Bausteinen
#define EE_LORA ((uint8_t *)(8 + LG_MAX * sizeof(LBlock)))

void loraConfig(char *s, bool save) {
  char *end;
  long khz = strtol(s, &end, 10);
  float bw = strtod(end, &end);
  long sf = strtol(end, &end, 10), cr = strtol(end, &end, 10), dbm = strtol(end, &end, 10);
  if (save && eeJob != W_NONE) { loraErr(F("beschaeftigt")); return; }
  if (!loraApply(khz, bw, sf, cr, dbm)) return;
  if (save) {
    LoraCfgRec r = { 'L', (uint8_t)sf, (uint8_t)cr, (int8_t)dbm, (uint16_t)bw, (uint32_t)khz };
    for (uint8_t i = 0; i < sizeof(r); i++) eeprom_update_byte(EE_LORA + i, ((uint8_t *)&r)[i]);
    eeFlush();
  }
  Serial.println(F("LORA OK"));
}

// Die Logik hat Funk-Bausteine: gespeicherte Einstellung laden und empfangen (gesendet wird nur von den Bausteinen)
void loraLogicStart() {
  LoraCfgRec r;
  eeprom_read_block(&r, EE_LORA, sizeof(r));
  if (r.magic != 'L') return;
  loraListen = true;
  loraApply(r.khz, r.bw, r.sf, r.cr, r.dbm);
}

// Sendet aus der Logik: true = erledigt (gesendet oder aussichtslos), false = später nochmal versuchen
bool loraPush(const char *text) {
  if (!loraReady) return true;
  if (loraTxBusy) return false;
  size_t n = strlen(text);
  loraAirUs = radio.getTimeOnAir(n);
  unsigned long wait;
  if (!loraMayTx(loraAirUs / 1000, &wait)) return false;
  if (radio.startTransmit((const uint8_t *)text, n) != RADIOLIB_ERR_NONE) { loraRx(); return true; }
  loraTxBusy = true;
  loraTxStart = millis();
  loraUsedMs += loraAirUs / 1000;
  return true;
}

void loraSend(const char *text) {
  size_t n = strlen(text);
  if (!loraReady) { loraErr(F("nicht eingerichtet")); return; }
  if (loraTxBusy) { loraErr(F("sendet gerade")); return; }
  if (n == 0 || n > 120) { loraErr(F("Laenge 1..120")); return; }
  loraAirUs = radio.getTimeOnAir(n);
  unsigned long wait;
  if (!loraMayTx(loraAirUs / 1000, &wait)) {
    Serial.print(F("LORA WAIT ")); Serial.println(wait);  // Sendezeit der Stunde aufgebraucht (1 %)
    return;
  }
  if (radio.startTransmit((const uint8_t *)text, n) != RADIOLIB_ERR_NONE) { loraErr(F("Senden")); loraRx(); return; }
  loraTxBusy = true;
  loraTxStart = millis();
  loraUsedMs += loraAirUs / 1000;
}

void loraTask(unsigned long now) {
  if (loraTxBusy && now - loraTxStart > 6000) { loraFlag = true; }  // hängt: aufräumen
  if (!loraFlag) return;
  loraFlag = false;
  if (loraTxBusy) {
    radio.finishTransmit();
    loraTxBusy = false;
    Serial.print(F("LORA TXOK ")); Serial.println(loraAirUs / 1000);
    loraRx();
    return;
  }
  if (!loraReady || !loraListen) return;
  uint8_t buf[128];
  size_t n = radio.getPacketLength();
  int st = radio.readData(buf, n < sizeof(buf) ? n : sizeof(buf) - 1);
  if (st == RADIOLIB_ERR_NONE) {
    if (n == 9 && buf[0] == '#') {  // Stichwort für die Funk-Bausteine
      buf[n] = 0;
      char *e;
      uint32_t h = strtoul((char *)buf + 1, &e, 16);
      if (!*e) { loraHash = h; loraHashNew = true; }
    }
    Serial.print(F("LORA RX ")); Serial.print((int)radio.getRSSI()); Serial.print(' ');
    Serial.print((int)(radio.getSNR() * 10)); Serial.print(' ');
    for (size_t i = 0; i < n && i < sizeof(buf) - 1; i++) Serial.write(buf[i] < 32 ? '?' : buf[i]);
    Serial.println();
  }
  loraRx();
}

// Aus, außer das Programm braucht den Funk (dann zurück zur gespeicherten Einstellung)
void loraOffKeepLogic() {
  loraOff();
  if (lgRunning && lgLora) loraLogicStart();
}

void handleLora(char *s) {
  if (!strncmp_P(s, PSTR("CFG "), 4)) loraConfig(s + 4, false);
  else if (!strncmp_P(s, PSTR("SAVE "), 5)) loraConfig(s + 5, true);
  else if (!strncmp_P(s, PSTR("TX "), 3)) loraSend(s + 3);
  else if (!strncmp_P(s, PSTR("LISTEN "), 7)) {
    loraListen = s[7] == '1';
    if (loraListen) loraRx(); else if (loraReady && !loraTxBusy) radio.standby();
    loraInfo();
  }
  else if (!strncmp_P(s, PSTR("OFF"), 3)) { loraOffKeepLogic(); loraInfo(); }
  else if (!strncmp_P(s, PSTR("INFO"), 4)) loraInfo();
  else loraErr(F("unbekannt"));
}
#endif

// Pegel für "logisch AUS" eines Logik-Ausgangs
uint8_t logicInverted(uint8_t p) {
  LBlock k;
  for (uint8_t i = 0; i < lgCount; i++) {
    lgBlock(i, k);
    if (isSink(k.type) && k.pin == p) return (k.flags >> 1) & 1;
  }
  return 0;
}

void applyFailsafe() {
  pcPresent = false;
  for (int p = 2; p < NPINS; p++) {
    if (mode_[p] != M_OUT) continue;
    if (lg_[p] & PF_SINK) {
      if (lg_[p] & PF_KEEP) continue;  // Logik läuft ohne PC weiter
      uint8_t kind = (lg_[p] >> 4) & 3;
      if (kind < 2) setOut(p, kind ^ logicInverted(p));
    } else if (fs_[p] >= 0) {
      setOut(p, fs_[p]);
    }
  }
  LBlock k;
  for (uint8_t i = 0; lgRunning && i < lgCount; i++) {  // Software-Eingänge: ihr Failsafe steht im Baustein
    lgBlock(i, k);
    if (k.type != B_VIN) continue;
    uint8_t kind = (k.flags >> 3) & 3;
    if (kind == 0) vin &= (uint16_t)~((uint16_t)1 << k.pin);
    else if (kind == 1) vin |= (uint16_t)1 << k.pin;
  }
  reportVin();
  displaysFailsafe();
#ifdef MEGAIO_LORA
  loraOffKeepLogic();  // ohne App nichts mehr funken – außer die gespeicherte Logik braucht den Funk
#endif
  Serial.println(F("FAILSAFE"));
}

void handle(char *s) {
  if (!strncmp_P(s, PSTR("TXT "), 4)) { handleText(s + 4); return; }
  if (!strncmp_P(s, PSTR("SC"), 2) && (s[2] == 'R' || s[2] == 'S') && s[3] == ' ') { handleScroll(s + 2); return; }
  if (!strncmp_P(s, PSTR("LG "), 3)) { handleLogic(s + 3); return; }
  if (!strncmp_P(s, PSTR("CLK"), 3)) { handleClock(s + 3); return; }
#ifdef ARDUINO_ARCH_ESP32
  if (!strncmp_P(s, PSTR("DVT "), 4)) { handleDval(s + 4); return; }
#endif
#ifdef MEGAIO_LORA
  if (!strncmp_P(s, PSTR("LORA "), 5)) { handleLora(s + 5); return; }
#endif
  char *cmd = strtok(s, " ");
  if (!cmd) return;
  char *a1 = strtok(NULL, " ");
  char *a2 = strtok(NULL, " ");
  char *a3 = strtok(NULL, " ");
  char *a4 = strtok(NULL, " ");
  int p = a1 ? atoi(a1) : -1;

  if (!strcmp_P(cmd, PSTR("PING"))) { Serial.println(F("PONG")); return; }
  if (!strcmp_P(cmd, PSTR("HELLO"))) { Serial.println(F(READY_LINE)); return; }
  if (!strcmp_P(cmd, PSTR("RESET"))) {  // Pins der Logik bleiben, wie sie sind
#ifdef MEGAIO_LORA
    loraOffKeepLogic();  // Funk bleibt aus, bis die App ihn neu einrichtet (oder die Logik ihn braucht)
#endif
    i2cReset();
    for (int i = 2; i < NPINS; i++) if (!lg_[i]) releasePin(i);
    if (lgUsesClock) i2cStart();
    return;
  }
  if (!strcmp_P(cmd, PSTR("SAFE"))) { applyFailsafe(); return; }
  if (!strcmp_P(cmd, PSTR("TIMEOUT"))) { timeoutMs = a1 ? strtoul(a1, NULL, 10) : 0; return; }
  if (!strcmp_P(cmd, PSTR("GET"))) {
    for (int i = 2; i < NPINS; i++) reportPin(i);
    reportVin();
#ifdef MEGAIO_DRIVERS
    drvForget();
#endif
    Serial.println(F("END"));
    return;
  }

  if (handleI2c(cmd, a1, a2, a3, a4)) return;

  if (!strcmp_P(cmd, PSTR("VI"))) {
    if (p < 0 || p >= VIN_COUNT || !a2) { err(F("Eingang")); return; }
    if (atoi(a2)) vin |= (uint16_t)1 << p; else vin &= (uint16_t)~((uint16_t)1 << p);
    reportVin();
    return;
  }

  if (!validPin(p)) { err(F("pin")); return; }

  if (lg_[p]) {  // Pin gehört der Logik
    if (!strcmp_P(cmd, PSTR("MODE"))) { reportPin(p); return; }
    if (!strcmp_P(cmd, PSTR("FS"))) return;
    if (!(lg_[p] & PF_SINK) || (lg_[p] & PF_ASSIGN)) { err(F("Pin wird von der Logik gesteuert")); return; }
  }

  if (!strcmp_P(cmd, PSTR("MODE"))) {
    if (!a2) { err(F("mode")); return; }
    if (i2cOn && (p == SDA || p == SCL) && strcmp_P(a2, PSTR("NONE"))) { err(F("Pin gehoert zum I2C-Bus")); return; }
    if (!strcmp_P(a2, PSTR("NONE"))) { releasePin(p); return; }
    if (strcmp_P(a2, PSTR("AIN")) && !digitalCapable(p)) { err(F("nur Analogeingang")); return; }
    if (!strcmp_P(a2, PSTR("OUT"))) {
      uint8_t lvl = a3 ? atoi(a3) : 0;
      pulseOn_[p] = false;
      isPwm_[p] = false;
      digitalWrite(p, lvl ? HIGH : LOW);  // Pegel vor pinMode setzen -> kein Glitch
      pinMode(p, OUTPUT);
      mode_[p] = M_OUT;
      val_[p] = lvl ? 1 : 0;
      report("S", p, val_[p]);
      return;
    }
    if (!strcmp_P(a2, PSTR("IN")) || !strcmp_P(a2, PSTR("INPU"))) {
      bool pu = !strcmp_P(a2, PSTR("INPU"));
      pinMode(p, pu ? INPUT_PULLUP : INPUT);
      mode_[p] = pu ? M_INPU : M_IN;
      inRaw_[p] = inStable_[p] = digitalRead(p);
      inSince_[p] = millis();
      reportPin(p);
      return;
    }
    if (!strcmp_P(a2, PSTR("AIN"))) {
      if (!isAnalogPin(p)) { err(F("kein Analogpin")); return; }
      if (digitalCapable(p)) pinMode(p, INPUT);
      mode_[p] = M_AIN;
      aLast_[p - FIRST_ANALOG] = analogRead(p - FIRST_ANALOG);
      reportPin(p);
      return;
    }
    err(F("mode"));
    return;
  }

  if (!strcmp_P(cmd, PSTR("FS"))) { fs_[p] = a2 ? constrain(atoi(a2), -1, 1) : -1; return; }

  if (mode_[p] != M_OUT) { err(F("kein Ausgang")); return; }

  if (!strcmp_P(cmd, PSTR("SET"))) { setOut(p, a2 ? atoi(a2) : 0); return; }
  if (!strcmp_P(cmd, PSTR("PWM"))) {
    if (!pwmPin(p)) { err(F("kein PWM-Pin")); return; }
    setPwm(p, a2 ? atoi(a2) : 0);
    return;
  }
  if (!strcmp_P(cmd, PSTR("PULSE"))) {
    unsigned long ms = a2 ? strtoul(a2, NULL, 10) : 500;
    uint8_t lvl = a3 ? atoi(a3) : 1;
    setOut(p, lvl);
    pulseOn_[p] = true;
    pulseRest_[p] = lvl ? 0 : 1;
    pulseStart_[p] = millis();
    pulseDur_[p] = ms;
    return;
  }
  err(F("unbekannt"));
}

void setup() {
#ifdef ARDUINO_ARCH_ESP32
  Serial.setRxBufferSize(1024);  // vor begin(); die App sendet Zeilen in Stößen
  EEPROM.begin(8 + LG_MAX * sizeof(LBlock) + 16);
  analogReadResolution(10);      // Werte 0..1023 wie beim Arduino
#endif
  Serial.begin(115200);
  for (int p = 0; p < NPINS; p++) { mode_[p] = M_NONE; fs_[p] = -1; }
  lgBoot();  // gespeicherte Logik läuft sofort, auch ohne PC
  lastRx = millis();
  Serial.println(F(READY_LINE));
}

void loop() {
  while (Serial.available()) {
    char ch = Serial.read();
    if (ch == '\n' || ch == '\r') {
      if (len_) {
        line_[len_] = 0;
        lastRx = millis();
        fsActive = false;
        pcPresent = true;
        handle(line_);
        len_ = 0;
      }
    } else if (len_ < sizeof(line_) - 1) {
      line_[len_++] = ch;
    }
  }

  unsigned long now = millis();

  for (int p = 2; p < NPINS; p++) {
    if (mode_[p] == M_OUT && pulseOn_[p] && now - pulseStart_[p] >= pulseDur_[p]) {
      setOut(p, pulseRest_[p]);
    } else if (mode_[p] == M_IN || mode_[p] == M_INPU) {
      uint8_t raw = digitalRead(p);
      if (raw != inRaw_[p]) { inRaw_[p] = raw; inSince_[p] = now; }
      else if (raw != inStable_[p] && now - inSince_[p] >= 20) { inStable_[p] = raw; report("IN", p, raw); }
    }
  }

  if (now - lastAnalog >= 100) {
    lastAnalog = now;
    for (int p = FIRST_ANALOG; p < NPINS; p++) {
      if (mode_[p] != M_AIN) continue;
      int v = analogRead(p - FIRST_ANALOG);  // Kanalnummer, gilt auch für A6/A7
      if (abs(v - aLast_[p - FIRST_ANALOG]) >= 4) { aLast_[p - FIRST_ANALOG] = v; report("A", p, v); }
    }
  }

  clockTask(now);
#ifdef ARDUINO_ARCH_ESP32
  dvalTask(now);
#endif
  scrollTask(now);
  i2cTask(now);
#ifdef MEGAIO_LORA
  loraTask(now);
#endif
#ifdef MEGAIO_DRIVERS
  if (!scanAddr) drvTask(now);
#endif
  lgTask(now);

  if (timeoutMs && !fsActive && now - lastRx > timeoutMs) {
    fsActive = true;
    applyFailsafe();
  }
}
