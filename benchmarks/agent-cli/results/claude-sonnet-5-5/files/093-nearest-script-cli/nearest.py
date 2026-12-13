#!/usr/bin/env python3
"""Usage: python3 nearest.py LAT LON N

Prints the N aircraft nearest to (LAT, LON) as CSV lines: hex,callsign,alt_ft,dist_km
Reads the API key from FLYITALYADSB_API_KEY.
"""
import csv
import json
import math
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
RADII_KM = [50, 150, 400, 1000, 2500, 6000, 20040]


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(min(1.0, a)))


def fetch(lat, lon, radius, key):
    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{radius}"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json", "User-Agent": "nearest-cli/1.0"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("ac") or []


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit(__doc__)
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("error: FLYITALYADSB_API_KEY is not set")
    if n <= 0:
        return

    ranked = []
    for radius in RADII_KM:
        try:
            ac = fetch(lat, lon, radius, key)
        except urllib.error.HTTPError as e:
            if e.code == 403 and ranked:
                break  # plan radius limit; use what we have
            sys.exit(f"error: HTTP {e.code} from API: {e.read().decode(errors='replace')[:300]}")
        except urllib.error.URLError as e:
            sys.exit(f"error: {e.reason}")
        ranked = []
        for a in ac:
            if a.get("lat") is None or a.get("lon") is None:
                continue
            ranked.append((haversine_km(lat, lon, a["lat"], a["lon"]), a))
        ranked.sort(key=lambda t: t[0])
        # Everything within `radius` is returned, so the first n are correct
        # only if the n-th is inside the queried radius.
        if len(ranked) >= n and ranked[n - 1][0] <= radius:
            break

    out = csv.writer(sys.stdout, lineterminator="\n")
    for d, a in ranked[:n]:
        alt = a.get("alt_baro")
        out.writerow([
            a.get("hex", ""),
            (a.get("flight") or "").strip(),
            "" if alt is None else alt,
            f"{d:.1f}",
        ])


if __name__ == "__main__":
    main()
