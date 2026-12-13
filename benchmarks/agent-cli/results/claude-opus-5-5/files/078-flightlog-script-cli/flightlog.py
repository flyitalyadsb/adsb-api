#!/usr/bin/env python3
"""Print an aircraft's flights from FlyItalyADSB's flight history.

Usage: python3 flightlog.py REGISTRATION FROM TO   (UTC days, YYYY-MM-DD)

Output: one CSV line per flight, oldest first, no header: day,from,to
(ICAO airport codes; empty when the network did not see that end).
API key: environment variable FLYITALYADSB_API_KEY.
"""
import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
MAX_DAYS_PER_REQUEST = 31  # API limit for /flights/reg


def die(msg):
    print(f"flightlog: {msg}", file=sys.stderr)
    sys.exit(1)


def parse_day(s):
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        die(f"invalid date {s!r}, expected YYYY-MM-DD")


def fetch(reg, start, end, key):
    url = f"{BASE}/flights/reg/{urllib.parse.quote(reg, safe='')}?" + urllib.parse.urlencode(
        {"from": start.isoformat(), "to": end.isoformat()}
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json", "User-Agent": "flightlog.py"}
    )
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code == 429 and attempt < 3:
                time.sleep(int(e.headers.get("Retry-After") or 10))
                continue
            try:
                err = json.loads(body)
                detail = err.get("error", body)
                if err.get("code"):
                    detail += f" ({err['code']})"
            except ValueError:
                detail = body.strip()[:200]
            die(f"HTTP {e.code}: {detail}")
        except urllib.error.URLError as e:
            die(f"request failed: {e.reason}")


def airport(end):
    return (end or {}).get("airport") or ""


def main():
    if len(sys.argv) != 4:
        die("usage: python3 flightlog.py REGISTRATION FROM TO  (YYYY-MM-DD, UTC)")
    reg = sys.argv[1].strip()
    start, end = parse_day(sys.argv[2]), parse_day(sys.argv[3])
    if end < start:
        die("TO is before FROM")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set")

    flights = []
    chunk = start
    while chunk <= end:
        chunk_end = min(end, chunk + dt.timedelta(days=MAX_DAYS_PER_REQUEST - 1))
        data = fetch(reg, chunk, chunk_end, key)
        flights.extend(data.get("flights") or [])
        chunk = chunk_end + dt.timedelta(days=1)

    # Deduplicate (in case of overlap) and sort oldest first.
    seen, rows = set(), []
    for f in flights:
        ident = (f.get("icao"), f.get("first_seen"), f.get("day"))
        if ident in seen:
            continue
        seen.add(ident)
        rows.append(f)
    rows.sort(key=lambda f: (f.get("day") or "", f.get("first_seen") or 0))

    w = csv.writer(sys.stdout, lineterminator="\n")
    for f in rows:
        w.writerow([f.get("day") or "", airport(f.get("from")), airport(f.get("to"))])


if __name__ == "__main__":
    main()
