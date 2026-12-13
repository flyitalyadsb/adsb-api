#!/usr/bin/env python3
"""Usage: nearest.py LAT LON N -- N nearest aircraft as CSV: hex,callsign,alt_ft,dist_km"""
import json, math, os, sys, urllib.request, urllib.error

BASE = "https://api.flyitalyadsb.com/v2"

def haversine(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(a)))

def fetch(lat, lon, radius, key):
    req = urllib.request.Request(
        f"{BASE}/lat/{lat}/lon/{lon}/dist/{radius}",
        headers={"X-Api-Key": key, "User-Agent": "nearest-script/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r).get("ac", [])

def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit(__doc__)
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    radius, rows = 50, []
    while True:
        try:
            ac = fetch(lat, lon, radius, key)
        except urllib.error.HTTPError as e:
            if e.code == 403 and rows is not None and radius > 50:
                break  # plan's max radius exceeded; use what we have
            sys.exit(f"API error: HTTP {e.code}")
        except urllib.error.URLError as e:
            sys.exit(f"Network error: {e.reason}")
        rows = []
        for a in ac:
            if a.get("lat") is None or a.get("lon") is None:
                continue
            rows.append((haversine(lat, lon, a["lat"], a["lon"]), a))
        # Complete only if N found within the requested radius
        if sum(1 for d, _ in rows if d <= radius) >= n or radius >= 20040:
            break
        radius = min(radius * 4, 20040)
    rows.sort(key=lambda x: x[0])
    for d, a in rows[:n]:
        alt = a.get("alt_baro", "")
        print(f"{a.get('hex','')},{str(a.get('flight','')).strip()},{alt},{d:.1f}")

if __name__ == "__main__":
    main()
