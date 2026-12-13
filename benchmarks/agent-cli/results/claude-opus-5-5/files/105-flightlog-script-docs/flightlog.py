#!/usr/bin/env python3
"""Print an aircraft's observed flights from FlyItalyADSB's flight history.

Usage: python3 flightlog.py REGISTRATION FROM TO   (UTC days, YYYY-MM-DD)

Output: one CSV line per flight, oldest first, no header: day,from,to
(ICAO airport codes; empty when the end wasn't observed).
Reads the API key from FLYITALYADSB_API_KEY.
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
USER_AGENT = "flightlog.py/1.0"


def die(msg):
    print(f"flightlog: {msg}", file=sys.stderr)
    sys.exit(1)


def parse_day(s):
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        die(f"invalid day {s!r}, expected YYYY-MM-DD")


def get_json(url, key, retries=5):
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key, "User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code in (429, 503) and attempt < retries - 1:
                retry_after = e.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after else 2 ** attempt
                except ValueError:
                    wait = 2 ** attempt
                time.sleep(min(wait, 60))
                continue
            try:
                err = json.loads(body)
                msg = err.get("error", body)
                extra = {k: err[k] for k in ("code", "max_days", "requested_days")
                         if k in err}
                if extra:
                    msg += f" {extra}"
            except ValueError:
                msg = body[:300]
            die(f"HTTP {e.code}: {msg}")
        except urllib.error.URLError as e:
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            die(f"network error: {e.reason}")
    die("too many retries")


def airport(end):
    if not end:
        return ""
    return end.get("airport") or ""


def main():
    if len(sys.argv) != 4:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        sys.exit(2)
    reg, start, end = sys.argv[1], parse_day(sys.argv[2]), parse_day(sys.argv[3])
    if end < start:
        die("TO must not be before FROM")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set")

    flights = []
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(end, chunk_start + dt.timedelta(days=MAX_DAYS_PER_REQUEST - 1))
        query = urllib.parse.urlencode(
            {"from": chunk_start.isoformat(), "to": chunk_end.isoformat()})
        url = f"{BASE}/flights/reg/{urllib.parse.quote(reg, safe='')}?{query}"
        data = get_json(url, key)
        flights.extend(data.get("flights") or [])
        chunk_start = chunk_end + dt.timedelta(days=1)

    def sort_key(f):
        t = f.get("first_seen") or (f.get("from") or {}).get("time") or 0
        return (f.get("day") or "", t)

    out = csv.writer(sys.stdout, lineterminator="\n")
    for f in sorted(flights, key=sort_key):
        out.writerow([f.get("day") or "", airport(f.get("from")), airport(f.get("to"))])


if __name__ == "__main__":
    main()
