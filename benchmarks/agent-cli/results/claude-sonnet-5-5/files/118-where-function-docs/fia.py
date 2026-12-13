"""Locate an aircraft by callsign using the FlyItalyADSB API."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the aircraft currently flying with
    this callsign, or None if it is not in the air (or has no position).

    alt_ft is 0 for an aircraft reported on the ground, None if unknown.
    """
    key = os.environ["FLYITALYADSB_API_KEY"]
    url = f"{BASE_URL}/callsign/{urllib.parse.quote(callsign.strip(), safe='')}"
    req = urllib.request.Request(url, headers={"X-Api-Key": key})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not seen in the air right now
            return None
        raise

    # Answer is the aircraft record itself; tolerate a list wrapper ("ac").
    ac = data["ac"][0] if isinstance(data.get("ac"), list) and data["ac"] else data
    if ac.get("lat") is None or ac.get("lon") is None:
        return None
    alt = ac.get("alt_baro")
    if alt == "ground":
        return None  # on the ground, not flying
    return {"lat": ac["lat"], "lon": ac["lon"], "alt_ft": alt}


if __name__ == "__main__":
    print(where_is("RYR72BF"))
