#!/usr/bin/env python3
"""Usage: departures.py AIRPORT YYYY-MM-DD -> JSON with departure count and top 3 destinations."""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter

API = "https://api.flyitalyadsb.com/v2/flights/airport/"


def fail(msg):
    print(json.dumps({"error": msg}), file=sys.stderr)
    sys.exit(1)


def main():
    if len(sys.argv) != 3:
        print("usage: departures.py AIRPORT YYYY-MM-DD", file=sys.stderr)
        sys.exit(2)
    airport, date = sys.argv[1].strip().upper(), sys.argv[2]
    if not re.fullmatch(r"[A-Z0-9]{3,4}", airport) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        print("usage: departures.py AIRPORT YYYY-MM-DD", file=sys.stderr)
        sys.exit(2)
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        fail("FLYITALYADSB_API_KEY is not set")
    url = API + urllib.parse.quote(airport) + "?" + urllib.parse.urlencode(
        {"type": "departures", "date": date})
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        fail(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:500]}")
    except (urllib.error.URLError, OSError, ValueError) as e:
        fail(str(e))
    flights = data.get("flights") or []
    if data.get("truncated"):
        fail("API response is truncated; cannot count reliably")
    dests = Counter()
    for f in flights:
        to = f.get("to") or {}
        code = to.get("airport")
        if code:
            dests[code] += 1
    # most frequent first; ties broken alphabetically for determinism
    top3 = [c for c, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    print(json.dumps({"count": len(flights), "top3": top3}))


main()
