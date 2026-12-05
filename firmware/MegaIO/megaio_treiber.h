/*
  Schnittstelle für Treiberpakete (zusätzliche I²C-Module).

  Eine "treiber.cpp" im Paket sieht so aus:

    #include "megaio_treiber.h"

    static bool start(uint8_t adresse) { ... return true; }        // Gerät einrichten
    static bool lesen(uint8_t adresse, uint8_t nr, long *wert) { ... return true; }

    MEGAIO_TREIBER = { 1, start, NULL, lesen };   // Anzahl Werte, start, takt, lesen

  Regeln:
  - Alle Funktionen "static" machen, damit sich Pakete nicht in die Quere kommen.
  - Nichts darf lange blockieren (kein delay() in takt/lesen): Sonst reagiert der Arduino nicht mehr
    und der Failsafe wirkt nicht.
  - Wire ist schon gestartet (100 kHz, mit Zeitlimit). Keine Pins umstellen.
*/
#pragma once
#include <Arduino.h>
#include <Wire.h>

struct MegaIoTreiber {
  uint8_t werte;                                              // Anzahl Messwerte (1..4)
  bool (*start)(uint8_t adresse);                             // false: Gerät antwortet nicht
  void (*takt)(uint8_t adresse, unsigned long jetzt);         // in jedem Durchlauf; darf NULL sein
  bool (*lesen)(uint8_t adresse, uint8_t nr, long *wert);     // alle 500 ms; false: kein Wert
};

struct DrvEntry {
  const char *id;
  const MegaIoTreiber *treiber;
};
extern const DrvEntry DRV_TABLE[];
extern const uint8_t DRV_COUNT;

#define MEGAIO_TREIBER                      \
  extern const MegaIoTreiber TREIBER_NAME; \
  const MegaIoTreiber TREIBER_NAME
