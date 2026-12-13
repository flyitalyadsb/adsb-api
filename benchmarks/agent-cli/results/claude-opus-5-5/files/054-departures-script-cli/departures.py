#!/usr/bin/env python3
"""Departures from an airport on one UTC day, from FlyItalyADSB's flight history.

Usage: python3 departures.py AIRPORT DATE   (ICAO code, YYYY-MM-DD)
Prints: {"count": N, "top3": ["XXXX", "YYYY", "ZZZZ"]}
Needs the API key in FLYITALYADSB_API_KEY.

Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date as _date

API = "https://api.flyitalyadsb.com/v2/flights/airport/{code}"


def fail(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


def main():
    if len(sys.argv) != 3:
        fail("usage: python3 departures.py AIRPORT DATE  (e.g. LIML 2026-12-12)")
    airport, day = sys.argv[1].strip().upper(), sys.argv[2].strip()
    try:
        _date.fromisoformat(day)
    except ValueError:
        fail(f"invalid date {day!r}: expected YYYY-MM-DD")

    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        fail("FLYITALYADSB_API_KEY is not set")

    url = API.format(code=urllib.parse.quote(airport, safe="")) + "?" + urllib.parse.urlencode(
        {"type": "departures", "date": day}
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "User-Agent": "departures.py", "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(body).get("error", body)
        except (ValueError, AttributeError):
            pass
        fail(f"API error {e.code}: {body}")
    except urllib.error.URLError as e:
        fail(f"network error: {e.reason}")

    flights = data.get("flights") or []
    count = data.get("count", len(flights))
    dests = Counter(
        (f.get("to") or {}).get("airport")
        for f in flights
        if (f.get("to") or {}).get("airport")
    )
    # Ties broken alphabetically so the output is deterministic.
    top3 = [code for code, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    print(json.dumps({"count": count, "top3": top3}))


if __name__ == "__main__":
    main()
