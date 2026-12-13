#!/usr/bin/env python3
"""Usage: maxalt.py HEX DATE  -> highest barometric altitude (ft) reported that UTC day."""
import json
import os
import sys
import urllib.error
import urllib.request


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: maxalt.py HEX YYYY-MM-DD")
    hexid, date = sys.argv[1].strip().lower(), sys.argv[2]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    req = urllib.request.Request(
        f"https://api.flyitalyadsb.com/v2/history/{hexid}/{date}",
        headers={"X-Api-Key": key, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")

    # trace point: [secs_after_timestamp, lat, lon, alt_baro|"ground"|None, ...]
    best = None
    for p in data.get("trace", []):
        if isinstance(p, (list, tuple)) and len(p) > 3:
            alt = p[3]
        elif isinstance(p, dict):
            alt = p.get("alt_baro", p.get("altitude"))
        else:
            continue
        if isinstance(alt, bool) or not isinstance(alt, (int, float)):
            continue
        if best is None or alt > best:
            best = alt
    if best is None:
        sys.exit("no barometric altitude reported")
    print(int(round(best)))


if __name__ == "__main__":
    main()
