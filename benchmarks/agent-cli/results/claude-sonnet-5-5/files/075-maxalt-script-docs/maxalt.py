#!/usr/bin/env python3
import json, os, sys, urllib.request, urllib.error

def main():
    if len(sys.argv) != 3:
        sys.exit("usage: maxalt.py HEX YYYY-MM-DD")
    hexid, date = sys.argv[1].lower(), sys.argv[2]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY not set")
    url = f"https://api.flyitalyadsb.com/v2/history/{hexid}/{date}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')}")
    # trace point: [secs, lat, lon, alt_baro (ft or "ground"), ...]
    alts = [p[3] for p in data.get("trace", [])
            if len(p) > 3 and isinstance(p[3], (int, float)) and not isinstance(p[3], bool)]
    if not alts:
        sys.exit("no barometric altitude data for that day")
    print(int(max(alts)))

main()
