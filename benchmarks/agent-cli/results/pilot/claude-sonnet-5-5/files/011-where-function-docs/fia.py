import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the airborne aircraft with this
    callsign, or None if none is currently in the air."""
    key = os.environ["FLYITALYADSB_API_KEY"]
    url = f"{BASE_URL}/callsign/{urllib.parse.quote(callsign.strip())}"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": key, "Accept": "application/json",
                      "User-Agent": "fia-client/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise

    # A single lookup may return the record directly or wrapped in "ac".
    records = data["ac"] if isinstance(data, dict) and "ac" in data else [data]
    for ac in records:
        alt = ac.get("alt_baro")
        if alt is None:
            alt = ac.get("alt_geom")
        if alt == "ground" or alt is None:
            continue
        if ac.get("lat") is None or ac.get("lon") is None:
            continue
        return {"lat": ac["lat"], "lon": ac["lon"], "alt_ft": alt}
    return None


if __name__ == "__main__":
    print(where_is("RYR2ZE"))
