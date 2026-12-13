#!/usr/bin/env python3
"""Usage: nearest.py LAT LON N -- print the N aircraft nearest to a point."""
import json, math, os, sys, urllib.request, urllib.error

BASE = "https://api.flyitalyadsb.com/v2"
RADII = (50, 150, 500)  # km; widen until N aircraft are found (free plan max 500)


def haversine(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def fetch(lat, lon, km, key):
    req = urllib.request.Request(
        f"{BASE}/lat/{lat}/lon/{lon}/dist/{km}",
        headers={"X-Api-Key": key, "User-Agent": "nearest.py"})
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

    rows = []
    try:
        for km in RADII:
            rows = []
            for ac in fetch(lat, lon, km, key):
                if ac.get("lat") is None or ac.get("lon") is None:
                    continue
                d = haversine(lat, lon, ac["lat"], ac["lon"])
                if d <= km:
                    rows.append((d, ac))
            if len(rows) >= n:
                break
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read().decode(errors='replace')[:200]}")
    except urllib.error.URLError as e:
        sys.exit(f"network error: {e.reason}")

    rows.sort(key=lambda r: r[0])
    for d, ac in rows[:n]:
        alt = ac.get("alt_baro")
        alt = "" if alt is None else alt
        call = (ac.get("flight") or "").strip().replace(",", " ")
        print(f"{ac.get('hex', '')},{call},{alt},{d:.1f}")


if __name__ == "__main__":
    main()
