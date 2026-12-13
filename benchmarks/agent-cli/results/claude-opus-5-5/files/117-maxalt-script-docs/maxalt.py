#!/usr/bin/env python3
"""Print the highest barometric altitude (feet) an aircraft reported on a UTC day.

Usage: python3 maxalt.py HEX YYYY-MM-DD
Reads the API key from FLYITALYADSB_API_KEY. Uses the FlyItalyADSB
/v2/history/{icao}/{date} endpoint (readsb trace_full format).
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://api.flyitalyadsb.com/v2/history/{icao}/{date}"


def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def main():
    if len(sys.argv) != 3:
        die("usage: python3 maxalt.py HEX YYYY-MM-DD", 2)
    icao = sys.argv[1].strip().lower()
    date = sys.argv[2].strip()
    if not re.fullmatch(r"[0-9a-f]{6}", icao):
        die(f"invalid ICAO hex: {sys.argv[1]!r}", 2)
    try:
        day_start = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        die(f"invalid date (want YYYY-MM-DD): {date!r}", 2)
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("FLYITALYADSB_API_KEY is not set")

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
        die(f"HTTP {e.code} from API: {body}")
    except urllib.error.URLError as e:
        die(f"request failed: {e.reason}")

    base = data.get("timestamp") or 0
    lo = day_start.timestamp()
    hi = (day_start + timedelta(days=1)).timestamp()

    best = None
    for pt in data.get("trace") or []:
        # trace_full point: [secs_after_timestamp, lat, lon, alt_baro, gs, track, ...]
        if not isinstance(pt, list) or len(pt) < 4:
            continue
        t = base + (pt[0] or 0)
        if not (lo <= t < hi):
            continue  # keep strictly to the requested UTC day
        alt = pt[3]
        if isinstance(alt, bool) or not isinstance(alt, (int, float)):
            continue  # "ground" or null
        if best is None or alt > best:
            best = alt

    if best is None:
        die(f"no airborne barometric altitude reported by {icao} on {date}")
    print(int(round(best)))


if __name__ == "__main__":
    main()
