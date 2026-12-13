#!/usr/bin/env python3
"""Usage: count_type.py TYPE LAT LON RADIUS_KM -- count aircraft of an ICAO type within a radius."""
import json, math, os, sys, urllib.error, urllib.request


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def main():
    if len(sys.argv) != 5:
        sys.exit("usage: count_type.py TYPE LAT LON RADIUS_KM")
    typ = sys.argv[1].strip().upper()
    try:
        lat, lon, radius = map(float, sys.argv[2:5])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    # /type is network-wide (no radius limit by plan), so filter by distance locally.
    req = urllib.request.Request(
        f"https://api.flyitalyadsb.com/v2/type/{typ}?fields=lat,lon,t",
        headers={"X-Api-Key": key, "Accept": "application/json",
                 "User-Agent": "count-type/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    n = sum(1 for ac in data.get("ac", [])
            if isinstance(ac.get("lat"), (int, float)) and isinstance(ac.get("lon"), (int, float))
            and haversine_km(lat, lon, ac["lat"], ac["lon"]) <= radius)
    print(n)


main()
