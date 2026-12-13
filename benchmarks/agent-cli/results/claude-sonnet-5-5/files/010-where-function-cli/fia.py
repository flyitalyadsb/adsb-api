import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the aircraft flying with this
    callsign right now, or None if none is in the air."""
    key = os.environ["FLYITALYADSB_API_KEY"]
    url = f"{BASE_URL}/callsign/{urllib.parse.quote(callsign.strip(), safe='')}"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not seen right now
            return None
        raise

    # Single-aircraft endpoints return the record; tolerate an "ac" list too.
    ac = data["ac"][0] if isinstance(data.get("ac"), list) and data["ac"] else data
    alt = ac.get("alt_baro")
    if alt == "ground":  # on the ground, not in the air
        return None
    lat, lon = ac.get("lat"), ac.get("lon")
    if lat is None or lon is None:  # no position known
        return None
    if alt is None:
        alt = ac.get("alt_geom")
    return {"lat": lat, "lon": lon, "alt_ft": alt}


if __name__ == "__main__":
    print(where_is("RYR472B"))
