#!/usr/bin/env python3
"""Count aircraft of an ICAO type currently seen by FlyItalyADSB within a radius.

Usage: python3 count_type.py TYPE LAT LON RADIUS_KM
Reads the API key from FLYITALYADSB_API_KEY.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 5:
        sys.exit("usage: count_type.py TYPE LAT LON RADIUS_KM")
    ac_type = sys.argv[1].strip().upper()
    try:
        lat, lon, radius = (float(x) for x in sys.argv[2:5])
    except ValueError:
        sys.exit("LAT, LON and RADIUS_KM must be numbers")

    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    # Radius endpoint (km); request only the fields we need.
    url = "{}/lat/{}/lon/{}/dist/{}?{}".format(
        BASE_URL, lat, lon, radius, urllib.parse.urlencode({"fields": "hex,t"})
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json",
                      "User-Agent": "count_type.py"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(body).get("error", body)
        except ValueError:
            msg = body[:300]
        sys.exit("API error {}: {}".format(e.code, msg))
    except urllib.error.URLError as e:
        sys.exit("network error: {}".format(e.reason))

    count = sum(
        1 for ac in data.get("ac") or []
        if (ac.get("t") or "").strip().upper() == ac_type
    )
    print(count)


if __name__ == "__main__":
    main()
