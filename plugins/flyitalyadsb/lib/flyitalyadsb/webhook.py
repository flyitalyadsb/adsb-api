"""Check that a webhook delivery comes from FlyItalyADSB (Standard Webhooks signature)."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import time
from typing import Mapping, Union

from .errors import header


def verify_webhook(secret: str, headers: Mapping[str, str], raw_body: Union[bytes, str],
                   tolerance_seconds: float = 300) -> bool:
    """True when a delivery really comes from FlyItalyADSB and is recent.

    Ignore duplicates with the ``webhook-id`` header, which stays the same on every retry.

    Args:
        secret: the webhook's secret, ``whsec_...``, shown once when it is created.
        headers: the request's headers, e.g. Flask's or Django's ``request.headers``.
        raw_body: the body as received, before ``json.loads``: parsing it and writing it
            again changes the bytes.
        tolerance_seconds: how old, or how far ahead, the delivery's time can be.

    Raises:
        ValueError: the secret is empty or not valid.
    """
    encoded = secret[len("whsec_"):] if secret.startswith("whsec_") else secret
    try:
        key = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        key = b""
    if not key:
        raise ValueError("the webhook secret is empty or not valid")
    message_id = header(headers, "webhook-id")
    timestamp = header(headers, "webhook-timestamp") or ""
    if not message_id or not (timestamp.isascii() and timestamp.isdigit() and len(timestamp) <= 12):
        return False
    if abs(time.time() - int(timestamp)) > tolerance_seconds:
        return False
    body = raw_body.encode("utf-8") if isinstance(raw_body, str) else raw_body
    digest = hmac.new(key, f"{message_id}.{timestamp}.".encode("utf-8") + body, hashlib.sha256).digest()
    expected = b"v1," + base64.b64encode(digest)
    given = (header(headers, "webhook-signature") or "").encode("utf-8", "replace").split()
    return any(hmac.compare_digest(signature, expected) for signature in given)
