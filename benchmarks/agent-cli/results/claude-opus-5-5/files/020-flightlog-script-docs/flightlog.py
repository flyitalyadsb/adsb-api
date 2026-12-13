#!/usr/bin/env python3
"""Print an aircraft's flights from FlyItalyADSB's flight history as CSV.

Usage: python3 flightlog.py REGISTRATION FROM TO   (UTC days, YYYY-MM-DD)
Output: one line per flight, oldest first, no header: day,from,to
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
MAX_DAYS_PER_REQUEST = 31
MAX_ATTEMPTS = 8


def fetch(url, key):
    delay = 2.0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        req = urllib.request.Request(
            url, headers={"X-Api-Key": key, "Accept": "application/json",
                          "User-Agent": "flightlog.py"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(body)
            except ValueError:
                err = {"error": body.strip()[:300]}
            if e.code in (429, 500, 502, 503, 504) and attempt < MAX_ATTEMPTS:
                wait = err.get("retry_after_s") or e.headers.get("Retry-After")
                try:
                    wait = float(wait)
                except (TypeError, ValueError):
                    wait = delay
                time.sleep(max(wait, delay))
                delay = min(delay * 2, 60)
                continue
            sys.exit(f"error: HTTP {e.code}: {err.get('error', body)}")
        except urllib.error.URLError as e:
            if attempt < MAX_ATTEMPTS:
                time.sleep(delay)
                delay = min(delay * 2, 60)
                continue
            sys.exit(f"error: {e.reason}")
    sys.exit("error: giving up after repeated retries")


def airport(end):
    return (end or {}).get("airport") or ""


def main():
    if len(sys.argv) != 4:
        sys.exit("usage: flightlog.py REGISTRATION FROM TO  (YYYY-MM-DD, UTC)")
    reg, start_s, end_s = sys.argv[1:]
    try:
        start = dt.date.fromisoformat(start_s)
        end = dt.date.fromisoformat(end_s)
    except ValueError:
        sys.exit("error: FROM and TO must be dates as YYYY-MM-DD")
    if end < start:
        sys.exit("error: TO is before FROM")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("error: set FLYITALYADSB_API_KEY")

    flights = []
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(end, chunk_start + dt.timedelta(days=MAX_DAYS_PER_REQUEST - 1))
        url = "%s/flights/reg/%s?%s" % (
            BASE, urllib.parse.quote(reg, safe=""),
            urllib.parse.urlencode({"from": chunk_start.isoformat(),
                                    "to": chunk_end.isoformat()}))
        data = fetch(url, key)
        flights.extend(data.get("flights") or [])
        chunk_start = chunk_end + dt.timedelta(days=1)

    def sort_key(f):
        t = f.get("first_seen") or (f.get("from") or {}).get("time") \
            or (f.get("to") or {}).get("time") or 0
        return (f.get("day") or "", t)

    out = csv.writer(sys.stdout, lineterminator="\n")
    for f in sorted(flights, key=sort_key):
        out.writerow([f.get("day") or "", airport(f.get("from")), airport(f.get("to"))])


if __name__ == "__main__":
    main()
