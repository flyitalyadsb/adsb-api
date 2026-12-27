// The library on an emulated ESP32: the key is typed on the serial port, never compiled in.
#include <Arduino.h>
#include <FlyItalyADSB.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include "FlyItalyADSBRoots.h"

#include "esp_eth.h"
#include "esp_event.h"
#include "esp_netif.h"

extern "C" wl_status_t __wrap__ZN12WiFiSTAClass6statusEv() { return WL_CONNECTED; }

static volatile bool online = false;

static void network() {
  esp_netif_init();
  esp_event_loop_create_default();
  esp_netif_config_t cfg = ESP_NETIF_DEFAULT_ETH();
  esp_netif_t* netif = esp_netif_new(&cfg);
  eth_mac_config_t mac = ETH_MAC_DEFAULT_CONFIG();
  eth_phy_config_t phy = ETH_PHY_DEFAULT_CONFIG();
  phy.autonego_timeout_ms = 100;
  esp_eth_config_t eth = ETH_DEFAULT_CONFIG(esp_eth_mac_new_openeth(&mac), esp_eth_phy_new_dp83848(&phy));
  esp_eth_handle_t handle = nullptr;
  ESP_ERROR_CHECK(esp_eth_driver_install(&eth, &handle));
  ESP_ERROR_CHECK(esp_netif_attach(netif, esp_eth_new_netif_glue(handle)));
  esp_event_handler_register(IP_EVENT, IP_EVENT_ETH_GOT_IP, [](void*, esp_event_base_t, int32_t, void*) { online = true; }, nullptr);
  ESP_ERROR_CHECK(esp_eth_start(handle));
}

static String line() {
  String s;
  for (;;) {
    while (Serial.available()) {
      char c = Serial.read();
      if (c == '\n') return s;
      if (c != '\r') s += c;
    }
    delay(5);
  }
}

static void ask(FlyItalyADSB& sky, const char* what, double lat, double lon, double km) {
  static Plane planes[8];
  uint32_t before = ESP.getFreeHeap(), t = millis();
  int count = sky.near(lat, lon, km, planes, 8);
  Serial.printf("\n[%s] count=%d total=%d status=%d error='%s' wait=%lus due=%d took=%lums heap %lu -> %lu, lowest ever %lu, stack left %u\n", what, count,
                sky.total(), sky.status(), sky.error(), (unsigned long)sky.waitSeconds(), sky.due(), (unsigned long)(millis() - t), (unsigned long)before,
                (unsigned long)ESP.getFreeHeap(), (unsigned long)ESP.getMinFreeHeap(), (unsigned)uxTaskGetStackHighWaterMark(nullptr));
  for (int i = 0; i < count; i++) {
    const Plane& p = planes[i];
    Serial.printf("  %-8s %-4s %6ld ft %6.1f km %s\n", p.callsign[0] ? p.callsign : p.hex, p.type, p.hasAltitude ? (long)p.altitudeFt : -1L, p.km, p.direction());
  }
}

struct Counting {
  Stream& in;
  size_t bytes = 0;
  uint32_t longest = 0;
  char tail[41] = {0};
  size_t readBytes(char* to, size_t n) {
    uint32_t t = millis();
    size_t got = in.readBytes(to, n);
    if (millis() - t > longest) longest = millis() - t;
    bytes += got;
    for (size_t i = 0; i < got; i++) { memmove(tail, tail + 1, 39); tail[39] = to[i] < 32 ? ' ' : to[i]; }
    return got;
  }
};

static void diagnose(const String& key, bool parse) {
  WiFiClientSecure tls;
  tls.setCACert(ROOT_CA);
  HTTPClient http;
  http.useHTTP10(true);
  http.setTimeout(10000);
  http.begin(tls, String("https://api.flyitalyadsb.com/v2/lat/50.5/lon/4.5/dist/500?fields=") + fia::FIELDS);
  http.addHeader("X-Api-Key", key);
  uint32_t t = millis();
  int status = http.GET();
  uint32_t head = millis() - t;
  Counting in{http.getStream()};
  static Plane planes[8];
  int total = 0, count = -2;
  if (parse) count = fia::readPlanes(in, 50.5, 4.5, false, planes, 8, total);
  else { char c; while (in.readBytes(&c, 1) == 1) {} }
  Serial.printf("[diagnose parse=%d] status=%d size=%d head=%lums body=%lums bytes=%u count=%d total=%d longest wait=%lums timeout=%lu connected=%d tail=%s\n", parse, status, http.getSize(),
                (unsigned long)head, (unsigned long)(millis() - t - head), (unsigned)in.bytes, count, total, (unsigned long)in.longest, (unsigned long)tls.getTimeout(), tls.connected(), in.tail);
  http.end();
}

static void run(void*) {
  Serial.println("READY");
  String key = line();
  uint32_t t = millis();
  while (!online && millis() - t < 20000) delay(50);
  Serial.printf("network=%d key=%u characters\n", online, key.length());
  configTime(0, 0, "pool.ntp.org");
  for (t = millis(); time(nullptr) < 1700000000 && millis() - t < 20000;) delay(100);
  Serial.printf("clock=%lld\n", (long long)time(nullptr));
  FlyItalyADSB wrong("not-a-key", "emulator/1.0");
  ask(wrong, "wrong key", 51.47, -0.4543, 15);
  FlyItalyADSB sky(key.c_str(), "emulator/1.0");
  sky.every(3);
  ask(sky, "over the plan's radius", 50.5, 4.5, 900);
  while (!sky.due()) delay(10);
  ask(sky, "after an error", 51.47, -0.4543, 50);
  for (int i = 0; i < 6; i++) { delay(1500); diagnose(key, i % 2 == 0); }
  Serial.println("DONE");
  vTaskDelete(nullptr);
}

extern "C" void app_main() {
  initArduino();
  Serial.begin(115200);
  network();
  xTaskCreatePinnedToCore(run, "loopTask", 8192, nullptr, 1, nullptr, 1);  // the same stack as Arduino's loop()
}
