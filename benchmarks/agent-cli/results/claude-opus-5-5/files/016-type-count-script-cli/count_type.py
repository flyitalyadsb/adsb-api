#!/usr/bin/env python3
"""Count aircraft of an ICAO type currently seen by FlyItalyADSB within a radius.

Usage: python3 count_type.py TYPE LAT LON RADIUS_KM

Uses GET https://api.flyitalyadsb.com/v2/type/{TYPE} (whole network, one
request, no radius cap) and filters by great-circle distance locally.
Reads the API key from FLYITALYADSB_API_KEY.
"""
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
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


def main():
    if len(sys.argv) != 5:
        die("usage: python3 count_type.py TYPE LAT LON RADIUS_KM", 2)
    ac_type = sys.argv[1].strip().upper()
    try:
        lat, lon, radius = float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
    except ValueError:
        die("LAT, LON and RADIUS_KM must be numbers", 2)
    if not ac_type.isalnum() or not -90 <= lat <= 90 or not -180 <= lon <= 180 or radius < 0:
        die("invalid TYPE, LAT, LON or RADIUS_KM", 2)

    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set")

    url = f"{BASE}/type/{urllib.parse.quote(ac_type)}?fields=t,lat,lon"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json",
                      "User-Agent": "count_type.py"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        try:
            body = json.load(e)
            detail = body.get("error", body)
        except Exception:
            detail = e.reason
        die(f"API error {e.code}: {detail}")
    except urllib.error.URLError as e:
        die(f"network error: {e.reason}")

    count = 0
    for ac in data.get("ac", []):
        a_lat, a_lon = ac.get("lat"), ac.get("lon")
        if a_lat is None or a_lon is None:
            continue  # no current position
        if haversine_km(lat, lon, a_lat, a_lon) <= radius:
            count += 1
    print(count)


if __name__ == "__main__":
    main()
