#!/usr/bin/env python3
"""Print the N aircraft nearest to a point right now, nearest first.

Usage: python3 nearest.py LAT LON N

Output: CSV without header: hex,callsign,alt_ft,dist_km
Data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import csv
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
START_RADIUS_KM = 50
WORLD_RADIUS_KM = 20040  # half the Earth's circumference: covers everything


def die(msg, code=1):
    print(f"nearest.py: {msg}", file=sys.stderr)
    sys.exit(code)


def fetch(lat, lon, radius_km, key):
    """Return (status, parsed_json) for an aircraft-within-radius request."""
    url = f"{BASE}/lat/{lat}/lon/{lon}/dist/{radius_km:g}?fields=hex,flight,lat,lon,alt_baro"
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key,
        "Accept": "application/json",
        "User-Agent": "nearest.py",
    })
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.status, json.load(resp)
        except urllib.error.HTTPError as e:
            try:
                body = json.load(e)
            except Exception:
                body = {}
            if e.code == 429 and attempt < 2 and e.headers.get("Retry-After"):
                time.sleep(min(float(e.headers["Retry-After"]), 60))
                continue
            return e.code, body
        except urllib.error.URLError as e:
            die(f"network error: {e.reason}")
    return 429, {}


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def main():
    if len(sys.argv) != 4:
        die("usage: python3 nearest.py LAT LON N", 2)
    try:
        lat, lon, n = float(sys.argv[1]), float(sys.argv[2]), int(sys.argv[3])
    except ValueError:
        die("LAT and LON must be numbers, N an integer", 2)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or n < 1:
        die("LAT must be in [-90,90], LON in [-180,180], N >= 1", 2)

    key = os.environ.get("FLYITALYADSB_API_KEY", "").strip()
    if not key:
        die("set the API key in the environment variable FLYITALYADSB_API_KEY")

    # Widen the radius until it holds at least N aircraft with a position
    # (then the N nearest inside the circle are the N nearest overall), or
    # until the plan's maximum radius / the whole world is reached.
    radius = START_RADIUS_KM
    max_radius = WORLD_RADIUS_KM
    while True:
        status, data = fetch(lat, lon, radius, key)
        if status == 403 and "max_radius_km" in data:
            max_radius = float(data["max_radius_km"])
            if radius <= max_radius:
                die(f"API error 403: {data.get('error', '')}")
            radius = max_radius
            continue
        if status != 200:
            msg = data.get("error") or "unexpected response"
            die(f"API error {status}: {msg}")

        planes = []
        for ac in data.get("ac", []):
            if ac.get("lat") is None or ac.get("lon") is None:
                continue
            d = haversine_km(lat, lon, ac["lat"], ac["lon"])
            if d <= radius:
                planes.append((d, ac))

        if len(planes) >= n or radius >= max_radius:
            break
        radius = min(radius * 4, max_radius)

    planes.sort(key=lambda p: p[0])
    out = csv.writer(sys.stdout, lineterminator="\n")
    for d, ac in planes[:n]:
        alt = ac.get("alt_baro")
        if isinstance(alt, (int, float)):
            alt = str(int(round(alt)))
        elif alt is None:
            alt = ""
        out.writerow([
            ac.get("hex", ""),
            (ac.get("flight") or "").strip(),
            alt,
            f"{d:.1f}",
        ])
    if len(planes) < n:
        print(f"nearest.py: only {len(planes)} aircraft found within "
              f"{radius:g} km", file=sys.stderr)


if __name__ == "__main__":
    main()
