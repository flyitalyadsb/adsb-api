"""Locate an aircraft by callsign with the FlyItalyADSB API.

Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the airborne aircraft with this
    callsign, or None if it is not in the air (or not seen right now).

    alt_ft is barometric altitude in feet (None if not transmitted).
    """
    key = os.environ.get("FLYITALYADSB_API_KEY")
    if not key:
        raise RuntimeError("FLYITALYADSB_API_KEY is not set")

    url = f"{BASE_URL}/callsign/{urllib.parse.quote(callsign.strip(), safe='')}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            ac = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not seen in the air right now
            return None
        raise

    alt = ac.get("alt_baro")
    if alt == "ground" or ac.get("lat") is None or ac.get("lon") is None:
        return None
    return {
        "lat": ac["lat"],
        "lon": ac["lon"],
        "alt_ft": alt if isinstance(alt, (int, float)) else None,
    }


if __name__ == "__main__":
    print(where_is("RYR72BF"))
