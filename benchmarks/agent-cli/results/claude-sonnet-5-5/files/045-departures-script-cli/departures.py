#!/usr/bin/env python3
import collections, json, os, sys, urllib.error, urllib.request

def main():
    if len(sys.argv) != 3:
        sys.exit("usage: departures.py AIRPORT YYYY-MM-DD")
    airport, date = sys.argv[1].upper(), sys.argv[2]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    url = (f"https://api.flyitalyadsb.com/v2/flights/airport/{airport}"
           f"?type=departures&date={date}")
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")
    flights = data.get("flights")
    if flights is None:
        flights = next((v for v in data.values() if isinstance(v, list)
                        and v and isinstance(v[0], dict) and "from" in v[0]), [])
    # keep only flights on the requested UTC day departing from this airport
    flights = [f for f in flights if f.get("day", date) == date]
    dests = collections.Counter(
        f["to"]["airport"] for f in flights
        if isinstance(f.get("to"), dict) and f["to"].get("airport"))
    top3 = [a for a, _ in sorted(dests.items(), key=lambda x: (-x[1], x[0]))[:3]]
    print(json.dumps({"count": len(flights), "top3": top3}))

main()
