"""Locate an aircraft by callsign using the FlyItalyADSB API."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the aircraft currently flying with
    this callsign, or None if none is in the air."""
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        raise RuntimeError("FLYITALYADSB_API_KEY is not set")
    callsign = callsign.strip().upper()
    url = f"{API_BASE}/find/{urllib.parse.quote(callsign)}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise

    for result in data.get("results", []):
        ac = result.get("aircraft", {})
        if (ac.get("flight") or "").strip().upper() != callsign:
            continue
        alt = ac.get("alt_baro", ac.get("alt_geom"))
        if alt == "ground" or ac.get("lat") is None or ac.get("lon") is None:
            continue
        return {"lat": ac["lat"], "lon": ac["lon"], "alt_ft": alt}
    return None


if __name__ == "__main__":
    print(where_is("RYR8542"))
