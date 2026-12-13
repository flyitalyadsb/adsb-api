#!/usr/bin/env python3
"""Print the highest barometric altitude (feet) an aircraft reported on a UTC day.

Usage: python3 maxalt.py HEX DATE   (DATE as YYYY-MM-DD)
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


def die(msg, code=1):
    print(f"maxalt: {msg}", file=sys.stderr)
    sys.exit(code)


def main():
    if len(sys.argv) != 3:
        die("usage: python3 maxalt.py HEX DATE (YYYY-MM-DD)", 2)
    icao, date = sys.argv[1].strip().lower(), sys.argv[2].strip()
    if not re.fullmatch(r"[0-9a-f]{6}", icao):
        die(f"invalid ICAO hex address: {sys.argv[1]!r}", 2)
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
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace").strip()
        if e.code == 404:
            die(f"no track for {icao} on {date} ({body[:300]})")
        die(f"HTTP {e.code}: {body[:500]}")
    except urllib.error.URLError as e:
        die(f"request failed: {e.reason}")

    # trace_full points: [secs, lat, lon, alt, gs, track, flags, vrate, details, ...]
    # alt is barometric unless flags bit 8 ("altitude is geometric") is set.
    best = None
    for pt in data.get("trace") or []:
        if not isinstance(pt, list) or len(pt) < 4:
            continue
        alts = []
        flags = pt[6] if len(pt) > 6 and isinstance(pt[6], int) else 0
        if not flags & 8:
            alts.append(pt[3])
        details = pt[8] if len(pt) > 8 and isinstance(pt[8], dict) else None
        if details:
            alts.append(details.get("alt_baro"))
        for a in alts:
            if isinstance(a, (int, float)) and not isinstance(a, bool):
                best = a if best is None else max(best, a)

    if best is None:
        die(f"no barometric altitude reported by {icao} on {date}")
    print(int(best))


if __name__ == "__main__":
    main()
