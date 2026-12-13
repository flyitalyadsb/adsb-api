#!/usr/bin/env python3
"""Usage: nearest.py LAT LON N -> hex,callsign,alt_ft,dist_km for the N nearest aircraft."""
import json, math, os, sys, urllib.request, urllib.error

BASE = "https://api.flyitalyadsb.com/v2"


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 2 * 6371.0088 * math.asin(math.sqrt(a))


def fetch(lat, lon, km, key):
    req = urllib.request.Request(
        f"{BASE}/lat/{lat}/lon/{lon}/dist/{km}",
        headers={"X-Api-Key": key, "User-Agent": "nearest-py"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            body = json.load(e)
        except Exception:
            body = {}
        return e.code, body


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

    radius, max_radius = 100, None
    while True:
        status, body = fetch(lat, lon, radius, key)
        if status == 403 and body.get("max_radius_km"):
            max_radius = body["max_radius_km"]
            if radius <= max_radius:
                sys.exit(f"error 403: {body}")
            radius = max_radius
            continue
        if status != 200:
            sys.exit(f"error {status}: {body.get('error', body)}")
        rows = []
        for ac in body.get("ac", []):
            if ac.get("lat") is None or ac.get("lon") is None:
                continue
            d = haversine_km(lat, lon, ac["lat"], ac["lon"])
            if d <= radius:  # everything inside the circle is complete
                rows.append((d, ac))
        # Done if enough aircraft, or the radius can't grow any more.
        if len(rows) >= n or radius >= (max_radius or 20040):
            break
        radius = min(radius * 4, max_radius or 20040)

    rows.sort(key=lambda r: r[0])
    for d, ac in rows[:n]:
        alt = ac.get("alt_baro", "")
        print(",".join([ac.get("hex", ""), (ac.get("flight") or "").strip(),
                        str(alt), f"{d:.1f}"]))


if __name__ == "__main__":
    main()
