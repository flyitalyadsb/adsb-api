#!/usr/bin/env python3
"""Print the highest barometric altitude (ft) an aircraft reported on a UTC day."""
import json
import os
import re
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2/history"


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: maxalt.py HEX YYYY-MM-DD")
    icao, date = sys.argv[1].strip().lower(), sys.argv[2].strip()
    if not re.fullmatch(r"[0-9a-f]{6}", icao):
        sys.exit("HEX must be a 6-digit ICAO address")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        sys.exit("DATE must be YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    req = urllib.request.Request(f"{BASE}/{icao}/{date}", headers={"X-Api-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")

    # trace point: [secs, lat, lon, alt_baro (ft or "ground"), gs, track, ...]
    alts = [p[3] for p in data.get("trace", [])
            if len(p) > 3 and isinstance(p[3], (int, float)) and not isinstance(p[3], bool)]
    if not alts:
        sys.exit("no altitude data for that aircraft/day")
    print(int(max(alts)))


if __name__ == "__main__":
    main()
