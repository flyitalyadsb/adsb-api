#!/usr/bin/env python3
"""Print the N aircraft nearest to LAT LON: hex,callsign,alt_ft,dist_km."""
import json
import math
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
WORLD_KM = 20040


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(a)))


def fetch(lat, lon, km, key):
    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{km}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "nearest.py"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r), None
    except urllib.error.HTTPError as e:
        try:
            body = json.load(e)
        except Exception:
            body = {}
        if e.code == 403 and "max_radius_km" in body:
            return None, body["max_radius_km"]
        sys.exit(f"error: HTTP {e.code}: {body.get('error', e.reason)}")
    except urllib.error.URLError as e:
        sys.exit(f"error: {e.reason}")


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit("usage: nearest.py LAT LON N (LAT, LON numbers; N integer)")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or n < 1:
        sys.exit("error: LAT must be in [-90,90], LON in [-180,180], N >= 1")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("error: FLYITALYADSB_API_KEY is not set")

    radius, cap = 100, WORLD_KM
    while True:
        radius = min(radius, cap)
        data, max_r = fetch(lat, lon, radius, key)
        if max_r is not None:  # plan limit: retry at the maximum
            cap = int(max_r)
            radius = cap
            continue
        rows = []
        for ac in data.get("ac", []):
            if "lat" not in ac or "lon" not in ac:
                continue
            d = haversine_km(lat, lon, ac["lat"], ac["lon"])
            rows.append((d, ac))
        rows.sort(key=lambda t: t[0])
        # Everything inside the circle is returned, so the first n are the true nearest
        # if at least n lie within the radius.
        inside = [t for t in rows if t[0] <= radius]
        if len(inside) >= n or radius >= cap:
            rows = inside[:n]
            break
        radius *= 4

    for d, ac in rows:
        alt = ac.get("alt_baro", "")
        alt = "ground" if alt == "ground" else ("" if alt == "" else str(int(round(alt))))
        call = (ac.get("flight") or "").strip().replace(",", " ")
        print(f"{ac.get('hex', '')},{call},{alt},{d:.1f}")


if __name__ == "__main__":
    main()
