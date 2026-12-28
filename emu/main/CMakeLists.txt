idf_component_register(SRCS "main.cpp" "example.cpp" "../../arduino/src/FlyItalyADSB.cpp" INCLUDE_DIRS "../../arduino/src" REQUIRES arduino-esp32 arduinojson esp_eth)
# The emulator has a wired network and no radio: only the question "is the Wi-Fi up?" is answered for it.
target_link_options(${COMPONENT_LIB} INTERFACE "-Wl,--wrap=_ZN12WiFiSTAClass6statusEv")
target_compile_definitions(${COMPONENT_LIB} PRIVATE ARDUINO_ARCH_ESP32)
