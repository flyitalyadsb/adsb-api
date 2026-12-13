#!/usr/bin/env python3
"""Print the N aircraft nearest to a point, nearest first, as CSV:
hex,callsign,alt_ft,dist_km

Usage: python3 nearest.py LAT LON N
Needs FLYITALYADSB_API_KEY in the environment. Uses the FlyItalyADSB v2
radius endpoint (/lat/{lat}/lon/{lon}/dist/{km}), widening the radius until
at least N aircraft are found or the plan's maximum radius is reached.
"""
import csv
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
FIELDS = "hex,flight,lat,lon,alt_baro"
START_KM = 50
WORLD_KM = 20040  # half the Earth's circumference: covers everything


def die(msg):
    print(f"nearest.py: {msg}", file=sys.stderr)
    sys.exit(1)


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


class RadiusTooLarge(Exception):
    def __init__(self, max_km):
        self.max_km = max_km


def fetch(key, lat, lon, km):
    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{km:g}?fields={FIELDS}"
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key,
        "Accept": "application/json",
        "User-Agent": "nearest.py",
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            try:
                body = json.loads(e.read().decode("utf-8", "replace"))
            except ValueError:
                body = {}
            if e.code == 403 and "max_radius_km" in body:
                raise RadiusTooLarge(float(body["max_radius_km"]))
            if e.code == 429 and attempt < 2:
                wait = e.headers.get("Retry-After")
                time.sleep(min(float(wait) if wait and wait.isdigit() else 5, 60))
                continue
            die(f"HTTP {e.code}: {body.get('error', e.reason)}")
        except urllib.error.URLError as e:
            die(f"request failed: {e.reason}")
    die("rate limited (HTTP 429), try again later")


def main():
    if len(sys.argv) != 4:
        die("usage: python3 nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        die("LAT and LON must be numbers and N an integer")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        die("LAT must be in [-90, 90] and LON in [-180, 180]")
    if n < 1:
        die("N must be at least 1")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("FLYITALYADSB_API_KEY is not set")

    km, max_km = START_KM, WORLD_KM
    while True:
        try:
            data = fetch(key, lat, lon, km)
        except RadiusTooLarge as e:
            max_km = e.max_km
            if km <= max_km:  # should not happen; avoid looping forever
                die(f"radius {km:g} km refused (plan maximum {max_km:g} km)")
            km = max_km
            continue
        aircraft = []
        for ac in data.get("ac") or []:
            if ac.get("lat") is None or ac.get("lon") is None or not ac.get("hex"):
                continue
            d = haversine_km(lat, lon, ac["lat"], ac["lon"])
            if d <= km:
                aircraft.append((d, ac))
        # Every aircraft within km is in the answer, so once we hold N of them
        # they are the N nearest overall.
        if len(aircraft) >= n or km >= max_km:
            break
        km = min(km * 4, max_km)

    aircraft.sort(key=lambda x: x[0])
    out = csv.writer(sys.stdout, lineterminator="\n")
    for d, ac in aircraft[:n]:
        alt = ac.get("alt_baro")
        if alt is None:
            alt = ""
        elif isinstance(alt, (int, float)):
            alt = str(int(round(alt)))
        out.writerow([ac["hex"], (ac.get("flight") or "").strip(), alt, f"{d:.2f}"])
    if len(aircraft) < n:
        print(f"nearest.py: only {len(aircraft)} aircraft within {km:g} km",
              file=sys.stderr)


if __name__ == "__main__":
    main()
