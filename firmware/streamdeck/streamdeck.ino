/*
 * DIY Stream Deck - Firmware 2 (zusammen mit dem Windows-Programm)
 * Board: Waveshare ESP32-S3-Touch-LCD-4.3 (SKU 25948, 800x480, mit Touch)
 *
 * Das Geraet meldet nur "Kachel gedrueckt" ueber USB (virtueller COM-Port).
 * Was dann passiert, bestimmt das Programm auf dem PC. Es schickt auch
 * Beschriftung, Farbe und Symbol; das Geraet speichert sie dauerhaft.
 *
 * Protokoll (Textzeilen):
 *   PC -> Geraet:  HALLO                                  Antwort: SDECK 1
 *                  K <nr> <symbol> <RRGGBB> <0|1> <Text>  Kachel setzen
 *                  SPEICHERN                              Antwort: OK
 *   Geraet -> PC:  T <nr>                                 Kachel gedrueckt
 *
 * Bibliothek: "GFX Library for Arduino" (moononournation), ab Version 1.6.5
 */

#include <Arduino.h>
#include <Wire.h>
#include <Preferences.h>
#include <Arduino_GFX_Library.h>
#include "USB.h"
#include "USBCDC.h"

#if ARDUINO_USB_MODE
#error "Bitte unter Werkzeuge > USB Mode den Eintrag 'USB-OTG (TinyUSB)' waehlen."
#endif
#if ARDUINO_USB_CDC_ON_BOOT
#error "Bitte unter Werkzeuge > USB CDC On Boot den Eintrag 'Disabled' waehlen."
#endif

USBCDC UsbPc;   // Verbindung zum Programm (Buchse "USB")

// ---------------- Einstellungen ----------------
// true, wenn das Display kopfueber im Rahmen sitzt
// (z. B. damit die USB-Buchsen nach oben zeigen)
const bool UM_180_GRAD = false;

#define FARBE(r, g, b) ((uint16_t)((((r) & 0xF8) << 8) | (((g) & 0xFC) << 3) | ((b) >> 3)))

// Reihenfolge muss zur Liste SYMBOLE im PC-Programm passen
enum Symbol : uint8_t {
  S_GLOBUS, S_VIDEO, S_MUSIK, S_CHAT, S_SPIEL,
  S_ORDNER, S_FOTO, S_MIKRO, S_TONAUS, S_SCHLOSS,
  S_VORHER, S_PLAY, S_WEITER, S_LEISER, S_LAUTER,
  S_STERN, S_KEINS, S_ANZAHL
};

const int ANZAHL = 15;
const int MAX_TEXT = 12;

struct Kachel {
  char text[MAX_TEXT + 1];
  uint8_t symbol;
  uint8_t r, g, b;
  uint8_t wiederholen;   // beim Gedrueckthalten wiederholen
};

// Startbelegung, bis das PC-Programm eine eigene schickt
const Kachel STARTBELEGUNG[ANZAHL] = {
  {"Browser",    S_GLOBUS,  37, 99, 235,  0},
  {"YouTube",    S_VIDEO,   190, 40, 40,  0},
  {"Spotify",    S_MUSIK,   22, 130, 70,  0},
  {"Discord",    S_CHAT,    90, 80, 200,  0},
  {"Steam",      S_SPIEL,   35, 70, 110,  0},
  {"Explorer",   S_ORDNER,  180, 125, 20, 0},
  {"Screenshot", S_FOTO,    15, 125, 130, 0},
  {"Mikro",      S_MIKRO,   170, 45, 110, 0},
  {"Ton aus",    S_TONAUS,  120, 50, 50,  0},
  {"Sperren",    S_SCHLOSS, 80, 85, 95,   0},
  {"Vorher",     S_VORHER,  55, 60, 75,   0},
  {"Play/Pause", S_PLAY,    55, 60, 75,   0},
  {"Weiter",     S_WEITER,  55, 60, 75,   0},
  {"Leiser",     S_LEISER,  55, 60, 75,   1},
  {"Lauter",     S_LAUTER,  55, 60, 75,   1},
};

