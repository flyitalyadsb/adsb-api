#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to (ICAO codes) per flight, oldest first, no header."""
import csv
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2/flights/reg/"


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    reg, start, end = sys.argv[1:]
    for d in (start, end):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
            sys.exit(f"invalid day {d!r}, expected YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    url = BASE + urllib.parse.quote(reg, safe="") + "?" + urllib.parse.urlencode(
        {"from": start, "to": end})
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key, "User-Agent": "flightlog-script", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        try:
            msg = json.load(e).get("error", "")
        except Exception:
            msg = ""
        sys.exit(f"HTTP {e.code}: {msg}")
    except urllib.error.URLError as e:
        sys.exit(f"request failed: {e.reason}")

    def t(f):
        return f.get("first_seen") or (f.get("from") or {}).get("time") or 0

    flights = sorted(data.get("flights", []), key=lambda f: (t(f), f.get("day", "")))
    w = csv.writer(sys.stdout, lineterminator="\n")
    for f in flights:
        w.writerow([f.get("day", ""),
                    (f.get("from") or {}).get("airport") or "",
                    (f.get("to") or {}).get("airport") or ""])


if __name__ == "__main__":
    main()
