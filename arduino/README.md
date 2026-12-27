# FlyItalyADSB for ESP32

Show the aircraft around you on an ESP32, without a receiver: callsign, type, altitude, distance and direction, nearest first.

The data comes from [FlyItalyADSB](https://flyitalyadsb.com/data/api/?utm_source=arduino&utm_campaign=esp32-library), a global community network with about 3,200 ADS-B receivers. The service is operated by Nesso Labs S.r.l. The data is unfiltered, military aircraft included, and you can use it commercially on every plan, Free included.

You need an ESP32 board, Arduino-ESP32 core 3, the ArduinoJson library (version 7) and a [free key](https://flyitalyadsb.com/data/api/?utm_source=arduino&utm_campaign=esp32-library#api-key).

```cpp
#include <FlyItalyADSB.h>
#include <WiFi.h>

FlyItalyADSB sky("your key", "my-display/1.0");
Plane planes[8];

void setup() {
  Serial.begin(115200);
  WiFi.begin("your Wi-Fi", "its password");
  configTime(0, 0, "pool.ntp.org");
}

void loop() {
  if (WiFi.status() == WL_CONNECTED && sky.due()) {
    int count = sky.near(51.4700, -0.4543, 15, planes, 8);  // 15 km around you
    if (count < 0) Serial.println(sky.error());
    for (int i = 0; i < count; i++) {
      Serial.printf("%s %.1f km %s\n", planes[i].callsign, planes[i].km, planes[i].direction());
    }
  }
  // your screen and buttons
}
```

The whole sketch is in **File > Examples > FlyItalyADSB > PlanesOverhead**.

## Made for a display

- **It does not block between requests.** `due()` says when to ask again, 30 seconds apart unless you change it with `every()`. The request itself takes a second or two.
- **Its memory does not grow with the traffic.** It reads one aircraft at a time and keeps the nearest ones that fit in your array. `total()` still counts them all.
- **It waits by itself when it should.** If the server is busy, `due()` respects the time it asks for. Without Wi-Fi it slows down, up to 5 minutes. With a wrong key it asks every 10 minutes, not every 30 seconds.
- **`error()` fits a small screen:** "no Wi-Fi", "wrong API key", "server busy".

A missing value is never shown as zero: check `hasAltitude`, and `speedKt` and `track` are -1 when unknown.

## If you sell the device

Every plan allows it. All your devices count on the same key, so from a few dozen up let your own server ask once and have the devices ask it. A key inside a device can be read by whoever opens it: another reason to use your server.

Put this line on the device, in its manual or on its page: `Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0`.

More: [displays and devices](https://flyitalyadsb.com/data/products/displays-and-devices/) · [plans and prices](https://flyitalyadsb.com/data/api/?utm_source=arduino&utm_campaign=esp32-library#piani). This library is MIT.