Kachel kacheln[ANZAHL];
Preferences speicher;

// ---------------- Hardware ----------------
const int PIN_SDA = 8;
const int PIN_SCL = 9;
const int PIN_TOUCH_INT = 4;

// CH422G (I/O-Erweiterung): jede Funktion hat eine eigene I2C-Adresse
const uint8_t CH422G_MODUS = 0x24;
const uint8_t CH422G_AUSGANG = 0x38;
// Bit 1 = Touch-Reset, Bit 2 = Hintergrundlicht, Bit 3 = LCD-Reset,
// Bit 4 = SD-Karte (inaktiv = 1), Bit 5 = USB/CAN (0 = USB)
const uint8_t IO_TOUCH_RESET = 0x18;  // Touch im Reset, Licht aus, USB
const uint8_t IO_DUNKEL      = 0x1A;  // Touch aktiv, Licht aus, USB
const uint8_t IO_NORMAL      = 0x1E;  // Touch aktiv, Licht an, USB

Arduino_ESP32RGBPanel *rgbpanel = new Arduino_ESP32RGBPanel(
  5 /* DE */, 3 /* VSYNC */, 46 /* HSYNC */, 7 /* PCLK */,
  1, 2, 42, 41, 40,           // Rot
  39, 0, 45, 48, 47, 21,      // Gruen
  14, 38, 18, 17, 10,         // Blau
  0, 40, 48, 88,              // HSYNC: Polaritaet, Front, Puls, Back
  0, 13, 3, 32,               // VSYNC: Polaritaet, Front, Puls, Back
  1, 16000000,                // PCLK invertiert, 16 MHz
  false, 0, 0,
  800 * 10);                  // Zwischenpuffer gegen verrutschtes Bild

Arduino_RGB_Display *gfx = new Arduino_RGB_Display(800, 480, rgbpanel, 0, true);

uint8_t touchAdresse = 0;
int touchMaxX = 800;
int touchMaxY = 480;

const uint16_t WEISS = 0xFFFF;
const uint16_t SCHWARZ = 0x0000;

const int SPALTEN = 5;
const int ZELLE = 160;
const int KACHEL_RAND = 4;

// ---------------- I/O-Erweiterung ----------------
void ch422g(uint8_t adresse, uint8_t wert) {
  Wire.beginTransmission(adresse);
  Wire.write(wert);
  Wire.endTransmission();
}

// ---------------- Touch (GT911) ----------------
bool touchRegisterLesen(uint16_t reg, uint8_t *ziel, size_t anzahl) {
  Wire.beginTransmission(touchAdresse);
  Wire.write((uint8_t)(reg >> 8));
  Wire.write((uint8_t)(reg & 0xFF));
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(touchAdresse, (uint8_t)anzahl) != anzahl) return false;
  for (size_t i = 0; i < anzahl; i++) ziel[i] = Wire.read();
  return true;
}

void touchRegisterSchreiben(uint16_t reg, uint8_t wert) {
  Wire.beginTransmission(touchAdresse);
  Wire.write((uint8_t)(reg >> 8));
  Wire.write((uint8_t)(reg & 0xFF));
  Wire.write(wert);
  Wire.endTransmission();
}

void touchSuchen() {
  const uint8_t moeglich[2] = {0x5D, 0x14};
  for (uint8_t a : moeglich) {
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) {
      touchAdresse = a;
      break;
    }
  }
  if (!touchAdresse) {
    Serial.println("Touch-Controller nicht gefunden.");
    return;
  }
  uint8_t d[4];
  if (touchRegisterLesen(0x8048, d, 4)) {
    int x = d[0] | (d[1] << 8);
    int y = d[2] | (d[3] << 8);
    if (x > 0 && y > 0) {
      touchMaxX = x;
      touchMaxY = y;
    }
  }
  Serial.printf("Touch an 0x%02X, Bereich %d x %d\n", touchAdresse, touchMaxX, touchMaxY);
}

