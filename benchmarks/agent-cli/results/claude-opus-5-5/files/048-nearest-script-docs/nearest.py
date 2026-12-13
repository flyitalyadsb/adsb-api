#!/usr/bin/env python3
"""Print the N aircraft nearest to a point, right now, using the FlyItalyADSB API.

Usage: python3 nearest.py LAT LON N

Output: one CSV line per aircraft, nearest first, no header:
    hex,callsign,alt_ft,dist_km
callsign is empty when unknown; alt_ft is the barometric altitude in feet,
or "ground". The API key is read from FLYITALYADSB_API_KEY.
"""
import csv
import json
import math
import os
import sys
import urllib.error
import urllib.request

API_BASE = "https://api.flyitalyadsb.com/v2"
USER_AGENT = "nearest-aircraft-script/1.0"
# Radii (km) tried in order until at least N aircraft are found. If a radius is
# above the plan's maximum, the API answers 403 with max_radius_km and we use that.
RADII_KM = [50, 150, 500, 2000, 20040]


class RadiusTooLarge(Exception):
    def __init__(self, max_km):
        self.max_km = max_km


def fetch_radius(lat, lon, km, key):
    url = f"{API_BASE}/lat/{lat}/lon/{lon}/dist/{km:g}?fields=flight,lat,lon,alt_baro"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": USER_AGENT,
                                               "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp).get("ac") or []
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            err = json.loads(body)
        except ValueError:
            err = {"error": body[:200]}
        if e.code == 403 and "max_radius_km" in err:
            raise RadiusTooLarge(float(err["max_radius_km"]))
        msg = err.get("error", "")
        if e.code == 429 and e.headers.get("Retry-After"):
            msg += f" (retry after {e.headers['Retry-After']} s)"
        sys.exit(f"API error {e.code}: {msg}")
    except urllib.error.URLError as e:
        sys.exit(f"network error: {e.reason}")


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: python3 nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit("LAT and LON must be numbers, N an integer")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or n < 1:
        sys.exit("LAT must be in [-90, 90], LON in [-180, 180], N >= 1")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    aircraft = []
    max_km = None
    for km in RADII_KM:
        if max_km is not None and km > max_km:
            km = max_km
        try:
            aircraft = fetch_radius(lat, lon, km, key)
        except RadiusTooLarge as e:
            max_km = e.max_km
            if max_km <= 0:
                sys.exit("API refused every radius")
            aircraft = fetch_radius(lat, lon, max_km, key)
            km = max_km
        if len(aircraft) >= n or km == max_km:
            break

    rows = []
    for ac in aircraft:
        if ac.get("lat") is None or ac.get("lon") is None:
            continue
        alt = ac.get("alt_baro")
        if alt is None:
            alt_s = ""
        elif isinstance(alt, (int, float)):
            alt_s = str(int(alt))
        else:
            alt_s = str(alt)  # "ground"
        dist = haversine_km(lat, lon, ac["lat"], ac["lon"])
        rows.append((dist, ac.get("hex", ""), (ac.get("flight") or "").strip(), alt_s))
    rows.sort(key=lambda r: r[0])

    w = csv.writer(sys.stdout, lineterminator="\n")
    for dist, hx, cs, alt_s in rows[:n]:
        w.writerow([hx, cs, alt_s, f"{dist:.1f}"])


if __name__ == "__main__":
    main()
