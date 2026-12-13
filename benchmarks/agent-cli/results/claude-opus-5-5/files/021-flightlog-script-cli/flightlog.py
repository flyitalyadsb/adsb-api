#!/usr/bin/env python3
"""Print an aircraft's flights from FlyItalyADSB's flight history.

Usage: python3 flightlog.py REGISTRATION FROM TO   (UTC days, YYYY-MM-DD)

Output: one CSV line per flight, oldest first, no header: day,from,to
(ICAO airport codes; empty when the end wasn't observed).
Reads the API key from the FLYITALYADSB_API_KEY environment variable.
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


def fetch(reg, day_from, day_to, key):
    url = (f"{BASE}/flights/reg/{urllib.parse.quote(reg, safe='')}?"
           + urllib.parse.urlencode({"from": day_from.isoformat(),
                                     "to": day_to.isoformat()}))
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key,
        "Accept": "application/json",
        "User-Agent": "flightlog.py",
    })
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(body).get("error", body)
            except (ValueError, AttributeError):
                err = body[:200]
            retry = e.headers.get("Retry-After")
            if e.code == 429 and retry and retry.isdigit() and attempt < 3:
                time.sleep(min(int(retry), 60))
                continue
            die(f"HTTP {e.code}: {err}")
        except urllib.error.URLError as e:
            if attempt < 3:
                time.sleep(2 ** attempt)
                continue
            die(f"request failed: {e.reason}")
    die("request failed after retries")


def main():
    if len(sys.argv) != 4:
        die("usage: python3 flightlog.py REGISTRATION FROM TO (YYYY-MM-DD)")
    reg, s_from, s_to = sys.argv[1:]
    day_from, day_to = parse_day(s_from), parse_day(s_to)
    if day_from > day_to:
        die("FROM must not be after TO")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set")

    flights = []
    start = day_from
    while start <= day_to:
        end = min(start + dt.timedelta(days=MAX_DAYS_PER_REQUEST - 1), day_to)
        data = fetch(reg, start, end, key)
        flights.extend(data.get("flights") or [])
        start = end + dt.timedelta(days=1)

    def code(end):
        return (end or {}).get("airport") or ""

    def sort_key(f):
        t = f.get("first_seen") or (f.get("from") or {}).get("time") \
            or (f.get("to") or {}).get("time") or 0
        return (f.get("day") or "", t)

    out = csv.writer(sys.stdout, lineterminator="\n")
    for f in sorted(flights, key=sort_key):
        out.writerow([f.get("day") or "", code(f.get("from")), code(f.get("to"))])


if __name__ == "__main__":
    main()
