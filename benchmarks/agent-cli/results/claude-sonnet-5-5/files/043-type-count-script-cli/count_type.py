#!/usr/bin/env python3
"""Usage: count_type.py TYPE LAT LON RADIUS_KM -- count aircraft of an ICAO type near a point."""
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
        lat, lon, dist = (float(x) for x in sys.argv[2:5])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{dist:g}"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "User-Agent": "count-type-script/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"network error: {e.reason}")

    print(sum(1 for ac in data.get("ac", []) if str(ac.get("t", "")).upper() == typ))


if __name__ == "__main__":
    main()
