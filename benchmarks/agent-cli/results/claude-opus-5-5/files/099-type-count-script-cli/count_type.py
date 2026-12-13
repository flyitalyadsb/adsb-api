#!/usr/bin/env python3
"""Count aircraft of an ICAO type designator within a radius of a point, right now.

Usage: python3 count_type.py TYPE LAT LON RADIUS_KM

Data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
Needs the API key in the environment variable FLYITALYADSB_API_KEY.
"""
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
USER_AGENT = "count-type-script/1.0"


def get(path, key, attempts=6):
    """GET a JSON endpoint, retrying 503 and 429 with a growing delay."""
    req = urllib.request.Request(
        BASE + path,
        headers={"X-Api-Key": key, "User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    delay = 2.0
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == attempts - 1:
                raise
            wait = delay
            retry_after = e.headers.get("Retry-After")
            if retry_after and retry_after.strip().isdigit():
                wait = max(wait, float(retry_after))
            time.sleep(min(wait, 60))
            delay *= 2


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def error_body(e):
    try:
        return json.loads(e.read().decode("utf-8", "replace"))
    except Exception:
        return {}


def main():
    if len(sys.argv) != 5:
        sys.exit("usage: python3 count_type.py TYPE LAT LON RADIUS_KM")
    ac_type = sys.argv[1].strip().upper()
    try:
        lat, lon, radius = float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180 and radius >= 0):
        sys.exit("LAT must be in [-90, 90], LON in [-180, 180], RADIUS_KM >= 0")

    key = os.environ.get("FLYITALYADSB_API_KEY", "").strip()
    if not key:
        sys.exit("set FLYITALYADSB_API_KEY")

    try:
        # Server-side radius search (kilometres); keep only the type field.
        data = get(f"/lat/{lat}/lon/{lon}/dist/{radius:g}?fields=t", key)
        count = sum(
            1 for ac in data.get("ac", [])
            if str(ac.get("t", "")).strip().upper() == ac_type
        )
    except urllib.error.HTTPError as e:
        body = error_body(e)
        if e.code != 403 or "max_radius_km" not in body:
            sys.exit(f"API error {e.code}: {body.get('error', e.reason)}")
        # Radius above the plan's maximum: fetch the type network-wide and
        # filter by distance locally.
        try:
            data = get(f"/type/{urllib.parse.quote(ac_type)}?fields=lat,lon", key)
        except urllib.error.HTTPError as e2:
            sys.exit(f"API error {e2.code}: {error_body(e2).get('error', e2.reason)}")
        count = sum(
            1 for ac in data.get("ac", [])
            if ac.get("lat") is not None and ac.get("lon") is not None
            and haversine_km(lat, lon, ac["lat"], ac["lon"]) <= radius
        )
    except urllib.error.URLError as e:
        sys.exit(f"network error: {e.reason}")

    print(count)


if __name__ == "__main__":
    main()
