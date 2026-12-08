// Load cell firmware v2 for Laser Dashboard 3.0 (design section 7.2).
// Extends the original load_sensor.ino (same pins, same HX711 library, raw counts only).
//
// Output at 115200 baud:
//   LOADCELL v2 rate=<Hz>          banner, printed at start and every 5 s (port identification)
//   <seq>,<micros>,<raw>            one line per HX711 sample
// The host detects dropped lines by seq and measures the real sample rate.
// The HX711 rate (10 or 80 samples/s) is set by the board's RATE pin, not by software;
// RATE_HZ below must be set to match the board so the banner is truthful.

#include "HX711.h"

const int DOUT_PIN = 6;   // DAT connected to D6
const int SCK_PIN  = 7;   // CLK connected to D7
const int VCC_PIN  = 5;   // VCC connected to D5
const int GND_PIN  = 8;   // GND connected to D8
const int RATE_HZ  = 10;  // 10 or 80, as wired on the HX711 board (open item H5)

HX711 scale;
unsigned long seq = 0;
unsigned long lastBanner = 0;

void printBanner() {
  Serial.print("LOADCELL v2 rate=");
  Serial.println(RATE_HZ);
}

void setup() {
  Serial.begin(115200);
  pinMode(VCC_PIN, OUTPUT);
  pinMode(GND_PIN, OUTPUT);
  digitalWrite(VCC_PIN, HIGH);
  digitalWrite(GND_PIN, LOW);
  scale.begin(DOUT_PIN, SCK_PIN);
  printBanner();
  lastBanner = millis();
}

void loop() {
  if (scale.is_ready()) {
    long raw = scale.read();   // raw ADC counts, no tare or scale (the host does that)
    Serial.print(seq++);
    Serial.print(',');
    Serial.print(micros());
    Serial.print(',');
    Serial.println(raw);
  }
  if (millis() - lastBanner > 5000UL) {
    printBanner();
    lastBanner = millis();
  }
}
