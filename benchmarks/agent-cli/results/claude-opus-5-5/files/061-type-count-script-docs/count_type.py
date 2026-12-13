#!/usr/bin/env python3
"""Count aircraft of an ICAO type seen by FlyItalyADSB within a radius of a point.

Usage: python3 count_type.py TYPE LAT LON RADIUS_KM
Reads the API key from the FLYITALYADSB_API_KEY environment variable.

Queries /v2/type/{TYPE} (network-wide, so no plan radius limit applies) and
counts the aircraft whose current position is within RADIUS_KM (great-circle).
Aircraft without a known position are not counted.
"""
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"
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
        sys.exit("error: LAT, LON and RADIUS_KM must be numbers")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or radius < 0:
        sys.exit("error: LAT/LON out of range or negative RADIUS_KM")

    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("error: FLYITALYADSB_API_KEY is not set")

    url = f"{BASE_URL}/type/{urllib.parse.quote(ac_type, safe='')}?fields=lat,lon"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json",
                      "User-Agent": "count_type.py"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(body).get("error", body)
        except (ValueError, AttributeError):
            pass
        sys.exit(f"error: HTTP {e.code}: {body}")
    except urllib.error.URLError as e:
        sys.exit(f"error: {e.reason}")

    count = 0
    for ac in data.get("ac") or []:
        alat, alon = ac.get("lat"), ac.get("lon")
        if alat is None or alon is None:
            continue
        if haversine_km(lat, lon, alat, alon) <= radius:
            count += 1
    print(count)


if __name__ == "__main__":
    main(sys.argv)
