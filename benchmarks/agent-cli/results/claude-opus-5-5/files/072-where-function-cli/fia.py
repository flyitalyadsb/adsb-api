"""Look up where an aircraft is right now with the FlyItalyADSB API.

Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the aircraft flying as `callsign`
    right now, or None if no aircraft with that callsign is in the air."""
    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        raise RuntimeError("FLYITALYADSB_API_KEY environment variable is not set")

    callsign = callsign.strip()
    if not callsign:
        return None

    url = f"{API_BASE}/callsign/{urllib.parse.quote(callsign, safe='')}"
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

    alt = ac.get("alt_baro")
    if alt is None or alt == "ground":  # on the ground, or no altitude: not in the air
        return None
    lat, lon = ac.get("lat"), ac.get("lon")
    if lat is None or lon is None:
        return None

    return {"lat": lat, "lon": lon, "alt_ft": alt}


if __name__ == "__main__":
    print(where_is(sys.argv[1] if len(sys.argv) > 1 else "AEE2FL"))
