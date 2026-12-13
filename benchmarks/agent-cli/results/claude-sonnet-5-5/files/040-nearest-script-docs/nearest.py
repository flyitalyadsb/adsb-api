#!/usr/bin/env python3
"""Print the N aircraft nearest to LAT LON: hex,callsign,alt_ft,dist_km (nearest first)."""
import json
import math
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(a)))


def fetch(lat, lon, km, key):
    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{km}?fields=hex,flight,lat,lon,alt_baro"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "nearest-py/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: nearest.py LAT LON N")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit("usage: nearest.py LAT LON N")
    if n <= 0:
        return

    # Widen the search until N aircraft lie within the radius searched (so the
    # N nearest are guaranteed to be included), or the plan's maximum is hit.
    km = 50
    while True:
        try:
            data = fetch(lat, lon, km, key)
        except urllib.error.HTTPError as e:
            body = {}
            try:
                body = json.load(e)
            except Exception:
                pass
            if e.code == 403 and body.get("max_radius_km") and body["max_radius_km"] < km:
                km = body["max_radius_km"]
                data = fetch(lat, lon, km, key)
                break
            sys.exit(f"API error {e.code}: {body.get('error', e.reason)}")
        except urllib.error.URLError as e:
            sys.exit(f"request failed: {e.reason}")
        within = [a for a in data.get("ac", []) if "lat" in a and "lon" in a
                  and haversine_km(lat, lon, a["lat"], a["lon"]) <= km]
        if len(within) >= n or km >= 20040:
            break
        km = min(km * 2, 20040)

    rows = []
    for a in data.get("ac", []):
        if "lat" not in a or "lon" not in a:
            continue
        d = haversine_km(lat, lon, a["lat"], a["lon"])
        alt = a.get("alt_baro")
        alt = "" if alt is None else alt  # int feet or "ground"
        rows.append((d, a["hex"], (a.get("flight") or "").strip(), alt))
    rows.sort()
    for d, hx, cs, alt in rows[:n]:
        print(f"{hx},{cs},{alt},{d:.1f}")


if __name__ == "__main__":
    main()
