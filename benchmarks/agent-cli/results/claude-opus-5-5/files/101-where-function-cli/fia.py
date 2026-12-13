"""Where is a flight right now? Uses the FlyItalyADSB API (https://flyitalyadsb.com/data/api/docs.md).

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
    """Return {"lat", "lon", "alt_ft"} for the aircraft flying with `callsign` now, else None.

    Returns None when the API doesn't see the aircraft (404), when it is on the
    ground, or when it has no recent position. Other errors (bad key, rate
    limit, network) raise an exception.
    """
    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        raise RuntimeError("FLYITALYADSB_API_KEY is not set")

    callsign = callsign.strip()
    if not callsign or "," in callsign:
        raise ValueError("expected a single callsign")

    url = f"{API_BASE}/callsign/{urllib.parse.quote(callsign, safe='')}"
    req = urllib.request.Request(
        url, headers={"X-Api-Key": api_key, "User-Agent": "fia-where-is/1.0", "Accept": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            ac = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None  # not seen in the air right now
        body = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"FlyItalyADSB API error {e.code}: {body}") from e

    alt = ac.get("alt_baro")
    if alt == "ground":
        return None  # seen, but on the ground, not flying
    if not isinstance(alt, (int, float)):
        alt = ac.get("alt_geom")  # fall back to GNSS altitude

    lat, lon = ac.get("lat"), ac.get("lon")
    if lat is None or lon is None:
        return None  # no recent position

    return {"lat": lat, "lon": lon, "alt_ft": alt}


if __name__ == "__main__":
    print(where_is(sys.argv[1] if len(sys.argv) > 1 else "RYR75QN"))
