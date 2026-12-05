/*
  MegaIO Firmware – Arduino Mega 2560, Uno, Nano
  Wird von der MegaIO-Desktop-App per USB (115200 Baud) gesteuert.
  Die Pin-Belegung kommt komplett aus der App, hier ist nichts fest verdrahtet.

  Protokoll (eine Zeile pro Befehl, '\n' am Ende):
    HELLO                 -> READY MEGAIO <version> <MEGA|UNO|NANO>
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

  I2C (SDA/SCL, Adressen dezimal):
    I2C SCAN              Geräte suchen -> I2C <adr> ..., I2C END
    DSP <adr> LCD <sp> <z>  HD44780-Display mit PCF8574 einrichten
    DSP <adr> OLED        OLED 128x64 (SSD1306/SSD1315), 21 Zeichen x 8 Zeilen
    DSP <adr> OFF         Display nicht mehr beschreiben
    TXT <adr> <zeile> <text>
    NFC <adr>|OFF         PN532-Leser abfragen

  Meldungen an die App:
    S <p> <0|1>   digitaler Ausgangszustand
    P <p> <v>     PWM-Wert
    IN <p> <0|1>  digitaler Eingang (entprellt)
    A <p> <v>     Analogwert 0..1023
    FAILSAFE      Failsafe wurde ausgelöst
    CARD <uid>    RFID-Karte gelesen (Hex)
    I2COK <adr> 0     Gerät antwortet
    I2CERR <adr> 0    Gerät antwortet nicht
    ERR <text>
*/

#include <Wire.h>

#define FW_VERSION "3"

#if defined(ARDUINO_AVR_MEGA2560) || defined(ARDUINO_AVR_MEGA)
  #define BOARD_NAME "MEGA"
#elif defined(ARDUINO_AVR_NANO)
  #define BOARD_NAME "NANO"
#else
  #define BOARD_NAME "UNO"
#endif
#define READY_LINE "READY MEGAIO " FW_VERSION " " BOARD_NAME

const uint8_t FIRST_ANALOG = A0;                        // Mega 54, Uno/Nano 14
const uint8_t NPINS = FIRST_ANALOG + NUM_ANALOG_INPUTS;  // Mega 70, Uno 20, Nano 22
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
int aLast_[NUM_ANALOG_INPUTS];

unsigned long lastRx = 0;
unsigned long timeoutMs = 0;
unsigned long lastAnalog = 0;
bool fsActive = false;

char line_[64];
uint8_t len_ = 0;

bool validPin(int p) { return p >= 2 && p < NPINS; }  // 0/1 = USB-Seriell
bool pwmPin(int p) { return digitalPinHasPWM(p); }
// A6/A7 des Nano haben keinen digitalen Teil
bool digitalCapable(int p) { return p < NUM_DIGITAL_PINS; }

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

#if defined(ARDUINO_AVR_MEGA2560) || defined(ARDUINO_AVR_MEGA)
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
  char text[DISP_ROWS][DISP_COLS];
};
Display disp_[MAX_DISP];

bool i2cOn = false;
uint8_t scanAddr = 0;  // 0 = keine Suche aktiv

bool i2cStart() {
  if (i2cOn) return true;
  if (mode_[SDA] != M_NONE || mode_[SCL] != M_NONE) { err(F("I2C-Pins sind belegt")); return false; }
  Wire.begin();
  Wire.setClock(100000);
  Wire.setWireTimeout(3000, true);  // ein hängender Bus darf den Failsafe nicht blockieren
  i2cOn = true;
  return true;
}

