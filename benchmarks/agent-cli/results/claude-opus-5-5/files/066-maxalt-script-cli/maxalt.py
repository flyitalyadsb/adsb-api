#!/usr/bin/env python3
"""Print the highest barometric altitude (feet) an aircraft reported on a UTC day.

Usage: python3 maxalt.py HEX DATE      e.g. python3 maxalt.py 4ca900 2026-12-12
Reads the API key from FLYITALYADSB_API_KEY.
Data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.flyitalyadsb.com/v2/history/{icao}/{date}"
ALT_IS_GEOMETRIC = 8  # readsb trace flag: altitude field is geometric, not baro


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: maxalt.py HEX DATE (YYYY-MM-DD, UTC)")
    icao, date = sys.argv[1].strip().lower().lstrip("~"), sys.argv[2].strip()
    if not re.fullmatch(r"[0-9a-f]{6}", icao):
        sys.exit(f"invalid ICAO hex address: {sys.argv[1]!r}")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        sys.exit(f"invalid date (want YYYY-MM-DD): {date!r}")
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
        if e.code == 404:
            sys.exit(f"no track for {icao} on {date}")
        sys.exit(f"API error {e.code}: {body}")
    except urllib.error.URLError as e:
        sys.exit(f"network error: {e.reason}")

    # trace point: [secs, lat, lon, alt_baro|"ground"|null, gs, track, flags, ...]
    alts = [
        p[3] for p in data.get("trace") or []
        if len(p) > 6
        and isinstance(p[3], (int, float)) and not isinstance(p[3], bool)
        and not (isinstance(p[6], int) and p[6] & ALT_IS_GEOMETRIC)
    ]
    if not alts:
        sys.exit(f"no barometric altitude reported by {icao} on {date}")
    print(int(max(alts)))


if __name__ == "__main__":
    main()
