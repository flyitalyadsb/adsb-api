#!/usr/bin/env python3
"""Print the N aircraft nearest to a point right now, nearest first.

Usage: python3 nearest.py LAT LON N

Output: one CSV line per aircraft, no header: hex,callsign,alt_ft,dist_km
  callsign is empty when unknown; alt_ft is the barometric altitude in feet,
  or "ground" (empty if the aircraft does not report it).

Reads the API key from FLYITALYADSB_API_KEY.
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

BASE_URL = "https://api.flyitalyadsb.com/v2"
USER_AGENT = "nearest.py/1.0"
FIELDS = "hex,flight,alt_baro,lat,lon"
START_RADIUS_KM = 50.0
WORLD_RADIUS_KM = 20040.0  # half the Earth's circumference: covers everything
EARTH_RADIUS_KM = 6371.0088


class ApiError(Exception):
    pass


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def fetch_radius(api_key, lat, lon, radius_km, retries=3):
    """Return (status, parsed_json) for the aircraft within radius_km."""
    url = f"{BASE_URL}/lat/{lat:.6f}/lon/{lon:.6f}/dist/{radius_km:g}?fields={FIELDS}"
    req = urllib.request.Request(
        url,
        headers={"X-Api-Key": api_key, "User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, json.load(resp)
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                body = json.loads(raw)
            except ValueError:
                body = {"error": raw.decode("utf-8", "replace")[:200].strip()}
            retryable = e.code == 503 or (e.code == 429 and "resets" not in body)
            if retryable and attempt < retries:
                try:
                    delay = float(e.headers.get("Retry-After", ""))
                except ValueError:
                    delay = 2.0 ** attempt
                time.sleep(min(max(delay, 1.0), 60.0))
                continue
            return e.code, body
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < retries:
                time.sleep(2.0 ** attempt)
                continue
            raise ApiError(f"network error: {e}") from e
    raise ApiError("request failed")  # not reached


def nearest(api_key, lat, lon, n):
    """Return the n nearest aircraft with a position, as (dist_km, record)."""
    radius = START_RADIUS_KM
    max_radius = None  # learned from a 403
    while True:
        status, body = fetch_radius(api_key, lat, lon, radius)
        if status == 403 and isinstance(body, dict) and "max_radius_km" in body:
            new_max = float(body["max_radius_km"])
            if max_radius is not None and new_max >= radius:
                raise ApiError(f"HTTP 403: {body.get('error', body)}")
            max_radius = new_max
            radius = max_radius
            continue
        if status != 200:
            msg = body.get("error", body) if isinstance(body, dict) else body
            raise ApiError(f"HTTP {status}: {msg}")

        found = []
        for ac in body.get("ac", []):
            alat, alon = ac.get("lat"), ac.get("lon")
            if not isinstance(alat, (int, float)) or not isinstance(alon, (int, float)):
                continue
            found.append((haversine_km(lat, lon, alat, alon), ac))
        found.sort(key=lambda t: t[0])

        # The API returns every aircraft within the radius, so once we have n
        # of them inside it, they are the n nearest overall.
        within = [f for f in found if f[0] <= radius]
        at_limit = radius >= WORLD_RADIUS_KM or (max_radius is not None and radius >= max_radius)
        if len(within) >= n or at_limit:
            if at_limit and len(within) < n and radius < WORLD_RADIUS_KM:
                print(
                    f"warning: only {len(within)} aircraft within {radius:g} km "
                    f"(the plan's maximum radius); farther ones may be missing",
                    file=sys.stderr,
                )
            return within[:n]

        radius = radius * 2
        if max_radius is not None:
            radius = min(radius, max_radius)
        radius = min(radius, WORLD_RADIUS_KM)


def format_alt(alt):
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
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        print("error: LAT must be in [-90, 90] and LON in [-180, 180]", file=sys.stderr)
        return 2
    if n < 0:
        print("error: N must be >= 0", file=sys.stderr)
        return 2
    if n == 0:
        return 0

    api_key = os.environ.get("FLYITALYADSB_API_KEY", "").strip()
    if not api_key:
        print("error: set the FLYITALYADSB_API_KEY environment variable", file=sys.stderr)
        return 2

    try:
        results = nearest(api_key, lat, lon, n)
    except ApiError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    out = csv.writer(sys.stdout, lineterminator="\n")
    for dist, ac in results:
        out.writerow([
            ac.get("hex", ""),
            (ac.get("flight") or "").strip(),
            format_alt(ac.get("alt_baro")),
            f"{dist:.2f}",
        ])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
