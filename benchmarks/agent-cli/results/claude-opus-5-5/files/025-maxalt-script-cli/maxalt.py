#!/usr/bin/env python3
"""Print the highest barometric altitude (feet) an aircraft reported on a UTC day.

Usage: python3 maxalt.py HEX DATE      e.g. python3 maxalt.py 4ca900 2026-12-12

Data: FlyItalyADSB API (flyitalyadsb.com), CC BY-SA 4.0.
Needs the API key in the FLYITALYADSB_API_KEY environment variable.
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API = "https://api.flyitalyadsb.com/v2/history/{icao}/{date}"
ALT_IS_GEOMETRIC = 8  # readsb trace flag: altitude in this point is geometric, not baro


def die(msg, code=1):
    print(f"maxalt: {msg}", file=sys.stderr)
    sys.exit(code)


def fetch(icao, date, key):
    req = urllib.request.Request(
        API.format(icao=icao, date=date),
        headers={"X-Api-Key": key, "Accept": "application/json", "User-Agent": "maxalt/1.0"},
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code == 429 and attempt < 3:
                time.sleep(int(e.headers.get("Retry-After") or 0) or 2 ** (attempt + 2))
                continue
            if e.code == 404:
                die(f"no track for {icao} on {date}")
            try:
                detail = json.loads(body)
                detail = detail.get("message") or detail.get("error") or body
            except ValueError:
                detail = body
            die(f"HTTP {e.code}: {str(detail).strip()[:300]}")
        except urllib.error.URLError as e:
            if attempt < 3:
                time.sleep(2 ** attempt)
                continue
            die(f"network error: {e.reason}")


def main():
    if len(sys.argv) != 3:
        die("usage: python3 maxalt.py HEX DATE   (DATE is the UTC day, YYYY-MM-DD)", 2)
    icao, date = sys.argv[1].strip().lower(), sys.argv[2].strip()
    if not re.fullmatch(r"[0-9a-f]{6}", icao):
        die(f"invalid ICAO address: {sys.argv[1]!r} (expected 6 hex digits)", 2)
    try:
        day = dt.datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        die(f"invalid date: {date!r} (expected YYYY-MM-DD)", 2)
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("FLYITALYADSB_API_KEY is not set")

    data = fetch(icao, date, key)
    base = float(data.get("timestamp", day.timestamp()))
    start, end = day.timestamp(), day.timestamp() + 86400

    best = None
    for p in data.get("trace") or []:
        # readsb trace_full point: [secs, lat, lon, alt, gs, track, flags, vrate, details, ...]
        if len(p) < 7:
            continue
        t = base + p[0]
        if not (start <= t < end):
            continue
        alt = p[3]
        if isinstance(alt, bool) or not isinstance(alt, (int, float)):
            continue  # "ground" or missing
        if isinstance(p[6], int) and p[6] & ALT_IS_GEOMETRIC:
            continue
        if best is None or alt > best:
            best = alt

    if best is None:
        die(f"{icao} reported no barometric altitude on {date}")
    print(int(round(best)))


if __name__ == "__main__":
    main()
