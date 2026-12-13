#!/usr/bin/env python3
"""Print an aircraft's flights from FlyItalyADSB's flight history.

Usage: python3 flightlog.py REGISTRATION FROM TO
  FROM, TO: UTC days, YYYY-MM-DD (inclusive)

Output: one CSV line per flight, oldest first, no header: day,from,to
(ICAO airport codes; empty when the end of the flight was not observed).
The API key is read from the FLYITALYADSB_API_KEY environment variable.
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


def die(msg):
    print(f"flightlog: {msg}", file=sys.stderr)
    sys.exit(1)


def parse_day(s):
    try:
        return dt.datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        die(f"invalid date {s!r}, expected YYYY-MM-DD")


def fetch(key, reg, day_from, day_to):
    url = "%s/flights/reg/%s?%s" % (
        BASE,
        urllib.parse.quote(reg, safe=""),
        urllib.parse.urlencode({"from": day_from.isoformat(), "to": day_to.isoformat()}),
    )
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json", "User-Agent": "flightlog.py"}
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code in (429, 503) and attempt < 4:
                try:
                    wait = int(e.headers.get("Retry-After", ""))
                except ValueError:
                    wait = 2 ** (attempt + 1)
                time.sleep(min(max(wait, 1), 120))
                continue
            try:
                detail = json.loads(body).get("error") or body
            except (ValueError, AttributeError):
                detail = body
            die(f"HTTP {e.code}: {detail}")
        except urllib.error.URLError as e:
            if attempt < 4:
                time.sleep(2 ** (attempt + 1))
                continue
            die(f"request failed: {e.reason}")
    die("request failed after retries")


def airport(end):
    if isinstance(end, dict):
        return end.get("airport") or ""
    return ""


def main(argv):
    if len(argv) != 4:
        print(__doc__.strip(), file=sys.stderr)
        sys.exit(2)
    reg = argv[1].strip()
    day_from, day_to = parse_day(argv[2]), parse_day(argv[3])
    if day_from > day_to:
        die("FROM is after TO")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        die("FLYITALYADSB_API_KEY is not set")

    flights = []
    seen = set()
    start = day_from
    while start <= day_to:
        end = min(start + dt.timedelta(days=MAX_DAYS_PER_REQUEST - 1), day_to)
        data = fetch(key, reg, start, end)
        for f in data.get("flights") or []:
            ident = (f.get("icao"), f.get("first_seen"), f.get("last_seen"))
            if ident in seen:
                continue
            seen.add(ident)
            flights.append(f)
        start = end + dt.timedelta(days=1)

    # The API returns newest first; sort oldest first.
    flights.sort(key=lambda f: (f.get("day") or "", f.get("first_seen") or 0))

    out = csv.writer(sys.stdout, lineterminator="\n")
    for f in flights:
        out.writerow([f.get("day") or "", airport(f.get("from")), airport(f.get("to"))])


if __name__ == "__main__":
    main(sys.argv)
