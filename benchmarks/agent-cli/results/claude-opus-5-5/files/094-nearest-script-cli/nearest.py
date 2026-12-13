#!/usr/bin/env python3
"""Print the N aircraft nearest to a point right now, nearest first.

Usage: python3 nearest.py LAT LON N

Output: one CSV line per aircraft, no header: hex,callsign,alt_ft,dist_km
  callsign is empty when unknown; alt_ft is the barometric altitude in feet,
  or "ground".

Reads the API key from FLYITALYADSB_API_KEY.
Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import csv
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

API = "https://api.flyitalyadsb.com/v2"
START_RADIUS_KM = 50
EARTH_RADIUS_KM = 6371.0088
WORLD_RADIUS_KM = 20040  # half the Earth's circumference: covers everything


def die(msg):
    print(f"nearest.py: {msg}", file=sys.stderr)
    sys.exit(1)


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


class RadiusTooLarge(Exception):
    def __init__(self, max_km):
        self.max_km = max_km


def fetch(key, lat, lon, radius_km, retries=3):
    url = (f"{API}/lat/{lat}/lon/{lon}/dist/{radius_km:g}"
           "?fields=hex,flight,lat,lon,alt_baro")
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key,
        "Accept": "application/json",
        "User-Agent": "nearest.py/1.0",
    })
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            try:
                body = json.load(e)
            except ValueError:
                body = {}
            if e.code == 403 and "max_radius_km" in body:
                raise RadiusTooLarge(float(body["max_radius_km"]))
            if e.code in (429, 503) and attempt < retries and "resets" not in body:
                wait = e.headers.get("Retry-After")
                time.sleep(min(float(wait) if wait and wait.isdigit() else 2 ** attempt, 60))
                continue
            msg = body.get("error") or f"HTTP {e.code} (non-JSON response, possibly blocked upstream)"
            die(f"API error {e.code}: {msg}")
        except urllib.error.URLError as e:
            if attempt < retries:
                time.sleep(2 ** attempt)
                continue
            die(f"network error: {e.reason}")
    die("giving up after retries")


def main():
    if len(sys.argv) != 4:
        die("usage: python3 nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        die("LAT and LON must be numbers, N an integer")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        die("LAT must be in [-90, 90] and LON in [-180, 180]")
    if n <= 0:
        return
    key = os.environ.get("FLYITALYADSB_API_KEY", "").strip()
    if not key:
        die("set the FLYITALYADSB_API_KEY environment variable")

    # Grow the radius until it holds at least N aircraft or hits the plan's maximum.
    # Every aircraft within the radius is returned, so once N are inside it the
    # N nearest are exact.
    radius = START_RADIUS_KM
    max_radius = WORLD_RADIUS_KM
    while True:
        try:
            data = fetch(key, lat, lon, radius)
        except RadiusTooLarge as e:
            max_radius = e.max_km
            if radius <= max_radius:  # should not happen; avoid looping
                die(f"radius {radius} km refused (plan maximum {max_radius} km)")
            radius = max_radius
            continue
        found = []
        for ac in data.get("ac") or []:
            if ac.get("lat") is None or ac.get("lon") is None:
                continue
            d = haversine_km(lat, lon, ac["lat"], ac["lon"])
            if d <= radius:
                found.append((d, ac))
        if len(found) >= n or radius >= max_radius:
            break
        radius = min(radius * 4, max_radius)

    found.sort(key=lambda t: t[0])
    if len(found) < n:
        print(f"nearest.py: only {len(found)} aircraft within {radius:g} km "
              "(the plan's maximum radius)", file=sys.stderr)

    out = csv.writer(sys.stdout, lineterminator="\n")
    for d, ac in found[:n]:
        alt = ac.get("alt_baro")
        if alt == "ground":
            alt_s = "ground"
        elif isinstance(alt, (int, float)):
            alt_s = str(int(round(alt)))
        else:
            alt_s = ""
        out.writerow([ac.get("hex", ""), (ac.get("flight") or "").strip(),
                      alt_s, f"{d:.2f}"])


if __name__ == "__main__":
    main()
