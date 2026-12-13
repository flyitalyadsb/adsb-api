#!/usr/bin/env python3
"""Departures from an airport on one UTC day, from FlyItalyADSB's flight history.

Usage: python3 departures.py AIRPORT DATE      (e.g. LIML 2026-12-12)
Prints: {"count": N, "top3": ["ICAO", "ICAO", "ICAO"]}
Needs the API key in the FLYITALYADSB_API_KEY environment variable.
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


def fail(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def main():
    if len(sys.argv) != 3:
        fail("usage: python3 departures.py AIRPORT YYYY-MM-DD")
    airport, date = sys.argv[1].strip().upper(), sys.argv[2].strip()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        fail(f"invalid date {date!r}, expected YYYY-MM-DD")

    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        fail("FLYITALYADSB_API_KEY is not set")

    url = API.format(
        code=urllib.parse.quote(airport, safe=""),
        query=urllib.parse.urlencode({"type": "departures", "date": date}),
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "User-Agent": "departures.py"}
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
        fail(f"HTTP {e.code}: {body}")
    except urllib.error.URLError as e:
        fail(f"request failed: {e.reason}")

    flights = data.get("flights") or []
    count = data.get("count", len(flights))
    if count != len(flights):
        print(f"warning: API reports count {count} but returned "
              f"{len(flights)} flights", file=sys.stderr)

    dests = Counter(
        (f.get("to") or {}).get("airport")
        for f in flights
        if (f.get("to") or {}).get("airport")
    )
    # Most frequent first; ties broken alphabetically for stable output.
    top3 = [code for code, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]

    print(json.dumps({"count": count, "top3": top3}))


if __name__ == "__main__":
    main()
