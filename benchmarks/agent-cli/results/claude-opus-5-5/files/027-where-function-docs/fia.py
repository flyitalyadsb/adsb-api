"""Look up where an aircraft is right now using the FlyItalyADSB API.

Docs: https://flyitalyadsb.com/data/api/docs.md
Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.flyitalyadsb.com/v2"
USER_AGENT = "fia-where-is/1.0"


def _normalize(callsign):
    # The API ignores case and spaces in callsigns; do the same for comparisons.
    return "".join(callsign.split()).upper()


def where_is(callsign, timeout=10):
    """Return {"lat", "lon", "alt_ft"} for the aircraft flying with `callsign`
    right now, or None if no aircraft with that callsign is in the air.

    Raises RuntimeError if FLYITALYADSB_API_KEY is not set, and
    urllib.error.HTTPError / URLError for API errors other than "not found"
    (bad key, rate limit, network failure...).
    """
    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        raise RuntimeError("environment variable FLYITALYADSB_API_KEY is not set")

    wanted = _normalize(callsign)
    if not wanted:
        raise ValueError("callsign must not be empty")

    url = f"{BASE_URL}/callsign/{urllib.parse.quote(wanted, safe='')}"
    req = urllib.request.Request(
        url,
        headers={
            "X-Api-Key": api_key,
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ac = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not seen in the air right now
            return None
        raise

    # /callsign also tries flight-number forms (e.g. FR5518 -> RYR5518).
    # Only accept the aircraft if it is actually transmitting the requested callsign.
    flight = _normalize(ac.get("flight") or "")
    if flight and flight != wanted:
        return None

    alt = ac.get("alt_baro")
    if alt == "ground":  # on the ground, not in the air
        return None
    if not isinstance(alt, (int, float)):
        alt = ac.get("alt_geom")  # fall back to GNSS altitude if no baro altitude

    return {"lat": ac.get("lat"), "lon": ac.get("lon"), "alt_ft": alt}


if __name__ == "__main__":
    cs = sys.argv[1] if len(sys.argv) > 1 else "EZS72XR"
    print(where_is(cs))
