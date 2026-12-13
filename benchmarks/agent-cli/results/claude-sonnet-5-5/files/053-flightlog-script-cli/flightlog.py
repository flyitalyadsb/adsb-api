#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to CSV (ICAO codes), oldest first. Needs FLYITALYADSB_API_KEY."""
import csv, datetime as dt, json, os, sys, urllib.error, urllib.parse, urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
MAX_SPAN = 31


def fetch(reg, start, end, key):
    url = f"{BASE}/flights/reg/{urllib.parse.quote(reg)}?from={start}&to={end}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r).get("flights", [])
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as e:
        sys.exit(f"Network error: {e.reason}")


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    reg, a, b = sys.argv[1:]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    try:
        d0, d1 = dt.date.fromisoformat(a), dt.date.fromisoformat(b)
    except ValueError:
        sys.exit("Dates must be YYYY-MM-DD")
    if d0 > d1:
        sys.exit("FROM must not be after TO")
    flights, seen = [], set()
    cur = d0
    while cur <= d1:
        end = min(cur + dt.timedelta(days=MAX_SPAN - 1), d1)
        for f in fetch(reg, cur.isoformat(), end.isoformat(), key):
            k = (f.get("first_seen"), f.get("icao"))
            if k in seen:
                continue
            seen.add(k)
            flights.append(f)
        cur = end + dt.timedelta(days=1)
    flights.sort(key=lambda f: (f.get("first_seen") or 0))
    w = csv.writer(sys.stdout, lineterminator="\n")
    for f in flights:
        org = (f.get("from") or {}).get("airport") or ""
        dst = (f.get("to") or {}).get("airport") or ""
        w.writerow([f.get("day", ""), org, dst])


if __name__ == "__main__":
    main()
