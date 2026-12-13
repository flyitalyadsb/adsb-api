"""Locate an aircraft by callsign using the FlyItalyADSB API."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the airborne aircraft with this
    callsign, or None if it is not in the air (or not seen right now)."""
    key = os.environ["FLYITALYADSB_API_KEY"]
    url = f"{BASE_URL}/callsign/{urllib.parse.quote(callsign.strip(), safe='')}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not found: no such aircraft in the air
            return None
        raise

    # Accept either a bare aircraft record or a {"ac": [...]} list.
    ac = data.get("ac", [data]) if isinstance(data, dict) else data
    for a in ac:
        alt = a.get("alt_baro")
        if alt == "ground" or a.get("lat") is None or a.get("lon") is None:
            continue
        return {"lat": a["lat"], "lon": a["lon"], "alt_ft": alt}
    return None


if __name__ == "__main__":
    print(where_is("RYR472B"))
