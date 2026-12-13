#!/usr/bin/env python3
"""Usage: departures.py AIRPORT DATE  (ICAO code, UTC day YYYY-MM-DD)"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: departures.py AIRPORT DATE")
    airport, date = sys.argv[1].upper(), sys.argv[2]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    url = "https://api.flyitalyadsb.com/v2/flights/airport/%s?%s" % (
        urllib.parse.quote(airport),
        urllib.parse.urlencode({"type": "departures", "date": date}),
    )
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "User-Agent": "departures-script"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit("HTTP %d: %s" % (e.code, e.read().decode("utf-8", "replace")))
    flights = data.get("flights", [])
    dests = Counter(
        f["to"]["airport"] for f in flights if f.get("to") and f["to"].get("airport")
    )
    # most frequent first; ties broken alphabetically for determinism
    top3 = [c for c, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    print(json.dumps({"count": len(flights), "top3": top3}))


if __name__ == "__main__":
    main()
