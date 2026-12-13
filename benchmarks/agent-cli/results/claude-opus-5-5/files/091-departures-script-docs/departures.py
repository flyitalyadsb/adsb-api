#!/usr/bin/env python3
"""Departures from an airport on one UTC day, from FlyItalyADSB's flight history.

Usage: python3 departures.py AIRPORT DATE   (ICAO code, YYYY-MM-DD)
Prints: {"count": N, "top3": ["ICAO", ...]}

Reads the API key from the environment variable FLYITALYADSB_API_KEY.
Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

BASE_URL = "https://api.flyitalyadsb.com/v2"


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def fetch_departures(airport, date, key, retries=3):
    url = (f"{BASE_URL}/flights/airport/{urllib.parse.quote(airport)}?"
           + urllib.parse.urlencode({"type": "departures", "date": date}))
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key,
        "Accept": "application/json",
        "User-Agent": "departures-script/1.0",
    })
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code in (429, 503) and attempt < retries:
                try:
                    wait = int(e.headers.get("Retry-After", ""))
                except ValueError:
                    wait = 2 ** attempt
                time.sleep(min(max(wait, 1), 60))
                continue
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
    airport = sys.argv[1].strip().upper()
    date = sys.argv[2].strip()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        die(f"invalid date {date!r}, expected YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set")

    data = fetch_departures(airport, date, key)
    flights = data.get("flights") or []

    # Only flights whose destination airport is known count for the top 3.
    dests = Counter(
        f["to"]["airport"]
        for f in flights
        if isinstance(f.get("to"), dict) and f["to"].get("airport")
    )
    # Most frequent first; ties broken alphabetically so output is stable.
    top3 = [code for code, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]

    count = data.get("count", len(flights))
    print(json.dumps({"count": count, "top3": top3}))


if __name__ == "__main__":
    main()
