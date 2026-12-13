#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to (ICAO codes) per flight, oldest first, no header."""
import json, os, sys, urllib.request, urllib.error, urllib.parse
from datetime import date, timedelta

BASE = "https://api.flyitalyadsb.com/v2/flights/reg/"

def fetch(reg, start, end, key):
    url = BASE + urllib.parse.quote(reg) + "?" + urllib.parse.urlencode({"from": start, "to": end})
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"error: HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"error: {e.reason}")

def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("error: FLYITALYADSB_API_KEY is not set")
    reg = sys.argv[1]
    try:
        d0, d1 = date.fromisoformat(sys.argv[2]), date.fromisoformat(sys.argv[3])
    except ValueError:
        sys.exit("error: days must be YYYY-MM-DD")
    if d0 > d1:
        sys.exit("error: FROM is after TO")
    flights = {}
    cur = d0
    while cur <= d1:  # API allows at most 31 days per request
        end = min(cur + timedelta(days=30), d1)
        data = fetch(reg, cur.isoformat(), end.isoformat(), key)
        for f in data.get("flights") or []:
            flights[(f.get("icao"), f.get("first_seen"), f.get("callsign"))] = f
        cur = end + timedelta(days=1)
    def code(side):
        return (side or {}).get("airport") or ""
    rows = sorted(flights.values(), key=lambda f: (f.get("first_seen") or 0))
    for f in rows:
        print(f"{f.get('day','')},{code(f.get('from'))},{code(f.get('to'))}")

main()
