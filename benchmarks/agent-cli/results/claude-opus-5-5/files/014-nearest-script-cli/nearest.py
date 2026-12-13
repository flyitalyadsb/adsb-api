#!/usr/bin/env python3
"""Print the N aircraft nearest to a point right now, nearest first.

Usage: python3 nearest.py LAT LON N

Output: one CSV line per aircraft, no header: hex,callsign,alt_ft,dist_km
  callsign is empty when unknown; alt_ft is the barometric altitude in feet,
  "ground" when on the ground, or empty when not reported.

Reads the API key from FLYITALYADSB_API_KEY.
Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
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
USER_AGENT = "nearest.py/1.0"
START_RADIUS_KM = 25.0
GROWTH = 4.0
WORLD_RADIUS_KM = 20040.0  # half the Earth's circumference: covers everything
EARTH_RADIUS_KM = 6371.0088


class ApiError(Exception):
    def __init__(self, status, body):
        self.status = status
        self.body = body
        msg = body.get("error") if isinstance(body, dict) else None
        super().__init__(f"HTTP {status}: {msg or body}")


def fetch(path, key, retries=3):
    req = urllib.request.Request(
        BASE + path,
        headers={"X-Api-Key": key, "User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            try:
                body = json.loads(raw)
            except ValueError:
                body = raw[:300]
            retry_after = e.headers.get("Retry-After")
            # 429 per-minute limit (has Retry-After) and 503 are transient.
            if attempt < retries and (e.code == 503 or (e.code == 429 and retry_after)):
                try:
                    delay = float(retry_after) if retry_after else 2 ** attempt
                except ValueError:
                    delay = 2 ** attempt
                time.sleep(min(max(delay, 1.0), 60.0))
                continue
            raise ApiError(e.code, body) from None


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def aircraft_within(lat, lon, radius_km, key):
    path = f"/lat/{lat}/lon/{lon}/dist/{radius_km:g}?fields=hex,flight,alt_baro,lat,lon"
    data = fetch(path, key)
    out = []
    for ac in data.get("ac") or []:
        alat, alon = ac.get("lat"), ac.get("lon")
        if not isinstance(alat, (int, float)) or not isinstance(alon, (int, float)):
            continue  # no current position: distance unknown
        out.append((haversine_km(lat, lon, alat, alon), ac))
    return out


def nearest(lat, lon, n, key):
    """Grow the search radius until it holds at least n aircraft (or hits the plan's max)."""
    radius = START_RADIUS_KM
    max_radius = WORLD_RADIUS_KM
    while True:
        try:
            found = aircraft_within(lat, lon, radius, key)
        except ApiError as e:
            # Radius above the plan's maximum: retry at the maximum.
            if e.status == 403 and isinstance(e.body, dict) and "max_radius_km" in e.body:
                new_max = float(e.body["max_radius_km"])
                if new_max < radius:
                    max_radius = new_max
                    radius = new_max
                    continue
            raise
        # Only aircraft inside the searched circle are guaranteed complete.
        inside = [x for x in found if x[0] <= radius]
        if len(inside) >= n:
            return sorted(inside, key=lambda x: x[0])[:n]
        if radius >= max_radius:  # can't search further: return what there is
            return sorted(found, key=lambda x: x[0])[:n]
        radius = min(radius * GROWTH, max_radius)


def fmt_alt(alt):
    if alt == "ground":
        return "ground"
    if isinstance(alt, (int, float)):
        return str(int(round(alt)))
    return ""


def main(argv):
    if len(argv) != 4:
        print("usage: python3 nearest.py LAT LON N", file=sys.stderr)
        return 2
    try:
        lat, lon, n = float(argv[1]), float(argv[2]), int(argv[3])
    except ValueError:
        print("error: LAT and LON must be numbers, N an integer", file=sys.stderr)
        return 2
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or n < 1:
        print("error: LAT in [-90,90], LON in [-180,180], N >= 1", file=sys.stderr)
        return 2
    key = os.environ.get("FLYITALYADSB_API_KEY", "").strip()
    if not key:
        print("error: set FLYITALYADSB_API_KEY", file=sys.stderr)
        return 2

    try:
        result = nearest(lat, lon, n, key)
    except ApiError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, OSError, ValueError) as e:
        print(f"error: request failed: {e}", file=sys.stderr)
        return 1

    w = csv.writer(sys.stdout, lineterminator="\n")
    for dist, ac in result:
        w.writerow([
            ac.get("hex", ""),
            (ac.get("flight") or "").strip(),
            fmt_alt(ac.get("alt_baro")),
            f"{dist:.2f}",
        ])
    if len(result) < n:
        print(f"note: only {len(result)} aircraft with a position found", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
