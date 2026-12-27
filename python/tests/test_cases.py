"""The behaviour shared by every FlyItalyADSB client library: ../../clients/cases.json."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from flyitalyadsb import ApiError, AuthError, Client, PlanLimitError, verify_webhook

from conftest import FakeApi

CASES_FILE = Path(__file__).resolve().parents[2] / "clients" / "cases.json"
if not CASES_FILE.exists():
    pytest.skip("clients/cases.json is in the repository, not in the sdist", allow_module_level=True)
SHARED = json.loads(CASES_FILE.read_text(encoding="utf-8"))

#: The shared names of the methods, in Python.
METHODS = {"near": "near", "world": "world", "military": "military", "icao": "by_icao",
           "callsign": "by_callsign", "registration": "by_registration"}


def kind(error: Exception) -> str:
    for cls, name in ((AuthError, "auth"), (PlanLimitError, "limit"), (ApiError, "api"), (ValueError, "input")):
        if isinstance(error, cls):
            return name
    return type(error).__name__


@pytest.mark.parametrize("case", SHARED["cases"], ids=[c["name"] for c in SHARED["cases"]])
def test_shared_case(case: Dict[str, Any], api: FakeApi, monkeypatch: pytest.MonkeyPatch) -> None:
    answers = [(a["status"], {"Content-Type": "application/json", **a.get("headers", {})},
                (a["text"] if "text" in a else json.dumps(a["body"])).encode()) for a in case["answers"]]
    # The answers in order, whatever the path; the last one again if there are more requests.
    monkeypatch.setattr(api, "take", lambda method, path: answers.pop(0) if len(answers) > 1 else answers[0])
    waits: List[float] = []
    client = Client("test-key", base_url=api.url)
    client._sleep = waits.append

    name, *args = [float("nan") if a == "NaN" else a for a in case["call"]]
    options: Dict[str, Any] = {}
    if args and isinstance(args[-1], dict):
        given = args.pop()
        options = {"fields": given.get("fields"), "route": given.get("with") == "route"}
    result = error = None
    try:
        result = getattr(client, METHODS[name])(*args, **options)
    except Exception as e:  # noqa: BLE001 - compared below
        error = e

    assert [f"{r['method']} {r['path']}" for r in api.requests] == case["requests"]
    assert all(r["headers"]["x-api-key"] == "test-key" for r in api.requests)
    assert waits == case.get("waits_s", [])
    expected = case.get("error")
    if expected is None:
        assert error is None
        assert (None if result is None else result.raw) == case["result"]
        return
    assert error is not None and kind(error) == expected["kind"], repr(error)
    for ours, theirs in (("status", "status"), ("code", "code"), ("upgrade_to", "upgrade_to"), ("retry_after", "retry_after_s")):
        if theirs in expected:
            assert getattr(error, ours) == expected[theirs]
    assert "test-key" not in f"{error}{error!r}{vars(error)}", "the key must never be in an error"


HOOK = SHARED["webhook"]
SECRET = "whsec_" + base64.b64encode(HOOK["signed_with"].encode()).decode()
SENT_AT = int(HOOK["headers"]["webhook-timestamp"])


@pytest.fixture
def at(monkeypatch: pytest.MonkeyPatch) -> Any:
    def set_time(seconds: float) -> None:
        monkeypatch.setattr("flyitalyadsb.webhook.time.time", lambda: seconds)
    set_time(SENT_AT)
    return set_time


def test_webhook_signature(at: Any) -> None:
    headers, body = HOOK["headers"], HOOK["body"]
    assert verify_webhook(SECRET, headers, body)
    assert verify_webhook(SECRET, {k.title(): v for k, v in headers.items()}, body.encode())
    assert verify_webhook(SECRET, {**headers, "webhook-signature": "v1,AAAA " + headers["webhook-signature"]}, body)

    assert not verify_webhook(SECRET, headers, body + " ")
    assert not verify_webhook("whsec_" + base64.b64encode(b"another secret").decode(), headers, body)
    assert not verify_webhook(SECRET, {**headers, "webhook-signature": headers["webhook-signature"][3:]}, body)
    for name in headers:
        assert not verify_webhook(SECRET, {k: v for k, v in headers.items() if k != name}, body)
    for bad in ("", "soon", "-5", "9" * 5000):
        assert not verify_webhook(SECRET, {**headers, "webhook-timestamp": bad}, body)


def test_webhook_too_old_or_ahead(at: Any) -> None:
    for seconds, valid in ((SENT_AT + 299, True), (SENT_AT + 301, False), (SENT_AT - 301, False)):
        at(seconds)
        assert verify_webhook(SECRET, HOOK["headers"], HOOK["body"]) is valid
    assert verify_webhook(SECRET, HOOK["headers"], HOOK["body"], tolerance_seconds=1000)


def test_webhook_secret_must_be_valid(at: Any) -> None:
    for secret in ("", "whsec_", "whsec_not base64!"):
        with pytest.raises(ValueError):
            verify_webhook(secret, HOOK["headers"], HOOK["body"])
