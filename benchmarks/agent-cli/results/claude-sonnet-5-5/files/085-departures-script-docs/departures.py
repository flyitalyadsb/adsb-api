#!/usr/bin/env python3
"""Usage: departures.py AIRPORT DATE  (ICAO code, UTC day YYYY-MM-DD)"""
import json, os, re, sys, urllib.error, urllib.parse, urllib.request
from collections import Counter

BASE = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: departures.py AIRPORT DATE")
    airport, date = sys.argv[1].upper(), sys.argv[2]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        sys.exit("DATE must be YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    url = (f"{BASE}/flights/airport/{urllib.parse.quote(airport)}"
           f"?type=departures&date={date}")
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key, "User-Agent": "departures-script"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:500]}")
    flights = data.get("flights", [])
    dests = Counter(
        f["to"]["airport"] for f in flights
        if isinstance(f.get("to"), dict) and f["to"].get("airport"))
    print(json.dumps({"count": len(flights),
                      "top3": [d for d, _ in dests.most_common(3)]}))


main()
