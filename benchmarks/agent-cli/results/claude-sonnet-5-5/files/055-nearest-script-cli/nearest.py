#!/usr/bin/env python3
"""Print the N aircraft nearest to a point: hex,callsign,alt_ft,dist_km"""
import csv
import json
import math
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
RADII_KM = [50, 100, 250, 500, 1000, 2500, 5000, 20040]


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(a)))


def fetch(lat, lon, km, key):
    req = urllib.request.Request(
        f"{BASE}/lat/{lat}/lon/{lon}/dist/{km}",
        headers={"X-Api-Key": key, "User-Agent": "nearest-py/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("ac", [])


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit("usage: nearest.py LAT LON N (LAT, LON numbers; N integer)")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("error: FLYITALYADSB_API_KEY is not set")

    # Widen the search until N aircraft lie within the radius searched
    # (then the N nearest are guaranteed to be among them); stop at the plan's limit.
    best = None
    for km in RADII_KM:
        try:
            ac = fetch(lat, lon, km, key)
        except urllib.error.HTTPError as e:
            if e.code == 403 and best is not None:
                break  # above the plan's maximum radius: use what we have
            sys.exit(f"error: API returned HTTP {e.code}: {e.read().decode(errors='replace')[:200]}")
        except urllib.error.URLError as e:
            sys.exit(f"error: {e.reason}")
        rows = []
        for a in ac:
            if "lat" not in a or "lon" not in a:
                continue
            d = haversine_km(lat, lon, a["lat"], a["lon"])
            rows.append((d, a.get("hex", ""), (a.get("flight") or "").strip(), a.get("alt_baro", "")))
        rows.sort(key=lambda r: r[0])
        best = rows
        if len([r for r in rows if r[0] <= km]) >= n:
            break

    w = csv.writer(sys.stdout, lineterminator="\n")
    for d, hx, cs, alt in best[:n]:
        w.writerow([hx, cs, alt, f"{d:.1f}"])


if __name__ == "__main__":
    main()
