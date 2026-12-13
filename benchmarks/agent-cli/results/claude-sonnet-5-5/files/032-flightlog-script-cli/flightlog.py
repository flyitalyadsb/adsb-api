#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to (ICAO codes) per flight, oldest first, no header."""
import csv, json, os, sys, urllib.error, urllib.parse, urllib.request
from datetime import date, timedelta

BASE = "https://api.flyitalyadsb.com/v2/flights/reg/"


def fetch(reg, start, end, key):
    url = f"{BASE}{urllib.parse.quote(reg)}?from={start}&to={end}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            msg = json.load(e).get("error", "")
        except Exception:
            msg = ""
        sys.exit(f"error: HTTP {e.code} {msg}".strip())
    except urllib.error.URLError as e:
        sys.exit(f"error: {e.reason}")


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    reg, a, b = sys.argv[1:]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("error: FLYITALYADSB_API_KEY is not set")
    try:
        d0, d1 = date.fromisoformat(a), date.fromisoformat(b)
    except ValueError:
        sys.exit("error: dates must be YYYY-MM-DD")
    if d0 > d1:
        sys.exit("error: FROM is after TO")
    flights = []
    cur = d0
    while cur <= d1:  # API allows at most 31 days per request
        end = min(cur + timedelta(days=30), d1)
        flights += fetch(reg, cur, end, key).get("flights", [])
        cur = end + timedelta(days=1)
    flights.sort(key=lambda f: f.get("first_seen") or 0)
    w = csv.writer(sys.stdout, lineterminator="\n")
    for f in flights:
        w.writerow([f.get("day", ""),
                    (f.get("from") or {}).get("airport") or "",
                    (f.get("to") or {}).get("airport") or ""])


if __name__ == "__main__":
    main()
