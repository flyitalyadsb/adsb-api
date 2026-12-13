#!/usr/bin/env python3
"""Usage: departures.py AIRPORT DATE  (ICAO code, UTC day YYYY-MM-DD)"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

BASE = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: departures.py AIRPORT DATE")
    airport, date = sys.argv[1].upper(), sys.argv[2]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    url = f"{BASE}/flights/airport/{urllib.parse.quote(airport)}?" + urllib.parse.urlencode(
        {"type": "departures", "date": date})
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read().decode(errors='replace')[:300]}")
    flights = data.get("flights") or []
    dests = Counter()
    for f in flights:
        code = (f.get("to") or {}).get("airport")
        if code:
            dests[code] += 1
    top = sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    print(json.dumps({"count": len(flights), "top3": [c for c, _ in top]}))


if __name__ == "__main__":
    main()
