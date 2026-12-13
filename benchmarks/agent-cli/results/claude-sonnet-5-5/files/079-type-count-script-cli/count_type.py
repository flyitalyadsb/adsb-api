#!/usr/bin/env python3
"""Usage: count_type.py TYPE LAT LON RADIUS_KM

Prints the number of aircraft of ICAO type TYPE that FlyItalyADSB sees
within RADIUS_KM of (LAT, LON) right now. Key: FLYITALYADSB_API_KEY.
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    typ = sys.argv[1].strip().upper()
    try:
        lat, lon, km = (float(x) for x in sys.argv[2:5])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{km}?fields=t"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "count_type/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"Request failed: {e.reason}")

    print(sum(1 for ac in data.get("ac", []) if str(ac.get("t", "")).upper() == typ))


if __name__ == "__main__":
    main()
