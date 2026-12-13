#!/usr/bin/env python3
"""Count aircraft of an ICAO type within a radius of a point, using FlyItalyADSB.

Usage: python3 count_type.py TYPE LAT LON RADIUS_KM
Needs the API key in FLYITALYADSB_API_KEY.

Uses /v2/type/{type} (whole network, so no plan radius limit applies) and
filters by great-circle distance locally. Aircraft with no position are skipped.
"""
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.flyitalyadsb.com/v2"
EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def main(argv):
    if len(argv) != 5:
        sys.exit("usage: count_type.py TYPE LAT LON RADIUS_KM")
    ac_type = argv[1].strip().upper()
    try:
        lat, lon, radius = float(argv[2]), float(argv[3]), float(argv[4])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    url = f"{API}/type/{urllib.parse.quote(ac_type)}?fields=hex,lat,lon"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read().decode(errors='replace')[:500]}")
    except urllib.error.URLError as e:
        sys.exit(f"network error: {e.reason}")

    count = 0
    for ac in data.get("ac") or []:
        a_lat, a_lon = ac.get("lat"), ac.get("lon")
        if a_lat is None or a_lon is None:
            continue
        if haversine_km(lat, lon, a_lat, a_lon) <= radius:
            count += 1
    print(count)


if __name__ == "__main__":
    main(sys.argv)
