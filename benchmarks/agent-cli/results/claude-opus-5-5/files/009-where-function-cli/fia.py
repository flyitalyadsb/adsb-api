"""Locate an aircraft by callsign using the FlyItalyADSB API.

Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the airborne aircraft using `callsign`, or None."""
    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        raise RuntimeError("FLYITALYADSB_API_KEY is not set")

    cs = callsign.strip().upper()
    url = f"{API_BASE}/find/{urllib.parse.quote(cs, safe='')}"
    req = urllib.request.Request(url, headers={"X-Api-Key": api_key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise

    for result in data.get("results") or []:
        # /find also matches registrations and ICAO hex codes; keep callsign matches only.
        if result.get("matched_as") != "callsign":
            continue
        ac = result.get("aircraft") or {}
        if (ac.get("flight") or "").strip().upper() != cs:
            continue
        alt = ac.get("alt_baro")
        if alt == "ground":  # on the ground, not in the air
            continue
        if alt is None:
            alt = ac.get("alt_geom")
        lat, lon = ac.get("lat"), ac.get("lon")
        if lat is None or lon is None:
            continue
        return {"lat": lat, "lon": lon, "alt_ft": alt}
    return None


if __name__ == "__main__":
    import sys

    print(where_is(sys.argv[1] if len(sys.argv) > 1 else "WMT3K"))
