#!/usr/bin/env python3
"""Departures from an airport on one UTC day, from FlyItalyADSB's flight history.

Usage: python3 departures.py AIRPORT DATE    (e.g. LIML 2026-12-12)
Prints: {"count": N, "top3": ["XXXX", "YYYY", "ZZZZ"]}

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
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def fetch_departures(airport, day, key):
    url = API.format(code=urllib.parse.quote(airport, safe="")) + "?" + urllib.parse.urlencode(
        {"type": "departures", "date": day}
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json", "User-Agent": "departures.py"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(body).get("error", body)
        except ValueError:
            pass
        die(f"HTTP {e.code}: {body}")
    except urllib.error.URLError as e:
        die(f"request failed: {e.reason}")


def main():
    if len(sys.argv) != 3:
        die("usage: python3 departures.py AIRPORT DATE  (ICAO code, YYYY-MM-DD)")
    airport, day = sys.argv[1].strip().upper(), sys.argv[2].strip()
    try:
        date.fromisoformat(day)
    except ValueError:
        die(f"invalid date {day!r}, expected YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set")

    data = fetch_departures(airport, day, key)
    flights = data.get("flights") or []

    destinations = Counter(
        f["to"]["airport"] for f in flights if isinstance(f.get("to"), dict) and f["to"].get("airport")
    )
    # Most frequent first; ties broken alphabetically so the output is deterministic.
    top3 = [code for code, _ in sorted(destinations.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]

    count = data.get("count")
    if not isinstance(count, int):
        count = len(flights)
    print(json.dumps({"count": count, "top3": top3}))


if __name__ == "__main__":
    main()
