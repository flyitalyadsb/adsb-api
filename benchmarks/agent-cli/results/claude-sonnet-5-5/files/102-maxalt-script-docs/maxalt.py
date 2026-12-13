#!/usr/bin/env python3
"""Print the highest barometric altitude (ft) an aircraft reported on a UTC day."""
import json
import os
import re
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: maxalt.py HEX YYYY-MM-DD")
    hexid = sys.argv[1].strip().lower()
    date = sys.argv[2].strip()
    if not re.fullmatch(r"[0-9a-f]{6}", hexid):
        sys.exit("invalid ICAO hex")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        sys.exit("invalid date, expected YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    req = urllib.request.Request(
        f"{BASE}/history/{hexid}/{date}",
        headers={"X-Api-Key": key, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")

    best = None
    for p in data.get("trace", []):
        # point: [secs_after_timestamp, lat, lon, alt_baro | "ground" | null, ...]
        if len(p) > 3 and isinstance(p[3], (int, float)) and not isinstance(p[3], bool):
            if best is None or p[3] > best:
                best = p[3]
    if best is None:
        sys.exit("no barometric altitude reported")
    print(int(best))


if __name__ == "__main__":
    main()
