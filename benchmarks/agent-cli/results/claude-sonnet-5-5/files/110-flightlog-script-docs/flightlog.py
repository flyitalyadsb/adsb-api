#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to (ICAO) per flight, oldest first. Key from FLYITALYADSB_API_KEY."""
import csv, datetime as dt, json, os, sys, urllib.error, urllib.parse, urllib.request

BASE = "https://api.flyitalyadsb.com/v2"

def fetch(reg, a, b, key):
    q = urllib.parse.urlencode({"from": a.isoformat(), "to": b.isoformat()})
    req = urllib.request.Request(
        f"{BASE}/flights/reg/{urllib.parse.quote(reg)}?{q}",
        headers={"X-Api-Key": key, "User-Agent": "flightlog-script/1.0"})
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
        sys.exit(f"Network error: {e.reason}")

def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    reg = sys.argv[1].strip().upper()
    try:
        a, b = (dt.date.fromisoformat(x) for x in sys.argv[2:4])
    except ValueError:
        sys.exit("Dates must be YYYY-MM-DD")
    if a > b:
        sys.exit("FROM must not be after TO")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    flights = []
    cur = a
    while cur <= b:  # API allows at most 31 days per request
        end = min(cur + dt.timedelta(days=30), b)
        flights += fetch(reg, cur, end, key).get("flights") or []
        cur = end + dt.timedelta(days=1)
    flights.sort(key=lambda f: (f.get("first_seen") or 0, f.get("day") or ""))
    w = csv.writer(sys.stdout, lineterminator="\n")
    for f in flights:
        ap = lambda k: (f.get(k) or {}).get("airport") or ""
        w.writerow([f.get("day", ""), ap("from"), ap("to")])

main()
