#!/usr/bin/env python3
"""Print the N aircraft nearest to LAT LON: hex,callsign,alt_ft,dist_km"""
import json
import math
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
FIELDS = "hex,flight,lat,lon,alt_baro"


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def fetch(key, lat, lon, radius):
    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{radius}?fields={FIELDS}"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "User-Agent": "nearest.py"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit("LAT and LON must be numbers, N an integer")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    if n <= 0:
        return

    # Widen the search until N aircraft are inside the radius (so the N nearest
    # are certain), stopping at the plan's maximum radius.
    radius, best = 100, None
    while True:
        try:
            data = fetch(key, lat, lon, radius)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code == 403 and best is not None:
                break  # radius above the plan's maximum: use what we have
            if e.code == 403:
                try:
                    mx = json.loads(body).get("max_radius_km")
                except ValueError:
                    mx = None
                if mx and mx < radius:
                    radius = mx
                    continue
            sys.exit(f"API error {e.code}: {body[:300]}")
        except urllib.error.URLError as e:
            sys.exit(f"request failed: {e.reason}")
        rows = []
        for ac in data.get("ac", []):
            if ac.get("lat") is None or ac.get("lon") is None:
                continue
            d = haversine_km(lat, lon, ac["lat"], ac["lon"])
            if d <= radius:
                rows.append((d, ac))
        rows.sort(key=lambda t: t[0])
        best = rows
        if len(rows) >= n or radius >= 20040:
            break
        radius = min(radius * 2, 20040)

    for d, ac in best[:n]:
        alt = ac.get("alt_baro", "")
        call = str(ac.get("flight", "")).strip().replace(",", "")
        print(f'{ac["hex"]},{call},{alt},{d:.1f}')


if __name__ == "__main__":
    main()
