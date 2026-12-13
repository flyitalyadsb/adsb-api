#!/usr/bin/env python3
"""Usage: maxalt.py HEX DATE  -> highest barometric altitude (ft) reported that UTC day."""
import json, os, re, sys, urllib.error, urllib.request

BASE = "https://api.flyitalyadsb.com/v2"


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: maxalt.py HEX YYYY-MM-DD")
    icao, day = sys.argv[1].strip().lower(), sys.argv[2]
    if not re.fullmatch(r"[0-9a-f]{6}", icao) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        sys.exit("invalid HEX or DATE")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    req = urllib.request.Request(f"{BASE}/history/{icao}/{day}",
                                 headers={"X-Api-Key": key, "User-Agent": "maxalt-script/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"API error {e.code}: {e.read()[:200].decode('replace')}")
    # readsb trace row: [secs, lat, lon, baro_alt (ft or "ground"), ...]
    alts = [p[3] for p in data.get("trace", [])
            if isinstance(p, list) and len(p) > 3
            and isinstance(p[3], (int, float)) and not isinstance(p[3], bool)]
    if not alts:
        sys.exit("no barometric altitude reported")
    print(int(round(max(alts))))


main()
