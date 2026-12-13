#!/usr/bin/env python3
"""Print the highest barometric altitude (ft) an aircraft reported on a UTC day.

Usage: python3 maxalt.py HEX YYYY-MM-DD
Reads the API key from FLYITALYADSB_API_KEY.
Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.flyitalyadsb.com/v2/history/{icao}/{date}"


def die(msg, code=1):
    print(f"maxalt: {msg}", file=sys.stderr)
    sys.exit(code)


def main(argv):
    if len(argv) != 3:
        die("usage: python3 maxalt.py HEX YYYY-MM-DD", 2)
    icao, date = argv[1].strip().lower(), argv[2].strip()
    if not re.fullmatch(r"[0-9a-f]{6}", icao):
        die(f"invalid ICAO hex address: {argv[1]!r}", 2)
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        die(f"invalid date (expected YYYY-MM-DD): {date!r}", 2)
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set", 2)

    req = urllib.request.Request(
        API.format(icao=icao, date=date),
        headers={"X-Api-Key": key, "Accept": "application/json",
                 "User-Agent": "maxalt.py"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        if e.code == 404:
            die(f"no track for {icao} on {date}: {body}")
        die(f"HTTP {e.code}: {body}")
    except urllib.error.URLError as e:
        die(f"request failed: {e.reason}")

    # trace_full: each point is [secs, lat, lon, alt, gs, track, flags, ...];
    # alt is barometric altitude in feet, "ground", or null.
    best = None
    for pt in data.get("trace") or []:
        if not isinstance(pt, list) or len(pt) < 4:
            continue
        alt = pt[3]
        if isinstance(alt, (int, float)) and not isinstance(alt, bool):
            best = alt if best is None else max(best, alt)

    if best is None:
        die(f"no barometric altitude reported by {icao} on {date}")
    print(int(best))


if __name__ == "__main__":
    main(sys.argv)
