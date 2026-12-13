#!/usr/bin/env python3
"""Count aircraft of one ICAO type currently seen by FlyItalyADSB within a radius.

Usage: python3 count_type.py TYPE LAT LON RADIUS_KM
Needs the API key in the environment variable FLYITALYADSB_API_KEY.

Uses /v2/type/{type} (whole network, one request, no plan radius limit) and
filters by great-circle distance locally. Aircraft without a position are
not counted.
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


def die(msg, code=1):
    print(f"count_type.py: {msg}", file=sys.stderr)
    sys.exit(code)


def main(argv):
    if len(argv) != 5:
        die("usage: python3 count_type.py TYPE LAT LON RADIUS_KM", 2)
    ac_type = argv[1].strip().upper()
    try:
        lat, lon, radius = float(argv[2]), float(argv[3]), float(argv[4])
    except ValueError:
        die("LAT, LON and RADIUS_KM must be numbers", 2)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and radius >= 0):
        die("LAT must be in [-90, 90], LON in [-180, 180], RADIUS_KM >= 0", 2)

    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set")

    url = f"{API_BASE}/type/{urllib.parse.quote(ac_type, safe='')}?fields=t,lat,lon"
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
            detail = json.loads(body).get("error", body)
        except (ValueError, AttributeError):
            detail = body
        die(f"HTTP {e.code}: {detail.strip()[:300]}")
    except (urllib.error.URLError, TimeoutError) as e:
        die(f"request failed: {e}")

    count = 0
    for ac in data.get("ac") or []:
        a_lat, a_lon = ac.get("lat"), ac.get("lon")
        if a_lat is None or a_lon is None:
            continue
        if ac.get("t") and ac["t"].upper() != ac_type:
            continue
        if haversine_km(lat, lon, a_lat, a_lon) <= radius:
            count += 1
    print(count)


if __name__ == "__main__":
    main(sys.argv)
