import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the airborne aircraft with this
    callsign, or None if none is in the air."""
    key = os.environ["FLYITALYADSB_API_KEY"]
    url = f"{BASE_URL}/callsign/{urllib.parse.quote(callsign.strip(), safe='')}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            ac = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not seen right now
            return None
        raise
    alt = ac.get("alt_baro")
    if ac.get("lat") is None or ac.get("lon") is None or alt == "ground":
        return None  # no position, or on the ground
    return {"lat": ac["lat"], "lon": ac["lon"], "alt_ft": alt}


if __name__ == "__main__":
    print(where_is("TVF56ZU"))
