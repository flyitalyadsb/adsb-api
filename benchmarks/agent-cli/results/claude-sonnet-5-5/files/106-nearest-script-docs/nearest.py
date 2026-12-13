#!/usr/bin/env python3
"""Usage: python3 nearest.py LAT LON N

Prints the N aircraft nearest to LAT,LON as CSV (no header):
hex,callsign,alt_ft,dist_km
"""
import json
import math
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def fetch(lat, lon, radius, key):
    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{radius}?fields=hex,flight,lat,lon,alt_baro"
    req = urllib.request.Request(url, headers={"X-Api-Key": key})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r).get("ac", [])


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit("usage: nearest.py LAT LON N (numbers)")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    radius = 100
    capped = False
    while True:
        try:
            ac = fetch(lat, lon, radius, key)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code == 403 and not capped:
                try:
                    mx = json.loads(body).get("max_radius_km")
                except ValueError:
                    mx = None
                if mx and mx < radius:
                    radius, capped = int(mx), True
                    continue
            sys.exit(f"API error {e.code}: {body[:200]}")
        except urllib.error.URLError as e:
            sys.exit(f"request failed: {e.reason}")

        rows = []
        for a in ac:
            if a.get("lat") is None or a.get("lon") is None:
                continue
            d = haversine_km(lat, lon, a["lat"], a["lon"])
            rows.append((d, a))
        rows.sort(key=lambda t: t[0])
        # Only aircraft within the queried radius are guaranteed complete.
        within = [t for t in rows if t[0] <= radius]
        if len(within) >= n or capped or radius >= 20040:
            rows = within if capped or radius < 20040 else rows
            break
        radius = min(radius * 4, 20040)

    for d, a in rows[:n]:
        alt = a.get("alt_baro")
        alt = "" if alt is None else alt
        print(f"{a.get('hex', '')},{(a.get('flight') or '').strip()},{alt},{d:.1f}")


if __name__ == "__main__":
    main()
