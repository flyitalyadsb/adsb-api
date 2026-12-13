#!/usr/bin/env python3
"""Print an aircraft's observed flights from FlyItalyADSB's flight history.

Usage: python3 flightlog.py REGISTRATION FROM TO   (UTC days, YYYY-MM-DD)

Output: CSV, no header, oldest first: day,from,to (ICAO codes; empty when unknown).
API key is read from the FLYITALYADSB_API_KEY environment variable.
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
        return dt.datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        die(f"invalid date {s!r}, expected YYYY-MM-DD")


def fetch(reg, start, end, key):
    url = "%s/flights/reg/%s?%s" % (
        BASE,
        urllib.parse.quote(reg, safe=""),
        urllib.parse.urlencode({"from": start.isoformat(), "to": end.isoformat()}),
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "User-Agent": "flightlog.py/1.0", "Accept": "application/json"}
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code == 429 and attempt < 4 and e.headers.get("Retry-After"):
                try:
                    time.sleep(min(int(e.headers["Retry-After"]), 120))
                    continue
                except ValueError:
                    pass
            try:
                err = json.loads(body).get("error", body)
            except ValueError:
                err = body[:300]
            die(f"HTTP {e.code}: {err}")
        except urllib.error.URLError as e:
            die(f"request failed: {e.reason}")
        except ValueError:
            die("response was not valid JSON")
    die("too many retries")


def airport(end):
    return (end or {}).get("airport") or ""


def main():
    if len(sys.argv) != 4:
        die("usage: python3 flightlog.py REGISTRATION FROM TO  (YYYY-MM-DD, UTC)")
    reg = sys.argv[1]
    start, end = parse_day(sys.argv[2]), parse_day(sys.argv[3])
    if start > end:
        die("FROM must not be after TO")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("environment variable FLYITALYADSB_API_KEY is not set")

    flights = []
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(end, chunk_start + dt.timedelta(days=MAX_DAYS_PER_REQUEST - 1))
        data = fetch(reg, chunk_start, chunk_end, key)
        flights.extend(data.get("flights") or [])
        chunk_start = chunk_end + dt.timedelta(days=1)

    # API returns newest first; sort oldest first (by day, then start time).
    def sort_key(f):
        t = f.get("first_seen") or (f.get("from") or {}).get("time") or (f.get("to") or {}).get("time") or 0
        return (f.get("day") or "", t)

    out = csv.writer(sys.stdout, lineterminator="\n")
    for f in sorted(flights, key=sort_key):
        out.writerow([f.get("day") or "", airport(f.get("from")), airport(f.get("to"))])


if __name__ == "__main__":
    main()
