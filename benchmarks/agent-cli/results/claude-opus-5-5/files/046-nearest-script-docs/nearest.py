#!/usr/bin/env python3
"""Print the N aircraft nearest to a point right now, using the FlyItalyADSB API.

Usage: python3 nearest.py LAT LON N
Output: one CSV line per aircraft, nearest first: hex,callsign,alt_ft,dist_km
Needs the API key in the environment variable FLYITALYADSB_API_KEY.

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

BASE = "https://api.flyitalyadsb.com/v2"
FIELDS = "hex,flight,lat,lon,alt_baro"
# Radii tried in turn (km) until at least N aircraft are found. The server
# returns every aircraft inside the radius, so the N nearest among them are
# the true N nearest. The plan's maximum caps the last step.
RADII_KM = [50, 150, 500, 1000, 2500, 20040]


class RadiusTooLarge(Exception):
    def __init__(self, max_km):
        self.max_km = max_km


def fetch(lat, lon, km, key):
    url = f"{BASE}/lat/{lat:.6f}/lon/{lon:.6f}/dist/{km:g}?fields={FIELDS}"
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key,
        "Accept": "application/json",
        "User-Agent": "nearest.py/1.0",
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                data = json.loads(body)
            except ValueError:
                data = {"error": body[:200]}
            if e.code == 403 and "max_radius_km" in data:
                raise RadiusTooLarge(float(data["max_radius_km"]))
            if e.code in (429, 503) and attempt < 2 and "resets" not in data:
                wait = e.headers.get("Retry-After")
                time.sleep(min(float(wait) if wait else 2 ** (attempt + 1), 60))
                continue
            sys.exit(f"error: HTTP {e.code}: {data.get('error', body[:200])}")
        except urllib.error.URLError as e:
            sys.exit(f"error: cannot reach the API: {e.reason}")


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(min(1.0, a)))


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: python3 nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit("error: LAT and LON must be numbers, N an integer")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or n < 1:
        sys.exit("error: LAT in [-90, 90], LON in [-180, 180], N >= 1")
    key = os.environ.get("FLYITALYADSB_API_KEY", "").strip()
    if not key:
        sys.exit("error: set FLYITALYADSB_API_KEY")

    max_km = None
    found = []
    for km in RADII_KM:
        if max_km is not None:
            km = min(km, max_km)
        try:
            data = fetch(lat, lon, km, key)
        except RadiusTooLarge as e:
            max_km = e.max_km
            data = fetch(lat, lon, max_km, key)
            km = max_km
        found = []
        for ac in data.get("ac", []):
            if ac.get("lat") is None or ac.get("lon") is None:
                continue
            d = haversine_km(lat, lon, ac["lat"], ac["lon"])
            found.append((d, ac))
        if len(found) >= n or km == max_km or km == RADII_KM[-1]:
            break

    found.sort(key=lambda t: t[0])
    out = csv.writer(sys.stdout, lineterminator="\n")
    for d, ac in found[:n]:
        alt = ac.get("alt_baro")
        if isinstance(alt, (int, float)):
            alt = str(int(round(alt)))
        elif alt is None:
            alt = ""
        out.writerow([ac.get("hex", ""), (ac.get("flight") or "").strip(), alt, f"{d:.1f}"])


if __name__ == "__main__":
    main()
