"""Locate a live aircraft by callsign using the FlyItalyADSB API."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the aircraft flying with `callsign`, else None."""
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        raise RuntimeError("FLYITALYADSB_API_KEY is not set")
    callsign = callsign.strip().upper()
    req = urllib.request.Request(
        f"{BASE_URL}/find/{urllib.parse.quote(callsign, safe='')}",
        headers={"X-Api-Key": key, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise

    for result in data.get("results") or []:
        if result.get("matched_as") != "callsign":
            continue
        ac = result.get("aircraft") or {}
        if (ac.get("flight") or "").strip().upper() != callsign:
            continue
        alt = ac.get("alt_baro")
        if alt == "ground" or ac.get("lat") is None or ac.get("lon") is None:
            continue
        if alt is None:
            alt = ac.get("alt_geom")
        return {"lat": ac["lat"], "lon": ac["lon"], "alt_ft": alt}
    return None


if __name__ == "__main__":
    import sys
    print(where_is(sys.argv[1] if len(sys.argv) > 1 else "RYR2ZE"))
