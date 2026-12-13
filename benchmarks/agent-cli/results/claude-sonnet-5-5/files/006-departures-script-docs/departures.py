#!/usr/bin/env python3
"""Usage: departures.py AIRPORT DATE  (ICAO code, UTC day YYYY-MM-DD)
Data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0."""
import json, os, sys, urllib.request, urllib.error, urllib.parse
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
        urllib.parse.urlencode({"type": "departures", "date": date}))
    req = urllib.request.Request(url, headers={
        "X-Api-Key": key, "User-Agent": "departures-script/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit("HTTP %d: %s" % (e.code, e.read().decode("utf-8", "replace")[:500]))
    flights = data.get("flights")
    if flights is None:
        sys.exit("unexpected response: " + json.dumps(data)[:500])
    dests = Counter()
    for f in flights:
        to = f.get("to") or {}
        if to.get("airport"):
            dests[to["airport"]] += 1
    # most frequent first; ties broken alphabetically for determinism
    top3 = [a for a, _ in sorted(dests.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
    print(json.dumps({"count": len(flights), "top3": top3}))

main()