// Rueckgabe: -1 = nichts Neues, 0 = kein Finger, 1 = Finger bei x/y
int touchLesen(int &x, int &y) {
  if (!touchAdresse) return -1;
  uint8_t status;
  if (!touchRegisterLesen(0x814E, &status, 1)) return -1;
  if (!(status & 0x80)) return -1;

  int ergebnis = 0;
  uint8_t punkte = status & 0x0F;
  if (punkte >= 1 && punkte <= 5) {
    uint8_t d[4];
    if (touchRegisterLesen(0x8150, d, 4)) {
      long rx = d[0] | (d[1] << 8);
      long ry = d[2] | (d[3] << 8);
      x = constrain(rx * 800 / touchMaxX, 0L, 799L);
      y = constrain(ry * 480 / touchMaxY, 0L, 479L);
      if (UM_180_GRAD) {
        x = 799 - x;
        y = 479 - y;
      }
      ergebnis = 1;
    }
  }
  touchRegisterSchreiben(0x814E, 0);
  return ergebnis;
}

// ---------------- Zeichnen ----------------
void dickeLinie(int x0, int y0, int x1, int y1, uint16_t f) {
  for (int dx = -2; dx <= 2; dx++)
    for (int dy = -2; dy <= 2; dy++)
      gfx->drawLine(x0 + dx, y0 + dy, x1 + dx, y1 + dy, f);
}

void lautsprecher(int x, int y, uint16_t f) {
  gfx->fillRect(x - 30, y - 10, 14, 20, f);
  gfx->fillTriangle(x - 18, y - 10, x, y - 26, x, y + 26, f);
  gfx->fillTriangle(x - 18, y - 10, x - 18, y + 10, x, y + 26, f);
}

