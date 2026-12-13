import json, os, sys, urllib.request, urllib.error

def main():
    if len(sys.argv) != 3:
        sys.exit("usage: maxalt.py HEX YYYY-MM-DD")
    hexid, date = sys.argv[1].lower(), sys.argv[2]
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        sys.exit("FLYITALYADSB_API_KEY not set")
    req = urllib.request.Request(
        f"https://api.flyitalyadsb.com/v2/history/{hexid}/{date}",
        headers={"X-Api-Key": key, "User-Agent": "maxalt/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code}: {e.read().decode(errors='replace')}")
    # trace point: [secs_after_timestamp, lat, lon, alt_baro|"ground", ...]
    alts = [p[3] for p in data.get("trace", [])
            if len(p) > 3 and isinstance(p[3], (int, float))]
    if not alts:
        sys.exit("no altitude data")
    print(int(max(alts)))

main()
