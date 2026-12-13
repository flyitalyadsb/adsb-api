"""Where is a flight right now? Uses the FlyItalyADSB API (https://flyitalyadsb.com/data/api/docs.md).

Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.flyitalyadsb.com/v2"
USER_AGENT = "fia-where-is/1.0"  # the docs recommend a User-Agent of your own


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the aircraft flying with `callsign` now, or None.

    None means no aircraft with that callsign is in the air and seen by the network
    right now (404), or it is on the ground, or it has no current position.
    Other API errors (bad key, rate limit, outage) raise an exception.
    """
    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        raise RuntimeError("FLYITALYADSB_API_KEY is not set")

    callsign = callsign.strip().upper()
    if not callsign:
        return None

    url = f"{API_BASE}/callsign/{urllib.parse.quote(callsign, safe='')}"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": api_key, "User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            ac = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not seen right now
            return None
        body = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"FlyItalyADSB API error {e.code}: {body}") from e

    alt = ac.get("alt_baro")
    if alt == "ground":  # on the ground, not in the air
        return None
    if not isinstance(alt, (int, float)):
        alt = ac.get("alt_geom")  # fall back to GNSS altitude

    lat, lon = ac.get("lat"), ac.get("lon")
    if lat is None or lon is None:
        return None

    return {"lat": lat, "lon": lon, "alt_ft": alt}


if __name__ == "__main__":
    import sys

    print(where_is(sys.argv[1] if len(sys.argv) > 1 else "LBT247"))
