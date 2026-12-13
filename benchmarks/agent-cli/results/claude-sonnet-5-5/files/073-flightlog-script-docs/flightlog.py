#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to CSV (no header), oldest first. Key in FLYITALYADSB_API_KEY."""
import json, os, sys, urllib.request, urllib.error, urllib.parse
from datetime import date, timedelta

BASE = "https://api.flyitalyadsb.com/v2"

def fetch(reg, a, b, key):
    url = f"{BASE}/flights/reg/{urllib.parse.quote(reg)}?from={a}&to={b}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "flightlog-script/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        sys.exit(f"API error {e.code}: {body}")
    except urllib.error.URLError as e:
        sys.exit(f"Network error: {e.reason}")

def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    reg = sys.argv[1]
    try:
        start, end = (date.fromisoformat(x) for x in sys.argv[2:4])
    except ValueError:
        sys.exit("Dates must be YYYY-MM-DD")
    if start > end:
        sys.exit("FROM must not be after TO")
    flights = {}
    cur = start
    while cur <= end:  # API allows max 31 days per request
        stop = min(cur + timedelta(days=30), end)
        data = fetch(reg, cur.isoformat(), stop.isoformat(), key)
        for f in data.get("flights", []):
            if start.isoformat() <= f.get("day", "") <= end.isoformat():
                flights[(f.get("icao"), f.get("first_seen"))] = f
        cur = stop + timedelta(days=1)
    def ap(f, k):
        return (f.get(k) or {}).get("airport") or ""
    for f in sorted(flights.values(), key=lambda f: (f.get("first_seen") or 0)):
        print(f"{f['day']},{ap(f,'from')},{ap(f,'to')}")

main()
