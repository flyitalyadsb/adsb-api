"""Locate an aircraft by callsign using the FlyItalyADSB API.

Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the airborne aircraft with this
    callsign, or None if no such aircraft is in the air right now.

    Raises RuntimeError if FLYITALYADSB_API_KEY is not set, and
    urllib.error.HTTPError for API errors other than 404 (e.g. 401, 429).
    """
    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        raise RuntimeError("FLYITALYADSB_API_KEY environment variable is not set")

    cs = callsign.strip().replace(" ", "")
    if not cs:
        return None

    url = f"{API_BASE}/callsign/{urllib.parse.quote(cs, safe='')}"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": api_key, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            ac = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not seen by the network right now
            return None
        raise

    lat, lon = ac.get("lat"), ac.get("lon")
    alt = ac.get("alt_baro")
    # No position, or on the ground ("ground") -> not in the air.
    if lat is None or lon is None or not isinstance(alt, (int, float)):
        return None

    return {"lat": lat, "lon": lon, "alt_ft": alt}


if __name__ == "__main__":
    import sys

    print(where_is(sys.argv[1] if len(sys.argv) > 1 else "EZS72XR"))
