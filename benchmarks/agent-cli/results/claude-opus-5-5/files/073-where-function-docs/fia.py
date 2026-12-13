"""Locate an aircraft by callsign using the FlyItalyADSB API.

Docs: https://flyitalyadsb.com/data/api/docs.md
Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

API_BASE = "https://api.flyitalyadsb.com/v2"
USER_AGENT = "fia-where-is/1.0"


def _normalize(callsign):
    return "".join(callsign.split()).upper()


def where_is(callsign, timeout=10):
    """Return {"lat", "lon", "alt_ft"} for the aircraft flying `callsign` now.

    Returns None when no aircraft with that callsign is airborne and seen by
    the network right now (not found, or on the ground).

    Raises RuntimeError if FLYITALYADSB_API_KEY is unset or the API answers
    with an error other than "not found".
    """
    api_key = os.environ.get("FLYITALYADSB_API_KEY")
    if not api_key:
        raise RuntimeError("environment variable FLYITALYADSB_API_KEY is not set")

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
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ac = json.load(resp)
    except urllib.error.HTTPError as e:
        if e.code == 404:  # not seen right now
            return None
        try:
            body = json.load(e)
            detail = body.get("error", body)
        except Exception:
            detail = e.reason
        raise RuntimeError(f"FlyItalyADSB API error {e.code}: {detail}") from e

    # The API also resolves flight numbers (e.g. FR5518 -> RYR5518, CPA0289 ->
    # CPA289). Only accept an aircraft actually transmitting this callsign.
    if _normalize(ac.get("flight") or "") != wanted:
        return None

    # alt_baro is the string "ground" when the aircraft is on the ground.
    alt = ac.get("alt_baro")
    if alt == "ground":
        return None
    if not isinstance(alt, (int, float)):
        alt = ac.get("alt_geom")  # fall back to GNSS altitude if baro missing

    return {"lat": ac.get("lat"), "lon": ac.get("lon"), "alt_ft": alt}


if __name__ == "__main__":
    import sys

    print(where_is(sys.argv[1] if len(sys.argv) > 1 else "AEE2FL"))
