#!/usr/bin/env python3
import json, os, sys, urllib.request, urllib.error

def main():
    if len(sys.argv) != 3:
        sys.exit("usage: maxalt.py HEX YYYY-MM-DD")
    hex_, date = sys.argv[1].lower(), sys.argv[2]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    req = urllib.request.Request(
        f"https://api.flyitalyadsb.com/v2/history/{hex_}/{date}",
        headers={"X-Api-Key": key, "Accept": "application/json",
                 "User-Agent": "maxalt/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    # trace point: [secs_after_timestamp, lat, lon, alt_baro (ft or "ground"), ...]
    alts = [p[3] for p in data.get("trace", [])
            if len(p) > 3 and isinstance(p[3], (int, float)) and not isinstance(p[3], bool)]
    if not alts:
        sys.exit("no altitude data found")
    print(int(max(alts)))

main()
