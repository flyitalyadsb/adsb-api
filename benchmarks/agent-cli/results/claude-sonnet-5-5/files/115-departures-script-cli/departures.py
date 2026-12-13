#!/usr/bin/env python3
"""Usage: departures.py AIRPORT DATE  (ICAO code, UTC day YYYY-MM-DD)"""
import json, os, re, sys, urllib.error, urllib.request
from collections import Counter

def main():
    if len(sys.argv) != 3:
        sys.exit("usage: departures.py AIRPORT DATE")
    airport, date = sys.argv[1].strip().upper(), sys.argv[2]
    if not re.fullmatch(r"[A-Z0-9]{3,4}", airport) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        sys.exit("AIRPORT must be an ICAO code and DATE YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    url = f"https://api.flyitalyadsb.com/v2/flights/airport/{airport}?type=departures&date={date}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "departures-script"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"network error: {e.reason}")
    flights = data.get("flights") or []
    dests = Counter()
    for f in flights:
        code = ((f.get("to") or {}).get("airport") or "").strip().upper()
        if code:
            dests[code] += 1
    # most frequent first; ties broken alphabetically for determinism
    top3 = [c for c, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    print(json.dumps({"count": len(flights), "top3": top3}))

main()
