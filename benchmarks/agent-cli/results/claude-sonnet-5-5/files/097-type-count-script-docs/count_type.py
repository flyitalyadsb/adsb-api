#!/usr/bin/env python3
"""Usage: python3 count_type.py TYPE LAT LON RADIUS_KM

Prints how many aircraft of the ICAO type designator TYPE FlyItalyADSB sees
within RADIUS_KM of (LAT, LON) right now. Key is read from FLYITALYADSB_API_KEY.
"""
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def main():
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    typ = sys.argv[1].strip().upper()
    try:
        lat, lon, radius = (float(x) for x in sys.argv[2:5])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    # /type covers the whole network (no plan radius limit); filter by distance here.
    url = f"{BASE}/type/{urllib.parse.quote(typ)}?fields=lat,lon"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # none of this type currently seen
            print(0)
            return
        sys.exit(f"API error {e.code}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"Request failed: {e.reason}")

    count = sum(
        1
        for ac in data.get("ac", [])
        if isinstance(ac.get("lat"), (int, float))
        and isinstance(ac.get("lon"), (int, float))
        and haversine_km(lat, lon, ac["lat"], ac["lon"]) <= radius
    )
    print(count)


if __name__ == "__main__":
    main()
