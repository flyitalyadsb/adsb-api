#!/usr/bin/env python3
"""Departures from an airport on one UTC day, from FlyItalyADSB's flight history.

Usage: python3 departures.py AIRPORT DATE      (e.g. LIML 2026-12-12)
Prints: {"count": N, "top3": ["ICAO", "ICAO", "ICAO"]}

Needs the API key in the FLYITALYADSB_API_KEY environment variable.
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

API = "https://api.flyitalyadsb.com/v2/flights/airport/{code}?{query}"


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def fetch_departures(airport, date, key):
    url = API.format(
        code=urllib.parse.quote(airport, safe=""),
        query=urllib.parse.urlencode({"type": "departures", "date": date}),
    )
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(body).get("error", body)
        except (ValueError, AttributeError):
            pass
        die(f"HTTP {e.code}: {body}")
    except urllib.error.URLError as e:
        die(f"request failed: {e.reason}")


def main():
    if len(sys.argv) != 3:
        die("usage: python3 departures.py AIRPORT DATE   (ICAO code, YYYY-MM-DD)")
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
    if data.get("count") is not None and data["count"] != len(flights):
        die(f"API reported count {data['count']} but returned {len(flights)} flights")

    destinations = Counter(
        f["to"]["airport"] for f in flights if f.get("to") and f["to"].get("airport")
    )
    # Most frequent first; ties broken alphabetically so the output is deterministic.
    top3 = [code for code, _ in sorted(destinations.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]

    print(json.dumps({"count": len(flights), "top3": top3}))


if __name__ == "__main__":
    main()
