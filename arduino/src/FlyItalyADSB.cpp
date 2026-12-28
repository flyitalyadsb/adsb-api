#ifndef ARDUINO_ARCH_ESP32
#error "This library is for ESP32 boards."
#endif

#include "FlyItalyADSB.h"

#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>

#include "FlyItalyADSBRoots.h"

namespace {
const uint16_t TIMEOUT_MS = 10000;
struct Board {
  static uint32_t millis() { return ::millis(); }
  static void delay(uint32_t ms) { ::delay(ms); }
};
}  // namespace

int FlyItalyADSB::near(double lat, double lon, double km, Plane* planes, int max) {
  char path[80];
  if (!fia::nearPath(lat, lon, km, path, sizeof path)) return done(0, -1, "wrong position");
  if (!key_ || !*key_) return done(401, -1, "no API key");
  if (WiFi.status() != WL_CONNECTED) return done(0, -1, "no Wi-Fi");

  WiFiClientSecure tls;
  tls.setCACert(ROOT_CA);
  HTTPClient http;
  http.useHTTP10(true);  // no chunks, so the answer can be read as it arrives
  http.setTimeout(TIMEOUT_MS);
  String url = String("https://api.flyitalyadsb.com") + path + "?fields=" + fia::FIELDS;
  if (!http.begin(tls, url)) return done(0, -1, "no connection");
  http.setUserAgent(String(app_ ? app_ : "") + " flyitalyadsb-esp32/0.1.0");
  http.addHeader("X-Api-Key", key_);
  const char* headers[] = {"Retry-After"};
  http.collectHeaders(headers, 1);

  int status = http.GET();
  int32_t retryAfterS = http.hasHeader("Retry-After") ? http.header("Retry-After").toInt() : -1;
  if (status != 200) {
    http.end();
    switch (status) {
      case 401: return done(status, retryAfterS, "wrong API key");
      case 403: return done(status, retryAfterS, "not in your plan");
      case 429: return done(status, retryAfterS, "too many requests");
      case 503: return done(status, retryAfterS, "server busy");
    }
    return done(status, retryAfterS, status > 0 ? "server error" : "no connection");
  }
  int total;
  fia::Patient<WiFiClientSecure, Board> answer(tls, TIMEOUT_MS);
  int count = fia::readPlanes(answer, lat, lon, withGround_, planes, max, total);
  http.end();
  if (count < 0) return done(0, -1, "answer cut short");
  total_ = total;
  done(200, -1, "");
  return count;
}

int FlyItalyADSB::done(int status, int32_t retryAfterS, const char* error) {
  status_ = status;
  error_ = error;
  failures_ = status == 200 ? 0 : (failures_ < 20 ? failures_ + 1 : failures_);
  waitMs_ = fia::nextDelayMs(status, retryAfterS, everyMs_, failures_);
  lastMs_ = millis();
  asked_ = true;
  return -1;
}
