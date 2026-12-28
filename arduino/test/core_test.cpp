// Tests of what needs no board. From arduino/, with the ArduinoJson header in test/:
//   c++ -std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined -Isrc -Itest test/core_test.cpp -o core_test && ./core_test ../clients/cases.json
#include "FlyItalyADSBCore.h"

#include <algorithm>
#include <fstream>
#include <iostream>
#include <sstream>
#include <string>

static int failed = 0;
#define CHECK(what)                                                    \
  do {                                                                 \
    if (!(what)) {                                                     \
      failed++;                                                        \
      std::cerr << "line " << __LINE__ << ": " << #what << "\n";       \
    }                                                                  \
  } while (0)

// Gives the text a few bytes at a time, like a network.
struct Network {
  std::string text;
  size_t at = 0;
  int read() { return at < text.size() ? (unsigned char)text[at++] : -1; }
  size_t readBytes(char* to, size_t size) {
    size_t n = 0;
    while (n < size && at < text.size()) to[n++] = text[at++];
    return n;
  }
};

// The ESP32's secure client: the answer comes in pieces with a gap before each one, and "no
// data yet" is -1. After the last piece the server closes, or goes silent.
struct Board {
  static uint32_t now;
  static uint32_t millis() { return now; }
  static void delay(uint32_t ms) { now += ms; }
};
uint32_t Board::now = 4294966000u;  // millis() goes back to 0 during the test
struct SecureClient {
  std::string text;
  size_t piece;
  uint32_t gapMs;
  bool closes;
  size_t at = 0;
  uint32_t last = Board::now;
  int read(uint8_t* to, size_t size) {
    if (at == text.size() || (at % piece == 0 && Board::now - last < gapMs)) return -1;
    size_t n = std::min({size, piece - at % piece, text.size() - at});
    memcpy(to, text.data() + at, n);
    at += n;
    last = Board::now;
    return (int)n;
  }
  bool connected() { return at < text.size() || !closes; }
};

static int readSlowly(SecureClient client, Plane* planes, int& total) {
  fia::Patient<SecureClient, Board> in(client, 10000);
  return fia::readPlanes(in, 45.0, 9.0, false, planes, 8, total);
}

static int read(const std::string& text, Plane* planes, int max, int& total, bool ground = false) {
  Network in{text};
  return fia::readPlanes(in, 45.0, 9.0, ground, planes, max, total);
}

static std::string sky(int n) {
  std::ostringstream s;
  s << "{\"now\":1.5,\"count\":" << n << ",\"ac\":[";
  for (int i = 0; i < n; i++) {
    s << (i ? ",\n " : "") << "{\"hex\":\"" << std::hex << 0x400000 + i << std::dec << "\",\"flight\":\"T" << i
      << "   \",\"lat\":" << 45.0 + (n - i) * 0.001 << ",\"lon\":9.0,\"alt_baro\":" << i << ",\"nested\":{\"a\":[1,{\"b\":\"]}\"}]}}";
  }
  s << "]}";
  return s.str();
}

// ArduinoJson keeps a short number such as 51.47 as a float: its text has the right digits.
static double number(JsonVariantConst v) { return v == "NaN" ? NAN : atof(v.as<std::string>().c_str()); }

