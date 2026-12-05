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

  Meldungen an die App:
    S <p> <0|1>   digitaler Ausgangszustand
    P <p> <v>     PWM-Wert
    IN <p> <0|1>  digitaler Eingang (entprellt)
    A <p> <v>     Analogwert 0..1023
    FAILSAFE      Failsafe wurde ausgelöst
    ERR <text>
*/

#define FW_VERSION "2"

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
  Serial.println("FAILSAFE");
}

void reportPin(int p) {
  switch (mode_[p]) {
    case M_OUT: report(isPwm_[p] ? "P" : "S", p, val_[p]); break;
    case M_IN:
    case M_INPU: report("IN", p, inStable_[p]); break;
    case M_AIN: report("A", p, aLast_[p - FIRST_ANALOG]); break;
  }
}

void err(const char *msg) { Serial.print("ERR "); Serial.println(msg); }

void handle(char *s) {
  char *cmd = strtok(s, " ");
  if (!cmd) return;
  char *a1 = strtok(NULL, " ");
  char *a2 = strtok(NULL, " ");
  char *a3 = strtok(NULL, " ");
  int p = a1 ? atoi(a1) : -1;

  if (!strcmp(cmd, "PING")) { Serial.println("PONG"); return; }
  if (!strcmp(cmd, "HELLO")) { Serial.println(F(READY_LINE)); return; }
  if (!strcmp(cmd, "RESET")) { for (int i = 2; i < NPINS; i++) releasePin(i); return; }
  if (!strcmp(cmd, "SAFE")) { applyFailsafe(); return; }
  if (!strcmp(cmd, "TIMEOUT")) { timeoutMs = a1 ? strtoul(a1, NULL, 10) : 0; return; }
  if (!strcmp(cmd, "GET")) {
    for (int i = 2; i < NPINS; i++) reportPin(i);
    Serial.println("END");
    return;
  }

  if (!validPin(p)) { err("pin"); return; }

  if (!strcmp(cmd, "MODE")) {
    if (!a2) { err("mode"); return; }
    if (!strcmp(a2, "NONE")) { releasePin(p); return; }
    if (strcmp(a2, "AIN") && !digitalCapable(p)) { err("nur Analogeingang"); return; }
    if (!strcmp(a2, "OUT")) {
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
    if (!strcmp(a2, "IN") || !strcmp(a2, "INPU")) {
      bool pu = !strcmp(a2, "INPU");
      pinMode(p, pu ? INPUT_PULLUP : INPUT);
      mode_[p] = pu ? M_INPU : M_IN;
      inRaw_[p] = inStable_[p] = digitalRead(p);
      inSince_[p] = millis();
      reportPin(p);
      return;
    }
    if (!strcmp(a2, "AIN")) {
      if (p < FIRST_ANALOG) { err("kein Analogpin"); return; }
      if (digitalCapable(p)) pinMode(p, INPUT);
      mode_[p] = M_AIN;
      aLast_[p - FIRST_ANALOG] = analogRead(p - FIRST_ANALOG);
      reportPin(p);
      return;
    }
    err("mode");
    return;
  }

  if (!strcmp(cmd, "FS")) { fs_[p] = a2 ? constrain(atoi(a2), -1, 1) : -1; return; }

  if (mode_[p] != M_OUT) { err("kein Ausgang"); return; }

  if (!strcmp(cmd, "SET")) { setOut(p, a2 ? atoi(a2) : 0); return; }
  if (!strcmp(cmd, "PWM")) {
    if (!pwmPin(p)) { err("kein PWM-Pin"); return; }
    setPwm(p, a2 ? atoi(a2) : 0);
    return;
  }
  if (!strcmp(cmd, "PULSE")) {
    unsigned long ms = a2 ? strtoul(a2, NULL, 10) : 500;
    uint8_t lvl = a3 ? atoi(a3) : 1;
    setOut(p, lvl);
    pulseOn_[p] = true;
    pulseRest_[p] = lvl ? 0 : 1;
    pulseStart_[p] = millis();
    pulseDur_[p] = ms;
    return;
  }
  err("unbekannt");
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

  if (timeoutMs && !fsActive && now - lastRx > timeoutMs) {
    fsActive = true;
    applyFailsafe();
  }
}
