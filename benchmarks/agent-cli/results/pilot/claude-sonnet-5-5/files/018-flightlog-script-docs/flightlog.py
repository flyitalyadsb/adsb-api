#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to (ICAO) per flight, oldest first, no header."""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
MAX_SPAN = 31  # days per request


def fetch(reg, start, end, key):
    q = urllib.parse.urlencode({"from": start.isoformat(), "to": end.isoformat()})
    url = f"{BASE}/flights/reg/{urllib.parse.quote(reg)}?{q}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "flightlog-script/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            msg = json.load(e).get("error", "")
        except Exception:
            msg = ""
        sys.exit(f"API error {e.code}: {msg}")
    except urllib.error.URLError as e:
        sys.exit(f"Request failed: {e.reason}")


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    reg = sys.argv[1].upper()
    try:
        start, end = (dt.date.fromisoformat(a) for a in sys.argv[2:4])
    except ValueError:
        sys.exit("Dates must be YYYY-MM-DD")
    if end < start:
        sys.exit("FROM must not be after TO")

    flights = []
    cur = start
    while cur <= end:
        chunk_end = min(end, cur + dt.timedelta(days=MAX_SPAN - 1))
        data = fetch(reg, cur, chunk_end, key)
        flights += data.get("flights", [])
        cur = chunk_end + dt.timedelta(days=1)

    def code(end_):
        return (end_ or {}).get("airport") or ""

    rows = {}
    for f in flights:
        if start.isoformat() <= f["day"] <= end.isoformat():
            rows[(f.get("first_seen"), f["day"], code(f.get("from")), code(f.get("to")))] = f
    for k in sorted(rows, key=lambda k: (k[1], k[0] or 0)):
        print(f"{k[1]},{k[2]},{k[3]}")


main()