int main(int argc, char** argv) {
  char path[80];

  // The paths of the cases every client library shares.
  std::ifstream file(argc > 1 ? argv[1] : "../clients/cases.json");
  JsonDocument shared;
  CHECK(!deserializeJson(shared, file));
  int ran = 0;
  for (JsonObjectConst c : shared["cases"].as<JsonArrayConst>()) {
    JsonArrayConst call = c["call"];
    bool plain = call[0] == "near" && call.size() == 4;
    if (!plain && call[0] != "world") continue;
    ran++;
    bool world = call[0] == "world";
    double lat = world ? 0 : number(call[1]);
    bool made = fia::nearPath(lat, world ? 0 : number(call[2]), world ? 20040 : number(call[3]), path, sizeof path);
    if (c["error"]["kind"] == "input") {
      CHECK(!made);
      continue;
    }
    CHECK(made && std::string("GET ") + path == c["requests"][0].as<std::string>());
    JsonObjectConst first = c["answers"][0];
    if (first["headers"]["Retry-After"].is<const char*>()) {
      long seconds = atol(first["headers"]["Retry-After"].as<const char*>());
      CHECK(fia::nextDelayMs(first["status"], seconds, 2000, 1) == (uint32_t)(seconds < 2 ? 2 : seconds) * 1000);
    }
  }
  CHECK(ran >= 8);

  // Pauses.
  CHECK(fia::nextDelayMs(200, -1, 30000, 0) == 30000);
  CHECK(fia::nextDelayMs(503, 1, 30000, 1) == 30000);        // never sooner than asked for in the sketch
  CHECK(fia::nextDelayMs(0, -1, 30000, 1) == 30000);         // the first failure
  CHECK(fia::nextDelayMs(0, -1, 30000, 3) == 120000);        // then longer
  CHECK(fia::nextDelayMs(0, -1, 30000, 20) == 300000);       // up to 5 minutes
  CHECK(fia::nextDelayMs(0, -1, 600000, 20) == 600000);      // unless the sketch asks for more
  CHECK(fia::nextDelayMs(401, -1, 30000, 1) == 600000);      // a wrong key is not asked twice a minute
  CHECK(fia::nextDelayMs(429, 2000000, 30000, 1) == 86400000);  // the month's quota: a day, then it looks again

  // Reading.
  Plane planes[8];
  int total = -1;
  CHECK(read("{\"now\":1,\"count\":0,\"ac\":[]}", planes, 8, total) == 0 && total == 0);
  CHECK(read("{\"ac\" : [ \n ] , \"now\":1}", planes, 8, total) == 0);

  std::string one =
      "{\"count\":4,\"note\":\"not \\\"ac here\",\"ac\":["
      "{\"hex\":\"~2abc12\",\"flight\":\"RYR55NU \",\"r\":\"EI-DCL\",\"t\":\"B738\",\"lat\":45.1,\"lon\":9,\"alt_baro\":3500,\"gs\":251.6,\"track\":359.7,\"dbFlags\":0},"
      "{\"hex\":\"33ffd1\",\"lat\":45,\"lon\":9.05,\"alt_baro\":0,\"dbFlags\":9},"
      "{\"hex\":\"111111\",\"lat\":45.01,\"lon\":9,\"alt_baro\":\"ground\"},"
      "{\"hex\":\"222222\",\"flight\":\"NOPOS\"}]}";
  CHECK(read(one, planes, 8, total) == 2 && total == 2);
  CHECK(std::string(planes[0].hex) == "33ffd1" && planes[0].military && planes[0].callsign[0] == 0);
  CHECK(planes[0].hasAltitude && planes[0].altitudeFt == 0 && !planes[0].onGround && planes[0].speedKt == -1);
  CHECK(planes[0].bearing == 90 && std::string(planes[0].direction()) == "E");
  CHECK(std::string(planes[1].hex) == "~2abc12" && std::string(planes[1].callsign) == "RYR55NU");
  CHECK(std::string(planes[1].type) == "B738" && planes[1].speedKt == 252 && planes[1].track == 0);
  CHECK(planes[1].km > 11.0 && planes[1].km < 11.2 && std::string(planes[1].direction()) == "N");
  CHECK(read(one, planes, 8, total, true) == 3 && planes[0].onGround && !planes[0].hasAltitude);

  // Keeps the nearest, nearest first.
  CHECK(read(sky(500), planes, 8, total) == 8 && total == 500);
  CHECK(std::string(planes[0].callsign) == "T499" && std::string(planes[7].callsign) == "T492");
  CHECK(read(sky(5000), planes, 8, total) == 8 && total == 5000);
  CHECK(read(sky(3), planes, 0, total) == 0 && total == 3);

  // Cut anywhere, it is an error and never a crash or half an answer.
  std::string whole = sky(5);
  size_t end = whole.rfind(']');
  for (size_t n = 0; n <= end; n++) CHECK(read(whole.substr(0, n), planes, 8, total) == -1);
  for (const char* bad : {"", "hello", "{\"error\":\"busy\"}", "{\"ac\":null}", "{\"ac\":[1]}", "{\"ac\":[{\"hex\":\"1\"} {\"hex\":\"2\"}]}"}) {
    CHECK(read(bad, planes, 8, total) == -1);
  }

  // A long answer with gaps between its pieces is read whole, whatever their size.
  for (size_t piece : {1, 100, 256, 1369, 4096}) {
    CHECK(readSlowly({sky(500), piece, 300, true}, planes, total) == 8 && total == 500);
  }
  CHECK(readSlowly({sky(500), 1369, 9000, true}, planes, total) == 8 && total == 500);
  // Closed or silent halfway, it ends: at once when closed, after the timeout when silent.
  std::string half = sky(500).substr(0, 20000);
  uint32_t start = Board::now;
  CHECK(readSlowly({half, 1369, 0, true}, planes, total) == -1 && Board::now - start < 100);
  start = Board::now;
  CHECK(readSlowly({half, 1369, 0, false}, planes, total) == -1 && Board::now - start >= 10000 && Board::now - start < 10200);

  // Text longer than its place is cut, not written past it.
  CHECK(read("{\"ac\":[{\"hex\":\"123456789012\",\"flight\":\"ABCDEFGHIJKL\",\"r\":\"A-VERY-LONG-REGISTRATION\",\"t\":\"LONGER\",\"lat\":1,\"lon\":1}]}", planes, 8, total) == 1);
  CHECK(std::string(planes[0].callsign) == "ABCDEFGH" && std::string(planes[0].type) == "LONG");

  // Across the date line, and round the compass.
  float km;
  uint16_t bearing;
  fia::distance(0, 179.9, 0, -179.9, km, bearing);
  CHECK(km > 22 && km < 22.5 && bearing == 90);
  Plane p{};
  p.bearing = 359;
  CHECK(std::string(p.direction()) == "N");
  p.bearing = 200;
  CHECK(std::string(p.direction()) == "S");

  std::cout << (failed ? "FAILED: " : "ok: ") << failed << " failed, " << ran << " shared cases\n";
  return failed != 0;
}
