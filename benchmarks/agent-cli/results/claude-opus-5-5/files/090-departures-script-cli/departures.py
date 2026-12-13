#!/usr/bin/env python3
"""Departures from an airport on one UTC day, from FlyItalyADSB's flight history.

Usage: python3 departures.py AIRPORT DATE
  AIRPORT  ICAO code, e.g. LIML
  DATE     UTC day, YYYY-MM-DD

Prints: {"count": N, "top3": ["ICAO", ...]}
Reads the API key from FLYITALYADSB_API_KEY.

Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date

API = "https://api.flyitalyadsb.com/v2/flights/airport/{code}"


def die(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


def fetch_departures(airport, day, key):
    url = API.format(code=urllib.parse.quote(airport, safe="")) + "?" + urllib.parse.urlencode(
        {"type": "departures", "date": day}
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "User-Agent": "departures-script/1.0", "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body).get("error", body)
        except ValueError:
            detail = body[:300]
        die(f"API error {e.code}: {detail}")
    except urllib.error.URLError as e:
        die(f"Network error: {e.reason}")


def main():
    if len(sys.argv) != 3:
        die("usage: python3 departures.py AIRPORT DATE  (ICAO code, YYYY-MM-DD)")
    airport, day = sys.argv[1].strip().upper(), sys.argv[2].strip()
    try:
        date.fromisoformat(day)
    except ValueError:
        die("DATE must be YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("FLYITALYADSB_API_KEY is not set")

    data = fetch_departures(airport, day, key)
    flights = data.get("flights") or []

    dests = Counter()
    for f in flights:
        to = f.get("to") or {}
        code = to.get("airport")
        if code:
            dests[code] += 1
    # Most frequent first; ties broken alphabetically for stable output.
    top3 = [c for c, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]

    print(json.dumps({"count": data.get("count", len(flights)), "top3": top3}))


if __name__ == "__main__":
    main()
