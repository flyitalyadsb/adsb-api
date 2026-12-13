#!/usr/bin/env python3
"""Print an aircraft's flights from FlyItalyADSB's flight history.

Usage: python3 flightlog.py REGISTRATION FROM TO   (UTC days, YYYY-MM-DD)

Output: one CSV line per flight, oldest first, no header: day,from,to
(ICAO airport codes; empty when unknown). Needs FLYITALYADSB_API_KEY.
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
MAX_DAYS_PER_REQUEST = 31  # API limit for /flights/reg


def fail(msg):
    print(f"flightlog: {msg}", file=sys.stderr)
    sys.exit(1)


def parse_day(s):
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        fail(f"invalid date {s!r}, expected YYYY-MM-DD")


def fetch(reg, start, end, key):
    url = "{}/flights/reg/{}?{}".format(
        BASE,
        urllib.parse.quote(reg, safe=""),
        urllib.parse.urlencode({"from": start.isoformat(), "to": end.isoformat()}),
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json",
                      "User-Agent": "flightlog.py"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            body = json.loads(body).get("error", body)
        except ValueError:
            pass
        fail(f"HTTP {e.code} for {start}..{end}: {body}")
    except urllib.error.URLError as e:
        fail(f"request failed: {e.reason}")


def airport(end):
    return (end or {}).get("airport") or ""


def main():
    if len(sys.argv) != 4:
        fail("usage: python3 flightlog.py REGISTRATION FROM TO")
    reg = sys.argv[1]
    start, end = parse_day(sys.argv[2]), parse_day(sys.argv[3])
    if start > end:
        fail("FROM must not be after TO")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        fail("environment variable FLYITALYADSB_API_KEY is not set")

    flights = []
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(end, chunk_start + dt.timedelta(days=MAX_DAYS_PER_REQUEST - 1))
        flights.extend(fetch(reg, chunk_start, chunk_end, key).get("flights") or [])
        chunk_start = chunk_end + dt.timedelta(days=1)

    # The JSON lists flights newest first; sort oldest first.
    flights.sort(key=lambda f: (f.get("day") or "", f.get("first_seen") or 0))

    out = csv.writer(sys.stdout, lineterminator="\n")
    for f in flights:
        out.writerow([f.get("day") or "", airport(f.get("from")), airport(f.get("to"))])


if __name__ == "__main__":
    main()
