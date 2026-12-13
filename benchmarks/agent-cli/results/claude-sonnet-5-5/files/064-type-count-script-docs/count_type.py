#!/usr/bin/env python3
"""Usage: count_type.py TYPE LAT LON RADIUS_KM -- prints count of aircraft of ICAO TYPE in radius."""
import json
import os
import sys
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 5:
        sys.exit("usage: count_type.py TYPE LAT LON RADIUS_KM")
    typ = sys.argv[1].strip().upper()
    lat, lon, radius = (float(x) for x in sys.argv[2:5])
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{radius:g}?fields=t"
    req = urllib.request.Request(url, headers={"X-Api-Key": key})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    print(sum(1 for a in data.get("ac", []) if str(a.get("t", "")).upper() == typ))


if __name__ == "__main__":
    main()