// Symbol, mittig um x/y, ca. 64 x 56 Pixel. bg = Kachelfarbe
void symbolZeichnen(Symbol s, int x, int y, uint16_t f, uint16_t bg) {
  switch (s) {
    case S_GLOBUS:
      for (int r = 26; r <= 29; r++) gfx->drawCircle(x, y, r, f);
      dickeLinie(x - 25, y, x + 25, y, f);
      dickeLinie(x, y - 25, x, y + 25, f);
      dickeLinie(x - 20, y - 16, x + 20, y - 16, f);
      dickeLinie(x - 20, y + 16, x + 20, y + 16, f);
      break;
    case S_VIDEO:  // Filmklappe
      gfx->fillRect(x - 30, y - 8, 60, 34, f);
      gfx->fillRect(x - 30, y - 26, 60, 12, f);
      for (int i = -20; i <= 20; i += 20)
        gfx->fillTriangle(x + i, y - 26, x + i + 9, y - 26, x + i - 4, y - 15, bg);
      break;
    case S_MUSIK:  // Doppelnote
      gfx->fillCircle(x - 16, y + 18, 11, f);
      gfx->fillCircle(x + 20, y + 12, 11, f);
      gfx->fillRect(x - 10, y - 22, 5, 40, f);
      gfx->fillRect(x + 26, y - 28, 5, 40, f);
      gfx->fillTriangle(x - 10, y - 22, x + 31, y - 28, x + 31, y - 16, f);
      gfx->fillTriangle(x - 10, y - 22, x - 10, y - 10, x + 31, y - 16, f);
      break;
    case S_CHAT:  // Sprechblase
      gfx->fillRoundRect(x - 32, y - 26, 64, 42, 12, f);
      gfx->fillTriangle(x - 18, y + 14, x - 2, y + 14, x - 22, y + 29, f);
      for (int i = -16; i <= 16; i += 16) gfx->fillCircle(x + i, y - 5, 5, bg);
      break;
    case S_SPIEL:  // Gamepad
      gfx->fillRoundRect(x - 34, y - 18, 68, 36, 17, f);
      gfx->fillRect(x - 24, y - 3, 18, 6, bg);
      gfx->fillRect(x - 18, y - 9, 6, 18, bg);
      gfx->fillCircle(x + 12, y + 4, 4, bg);
      gfx->fillCircle(x + 21, y - 5, 4, bg);
      break;
    case S_ORDNER:
      gfx->fillRoundRect(x - 31, y - 24, 28, 14, 4, f);
      gfx->fillRoundRect(x - 31, y - 16, 62, 42, 5, f);
      gfx->fillRect(x - 31, y - 7, 62, 3, bg);
      break;
    case S_FOTO:  // Kamera
      gfx->fillRect(x - 12, y - 26, 24, 10, f);
      gfx->fillRoundRect(x - 32, y - 19, 64, 44, 7, f);
      gfx->fillCircle(x, y + 3, 15, bg);
      gfx->fillCircle(x, y + 3, 8, f);
      break;
    case S_MIKRO:
      gfx->fillRoundRect(x - 11, y - 30, 22, 40, 11, f);
      dickeLinie(x - 20, y - 2, x - 20, y + 6, f);
      dickeLinie(x + 20, y - 2, x + 20, y + 6, f);
      dickeLinie(x - 20, y + 6, x - 10, y + 18, f);
      dickeLinie(x + 20, y + 6, x + 10, y + 18, f);
      dickeLinie(x - 10, y + 18, x + 10, y + 18, f);
      gfx->fillRect(x - 2, y + 18, 5, 11, f);
      gfx->fillRect(x - 14, y + 27, 29, 5, f);
      break;
    case S_TONAUS:
      lautsprecher(x, y, f);
      dickeLinie(x + 9, y - 11, x + 29, y + 11, f);
      dickeLinie(x + 29, y - 11, x + 9, y + 11, f);
      break;
    case S_SCHLOSS:
      for (int r = 13; r <= 18; r++) gfx->drawCircle(x, y - 10, r, f);
      gfx->fillRect(x - 20, y - 9, 41, 12, bg);
      gfx->fillRect(x - 18, y - 11, 6, 14, f);
      gfx->fillRect(x + 13, y - 11, 6, 14, f);
      gfx->fillRoundRect(x - 26, y - 1, 53, 32, 6, f);
      gfx->fillCircle(x, y + 12, 5, bg);
      gfx->fillRect(x - 2, y + 12, 5, 11, bg);
      break;
    case S_VORHER:
      gfx->fillRect(x - 30, y - 22, 7, 45, f);
      gfx->fillTriangle(x - 22, y, x + 3, y - 22, x + 3, y + 22, f);
      gfx->fillTriangle(x + 3, y, x + 28, y - 22, x + 28, y + 22, f);
      break;
    case S_PLAY:
      gfx->fillTriangle(x - 28, y - 22, x - 28, y + 22, x + 4, y, f);
      gfx->fillRect(x + 10, y - 22, 7, 45, f);
      gfx->fillRect(x + 23, y - 22, 7, 45, f);
      break;
    case S_WEITER:
      gfx->fillTriangle(x - 28, y - 22, x - 28, y + 22, x - 3, y, f);
      gfx->fillTriangle(x - 3, y - 22, x - 3, y + 22, x + 22, y, f);
      gfx->fillRect(x + 23, y - 22, 7, 45, f);
      break;
    case S_LEISER:
      lautsprecher(x, y, f);
      gfx->fillRect(x + 9, y - 3, 22, 6, f);
      break;
    case S_LAUTER:
      lautsprecher(x, y, f);
      gfx->fillRect(x + 9, y - 3, 22, 6, f);
      gfx->fillRect(x + 17, y - 11, 6, 22, f);
      break;
    case S_STERN: {
      const int8_t p[10][2] = {{0, -30}, {7, -10}, {29, -9}, {12, 4}, {18, 25},
                               {0, 13}, {-18, 25}, {-12, 4}, {-29, -9}, {-7, -10}};
      for (int i = 0; i < 10; i++)
        gfx->fillTriangle(x, y, x + p[i][0], y + p[i][1],
                          x + p[(i + 1) % 10][0], y + p[(i + 1) % 10][1], f);
      break;
    }
    default:
      break;
  }
}

