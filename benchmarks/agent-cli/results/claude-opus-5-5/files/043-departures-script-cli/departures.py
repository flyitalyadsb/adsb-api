#!/usr/bin/env python3
"""Departures from an airport on one UTC day, from FlyItalyADSB's flight history.

Usage: python3 departures.py AIRPORT DATE
  AIRPORT  ICAO code, e.g. LIML
  DATE     UTC day, YYYY-MM-DD

Prints {"count": N, "top3": [ICAO, ICAO, ICAO]}.
Reads the API key from FLYITALYADSB_API_KEY.

Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

API = "https://api.flyitalyadsb.com/v2"


def fail(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def fetch_departures(airport, date, key):
    url = f"{API}/flights/airport/{urllib.parse.quote(airport)}?" + urllib.parse.urlencode(
        {"type": "departures", "date": date}
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json", "User-Agent": "departures.py"}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        try:
            detail = json.load(e).get("error", "")
        except Exception:
            detail = ""
        fail(f"HTTP {e.code} from FlyItalyADSB API" + (f": {detail}" if detail else ""))
    except urllib.error.URLError as e:
        fail(f"cannot reach FlyItalyADSB API: {e.reason}")


def main():
    if len(sys.argv) != 3:
        fail("usage: python3 departures.py AIRPORT DATE  (ICAO code, YYYY-MM-DD)")
    airport, date = sys.argv[1].strip().upper(), sys.argv[2].strip()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        fail(f"invalid date {date!r}, expected YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        fail("FLYITALYADSB_API_KEY is not set")

    data = fetch_departures(airport, date, key)
    flights = data.get("flights") or []

    # Destination unknown => "to" is null (or has no airport code).
    dests = Counter(
        f["to"]["airport"] for f in flights if f.get("to") and f["to"].get("airport")
    )
    # Most frequent first; ties broken alphabetically for a stable result.
    top3 = [code for code, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]

    print(json.dumps({"count": len(flights), "top3": top3}))


if __name__ == "__main__":
    main()
