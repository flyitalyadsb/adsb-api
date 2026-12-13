#!/usr/bin/env python3
"""Print the highest barometric altitude (ft) an aircraft reported on a UTC day.

Usage: python3 maxalt.py HEX YYYY-MM-DD
Uses the FlyItalyADSB API: GET /v2/history/{icao}/{date} (readsb trace_full).
"""
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.flyitalyadsb.com/v2/history/{icao}/{date}"


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: python3 maxalt.py HEX YYYY-MM-DD")
    icao, date = sys.argv[1].strip().lower(), sys.argv[2].strip()
    if not re.fullmatch(r"~?[0-9a-f]{6}", icao):
        sys.exit(f"invalid ICAO hex: {sys.argv[1]}")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        sys.exit(f"invalid date (expected YYYY-MM-DD): {date}")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")

    req = urllib.request.Request(
        API.format(icao=icao, date=date),
        headers={"X-Api-Key": key, "Accept": "application/json",
                 "User-Agent": "maxalt.py"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        sys.exit(f"HTTP {e.code}: {body}")

    # trace point: [secs, lat, lon, baro_alt (ft or "ground" or null), gs, track, ...]
    alts = [p[3] for p in data.get("trace") or []
            if len(p) > 3 and isinstance(p[3], (int, float))
            and not isinstance(p[3], bool)]
    if not alts:
        sys.exit(f"no barometric altitude reported for {icao} on {date}")
    print(int(max(alts)))


if __name__ == "__main__":
    main()
