"""Locate a flying aircraft by callsign via the FlyItalyADSB API."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the aircraft with this callsign, or None.

    None means no aircraft with that callsign is airborne (not found, on the
    ground, or without a position). alt_ft is barometric altitude, falling
    back to geometric altitude, or None if neither is reported.
    """
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        raise RuntimeError("FLYITALYADSB_API_KEY is not set")

    url = f"{BASE_URL}/callsign/{urllib.parse.quote(callsign.strip(), safe='')}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise

    # Single-aircraft answers may be the record itself or wrapped in "ac".
    ac = data
    if isinstance(data.get("ac"), list):
        ac = data["ac"][0] if data["ac"] else None
    if not ac:
        return None

    alt = ac.get("alt_baro")
    if alt == "ground" or ac.get("lat") is None or ac.get("lon") is None:
        return None
    if not isinstance(alt, (int, float)):
        alt = ac.get("alt_geom")
    return {"lat": ac["lat"], "lon": ac["lon"], "alt_ft": alt}


if __name__ == "__main__":
    print(where_is("RYR8AA"))
