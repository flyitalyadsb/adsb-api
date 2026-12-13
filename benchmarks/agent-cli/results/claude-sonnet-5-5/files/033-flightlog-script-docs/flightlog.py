#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to (ICAO codes) per flight, oldest first. Key: FLYITALYADSB_API_KEY."""
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2/flights/reg/"


def fetch(reg, a, b, key):
    url = BASE + urllib.parse.quote(reg, safe="") + "?" + urllib.parse.urlencode(
        {"from": a.isoformat(), "to": b.isoformat()})
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "flightlog-script"})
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
        sys.exit(f"request failed: {e.reason}")


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    reg = sys.argv[1]
    try:
        start, end = (dt.date.fromisoformat(x) for x in sys.argv[2:4])
    except ValueError:
        sys.exit("dates must be YYYY-MM-DD")
    if start > end:
        sys.exit("FROM must not be after TO")

    flights = []
    a = start
    while a <= end:  # the API allows at most 31 days per request
        b = min(a + dt.timedelta(days=30), end)
        data = fetch(reg, a, b, key)
        flights += data.get("flights") or []
        a = b + dt.timedelta(days=1)

    def code(end_):
        return (end_ or {}).get("airport") or ""

    flights.sort(key=lambda f: (f.get("first_seen") or 0, f.get("day") or ""))
    for f in flights:
        day = f.get("day") or ""
        if start.isoformat() <= day <= end.isoformat():
            print(f"{day},{code(f.get('from'))},{code(f.get('to'))}")


main()
