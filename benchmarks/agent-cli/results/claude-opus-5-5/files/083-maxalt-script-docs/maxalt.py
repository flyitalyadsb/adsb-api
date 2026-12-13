#!/usr/bin/env python3
"""Print the highest barometric altitude (feet) an aircraft reported on a UTC day.

Usage: python3 maxalt.py HEX DATE   (e.g. 4ca900 2026-12-12)

Data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

API = "https://api.flyitalyadsb.com/v2/history/{icao}/{date}"
GEOMETRIC_ALT_FLAG = 8  # trace flags: altitude is geometric, not barometric


def fail(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def fetch(icao, date, key):
    req = urllib.request.Request(
        API.format(icao=icao, date=date),
        headers={"X-Api-Key": key, "Accept": "application/json", "User-Agent": "maxalt.py/1.0"},
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code in (429, 503) and attempt < 3:
                try:
                    delay = int(e.headers.get("Retry-After", ""))
                except ValueError:
                    delay = 2 ** (attempt + 1)
                time.sleep(min(max(delay, 1), 120))
                continue
            try:
                detail = json.loads(body).get("error", body)
            except (ValueError, AttributeError):
                detail = body
            if e.code == 404:
                fail(f"no track for {icao} on {date} ({detail})")
            fail(f"HTTP {e.code}: {detail}")
        except urllib.error.URLError as e:
            fail(f"request failed: {e.reason}")


def max_baro_alt(data):
    best = None
    for p in data.get("trace") or []:
        alt = p[3] if len(p) > 3 else None
        flags = p[6] if len(p) > 6 and isinstance(p[6], int) else 0
        if flags & GEOMETRIC_ALT_FLAG:
            # Point's altitude is geometric; use alt_baro from the details object if any.
            details = p[8] if len(p) > 8 and isinstance(p[8], dict) else {}
            alt = details.get("alt_baro")
        if isinstance(alt, (int, float)) and not isinstance(alt, bool):
            best = alt if best is None else max(best, alt)
    return best


def main():
    if len(sys.argv) != 3:
        fail("usage: python3 maxalt.py HEX DATE  (DATE as YYYY-MM-DD, UTC)")
    icao, date = sys.argv[1].strip().lower(), sys.argv[2].strip()
    if not re.fullmatch(r"[0-9a-f]{6}", icao):
        fail("HEX must be a 6-character ICAO hex address")
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        fail("DATE must be YYYY-MM-DD")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        fail("FLYITALYADSB_API_KEY is not set")

    best = max_baro_alt(fetch(icao, date, key))
    if best is None:
        fail(f"no barometric altitude reported by {icao} on {date}")
    print(int(round(best)))


if __name__ == "__main__":
    main()