bool i2cSend(uint8_t addr, const uint8_t *data, uint8_t n) {
  Wire.beginTransmission(addr);
  Wire.write(data, n);
  return Wire.endTransmission() == 0;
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

void addDisplay(uint8_t addr, uint8_t type, uint8_t cols, uint8_t rows) {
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
  d->row = 0;
  for (uint8_t r = 0; r < d->rows; r++) setRow(*d, r, "");
}

void displaysFailsafe() {
  for (uint8_t i = 0; i < MAX_DISP; i++) {
    if (disp_[i].type == D_NONE) continue;
    setRow(disp_[i], 0, "Keine Verbindung");
    for (uint8_t r = 1; r < disp_[i].rows; r++) setRow(disp_[i], r, "");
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
  bool ok = d.type == D_LCD ? lcdByte(d.addr, d.text[d.row][d.col], true)
                            : oledChar(d.addr, d.row, d.col, d.text[d.row][d.col]);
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

void i2cReset() {
  for (uint8_t i = 0; i < MAX_DISP; i++) disp_[i].type = D_NONE;
  nfcState = N_OFF;
  scanAddr = 0;
  if (i2cOn) { Wire.end(); i2cOn = false; }
}

void i2cTask(unsigned long now) {
  if (!i2cOn) return;
  if (scanAddr) {
    Wire.beginTransmission(scanAddr);
    if (Wire.endTransmission() == 0) { Serial.print(F("I2C ")); Serial.println(scanAddr); }
    if (++scanAddr > 119) { scanAddr = 0; Serial.println(F("I2C END")); }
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
    else { Display *d = findDisplay(addr); if (d) d->type = D_NONE; }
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
  if (d) setRow(*d, row, end);
}

// ================================================================== Pins
void setOut(int p, uint8_t v) {
  pulseOn_[p] = false;
  isPwm_[p] = false;
  digitalWrite(p, v ? HIGH : LOW);
  val_[p] = v ? 1 : 0;
  report("S", p, val_[p]);
}

void setPwm(int p, int v) {
  pulseOn_[p] = false;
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

void applyFailsafe() {
  for (int p = 2; p < NPINS; p++) {
    if (mode_[p] == M_OUT && fs_[p] >= 0) setOut(p, fs_[p]);
  }
  displaysFailsafe();
  Serial.println(F("FAILSAFE"));
}

void reportPin(int p) {
  switch (mode_[p]) {
    case M_OUT: report(isPwm_[p] ? "P" : "S", p, val_[p]); break;
    case M_IN:
    case M_INPU: report("IN", p, inStable_[p]); break;
    case M_AIN: report("A", p, aLast_[p - FIRST_ANALOG]); break;
  }
}

void handle(char *s) {
  if (!strncmp_P(s, PSTR("TXT "), 4)) { handleText(s + 4); return; }
  char *cmd = strtok(s, " ");
  if (!cmd) return;
  char *a1 = strtok(NULL, " ");
  char *a2 = strtok(NULL, " ");
  char *a3 = strtok(NULL, " ");
  char *a4 = strtok(NULL, " ");
  int p = a1 ? atoi(a1) : -1;

  if (!strcmp_P(cmd, PSTR("PING"))) { Serial.println(F("PONG")); return; }
  if (!strcmp_P(cmd, PSTR("HELLO"))) { Serial.println(F(READY_LINE)); return; }
  if (!strcmp_P(cmd, PSTR("RESET"))) { i2cReset(); for (int i = 2; i < NPINS; i++) releasePin(i); return; }
  if (!strcmp_P(cmd, PSTR("SAFE"))) { applyFailsafe(); return; }
  if (!strcmp_P(cmd, PSTR("TIMEOUT"))) { timeoutMs = a1 ? strtoul(a1, NULL, 10) : 0; return; }
  if (!strcmp_P(cmd, PSTR("GET"))) {
    for (int i = 2; i < NPINS; i++) reportPin(i);
    Serial.println(F("END"));
    return;
  }

  if (handleI2c(cmd, a1, a2, a3, a4)) return;

  if (!validPin(p)) { err(F("pin")); return; }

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
      if (p < FIRST_ANALOG) { err(F("kein Analogpin")); return; }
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
  Serial.begin(115200);
  for (int p = 0; p < NPINS; p++) { mode_[p] = M_NONE; fs_[p] = -1; }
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

  i2cTask(now);

  if (timeoutMs && !fsActive && now - lastRx > timeoutMs) {
    fsActive = true;
    applyFailsafe();
  }
}
