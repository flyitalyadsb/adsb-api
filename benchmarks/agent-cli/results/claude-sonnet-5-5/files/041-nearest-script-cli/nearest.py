#!/usr/bin/env python3
"""Print the N aircraft nearest to a point: hex,callsign,alt_ft,dist_km."""
import json
import math
import os
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
FIELDS = "hex,flight,alt_baro,lat,lon"


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def fetch(key, lat, lon, radius):
    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{radius}?fields={FIELDS}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "nearest-cli/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["ac"]


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: nearest.py LAT LON N")
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        sys.exit("LAT and LON must be numbers and N an integer")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    if n <= 0:
        return

    # Widen the search until it holds N aircraft (or the plan's maximum radius is reached);
    # every aircraft nearer than the radius is then in the answer, so the N nearest are exact.
    radius, ac, max_radius = 50, [], None
    while True:
        try:
            ac = fetch(key, lat, lon, radius)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                max_radius = json.loads(body).get("max_radius_km")
            except ValueError:
                pass
            if e.code == 403 and max_radius and max_radius < radius:
                radius = max_radius
                continue
            sys.exit(f"API error {e.code}: {body[:300]}")
        except urllib.error.URLError as e:
            sys.exit(f"network error: {e.reason}")
        ac = [a for a in ac if "lat" in a and "lon" in a]
        if len(ac) >= n or radius >= (max_radius or 20040):
            break
        radius = min(radius * 2, max_radius or 20040)

    rows = sorted((haversine_km(lat, lon, a["lat"], a["lon"]), a) for a in ac)[:n]
    for d, a in rows:
        alt = a.get("alt_baro", "")
        cs = (a.get("flight") or "").strip().replace(",", " ")
        print(f"{a['hex']},{cs},{alt},{d:.1f}")


if __name__ == "__main__":
    main()
