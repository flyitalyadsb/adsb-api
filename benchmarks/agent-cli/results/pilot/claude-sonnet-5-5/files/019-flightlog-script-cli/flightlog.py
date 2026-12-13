#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to (ICAO codes) per flight, oldest first, no header."""
import csv
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: flightlog.py REGISTRATION FROM TO")
    reg, start, end = sys.argv[1:]
    for d in (start, end):
        try:
            datetime.date.fromisoformat(d)
        except ValueError:
            sys.exit(f"invalid day {d!r}, expected YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    url = f"{BASE}/flights/reg/{urllib.parse.quote(reg)}?" + urllib.parse.urlencode(
        {"from": start, "to": end})
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key, "Accept": "application/json",
        "User-Agent": "flightlog-script/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"request failed: {e.reason}")

    flights = data.get("flights") or []
    flights.sort(key=lambda f: f.get("first_seen") or 0)
    w = csv.writer(sys.stdout, lineterminator="\n")
    for f in flights:
        day = f.get("day") or datetime.datetime.fromtimestamp(
            f.get("first_seen") or 0, datetime.timezone.utc).strftime("%Y-%m-%d")
        w.writerow([day,
                    (f.get("from") or {}).get("airport") or "",
                    (f.get("to") or {}).get("airport") or ""])


if __name__ == "__main__":
    main()
