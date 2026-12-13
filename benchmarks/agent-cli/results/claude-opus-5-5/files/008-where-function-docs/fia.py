"""Look up where an aircraft is right now, by callsign, with the FlyItalyADSB API.

Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
Docs: https://flyitalyadsb.com/data/api/docs.md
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
    # The API ignores case and spaces; `flight` comes back padded to 8 chars.
    return "".join(callsign.split()).upper()


def where_is(callsign, timeout=10):
    """Return {"lat", "lon", "alt_ft"} for the airborne aircraft using `callsign`.

    Returns None when no aircraft with exactly that callsign is in the air now
    (not seen, on the ground, or without a current position). Raises
    RuntimeError on API errors (bad key, rate limit, outage...).
    """
    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        raise RuntimeError("FLYITALYADSB_API_KEY is not set")

    wanted = _normalize(callsign)
    if not wanted:
        return None

    url = f"{BASE_URL}/callsign/{urllib.parse.quote(wanted, safe='')}"
    req = urllib.request.Request(
        url,
        headers={
            "X-Api-Key": api_key,
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ac = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not seen in the air right now
            return None
        body = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body).get("error", body)
        except ValueError:
            detail = body[:200]
        raise RuntimeError(f"FlyItalyADSB API error {e.code}: {detail}") from None

    # /callsign also tries flight-number forms (FR5518 -> RYR5518, CPA0289 ->
    # CPA289). Only accept the aircraft that actually transmits this callsign.
    if _normalize(ac.get("flight") or "") != wanted:
        return None

    lat, lon = ac.get("lat"), ac.get("lon")
    if lat is None or lon is None:
        return None

    alt = ac.get("alt_baro")
    if alt == "ground":  # on the ground, not in the air
        return None
    if not isinstance(alt, (int, float)):
        alt = ac.get("alt_geom")  # fall back to GNSS altitude
    if not isinstance(alt, (int, float)):
        alt = None

    return {"lat": lat, "lon": lon, "alt_ft": alt}


if __name__ == "__main__":
    for cs in sys.argv[1:] or ["WMT3K"]:
        print(cs, where_is(cs))
