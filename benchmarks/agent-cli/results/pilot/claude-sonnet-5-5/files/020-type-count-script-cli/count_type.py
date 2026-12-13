#!/usr/bin/env python3
"""Usage: python3 count_type.py TYPE LAT LON RADIUS_KM
Prints how many aircraft of ICAO type TYPE FlyItalyADSB sees within RADIUS_KM of the point."""
import json
import math
import os
import sys
import urllib.error
import urllib.request

API = "https://api.flyitalyadsb.com/v2"


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 6371.0088 * 2 * math.asin(math.sqrt(a))


def main():
    if len(sys.argv) != 5:
        sys.exit("usage: count_type.py TYPE LAT LON RADIUS_KM")
    typ = sys.argv[1].strip().upper()
    try:
        lat, lon, radius = float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    url = f"{API}/lat/{lat}/lon/{lon}/dist/{radius:g}?fields=light"
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key, "Accept": "application/json",
        "User-Agent": "count-type-script/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"network error: {e.reason}")

    aircraft = data.get("aircraft", data.get("ac", []))
    n = 0
    for a in aircraft:
        if str(a.get("t", "")).upper() != typ:
            continue
        # Re-check the radius ourselves in case the API's unit differs.
        d = a.get("distance_km", a.get("dst"))
        if "lat" in a and "lon" in a:
            d = haversine_km(lat, lon, a["lat"], a["lon"])
        if d is None or d <= radius:
            n += 1
    print(n)


main()
