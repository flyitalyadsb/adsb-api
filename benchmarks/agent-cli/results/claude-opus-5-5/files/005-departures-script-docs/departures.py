#!/usr/bin/env python3
"""Departures from an airport on one UTC day, from FlyItalyADSB's flight history.

Usage: python3 departures.py AIRPORT DATE
  AIRPORT  ICAO code, e.g. LIML
  DATE     UTC day, YYYY-MM-DD

Prints {"count": N, "top3": [ICAO, ICAO, ICAO]}. top3 counts only flights whose
destination is known; ties are broken alphabetically. Needs FLYITALYADSB_API_KEY.

API docs: https://flyitalyadsb.com/data/api/docs/endpoints.md#observed-flights
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

API = "https://api.flyitalyadsb.com/v2/flights/airport/{code}?{query}"


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def fetch_departures(airport, date, key):
    url = API.format(
        code=urllib.parse.quote(airport, safe=""),
        query=urllib.parse.urlencode({"type": "departures", "date": date}),
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json",
                      "User-Agent": "departures.py"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body).get("error", body)
        except ValueError:
            detail = body[:300]
        die(f"HTTP {e.code}: {detail}")
    except urllib.error.URLError as e:
        die(f"request failed: {e.reason}")


def main():
    if len(sys.argv) != 3:
        die("usage: python3 departures.py AIRPORT DATE  (e.g. LIML 2026-12-12)")
    airport, date = sys.argv[1].strip().upper(), sys.argv[2].strip()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        die(f"invalid date {date!r}, expected YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("FLYITALYADSB_API_KEY is not set")

    data = fetch_departures(airport, date, key)
    flights = data.get("flights") or []

    dests = Counter(
        f["to"]["airport"]
        for f in flights
        if isinstance(f.get("to"), dict) and f["to"].get("airport")
    )
    top3 = [code for code, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]

    print(json.dumps({"count": len(flights), "top3": top3}))


if __name__ == "__main__":
    main()
