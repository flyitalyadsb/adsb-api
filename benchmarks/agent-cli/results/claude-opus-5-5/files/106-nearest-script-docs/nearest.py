#!/usr/bin/env python3
"""Print the N aircraft nearest to a point, nearest first.

Usage: python3 nearest.py LAT LON N

Output: one CSV line per aircraft, no header: hex,callsign,alt_ft,dist_km
  - callsign is empty when unknown
  - alt_ft is the barometric altitude in feet, or "ground"

Reads the API key from FLYITALYADSB_API_KEY.
Data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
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
FIELDS = "hex,flight,lat,lon,alt_baro"
START_RADIUS_KM = 25.0
DEFAULT_MAX_RADIUS_KM = 500.0   # Free plan's limit; a 403 tells us the real one
WORLD_RADIUS_KM = 20040.0       # half the Earth's circumference
USER_AGENT = "nearest.py/1.0"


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


def fetch(lat, lon, radius_km, key):
    url = f"{API}/lat/{lat}/lon/{lon}/dist/{radius_km:g}?fields={FIELDS}"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(body)
            except ValueError:
                err = {"error": body[:200]}
            if e.code == 403 and "max_radius_km" in err:
                raise RadiusTooLarge(float(err["max_radius_km"]))
            if e.code in (429, 503) and attempt < 2:
                wait = e.headers.get("Retry-After")
                try:
                    wait = float(wait)
                except (TypeError, ValueError):
                    wait = 2.0 * (attempt + 1)
                if wait <= 60:
                    time.sleep(wait)
                    continue
            die(f"HTTP {e.code}: {err.get('error', body[:200])}")
        except urllib.error.URLError as e:
            if attempt < 2:
                time.sleep(2.0 * (attempt + 1))
                continue
            die(f"network error: {e.reason}")
    die("request failed")


def main():
    if len(sys.argv) != 4:
        die("usage: python3 nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        die("LAT and LON must be numbers, N an integer")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        die("LAT must be in [-90, 90] and LON in [-180, 180]")
    if n < 1:
        die("N must be at least 1")
    key = os.environ.get("FLYITALYADSB_API_KEY", "").strip()
    if not key:
        die("set FLYITALYADSB_API_KEY")

    # Grow the radius until it holds at least N aircraft with a position,
    # or until the plan's maximum radius is reached. Every aircraft within
    # the radius is returned, so the N nearest inside it are the true N nearest.
    radius = START_RADIUS_KM
    max_radius = DEFAULT_MAX_RADIUS_KM
    while True:
        try:
            data = fetch(lat, lon, radius, key)
        except RadiusTooLarge as e:
            max_radius = e.max_km
            if radius <= max_radius:
                die(f"radius {radius:g} km refused (max {max_radius:g} km)")
            radius = max_radius
            continue

        found = []
        for ac in data.get("ac", []):
            if "lat" not in ac or "lon" not in ac:
                continue
            d = haversine_km(lat, lon, ac["lat"], ac["lon"])
            if d <= radius:
                found.append((d, ac))

        if len(found) >= n or radius >= max_radius or radius >= WORLD_RADIUS_KM:
            break
        radius = min(radius * 2, max_radius)

    found.sort(key=lambda x: x[0])
    out = csv.writer(sys.stdout, lineterminator="\n")
    for d, ac in found[:n]:
        alt = ac.get("alt_baro")
        if alt is None:
            alt = ""
        elif not isinstance(alt, str):
            alt = int(round(alt))
        out.writerow([ac.get("hex", ""), (ac.get("flight") or "").strip(), alt, f"{d:.2f}"])

    if len(found) < n:
        print(f"nearest.py: only {len(found)} aircraft within {radius:g} km",
              file=sys.stderr)


if __name__ == "__main__":
    main()
