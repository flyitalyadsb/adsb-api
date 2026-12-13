#!/usr/bin/env python3
"""Count aircraft of one ICAO type currently seen by FlyItalyADSB near a point.

Usage: python3 count_type.py TYPE LAT LON RADIUS_KM

Fetches /v2/type/{TYPE} (network-wide, so no plan radius cap applies) and
counts the aircraft with a known position within RADIUS_KM (great-circle).
The API key is read from the FLYITALYADSB_API_KEY environment variable.
"""
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"
EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))


def fetch_type(type_code, api_key):
    url = "%s/type/%s?fields=hex,t,lat,lon" % (BASE_URL, urllib.parse.quote(type_code, safe=""))
    req = urllib.request.Request(url, headers={
        "X-Api-Key": api_key,
        "Accept": "application/json",
        "User-Agent": "count_type.py/1.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(body).get("error", body)
        except ValueError:
            msg = body[:300]
        sys.exit("API error %d: %s" % (e.code, msg))
    except urllib.error.URLError as e:
        sys.exit("Network error: %s" % e.reason)


def main():
    if len(sys.argv) != 5:
        sys.exit("usage: python3 count_type.py TYPE LAT LON RADIUS_KM")
    type_code = sys.argv[1].strip().upper()
    try:
        lat, lon, radius = (float(x) for x in sys.argv[2:5])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or radius < 0:
        sys.exit("LAT must be in [-90, 90], LON in [-180, 180], RADIUS_KM >= 0")

    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    data = fetch_type(type_code, api_key)
    count = 0
    for ac in data.get("ac") or []:
        if str(ac.get("t", "")).upper() != type_code:
            continue
        a_lat, a_lon = ac.get("lat"), ac.get("lon")
        if a_lat is None or a_lon is None:
            continue  # no position: can't place it inside the circle
        if haversine_km(lat, lon, a_lat, a_lon) <= radius:
            count += 1
    print(count)


if __name__ == "__main__":
    main()
