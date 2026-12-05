// Beispieltreiber: Temperatur der DS3231 (Register 0x11/0x12, Schritte von 0,25 °C)
#include "megaio_treiber.h"

static bool registerLesen(uint8_t adresse, uint8_t ab, uint8_t *ziel, uint8_t anzahl) {
  Wire.beginTransmission(adresse);
  Wire.write(ab);
  if (Wire.endTransmission() != 0) return false;
  if (Wire.requestFrom(adresse, anzahl) != anzahl) return false;
  for (uint8_t i = 0; i < anzahl; i++) ziel[i] = Wire.read();
  return true;
}

static bool start(uint8_t adresse) {
  uint8_t b[2];
  return registerLesen(adresse, 0x11, b, 2);
}

static bool lesen(uint8_t adresse, uint8_t nr, long *wert) {
  uint8_t b[2];
  if (nr != 0 || !registerLesen(adresse, 0x11, b, 2)) return false;
  *wert = (long)(int8_t)b[0] * 4 + (b[1] >> 6);  // Viertelgrad
  return true;
}

MEGAIO_TREIBER = { 1, start, NULL, lesen };
