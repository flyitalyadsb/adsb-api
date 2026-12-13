#!/usr/bin/env python3
"""Departures from an airport on one UTC day, from FlyItalyADSB's flight history.

Usage: python3 departures.py AIRPORT DATE   (e.g. LIML 2026-12-12)
Prints: {"count": N, "top3": ["ICAO", ...]}
Needs the API key in the FLYITALYADSB_API_KEY environment variable.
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

BASE = "https://api.flyitalyadsb.com/v2"


def fetch(url, key, attempts=4):
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json",
                      "User-Agent": "departures.py"})
    for i in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code in (429, 503) and i < attempts - 1:
                try:
                    wait = int(e.headers.get("Retry-After", ""))
                except ValueError:
                    wait = 2 ** (i + 1)
                time.sleep(min(wait, 60))
                continue
            try:
                msg = json.loads(body).get("error", body)
            except ValueError:
                msg = body[:300]
            sys.exit(f"error: HTTP {e.code}: {msg}")
        except urllib.error.URLError as e:
            if i < attempts - 1:
                time.sleep(2 ** (i + 1))
                continue
            sys.exit(f"error: {e.reason}")


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: python3 departures.py AIRPORT DATE  (ICAO code, YYYY-MM-DD)")
    airport, date = sys.argv[1].strip().upper(), sys.argv[2].strip()
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        sys.exit("error: DATE must be YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("error: set the FLYITALYADSB_API_KEY environment variable")

    url = (f"{BASE}/flights/airport/{urllib.parse.quote(airport)}?"
           + urllib.parse.urlencode({"type": "departures", "date": date}))
    data = fetch(url, key)
    flights = data.get("flights") or []

    dests = Counter()
    for f in flights:
        to = f.get("to") or {}
        code = to.get("airport")
        if code:
            dests[code] += 1
    # Most frequent first; ties broken alphabetically so output is deterministic.
    top3 = [c for c, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]

    print(json.dumps({"count": data.get("count", len(flights)), "top3": top3}))


if __name__ == "__main__":
    main()
