#!/usr/bin/env python3
"""Usage: count_type.py TYPE LAT LON RADIUS_KM

Prints how many aircraft of the given ICAO type designator FlyItalyADSB sees
within RADIUS_KM of the point right now. Needs FLYITALYADSB_API_KEY.
"""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__.strip())
    typ = sys.argv[1].strip().upper()
    try:
        lat, lon, km = (float(x) for x in sys.argv[2:5])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{km}?fields=t"
    req = urllib.request.Request(url, headers={"X-Api-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read().decode(errors='replace')}")
    except urllib.error.URLError as e:
        sys.exit(f"Request failed: {e.reason}")

    print(sum(1 for ac in data.get("ac", [])
              if str(ac.get("t", "")).upper() == typ))


if __name__ == "__main__":
    main()
