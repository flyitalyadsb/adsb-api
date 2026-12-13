#!/usr/bin/env python3
"""Print the highest barometric altitude (ft) an aircraft reported on a UTC day.

Usage: python3 maxalt.py HEX YYYY-MM-DD
Reads the API key from FLYITALYADSB_API_KEY. Data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request

API = "https://api.flyitalyadsb.com/v2/history/{icao}/{date}"

# readsb trace_full point layout: [secs_after_timestamp, lat, lon, alt, gs, track, flags, ...]
FLAG_ALT_GEOMETRIC = 8  # point's altitude is geometric, not barometric


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def main():
    if len(sys.argv) != 3:
        die("usage: python3 maxalt.py HEX YYYY-MM-DD")
    icao = sys.argv[1].strip().lower()
    date = sys.argv[2].strip()
    if not re.fullmatch(r"[0-9a-f]{6}", icao):
        die(f"invalid ICAO hex address: {sys.argv[1]!r}")
    try:
        day = datetime.datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        die(f"invalid date (expected YYYY-MM-DD): {date!r}")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("FLYITALYADSB_API_KEY is not set")

    req = urllib.request.Request(
        API.format(icao=icao, date=date),
        headers={"X-Api-Key": key, "Accept": "application/json", "User-Agent": "maxalt.py"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:500]
        if e.code == 404:
            die(f"no track for {icao} on {date}: {body}")
        die(f"HTTP {e.code}: {body}")
    except urllib.error.URLError as e:
        die(f"request failed: {e.reason}")

    base = float(data.get("timestamp", day.timestamp()))
    day_start = day.timestamp()
    day_end = day_start + 86400

    best = None
    for pt in data.get("trace") or []:
        if len(pt) < 7:
            continue
        t = base + pt[0]
        if not (day_start <= t < day_end):
            continue
        alt, flags = pt[3], pt[6] or 0
        # Skip "ground", null, and points whose altitude is geometric.
        if not isinstance(alt, (int, float)) or isinstance(alt, bool) or flags & FLAG_ALT_GEOMETRIC:
            continue
        if best is None or alt > best:
            best = alt

    if best is None:
        die(f"no barometric altitude reported by {icao} on {date}")
    print(int(best))


if __name__ == "__main__":
    main()
