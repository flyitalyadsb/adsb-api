#!/usr/bin/env python3
"""Print an aircraft's flights from the FlyItalyADSB flight history as CSV.

Usage: python3 flightlog.py REGISTRATION FROM TO   (UTC days, YYYY-MM-DD)

Output: one line per flight, oldest first, no header: day,from,to
(ICAO airport codes; empty when the end wasn't observed).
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
USER_AGENT = "flightlog/1.0"


def die(msg, code=1):
    print(f"flightlog: {msg}", file=sys.stderr)
    sys.exit(code)


def parse_day(s, name):
    try:
        return dt.datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        die(f"{name} must be a day as YYYY-MM-DD, got {s!r}", 2)


def get_json(url, key, retries=4):
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json", "User-Agent": USER_AGENT}
    )
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(body)
            except ValueError:
                err = {"error": body[:200]}
            if attempt < retries and (e.code == 503 or (e.code == 429 and "resets" not in err)):
                try:
                    wait = float(e.headers.get("Retry-After", ""))
                except ValueError:
                    wait = 2 ** attempt
                time.sleep(min(max(wait, 1), 60))
                continue
            die(f"HTTP {e.code}: {err.get('error', body[:200])}")
        except urllib.error.URLError as e:
            if attempt < retries:
                time.sleep(2 ** attempt)
                continue
            die(f"network error: {e.reason}")


def airport(end):
    if not isinstance(end, dict):
        return ""
    return end.get("airport") or ""


def main(argv):
    if len(argv) != 4:
        die("usage: python3 flightlog.py REGISTRATION FROM TO  (days as YYYY-MM-DD, UTC)", 2)
    reg, start_s, end_s = argv[1].strip(), argv[2], argv[3]
    start, end = parse_day(start_s, "FROM"), parse_day(end_s, "TO")
    if not reg:
        die("REGISTRATION must not be empty", 2)
    if start > end:
        die("FROM must not be after TO", 2)
    key = os.environ.get("FLYITALYADSB_API_KEY", "").strip()
    if not key:
        die("set the FLYITALYADSB_API_KEY environment variable", 2)

    flights, seen = [], set()
    chunk_start = start
    while chunk_start <= end:
        chunk_end = min(end, chunk_start + dt.timedelta(days=MAX_DAYS_PER_REQUEST - 1))
        qs = urllib.parse.urlencode({"from": chunk_start.isoformat(), "to": chunk_end.isoformat()})
        url = f"{BASE}/flights/reg/{urllib.parse.quote(reg, safe='')}?{qs}"
        data = get_json(url, key)
        missing = (data.get("coverage") or {}).get("missing") or []
        if missing:
            print(f"flightlog: days not in the flight history: {', '.join(map(str, missing))}",
                  file=sys.stderr)
        for f in data.get("flights") or []:
            ident = (f.get("icao"), f.get("first_seen"), f.get("day"))
            if ident in seen:
                continue
            seen.add(ident)
            flights.append(f)
        chunk_start = chunk_end + dt.timedelta(days=1)

    flights.sort(key=lambda f: (f.get("day") or "", f.get("first_seen") or 0))
    w = csv.writer(sys.stdout, lineterminator="\n")
    for f in flights:
        w.writerow([f.get("day") or "", airport(f.get("from")), airport(f.get("to"))])


if __name__ == "__main__":
    main(sys.argv)
