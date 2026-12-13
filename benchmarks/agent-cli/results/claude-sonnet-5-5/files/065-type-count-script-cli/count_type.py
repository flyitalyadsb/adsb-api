#!/usr/bin/env python3
"""Usage: python3 count_type.py TYPE LAT LON RADIUS_KM

Prints the number of aircraft of the given ICAO type designator that
FlyItalyADSB sees within RADIUS_KM of the point right now.
The API key is read from FLYITALYADSB_API_KEY.
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 5:
        sys.exit("usage: count_type.py TYPE LAT LON RADIUS_KM")
    typ = sys.argv[1].strip().upper()
    try:
        lat, lon, radius = float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{radius:g}?fields=t"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "User-Agent": "count-type/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"request failed: {e.reason}")

    # The radius endpoint has no type filter, so filter on the type field.
    print(sum(1 for ac in data.get("ac", []) if str(ac.get("t", "")).upper() == typ))


if __name__ == "__main__":
    main()
