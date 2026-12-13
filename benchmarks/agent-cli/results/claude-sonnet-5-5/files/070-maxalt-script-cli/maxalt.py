#!/usr/bin/env python3
import json, os, sys, urllib.request, urllib.error

def main():
    if len(sys.argv) != 3:
        sys.exit("usage: maxalt.py HEX YYYY-MM-DD")
    hexid, date = sys.argv[1].strip().lower(), sys.argv[2]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    req = urllib.request.Request(
        f"https://api.flyitalyadsb.com/v2/history/{hexid}/{date}",
        headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    best = None
    for p in data.get("trace") or []:
        # readsb trace point: [secs, lat, lon, alt_baro, gs, track, flags, ...]
        if len(p) > 3 and isinstance(p[3], (int, float)) and not isinstance(p[3], bool):
            if best is None or p[3] > best:
                best = p[3]
    if best is None:
        sys.exit("no barometric altitude reports found")
    print(int(best))

main()
