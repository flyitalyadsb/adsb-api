#!/usr/bin/env python3
"""Print the N aircraft nearest to LAT LON: hex,callsign,alt_ft,dist_km"""
import json
import math
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
MAX_RADIUS_KM = 20040  # half Earth's circumference: covers the whole world


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(a)))


def fetch(lat, lon, radius, key):
    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{radius}?fields=hex,flight,alt_baro,lat,lon"
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key, "Accept": "application/json", "User-Agent": "nearest.py/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("ac", [])


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit("usage: nearest.py LAT LON N")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    if n <= 0:
        return

    radius = 100
    while True:
        try:
            ac = fetch(lat, lon, radius, key)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code == 403 and "max_radius_km" in body:
                # plan cap: retry once at the cap, then accept what we get
                try:
                    cap = int(json.loads(body)["max_radius_km"])
                except (ValueError, KeyError, TypeError):
                    cap = 0
                if 0 < cap < radius:
                    radius = cap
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
        # The n nearest are certain only if the n-th lies inside the searched circle.
        done = radius >= MAX_RADIUS_KM or (len(rows) >= n and rows[n - 1][0] <= radius)
        if done:
            break
        radius = min(radius * 4, MAX_RADIUS_KM)

    for d, a in rows[:n]:
        alt = a.get("alt_baro")
        alt = "" if alt is None else str(alt)
        call = (a.get("flight") or "").strip().replace(",", " ")
        print(f"{a['hex']},{call},{alt},{d:.1f}")


if __name__ == "__main__":
    main()
