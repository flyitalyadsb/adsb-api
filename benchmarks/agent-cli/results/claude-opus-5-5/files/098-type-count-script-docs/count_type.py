#!/usr/bin/env python3
"""Count aircraft of an ICAO type designator within a radius of a point, live.

Usage: python3 count_type.py TYPE LAT LON RADIUS_KM

Uses the FlyItalyADSB REST API v2 radius endpoint (radius in kilometres) and
filters the result by the aircraft's ICAO type code (`t`).
Reads the API key from the FLYITALYADSB_API_KEY environment variable.
Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"


def die(msg, code=1):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def main():
    if len(sys.argv) != 5:
        die("usage: python3 count_type.py TYPE LAT LON RADIUS_KM", 2)

    type_code = sys.argv[1].strip().upper()
    try:
        lat, lon, radius = (float(x) for x in sys.argv[2:5])
    except ValueError:
        die("LAT, LON and RADIUS_KM must be numbers", 2)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or radius <= 0:
        die("LAT must be in [-90, 90], LON in [-180, 180], RADIUS_KM > 0", 2)

    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        die("FLYITALYADSB_API_KEY is not set")

    url = f"{BASE_URL}/lat/{lat}/lon/{lon}/dist/{radius}?fields=hex,t"
    req = urllib.request.Request(
        url,
        headers={"X-Api-Key": api_key, "Accept": "application/json",
                 "User-Agent": "count_type.py"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body).get("error", body)
        except (ValueError, AttributeError):
            detail = body
        die(f"HTTP {e.code}: {detail}")
    except urllib.error.URLError as e:
        die(f"request failed: {e.reason}")

    count = sum(
        1 for ac in data.get("ac") or []
        if (ac.get("t") or "").strip().upper() == type_code
    )
    print(count)


if __name__ == "__main__":
    main()
