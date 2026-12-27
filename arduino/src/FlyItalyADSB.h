// Live aircraft around you on an ESP32, from the FlyItalyADSB API.
// https://flyitalyadsb.com/data/api/
#pragma once

#include <Arduino.h>

#include "FlyItalyADSBCore.h"

/// The credit the data's licence asks for: on the device, in its manual or on its page.
#define FLYITALYADSB_ATTRIBUTION "Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0"

class FlyItalyADSB {
 public:
  /// app: your device's name and version, for example "my-display/1.0".
  FlyItalyADSB(const char* apiKey, const char* app) : key_(apiKey), app_(app) {}

  /// Seconds between requests, 30 by default and never less than 2.
  void every(uint16_t seconds) { everyMs_ = (seconds < 2 ? 2 : seconds) * 1000UL; }

  /// Also aircraft taxiing or parked. Off by default.
  void withGround(bool yes) { withGround_ = yes; }

  /// True when it is time to ask again. Call it in loop(): it never waits. After an error it
  /// takes longer, and as long as the API asked for when it said so.
  bool due() const { return !asked_ || millis() - lastMs_ >= waitMs_; }

  /// Asks for the aircraft within `km` of a point and keeps the nearest `max`, nearest first.
  /// Returns how many there are in `planes`, or -1: then see error(). `planes` is only
  /// touched when an answer arrives, but after -1 do not rely on it.
  /// Takes a second or two, mostly for the secure connection.
  int near(double lat, double lon, double km, Plane* planes, int max);

  /// All the aircraft of the last answer, also those that did not fit in `planes`.
  int total() const { return total_; }

  /// The HTTP status of the last request; 0 or less when there was no answer.
  int status() const { return status_; }

  /// What went wrong, in a few words for a small screen. "" when all is well.
  const char* error() const { return error_; }

  /// Seconds before due() is true again.
  uint32_t waitSeconds() const {
    uint32_t gone = millis() - lastMs_;
    return !asked_ || gone >= waitMs_ ? 0 : (waitMs_ - gone + 999) / 1000;
  }

 private:
  int done(int status, int32_t retryAfterS, const char* error);

  const char* key_;
  const char* app_;
  uint32_t everyMs_ = 30000;
  uint32_t lastMs_ = 0;
  uint32_t waitMs_ = 0;
  const char* error_ = "";
  int total_ = 0;
  int status_ = 0;
  uint8_t failures_ = 0;
  bool asked_ = false;
  bool withGround_ = false;
};
