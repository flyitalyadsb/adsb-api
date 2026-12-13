#!/usr/bin/env python3
"""Usage: departures.py AIRPORT(ICAO) DATE(YYYY-MM-DD, UTC)"""
import json, os, sys, urllib.request, urllib.error
from collections import Counter

BASE = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: departures.py AIRPORT DATE")
    airport, date = sys.argv[1].upper(), sys.argv[2]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    url = f"{BASE}/flights/airport/{airport}?type=departures&date={date}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')}")
    flights = data.get("flights")
    if flights is None:
        flights = next((v for v in data.values() if isinstance(v, list)), [])
    dests = Counter()
    for f in flights:
        to = f.get("to") or {}
        code = to.get("airport")
        if code:
            dests[code] += 1
    top = sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    print(json.dumps({"count": len(flights), "top3": [c for c, _ in top]}))


main()
