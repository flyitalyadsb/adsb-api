#!/usr/bin/env python3
"""Print the highest barometric altitude (feet) an aircraft reported on a UTC day.

Usage: python3 maxalt.py HEX YYYY-MM-DD
Uses the FlyItalyADSB track endpoint /v2/history/{icao}/{date} (readsb trace_full).
API key is read from the FLYITALYADSB_API_KEY environment variable.
"""
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.flyitalyadsb.com/v2/history/{icao}/{date}"

# readsb trace point layout: [secs, lat, lon, alt_baro, gs, track, flags, ...]
ALT_IDX = 3
FLAGS_IDX = 6
FLAG_ALT_GEOMETRIC = 8  # altitude in this point is geometric, not barometric


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: python3 maxalt.py HEX YYYY-MM-DD")
    icao = sys.argv[1].strip().lower()
    date = sys.argv[2].strip()
    if not re.fullmatch(r"[0-9a-f]{6}", icao):
        sys.exit("error: HEX must be a 6-character ICAO hex address")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        sys.exit("error: DATE must be YYYY-MM-DD")

    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("error: FLYITALYADSB_API_KEY is not set")

    req = urllib.request.Request(
        API.format(icao=icao, date=date),
        headers={"X-Api-Key": key, "User-Agent": "maxalt.py", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            msg = json.loads(body).get("error", body)
        except ValueError:
            msg = body[:200]
        sys.exit(f"error: HTTP {e.code}: {msg}")
    except urllib.error.URLError as e:
        sys.exit(f"error: request failed: {e.reason}")

    best = None
    for p in data.get("trace") or []:
        if len(p) <= FLAGS_IDX:
            continue
        alt = p[ALT_IDX]
        flags = p[FLAGS_IDX] or 0
        # skip "ground", null, and points whose altitude is geometric
        if isinstance(alt, bool) or not isinstance(alt, (int, float)):
            continue
        if flags & FLAG_ALT_GEOMETRIC:
            continue
        if best is None or alt > best:
            best = alt

    if best is None:
        sys.exit(f"error: no barometric altitude reported by {icao} on {date}")
    print(int(best))


if __name__ == "__main__":
    main()
