#!/usr/bin/env python3
"""Count aircraft of an ICAO type within a radius of a point, using FlyItalyADSB.

Usage: python3 count_type.py TYPE LAT LON RADIUS_KM

Uses GET /v2/type/{type} (whole network, one request) and filters by
great-circle distance locally, so the plan's maximum-radius limit does not
apply. Aircraft without a current position are not counted.
"""
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.flyitalyadsb.com/v2"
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
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or radius < 0:
        sys.exit("invalid coordinates or radius")

    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    url = f"{API_BASE}/type/{urllib.parse.quote(ac_type, safe='')}?fields=lat,lon"
    req = urllib.request.Request(
        url,
        headers={"X-Api-Key": key, "Accept": "application/json",
                 "User-Agent": "count_type.py"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(body).get("error", body)
        except ValueError:
            msg = body[:300]
        sys.exit(f"API error {e.code}: {msg}")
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