void kachelZeichnen(int i, bool gedrueckt) {
  const Kachel &k = kacheln[i];
  int px = (i % SPALTEN) * ZELLE;
  int py = (i / SPALTEN) * ZELLE;
  uint16_t farbe = FARBE(k.r, k.g, k.b);
  // helle Kacheln bekommen schwarze Schrift
  bool hell = (299L * k.r + 587L * k.g + 114L * k.b) / 1000 > 160;
  uint16_t vorn = hell ? SCHWARZ : WEISS;
  uint16_t grund = gedrueckt ? vorn : farbe;
  uint16_t schrift = gedrueckt ? farbe : vorn;

  gfx->fillRoundRect(px + KACHEL_RAND, py + KACHEL_RAND,
                     ZELLE - 2 * KACHEL_RAND, ZELLE - 2 * KACHEL_RAND, 18, grund);
  bool ohneSymbol = k.symbol == S_KEINS;
  if (!ohneSymbol) symbolZeichnen((Symbol)k.symbol, px + ZELLE / 2, py + 65, schrift, grund);

  gfx->setTextSize(2);        // 12 x 16 Pixel je Zeichen
  gfx->setTextColor(schrift);
  gfx->setCursor(px + (ZELLE - (int)strlen(k.text) * 12) / 2, py + (ohneSymbol ? 72 : 120));
  gfx->print(k.text);
}

// ---------------- Verbindung zum PC ----------------
int aktiv = -1;               // gedrueckte Kachel
bool pcDa = false;
unsigned long letzterGruss = 0;

// kleiner oranger Punkt oben links = Programm nicht verbunden
void pcPunkt() {
  gfx->fillCircle(5, 5, 4, pcDa ? SCHWARZ : FARBE(255, 140, 0));
}

void laden() {
  memcpy(kacheln, STARTBELEGUNG, sizeof(kacheln));
  if (speicher.begin("streamdeck", true)) {
    if (speicher.getBytesLength("kacheln") == sizeof(kacheln))
      speicher.getBytes("kacheln", kacheln, sizeof(kacheln));
    speicher.end();
  }
  for (Kachel &k : kacheln) {
    k.text[MAX_TEXT] = 0;
    if (k.symbol >= S_ANZAHL) k.symbol = S_KEINS;
  }
}

// schreibt nur bei Aenderungen, das schont den Flash-Speicher
void speichern() {
  if (!speicher.begin("streamdeck", false)) return;
  Kachel alt[ANZAHL];
  bool gleich = speicher.getBytesLength("kacheln") == sizeof(alt) &&
                speicher.getBytes("kacheln", alt, sizeof(alt)) == sizeof(alt) &&
                memcmp(alt, kacheln, sizeof(alt)) == 0;
  if (!gleich) speicher.putBytes("kacheln", kacheln, sizeof(kacheln));
  speicher.end();
}

void befehl(const char *z) {
  if (strcmp(z, "HALLO") == 0) {
    letzterGruss = millis();
    if (!pcDa) {
      pcDa = true;
      pcPunkt();
    }
    UsbPc.print("SDECK 1\n");
  } else if (strcmp(z, "SPEICHERN") == 0) {
    speichern();
    UsbPc.print("OK\n");
  } else if (z[0] == 'K' && z[1] == ' ') {
    int nr = -1, sym = -1, wdh = 0, pos = -1;
    unsigned int rgb = 0;
    if (sscanf(z, "K %d %d %6x %d %n", &nr, &sym, &rgb, &wdh, &pos) < 4 || pos < 0) return;
    if (nr < 0 || nr >= ANZAHL || sym < 0 || sym >= S_ANZAHL) return;
    Kachel neu;
    memset(&neu, 0, sizeof(neu));
    strncpy(neu.text, z + pos, MAX_TEXT);
    neu.symbol = sym;
    neu.r = (rgb >> 16) & 0xFF;
    neu.g = (rgb >> 8) & 0xFF;
    neu.b = rgb & 0xFF;
    neu.wiederholen = wdh ? 1 : 0;
    if (memcmp(&neu, &kacheln[nr], sizeof(neu)) != 0) {
      kacheln[nr] = neu;
      kachelZeichnen(nr, nr == aktiv);
    }
  }
}

