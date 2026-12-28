// The aircraft nearest to you, on the serial monitor (115200 baud).
//
// Fill in the five lines below. A free key takes a minute, commercial use allowed:
// https://flyitalyadsb.com/data/api/?utm_source=arduino&utm_campaign=esp32-library#api-key

#include <FlyItalyADSB.h>
#include <WiFi.h>

const char* WIFI_NAME = "your Wi-Fi";
const char* WIFI_PASSWORD = "its password";
const char* API_KEY = "your key";
const double HOME_LAT = 51.4700;
const double HOME_LON = -0.4543;

FlyItalyADSB sky(API_KEY, "planes-overhead/1.0");
Plane planes[8];

void setup() {
  Serial.begin(115200);
  WiFi.begin(WIFI_NAME, WIFI_PASSWORD);
  configTime(0, 0, "pool.ntp.org");  // the right time, to check the server's certificate
}

void loop() {
  if (WiFi.status() == WL_CONNECTED && sky.due()) {
    int count = sky.near(HOME_LAT, HOME_LON, 15, planes, 8);
    if (count < 0) {
      Serial.printf("%s, next try in %lu s\n", sky.error(), (unsigned long)sky.waitSeconds());
    } else {
      Serial.printf("\n%d aircraft within 15 km\n", sky.total());
      for (int i = 0; i < count; i++) {
        const Plane& p = planes[i];
        char altitude[12] = "?";
        if (p.hasAltitude) snprintf(altitude, sizeof altitude, "%ld ft", (long)p.altitudeFt);
        Serial.printf("%-8s %-4s %9s %5.1f km %s\n", p.callsign[0] ? p.callsign : p.hex, p.type, altitude,
                      p.km, p.direction());
      }
    }
  }
  // Your screen, buttons and lights go here: nothing above waits between requests.
}
