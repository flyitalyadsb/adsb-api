// The parts of the library that need no board: addresses, distances, pauses and reading
// the answer. test/core_test.cpp runs them on a computer.
#pragma once

#include <ArduinoJson.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

/// One aircraft, as a display needs it.
struct Plane {
  char hex[8];           ///< 24-bit ICAO address; a leading ~ marks a non-ICAO one
  char callsign[9];      ///< "" when the aircraft sends none
  char registration[12]; ///< "" when unknown
  char type[5];          ///< ICAO type designator, for example A320; "" when unknown
  float lat, lon;
  float km;              ///< distance from the centre of the request
  uint16_t bearing;      ///< direction from the centre, in degrees: 0 north, 90 east
  int32_t altitudeFt;    ///< only when hasAltitude
  int16_t speedKt;       ///< -1 when unknown
  int16_t track;         ///< where it is heading, in degrees; -1 when unknown
  bool hasAltitude;
  bool onGround;
  bool military;

  /// "N", "NE", "E"... from the centre of the request.
  const char* direction() const {
    static const char* const names[] = {"N", "NE", "E", "SE", "S", "SW", "W", "NW"};
    return names[((bearing + 22) / 45) % 8];
  }
};

namespace fia {

const char FIELDS[] = "flight,r,t,lat,lon,alt_baro,gs,track,dbFlags";

/// A number with at most 6 decimals and no exponent. `out` needs 16 bytes.
inline void decimal(double value, char* out, size_t size) {
  snprintf(out, size, "%.6f", value);
  char* end = out + strlen(out) - 1;
  while (*end == '0') *end-- = 0;
  if (*end == '.') *end = 0;
  if (strcmp(out, "-0") == 0) strcpy(out, "0");
}

/// The path of a request, or false when an argument is out of range (NaN included).
inline bool nearPath(double lat, double lon, double km, char* out, size_t size) {
  if (!(lat >= -90 && lat <= 90 && lon >= -180 && lon <= 180 && km >= 0 && km <= 20040)) return false;
  char a[16], b[16], c[16];
  decimal(lat, a, sizeof a);
  decimal(lon, b, sizeof b);
  decimal(km, c, sizeof c);
  return snprintf(out, size, "/v2/lat/%s/lon/%s/dist/%s", a, b, c) < (int)size;
}

/// How long to wait before the next request.
///
/// status: the HTTP status, 0 or less when there was no answer. retryAfterS: the seconds the
/// API asked for, -1 when it did not. failures: how many requests have failed in a row.
inline uint32_t nextDelayMs(int status, int32_t retryAfterS, uint32_t everyMs, uint8_t failures) {
  const uint32_t MINUTE = 60000, DAY = 86400000;
  if (status == 200) return everyMs;
  uint32_t wait = everyMs;
  if (status == 401 || status == 403) {
    wait = 10 * MINUTE;  // a wrong key or a plan limit: asking again soon changes nothing
  } else if (retryAfterS < 0) {
    for (uint8_t i = 1; i < failures && wait < 5 * MINUTE; i++) wait *= 2;
    if (wait > 5 * MINUTE) wait = 5 * MINUTE;
  }
  if (retryAfterS >= 0) {
    uint32_t asked = retryAfterS > 86400 ? DAY : (uint32_t)retryAfterS * 1000;
    if (asked > wait) wait = asked;
  }
  return wait > everyMs ? wait : everyMs;
}

inline void distance(double lat1, double lon1, double lat2, double lon2, float& km, uint16_t& bearing) {
  const double rad = 3.14159265358979 / 180;
  double dLat = (lat2 - lat1) * rad, dLon = (lon2 - lon1) * rad;
  double a = sin(dLat / 2), b = sin(dLon / 2);
  double h = a * a + cos(lat1 * rad) * cos(lat2 * rad) * b * b;
  km = 12742 * asin(sqrt(h > 1 ? 1 : h));
  double y = sin(dLon) * cos(lat2 * rad);
  double x = cos(lat1 * rad) * sin(lat2 * rad) - sin(lat1 * rad) * cos(lat2 * rad) * cos(dLon);
  bearing = (uint16_t)lround(fmod(atan2(y, x) / rad + 360, 360)) % 360;
}

inline void copyText(const char* from, char* to, size_t size) {
  size_t n = 0;
  if (from) {
    while (from[n] && n + 1 < size) {
      to[n] = from[n];
      n++;
    }
  }
  while (n && to[n - 1] == ' ') n--;  // callsigns come padded with spaces
  to[n] = 0;
}

/// False when the aircraft has no position yet.
inline bool toPlane(JsonObjectConst a, double lat, double lon, Plane& p) {
  if (!a["lat"].is<double>() || !a["lon"].is<double>()) return false;
  copyText(a["hex"], p.hex, sizeof p.hex);
  copyText(a["flight"], p.callsign, sizeof p.callsign);
  copyText(a["r"], p.registration, sizeof p.registration);
  copyText(a["t"], p.type, sizeof p.type);
  p.lat = a["lat"];
  p.lon = a["lon"];
  distance(lat, lon, a["lat"], a["lon"], p.km, p.bearing);
  p.onGround = a["alt_baro"].is<const char*>();  // the word "ground"
  p.hasAltitude = a["alt_baro"].is<double>();
  p.altitudeFt = p.hasAltitude ? (int32_t)a["alt_baro"].as<double>() : 0;
  p.speedKt = a["gs"].is<double>() ? (int16_t)lround(a["gs"].as<double>()) : -1;
  p.track = a["track"].is<double>() ? (int16_t)(lround(a["track"].as<double>()) % 360) : -1;
  p.military = (a["dbFlags"] | 0) & 1;
  return true;
}

/// Puts a plane in a list sorted by distance, keeping the nearest `max`.
inline void keepNearest(const Plane& p, Plane* planes, int& count, int max) {
  if (max <= 0 || (count == max && p.km >= planes[max - 1].km)) return;
  int i = count < max ? count++ : max - 1;
  for (; i > 0 && planes[i - 1].km > p.km; i--) planes[i] = planes[i - 1];
  planes[i] = p;
}

/// Reads from a connection and waits when the next bytes are not here yet. The secure client
/// of the ESP32 core answers "no data yet" as an error, so its own readBytes() gives up at the
/// first gap in a long answer. Ends when the server has closed or after `timeoutMs` of silence.
/// Board has millis() and delay().
template <typename Client, typename Board>
class Patient {
 public:
  Patient(Client& client, uint32_t timeoutMs) : client_(client), timeoutMs_(timeoutMs) {}

