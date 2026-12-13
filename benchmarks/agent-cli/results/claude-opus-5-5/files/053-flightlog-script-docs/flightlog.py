#!/usr/bin/env python3
"""Print an aircraft's observed flights from FlyItalyADSB's flight history.

Usage: python3 flightlog.py REGISTRATION FROM TO   (UTC days, YYYY-MM-DD)

Output: one CSV line per flight, oldest first: day,from,to (ICAO codes,
empty when unknown). The API key is read from FLYITALYADSB_API_KEY.
"""
import csv
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2"
MAX_DAYS_PER_REQUEST = 31


def die(msg):
    print(f"flightlog: {msg}", file=sys.stderr)
    sys.exit(1)


def fetch(key, reg, start, end):
    url = (f"{BASE}/flights/reg/{urllib.parse.quote(reg, safe='')}?"
           + urllib.parse.urlencode({"from": start.isoformat(), "to": end.isoformat()}))
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key, "Accept": "application/json", "User-Agent": "flightlog/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(body).get("error", body)
        except (ValueError, AttributeError):
            pass
        die(f"HTTP {e.code}: {body}")
    except urllib.error.URLError as e:
        die(f"request failed: {e.reason}")


def airport(end):
    return (end or {}).get("airport") or ""


def main():
    if len(sys.argv) != 4:
        die("usage: python3 flightlog.py REGISTRATION FROM TO  (YYYY-MM-DD, UTC)")
    reg = sys.argv[1]
    try:
        start = dt.date.fromisoformat(sys.argv[2])
        end = dt.date.fromisoformat(sys.argv[3])
    except ValueError:
        die("dates must be YYYY-MM-DD")
    if start > end:
        die("FROM must not be after TO")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set")

    flights = []
    chunk_start = start
    while chunk_start <= end:  # the API allows at most 31 days per request
        chunk_end = min(end, chunk_start + dt.timedelta(days=MAX_DAYS_PER_REQUEST - 1))
        flights.extend(fetch(key, reg, chunk_start, chunk_end).get("flights") or [])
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
