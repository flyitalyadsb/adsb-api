#!/usr/bin/env python3
"""Print the highest barometric altitude (ft) an aircraft reported on a UTC day."""
import json
import os
import re
import sys
import urllib.error
import urllib.request

BASE = "https://api.flyitalyadsb.com/v2/history"


def main():
    if len(sys.argv) != 3:
        sys.exit("usage: maxalt.py HEX YYYY-MM-DD")
    hex_, date = sys.argv[1].strip().lower(), sys.argv[2].strip()
    if hex_.startswith("0x"):
        hex_ = hex_[2:]
    if not re.fullmatch(r"[0-9a-f]{6}", hex_) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        sys.exit("invalid HEX or DATE")
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY is not set")
    req = urllib.request.Request(f"{BASE}/{hex_}/{date}",
                                 headers={"X-Api-Key": key, "Accept": "application/json",
                                          "User-Agent": "maxalt/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
    best = None
    for p in data.get("trace", []):
        alt = p[3] if len(p) > 3 else None
        if isinstance(alt, (int, float)) and not isinstance(alt, bool):
            if best is None or alt > best:
                best = alt
    if best is None:
        sys.exit("no barometric altitude reported")
    print(int(best))


if __name__ == "__main__":
    main()
