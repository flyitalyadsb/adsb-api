"""Look up where an aircraft is right now using the FlyItalyADSB API.

Docs: https://flyitalyadsb.com/data/api/docs.md
Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.flyitalyadsb.com/v2"
USER_AGENT = "fia.py/1.0"


def _normalize(callsign):
    return "".join(callsign.split()).upper()


def where_is(callsign):
    """Return {"lat", "lon", "alt_ft"} for the airborne aircraft using `callsign`,
    or None when no aircraft with that callsign is in the air right now."""
    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        raise RuntimeError("FLYITALYADSB_API_KEY environment variable is not set")

    wanted = _normalize(callsign)
    if not wanted:
        raise ValueError("callsign must not be empty")

    url = f"{API_BASE}/callsign/{urllib.parse.quote(wanted, safe='')}"
    req = urllib.request.Request(
        url,
        headers={
            "X-Api-Key": api_key,
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            ac = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not seen right now
            return None
        body = e.read().decode("utf-8", "replace")[:500]
        raise RuntimeError(f"FlyItalyADSB API error {e.code}: {body}") from e

    # The API may also match a flight-number form (e.g. FR5518 -> RYR5518).
    # Only accept the aircraft actually transmitting the requested callsign.
    if _normalize(ac.get("flight") or "") != wanted:
        return None

    # alt_baro is the string "ground" when the aircraft is on the ground.
    alt = ac.get("alt_baro")
    if alt == "ground":
        return None
    if not isinstance(alt, (int, float)):
        alt = ac.get("alt_geom")

    lat, lon = ac.get("lat"), ac.get("lon")
    if lat is None or lon is None:
        return None  # no current position

    return {"lat": lat, "lon": lon, "alt_ft": alt}


if __name__ == "__main__":
    import sys

    print(where_is(sys.argv[1] if len(sys.argv) > 1 else "RYR75QN"))
