#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to (ICAO codes) per flight, oldest first. Key: FLYITALYADSB_API_KEY."""
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2/flights/reg/"


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    reg, start, end = sys.argv[1:]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    try:
        d1 = datetime.date.fromisoformat(start)
        d2 = datetime.date.fromisoformat(end)
    except ValueError:
        sys.exit("dates must be YYYY-MM-DD")
    if d1 > d2:
        sys.exit("FROM must not be after TO")

    flights = []
    # The API allows at most 31 days per request: go in chunks.
    cur = d1
    while cur <= d2:
        chunk_end = min(cur + datetime.timedelta(days=30), d2)
        qs = urllib.parse.urlencode({"from": cur.isoformat(), "to": chunk_end.isoformat()})
        url = BASE + urllib.parse.quote(reg, safe="") + "?" + qs
        req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.load(r)
        except urllib.error.HTTPError as e:
            sys.exit(f"API error {e.code}: {e.read().decode(errors='replace')[:300]}")
        except urllib.error.URLError as e:
            sys.exit(f"request failed: {e.reason}")
        flights += data.get("flights", [])
        cur = chunk_end + datetime.timedelta(days=1)

    flights.sort(key=lambda f: f.get("first_seen") or 0)
    for f in flights:
        a = (f.get("from") or {}).get("airport") or ""
        b = (f.get("to") or {}).get("airport") or ""
        print(f"{f.get('day', '')},{a},{b}")


if __name__ == "__main__":
    main()