  size_t readBytes(char* to, size_t size) {
    size_t n = 0;
    while (n < size && (at_ < have_ || fill())) to[n++] = (char)buffer_[at_++];
    return n;
  }

 private:
  bool fill() {
    at_ = have_ = 0;
    for (uint32_t start = Board::millis(); Board::millis() - start < timeoutMs_; Board::delay(2)) {
      bool open = client_.connected();  // before reading: what came with the closing is still read
      int got = client_.read(buffer_, sizeof buffer_);
      if (got > 0) {
        have_ = got;
        return true;
      }
      if (!open) return false;
    }
    return false;
  }

  Client& client_;
  uint32_t timeoutMs_;
  int at_ = 0, have_ = 0;
  uint8_t buffer_[256];
};

/// The next character that is not white space, or 0 at the end.
template <typename Reader>
char nextChar(Reader& in) {
  char c;
  while (in.readBytes(&c, 1) == 1) {
    if (c != ' ' && c != '\n' && c != '\r' && c != '\t') return c;
  }
  return 0;
}

/// A reader that gives back one character already taken.
template <typename Reader>
class PutBack {
 public:
  PutBack(Reader& in, char first) : in_(in), first_(first) {}
  int read() {
    char c;
    return readBytes(&c, 1) == 1 ? (unsigned char)c : -1;
  }
  size_t readBytes(char* to, size_t size) {
    if (!first_ || !size) return in_.readBytes(to, size);
    *to = first_;
    first_ = 0;
    return size == 1 ? 1 : 1 + in_.readBytes(to + 1, size - 1);
  }

 private:
  Reader& in_;
  char first_;
};

/// Reads {"now":...,"ac":[{...},{...}]} one aircraft at a time, so that the memory used does
/// not grow with the answer. Returns how many planes were kept, or -1 when the answer is cut
/// or is not what we asked for. `total` counts every aircraft with a position.
template <typename Reader>
int readPlanes(Reader& in, double lat, double lon, bool withGround, Plane* planes, int max, int& total) {
  total = 0;
  const char* const key = "\"ac\"";
  for (int matched = 0; matched < 4;) {
    char c;
    if (in.readBytes(&c, 1) != 1) return -1;
    matched = c == key[matched] ? matched + 1 : (c == '"' ? 1 : 0);
  }
  if (nextChar(in) != ':' || nextChar(in) != '[') return -1;

  int count = 0;
  char c = nextChar(in);
  if (c == ']') return 0;
  JsonDocument doc;
  while (c == '{') {
    PutBack<Reader> one(in, c);
    if (deserializeJson(doc, one)) return -1;
    Plane p;
    if (toPlane(doc.as<JsonObjectConst>(), lat, lon, p) && (withGround || !p.onGround)) {
      total++;
      keepNearest(p, planes, count, max);
    }
    c = nextChar(in);
    if (c == ']') return count;
    if (c != ',') return -1;
    c = nextChar(in);
  }
  return -1;
}

}  // namespace fia
