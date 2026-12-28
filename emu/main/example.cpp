// The public example, as it is but for the radius, on the emulator's network.
#include <Arduino.h>
#define ROOT_CA example_ROOT_CA
#define setup example_setup
#define loop example_loop
#include "example/example.h"
char typed_key[80];
void run_example(const char* key) {
  strlcpy(typed_key, key, sizeof typed_key);
  for (int i = 0; i < 5; i++) {
    uint32_t t = millis();
    bool ok = fetchPlanes();
    Serial.printf("[example] ok=%d aircraft=%d took=%lums lowest heap ever %lu\n", ok, shownTotal, (unsigned long)(millis() - t), (unsigned long)ESP.getMinFreeHeap());
    delay(2000);
  }
}
