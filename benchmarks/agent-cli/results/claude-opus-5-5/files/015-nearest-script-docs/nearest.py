#!/usr/bin/env python3
"""Print the N aircraft nearest to a point right now, nearest first.

Usage: python3 nearest.py LAT LON N

Output: one CSV line per aircraft, no header: hex,callsign,alt_ft,dist_km
  callsign is empty when unknown; alt_ft is the barometric altitude in feet,
  or "ground". Data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.

Reads the API key from the FLYITALYADSB_API_KEY environment variable.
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
START_RADIUS_KM = 50
WORLD_RADIUS_KM = 20040  # half the Earth's circumference
EARTH_RADIUS_KM = 6371.0088


def die(msg):
    print(f"nearest.py: {msg}", file=sys.stderr)
    sys.exit(1)


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def fetch_radius(key, lat, lon, km):
    """Return (status, json_body) for the aircraft within km of the point."""
    url = f"{API}/lat/{lat}/lon/{lon}/dist/{km:g}?fields={FIELDS}"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "User-Agent": "nearest.py/1.0", "Accept": "application/json"}
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, json.load(resp)
        except urllib.error.HTTPError as e:
            try:
                body = json.load(e)
            except ValueError:
                body = {"error": f"HTTP {e.code} (non-JSON response)"}
            if e.code == 429 and "resets" not in body and attempt < 2:
                time.sleep(min(int(e.headers.get("Retry-After", "5") or 5), 60))
                continue
            if e.code == 503 and attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            return e.code, body
        except urllib.error.URLError as e:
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
    if n < 1:
        die("N must be at least 1")
    key = os.environ.get("FLYITALYADSB_API_KEY", "").strip()
    if not key:
        die("set the FLYITALYADSB_API_KEY environment variable")

    # The API has no "closest" endpoint in /v2, so ask for a radius and widen
    # it until it holds at least N aircraft (or hits the plan's maximum).
    # Everything within the radius is returned, so once N aircraft lie within
    # it, they are guaranteed to be the N nearest.
    radius = START_RADIUS_KM
    max_radius = WORLD_RADIUS_KM
    while True:
        status, body = fetch_radius(key, lat, lon, radius)
        if status == 403 and "max_radius_km" in body and radius > body["max_radius_km"]:
            max_radius = float(body["max_radius_km"])
            radius = max_radius
            continue
        if status != 200:
            die(f"API error {status}: {body.get('error', body)}")

        found = []
        for ac in body.get("ac", []):
            if ac.get("lat") is None or ac.get("lon") is None:
                continue
            d = haversine_km(lat, lon, ac["lat"], ac["lon"])
            if d <= radius:
                found.append((d, ac))
        if len(found) >= n or radius >= max_radius:
            break
        radius = min(radius * 2, max_radius)

    found.sort(key=lambda x: x[0])
    out = csv.writer(sys.stdout, lineterminator="\n")
    for d, ac in found[:n]:
        alt = ac.get("alt_baro")
        alt_ft = "" if alt is None else ("ground" if alt == "ground" else str(round(alt)))
        out.writerow([ac["hex"], (ac.get("flight") or "").strip(), alt_ft, f"{d:.2f}"])
    if len(found) < n:
        print(f"nearest.py: only {len(found)} aircraft within {radius:g} km "
              "(the plan's maximum radius)", file=sys.stderr)


if __name__ == "__main__":
    main()
