#!/usr/bin/env python3
"""Usage: flightlog.py REGISTRATION FROM TO  (UTC days, YYYY-MM-DD)
Prints day,from,to (ICAO codes) per flight, oldest first. Key: FLYITALYADSB_API_KEY."""
import csv, json, os, sys, urllib.error, urllib.parse, urllib.request

def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    reg, start, end = sys.argv[1:]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    url = ("https://api.flyitalyadsb.com/v2/flights/reg/" + urllib.parse.quote(reg, safe="")
           + "?" + urllib.parse.urlencode({"from": start, "to": end}))
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "flightlog.py"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')}")
    except urllib.error.URLError as e:
        sys.exit(f"request failed: {e.reason}")
    flights = sorted(data.get("flights", []), key=lambda f: (f.get("first_seen") or 0))
    w = csv.writer(sys.stdout, lineterminator="\n")
    for f in flights:
        w.writerow([f.get("day", ""),
                    (f.get("from") or {}).get("airport") or "",
                    (f.get("to") or {}).get("airport") or ""])

main()
