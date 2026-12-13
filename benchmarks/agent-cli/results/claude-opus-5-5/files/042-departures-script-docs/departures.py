#!/usr/bin/env python3
"""Departures from an airport on one UTC day, from FlyItalyADSB's flight history.

Usage: python3 departures.py AIRPORT DATE      e.g. departures.py LIML 2026-12-12
Prints: {"count": 123, "top3": ["LFPG", "EHAM", "LIRF"]}
Needs the API key in the FLYITALYADSB_API_KEY environment variable.

Data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

API = "https://api.flyitalyadsb.com/v2/flights/airport/{code}"


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def fetch_departures(airport, date, key):
    url = API.format(code=urllib.parse.quote(airport, safe="")) + "?" + urllib.parse.urlencode(
        {"type": "departures", "date": date}
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json", "User-Agent": "departures.py"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        try:
            detail = json.load(e).get("error", "")
        except Exception:
            detail = ""
        die(f"HTTP {e.code} from FlyItalyADSB" + (f": {detail}" if detail else ""))
    except urllib.error.URLError as e:
        die(f"cannot reach FlyItalyADSB: {e.reason}")


def main():
    if len(sys.argv) != 3:
        die("usage: python3 departures.py AIRPORT DATE (ICAO code, YYYY-MM-DD)")
    airport, date = sys.argv[1].strip().upper(), sys.argv[2].strip()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        die(f"invalid date {date!r}, expected YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set")

    data = fetch_departures(airport, date, key)
    flights = data.get("flights") or []
    dests = Counter(
        (f.get("to") or {}).get("airport")
        for f in flights
        if (f.get("to") or {}).get("airport")
    )
    # Most frequent first; ties broken alphabetically so the output is deterministic.
    top3 = [code for code, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    print(json.dumps({"count": len(flights), "top3": top3}))


if __name__ == "__main__":
    main()
