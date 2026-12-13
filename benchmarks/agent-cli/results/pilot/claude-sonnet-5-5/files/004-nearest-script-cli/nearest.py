#!/usr/bin/env python3
"""Print the N aircraft nearest to a point: hex,callsign,alt_ft,dist_km"""
import csv, json, math, os, sys, urllib.request, urllib.error

BASE = "https://api.flyitalyadsb.com/v2"
RADII = (50, 150, 500)  # km; 500 is the API maximum


def haversine(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def fetch(lat, lon, radius, key):
    req = urllib.request.Request(f"{BASE}/lat/{lat}/lon/{lon}/dist/{radius}",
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
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or n < 1:
        sys.exit("invalid LAT, LON or N")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    rows = []
    for radius in RADII:
        try:
            ac = fetch(lat, lon, radius, key)
        except urllib.error.HTTPError as e:
            sys.exit(f"API error: HTTP {e.code}")
        except (urllib.error.URLError, OSError) as e:
            sys.exit(f"network error: {e}")
        rows = []
        for a in ac:
            if a.get("lat") is None or a.get("lon") is None:
                continue
            d = haversine(lat, lon, a["lat"], a["lon"])
            if d <= radius:  # only trust results inside the queried circle
                rows.append((d, a))
        if len(rows) >= n:
            break
    rows.sort(key=lambda t: t[0])
    w = csv.writer(sys.stdout, lineterminator="\n")
    for d, a in rows[:n]:
        alt = a.get("alt_baro")
        w.writerow([a.get("hex", ""), (a.get("flight") or "").strip(),
                    "" if alt is None else alt, f"{d:.1f}"])


if __name__ == "__main__":
    main()