void pcLesen() {
  static char zeile[64];
  static size_t laenge = 0;
  static bool zuLang = false;
  while (UsbPc.available()) {
    int c = UsbPc.read();
    if (c == '\n') {
      zeile[laenge] = 0;
      if (!zuLang) befehl(zeile);
      laenge = 0;
      zuLang = false;
    } else if (c != '\r') {
      if (laenge < sizeof(zeile) - 1) zeile[laenge++] = (char)c;
      else zuLang = true;
    }
  }
}

void ausloesen(int nr) {
  if (pcDa) UsbPc.printf("T %d\n", nr);
}

// ---------------- Start ----------------
void setup() {
  Serial.begin(115200);
  Wire.begin(PIN_SDA, PIN_SCL, 400000);

  // I/O-Erweiterung auf Ausgang, USB-Weg waehlen, Touch zuruecksetzen.
  // INT auf LOW waehrend des Resets stellt die Touch-Adresse 0x5D ein.
  ch422g(CH422G_MODUS, 0x01);
  ch422g(CH422G_AUSGANG, IO_TOUCH_RESET);
  pinMode(PIN_TOUCH_INT, OUTPUT);
  digitalWrite(PIN_TOUCH_INT, LOW);
  delay(20);
  ch422g(CH422G_AUSGANG, IO_DUNKEL);
  delay(60);
  pinMode(PIN_TOUCH_INT, INPUT);
  delay(60);

  if (!gfx->begin()) {
    Serial.println("Display-Start fehlgeschlagen. Ist 'PSRAM: OPI PSRAM' eingestellt?");
    while (true) delay(1000);
  }
  if (UM_180_GRAD) gfx->setRotation(2);
  gfx->fillScreen(SCHWARZ);
  laden();
  for (int i = 0; i < ANZAHL; i++) kachelZeichnen(i, false);
  pcPunkt();
  ch422g(CH422G_AUSGANG, IO_NORMAL);

  touchSuchen();

  USB.productName("DIY Stream Deck");
  UsbPc.setRxBufferSize(2048);   // alle 15 Kacheln kommen auf einmal
  UsbPc.enableReboot(false);     // Oeffnen des Ports darf nicht neu starten
  UsbPc.begin();
  UsbPc.setTxTimeoutMs(50);
  USB.begin();
}

// ---------------- Hauptschleife ----------------
bool fingerDa = false;
unsigned long letzterKontakt = 0;
unsigned long naechsteWiederholung = 0;

void loslassen() {
  if (aktiv >= 0) kachelZeichnen(aktiv, false);
  aktiv = -1;
  fingerDa = false;
}

void loop() {
  pcLesen();
  if (pcDa && millis() - letzterGruss > 7000) {   // Programm weg
    pcDa = false;
    pcPunkt();
  }

  int x = 0, y = 0;
  int t = touchLesen(x, y);
  unsigned long jetzt = millis();

  if (t == 1) {
    letzterKontakt = jetzt;
    if (!fingerDa) {          // neue Beruehrung: genau einmal ausloesen
      fingerDa = true;
      aktiv = (y / ZELLE) * SPALTEN + (x / ZELLE);
      kachelZeichnen(aktiv, true);
      ausloesen(aktiv);
      naechsteWiederholung = millis() + 400;
    }
  } else if (t == 0) {
    loslassen();
  }

  if (fingerDa) {
    if (millis() - letzterKontakt > 250) {
      loslassen();            // Sicherheitsnetz, falls "losgelassen" fehlt
    } else if (aktiv >= 0 && kacheln[aktiv].wiederholen &&
               (long)(millis() - naechsteWiederholung) >= 0) {
      ausloesen(aktiv);
      naechsteWiederholung = millis() + 120;
    }
  }

  delay(10);
}
