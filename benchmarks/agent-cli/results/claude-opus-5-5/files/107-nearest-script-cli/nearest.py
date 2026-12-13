#!/usr/bin/env python3
"""Print the N aircraft nearest to a point right now, nearest first.

Usage: python3 nearest.py LAT LON N

Output: one CSV line per aircraft, no header: hex,callsign,alt_ft,dist_km
  callsign is empty when unknown; alt_ft is barometric altitude in feet,
  or "ground" when on the ground (empty if not transmitted).

Reads the API key from the FLYITALYADSB_API_KEY environment variable.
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
USER_AGENT = "nearest.py/1.0"
START_RADIUS_KM = 50
DEFAULT_MAX_RADIUS_KM = 500  # Free plan; raised/lowered from the API's 403 answer
WORLD_RADIUS_KM = 20040


def die(msg, code=1):
    print(f"nearest.py: {msg}", file=sys.stderr)
    sys.exit(code)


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


def fetch(lat, lon, km, key, retries=3):
    url = f"{API}/lat/{lat}/lon/{lon}/dist/{km:g}?fields=hex,flight,lat,lon,alt_baro"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(body)
            except ValueError:
                err = {"error": body.strip()[:200]}
            if e.code == 403 and "max_radius_km" in err:
                raise RadiusTooLarge(float(err["max_radius_km"]))
            if e.code in (429, 502, 503, 504) and attempt < retries:
                wait = e.headers.get("Retry-After")
                try:
                    wait = float(wait)
                except (TypeError, ValueError):
                    wait = 2 ** attempt
                if wait > 60:  # e.g. monthly quota exhausted: don't hang
                    die(f"HTTP {e.code}: {err.get('error', '')}")
                time.sleep(wait)
                continue
            die(f"HTTP {e.code}: {err.get('error', body[:200])}")
        except urllib.error.URLError as e:
            if attempt < retries:
                time.sleep(2 ** attempt)
                continue
            die(f"network error: {e.reason}")


def main():
    if len(sys.argv) != 4:
        die("usage: python3 nearest.py LAT LON N", 2)
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        die("LAT and LON must be numbers and N an integer", 2)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        die("LAT must be in [-90, 90] and LON in [-180, 180]", 2)
    if n <= 0:
        return
    key = os.environ.get("FLYITALYADSB_API_KEY", "").strip()
    if not key:
        die("set the FLYITALYADSB_API_KEY environment variable")

    # Grow the radius until it holds at least N positioned aircraft (or we hit
    # the plan's maximum). Every aircraft within the radius is returned, so the
    # N nearest among them are the true N nearest.
    radius = START_RADIUS_KM
    max_radius = DEFAULT_MAX_RADIUS_KM
    while True:
        try:
            data = fetch(lat, lon, radius, key)
        except RadiusTooLarge as e:
            if e.max_km <= 0 or e.max_km >= radius:
                die(f"radius {radius:g} km refused (max {e.max_km:g} km)")
            max_radius = radius = e.max_km
            continue
        planes = []
        for ac in data.get("ac") or []:
            if ac.get("lat") is None or ac.get("lon") is None:
                continue
            d = haversine_km(lat, lon, ac["lat"], ac["lon"])
            if d <= radius:
                planes.append((d, ac))
        if len(planes) >= n or radius >= min(max_radius, WORLD_RADIUS_KM):
            break
        radius = min(radius * 2, max_radius, WORLD_RADIUS_KM)

    planes.sort(key=lambda p: p[0])
    out = csv.writer(sys.stdout, lineterminator="\n")
    for d, ac in planes[:n]:
        alt = ac.get("alt_baro")
        if isinstance(alt, (int, float)):
            alt = str(int(round(alt)))
        elif alt is None:
            alt = ""
        out.writerow([ac.get("hex", ""), (ac.get("flight") or "").strip(), alt, f"{d:.1f}"])
    if len(planes) < n:
        print(f"nearest.py: only {len(planes)} aircraft within {radius:g} km", file=sys.stderr)


if __name__ == "__main__":
    main()
