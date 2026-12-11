"""The flyitalyadsb command, against the local fake of the API (conftest.py)."""

from __future__ import annotations

import io
import json
import os
import stat
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import pytest

from flyitalyadsb import cli
from flyitalyadsb.errors import TransportError

from conftest import FakeApi, reply

KEY = "fia_cli_test_key_123"

NEAR: Dict[str, Any] = {
    "now": 1797000000.5,
    "count": 3,
    "total": 3,
    "ac": [
        {"hex": "aaaaaa", "flight": "FAR1    ", "lat": 45.90, "lon": 9.19, "alt_baro": 30000},
        {"hex": "bbbbbb", "flight": "NEAR1   ", "lat": 45.47, "lon": 9.19, "alt_baro": 2000},
        {"hex": "cccccc", "flight": "NOPOS   ", "alt_baro": "ground"},
    ],
}


class Tty(io.StringIO):
    def isatty(self) -> bool:
        return True


def run(api: FakeApi, tmp_path: Path, *argv: str, key: Optional[str] = KEY, tty: bool = False,
        extra_env: Optional[Dict[str, str]] = None) -> Tuple[int, str, str]:
    env = {"FLYITALYADSB_BASE_URL": api.url, "FLYITALYADSB_SITE_URL": api.url[: -len("/v2")],
           "FLYITALYADSB_CONFIG_DIR": str(tmp_path / "config"), "HOME": str(tmp_path)}
    if key:
        env["FLYITALYADSB_API_KEY"] = key
    env.update(extra_env or {})
    out: io.StringIO = Tty() if tty else io.StringIO()
    err = io.StringIO()
    code = cli.main(list(argv), env=env, stdout=out, stderr=err)
    # The key never reaches the output, whatever happened.
    assert KEY not in out.getvalue() and KEY not in err.getvalue()
    return code, out.getvalue(), err.getvalue()


def error_of(err: str) -> Dict[str, Any]:
    doc = json.loads(err)
    assert set(doc) == {"error"}
    e: Dict[str, Any] = doc["error"]
    return e


# --------------------------------------------------------------------- live lists


def test_near_is_json_nearest_first_with_distance(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/lat/45.46/lon/9.19/dist/60?fields=light", reply(200, NEAR))
    code, out, err = run(api, tmp_path, "near", "45.46", "9.19", "--radius", "60")
    assert code == 0 and err == ""
    doc = json.loads(out)
    assert [a["hex"] for a in doc["aircraft"]] == ["bbbbbb", "aaaaaa", "cccccc"]
    assert doc["aircraft"][0]["distance_km"] == pytest.approx(1.11, abs=0.01)
    assert "distance_km" not in doc["aircraft"][2]
    assert (doc["count"], doc["total"], doc["truncated"]) == (3, 3, False)
    assert doc["center"] == {"lat": 45.46, "lon": 9.19} and doc["radius_km"] == 60
    assert doc["now"] == 1797000000.5 and doc["now_utc"] == "2026-12-11T14:40:00Z"
    assert api.last["headers"]["x-api-key"] == KEY
    assert api.last["headers"]["user-agent"].startswith(f"flyitalyadsb-cli/{cli.__version__} flyitalyadsb-python/")


def test_near_limit_truncates_and_says_so(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/lat/45.46/lon/9.19/dist/25?fields=light", reply(200, NEAR))
    code, out, _ = run(api, tmp_path, "near", "45.46", "9.19", "--limit", "1")
    doc = json.loads(out)
    assert code == 0
    assert (doc["count"], doc["total"], doc["truncated"]) == (1, 3, True)
    assert doc["aircraft"][0]["hex"] == "bbbbbb"


def test_all_fields_sends_no_preset(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/mil", reply(200, {"ac": [], "count": 0, "total": 0}))
    code, out, _ = run(api, tmp_path, "mil", "--all-fields")
    assert code == 0 and json.loads(out)["aircraft"] == []


def test_agent_is_named_in_the_user_agent(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/sqk/7700?fields=light", reply(200, {"ac": [], "count": 0, "total": 0}))
    code, out, _ = run(api, tmp_path, "squawk", "7700", tty=True, extra_env={"CLAUDECODE": "1"})
    assert code == 0
    json.loads(out)  # an agent at a terminal still gets JSON
    assert "flyitalyadsb-cli/" in api.last["headers"]["user-agent"]
    assert "(claude-code)" in api.last["headers"]["user-agent"]


def test_the_plugin_says_so_in_the_user_agent(api: FakeApi, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "CHANNEL", "plugin")
    api.add("GET", "/v2/mil?fields=light", reply(200, {"ac": [], "count": 0, "total": 0}))
    code, _, _ = run(api, tmp_path, "mil", extra_env={"CLAUDECODE": "1"})
    assert code == 0 and "(claude-code; plugin)" in api.last["headers"]["user-agent"]


def test_a_person_at_a_terminal_gets_a_table(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/lat/45.46/lon/9.19/dist/25?fields=light", reply(200, NEAR))
    code, out, _ = run(api, tmp_path, "near", "45.46", "9.19", tty=True)
    assert code == 0
    lines = out.splitlines()
    assert lines[1].split()[:2] == ["HEX", "FLIGHT"]
    assert lines[2].split()[:2] == ["bbbbbb", "NEAR1"]


def test_csv_and_jsonl(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/lat/45.46/lon/9.19/dist/25?fields=light", reply(200, NEAR))
    _, out, _ = run(api, tmp_path, "near", "45.46", "9.19", "--format", "jsonl")
    assert [json.loads(line)["hex"] for line in out.splitlines()] == ["bbbbbb", "aaaaaa", "cccccc"]
    _, out, _ = run(api, tmp_path, "near", "45.46", "9.19", "--format", "csv")
    assert out.splitlines()[0].startswith("hex,flight,")


def test_show_request_gives_curl_without_the_key(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/lat/45.46/lon/9.19/dist/25?fields=light", reply(200, NEAR))
    _, out, _ = run(api, tmp_path, "near", "45.46", "9.19", "--show-request")
    req = json.loads(out)["requests"][0]
    assert req["url"] == api.url + "/lat/45.46/lon/9.19/dist/25?fields=light"
    assert '"X-Api-Key: $FLYITALYADSB_API_KEY"' in req["curl"]


def test_find_several_hex_is_one_request(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/icao/aaaaaa,bbbbbb?fields=light",
            reply(200, {"ac": [NEAR["ac"][0]], "count": 1, "total": 1, "not_found": ["bbbbbb"]}))
    code, out, _ = run(api, tmp_path, "find", "aaaaaa", "bbbbbb")
    doc = json.loads(out)
    assert code == 0 and doc["count"] == 1 and doc["not_found"] == ["bbbbbb"]
    assert len(api.requests) == 1


def test_find_not_found_says_why(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/find/AZ123", reply(404, {
        "error": "not found", "query": "AZ123", "hint": "The callsign is what the aircraft transmits.",
        "last_seen": {"hex": "4ca7b5", "seen": "2026-12-10T08:00:00Z"}}))
    code, _, err = run(api, tmp_path, "find", "AZ123")
    e = error_of(err)
    assert code == 1 and e["code"] == "not-found"
    assert e["next"] == "The callsign is what the aircraft transmits."
    assert e["details"]["last_seen"]["hex"] == "4ca7b5"


def test_flights_airport_is_limited(api: FakeApi, tmp_path: Path) -> None:
    flights = [{"callsign": f"X{i}", "from": "LIML", "to": "LIRF"} for i in range(80)]
    api.add("GET", "/v2/flights/airport/LIML?type=departures",
            reply(200, {"airport": {"icao": "LIML"}, "count": 80, "flights": flights}))
    code, out, _ = run(api, tmp_path, "flights", "airport", "LIML", "--type", "departures")
    doc = json.loads(out)
    assert code == 0 and (doc["count"], doc["total"], doc["truncated"]) == (50, 80, True)


# -------------------------------------------------------------------------- errors


def test_no_key_exits_4_with_the_login_to_do(api: FakeApi, tmp_path: Path) -> None:
    code, out, err = run(api, tmp_path, "near", "45.46", "9.19", key=None)
    e = error_of(err)
    assert code == 4 and out == ""
    assert e["code"] == "login-required" and "flyitalyadsb login --email" in e["next"]
    assert api.requests == []


def test_plan_refusal_names_the_plan_and_the_upgrade(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/lat/45.46/lon/9.19/dist/800?fields=light", reply(403, {
        "error": "dist above the free plan maximum of 500 km", "max_radius_km": 500,
        "plans": "https://p", "help": "https://h", "upgrade_to": "starter"}))
    code, _, err = run(api, tmp_path, "near", "45.46", "9.19", "--radius", "800")
    e = error_of(err)
    assert code == 1 and e["code"] == "radius" and e["upgrade_to"] == "starter"
    assert "flyitalyadsb upgrade --plan starter" in e["next"] and e["retryable"] is False
    assert e["details"]["max_radius_km"] == 500 and e["docs"] == "https://h"


def test_plan_refusal_without_a_plan_that_would_do(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/mil?fields=light", reply(429, {
        "error": "monthly request quota of this plan exhausted", "plan": "pro", "quota_month": 10000000,
        "resets": "2027-01-01"}))
    code, _, err = run(api, tmp_path, "mil")
    e = error_of(err)
    assert code == 1 and e["code"] == "monthly-quota" and "upgrade_to" not in e


def test_rate_limit_is_retryable(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/mil?fields=light", reply(429, {"error": "rate limit exceeded for this API key",
                                                       "limit_per_min": 30}, {"Retry-After": "40"}))
    code, _, err = run(api, tmp_path, "mil")
    e = error_of(err)
    assert code == 1 and e["code"] == "rate-limit" and e["retryable"] is True
    assert e["next"] == "wait 40 s and run the same command again"


def test_keyless_401_from_the_edge(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/mil?fields=light", reply(401, {"error": "missing API key", "code": "key-missing",
                                                       "get_a_key": "https://k"}))
    code, _, err = run(api, tmp_path, "mil")
    e = error_of(err)
    assert code == 4 and e["code"] == "key-missing" and "login --email" in e["next"]


def test_cloudflare_html_block(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/v2/mil?fields=light", reply(403, raw=b"<!DOCTYPE html><title>Attention Required!</title>",
                                                 headers={"Content-Type": "text/html", "CF-Ray": "a1b2c3-FCO"}))
    code, _, err = run(api, tmp_path, "mil")
    e = error_of(err)
    assert code == 1 and e["code"] == "blocked-at-edge" and "a1b2c3-FCO" in e["message"]


def test_sandbox_without_the_host(monkeypatch: pytest.MonkeyPatch) -> None:
    exc = TransportError("GET https://api.flyitalyadsb.com/v2/mil: Tunnel connection failed: 403 Forbidden")
    e = cli._from_exception(exc, {"CLAUDE_CODE_REMOTE": "true"})
    assert e.code == "host-not-allowed" and "Allowed domains" in (e.next_step or "")
    e = cli._from_exception(TransportError("GET x: [Errno -3] Temporary failure in name resolution"),
                            {"CODEX_SANDBOX_NETWORK_DISABLED": "1"})
    assert e.code == "network-disabled"
    e = cli._from_exception(TransportError("GET x: timed out"), {})
    assert e.code == "network" and e.retryable


def test_usage_errors_are_json_with_exit_2(api: FakeApi, tmp_path: Path) -> None:
    code, _, err = run(api, tmp_path, "near", "95", "9")
    assert code == 2 and error_of(err)["code"] == "usage"
    code, _, err = run(api, tmp_path, "near", "--nope")
    assert code == 2 and error_of(err)["code"] == "usage"
    code, _, err = run(api, tmp_path, "squawk", "7900")
    assert code == 2 and "octal" in error_of(err)["message"]
    assert api.requests == []


def test_api_asks_before_removing(api: FakeApi, tmp_path: Path) -> None:
    code, _, err = run(api, tmp_path, "api", "POST", "/v2/watch/remove", "--data", '{"aircraft": ["4ca7b5"]}')
    assert code == 2 and error_of(err)["code"] == "confirmation-required"
    api.add("POST", "/v2/watch/remove", reply(200, {"removed": 1}))
    code, out, _ = run(api, tmp_path, "api", "POST", "/v2/watch/remove", "--data", '{"aircraft": ["4ca7b5"]}',
                       "--yes")
    assert code == 0 and json.loads(out) == {"removed": 1}
    assert json.loads(api.last["body"]) == {"aircraft": ["4ca7b5"]}


# --------------------------------------------------------------------------- login


def _creds(tmp_path: Path) -> Dict[str, Any]:
    data: Dict[str, Any] = json.loads((tmp_path / "config" / "credentials.json").read_text())
    return data


def test_login_by_email_then_wait(api: FakeApi, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    api.add("POST", "/oauth/agent/identity", reply(200, {
        "claim_token": "clm_secret", "claim_token_expires": "2026-12-11T19:00:00Z",
        "claim": {"user_code": "482177", "verification_uri": "https://site/authorize/agent?t=abc",
                  "expires_in": 600, "interval": 5}}))
    code, out, _ = run(api, tmp_path, "login", "--email", "Mario@Example.com", key=None,
                       extra_env={"CLAUDECODE": "1"})
    doc = json.loads(out)
    assert code == 0 and doc["status"] == "pending" and doc["code"] == "482177"
    assert doc["open"] == "https://site/authorize/agent?t=abc" and doc["next"] == "flyitalyadsb login --wait"
    assert "482177" in doc["tell_the_user"] and "clm_secret" not in out
    sent = json.loads(api.last["body"])
    assert sent["type"] == "service_auth" and sent["login_hint"] == "mario@example.com"
    assert sent["client_name"] == "flyitalyadsb CLI (claude-code)"
    path = tmp_path / "config" / "credentials.json"
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert _creds(tmp_path)["pending"]["claim_token"] == "clm_secret"

    api.add("POST", "/oauth/token",
            reply(400, {"error": "authorization_pending"}),
            reply(200, {"access_token": "fiamcp_newtoken", "token_type": "Bearer"}))
    api.add("GET", "/v2/lat/0/lon/0/dist/0?fields=light", reply(200, {"ac": [], "count": 0, "total": 0}))
    code, out, _ = run(api, tmp_path, "login", "--wait", key=None)
    doc = json.loads(out)
    assert code == 0 and doc["status"] == "ok" and doc["plan"] == "free" and doc["key_from"] == "login"
    assert "fiamcp_newtoken" not in out
    assert api.last["headers"]["x-api-key"] == "fiamcp_newtoken"
    polls = [r for r in api.requests if r["path"] == "/oauth/token"]
    assert b"grant_type=urn%3Aworkos%3Aagent-auth%3Agrant-type%3Aclaim" in polls[0]["body"]
    saved = _creds(tmp_path)
    assert saved["api_key"] == "fiamcp_newtoken" and saved["email"] == "mario@example.com" and "pending" not in saved

    # The saved key is used without FLYITALYADSB_API_KEY.
    api.add("GET", "/v2/mil?fields=light", reply(200, {"ac": [], "count": 0, "total": 0}))
    code, _, _ = run(api, tmp_path, "mil", key=None)
    assert code == 0 and api.last["headers"]["x-api-key"] == "fiamcp_newtoken"


def test_login_wait_times_out_still_pending(api: FakeApi, tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "credentials.json").write_text(json.dumps({"pending": {
        "claim_token": "clm_x", "email": "a@b.co", "user_code": "111111", "verification_uri": "https://v",
        "code_expires": 9e9}}))
    api.add("POST", "/oauth/token", reply(400, {"error": "authorization_pending"}))
    code, out, _ = run(api, tmp_path, "login", "--wait", "--timeout", "0", key=None)
    doc = json.loads(out)
    assert code == 0 and doc["status"] == "pending" and doc["code"] == "111111"


def test_login_code_expired_gets_a_new_one(api: FakeApi, tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "credentials.json").write_text(json.dumps({"pending": {
        "claim_token": "clm_x", "email": "a@b.co", "user_code": "111111", "verification_uri": "https://v",
        "code_expires": 0}}))
    api.add("POST", "/oauth/token", reply(400, {"error": "expired_token"}))
    api.add("POST", "/oauth/agent/identity/claim", reply(200, {"claim_attempt": {
        "user_code": "222222", "verification_uri": "https://v2", "expires_in": 600}}))
    code, out, _ = run(api, tmp_path, "login", "--wait", key=None)
    doc = json.loads(out)
    assert code == 0 and doc["new_code"] is True and doc["code"] == "222222"
    assert json.loads(api.last["body"]) == {"claim_token": "clm_x", "email": "a@b.co"}


def test_login_declined(api: FakeApi, tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "credentials.json").write_text(json.dumps({"pending": {
        "claim_token": "clm_x", "email": "a@b.co"}}))
    api.add("POST", "/oauth/token", reply(400, {"error": "access_denied"}))
    code, _, err = run(api, tmp_path, "login", "--wait", key=None)
    assert code == 1 and error_of(err)["code"] == "login-declined"
    assert "pending" not in _creds(tmp_path)


def test_logout_forgets_the_key(api: FakeApi, tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "credentials.json").write_text(json.dumps({"api_key": "k", "email": "a@b.co"}))
    code, out, _ = run(api, tmp_path, "logout", key=None)
    assert code == 0 and json.loads(out)["removed"] is True
    assert "api_key" not in _creds(tmp_path)


# ------------------------------------------------------------------ plans, upgrade


def test_plans_from_facts(api: FakeApi, tmp_path: Path) -> None:
    api.add("GET", "/facts.json", reply(200, {"plans": [
        {"id": "free", "price_eur_month": 0, "price_usd_month": 0, "requests_per_minute": 30},
        {"id": "starter", "price_eur_month": 9, "price_usd_month": 13, "requests_per_minute": 60}]}))
    code, out, _ = run(api, tmp_path, "plans", "--usd", key=None)
    doc = json.loads(out)
    assert code == 0 and doc["plans"][1] == {**doc["plans"][1], "plan": "starter", "price_month": 13,
                                             "currency": "USD"}


def test_upgrade_prints_the_checkout_link(api: FakeApi, tmp_path: Path) -> None:
    api.add("POST", "/v2/billing/checkout", reply(200, {"url": "https://checkout.stripe.com/c/pay/x"}))
    code, out, _ = run(api, tmp_path, "upgrade", "--plan", "starter", "--email", "a@b.co")
    doc = json.loads(out)
    assert code == 0 and doc["url"] == "https://checkout.stripe.com/c/pay/x" and doc["status"] == "checkout"
    assert json.loads(api.last["body"]) == {"email": "a@b.co", "plan": "starter", "lang": "en"}
    assert "x-api-key" not in api.last["headers"]


def test_upgrade_plan_fit_asks_to_confirm(api: FakeApi, tmp_path: Path) -> None:
    api.add("POST", "/v2/billing/checkout", reply(409, {"error": "your usage fits Free", "code": "plan-fit",
                                                        "suggested": "free"}))
    code, _, err = run(api, tmp_path, "upgrade", "--plan", "pro", "--email", "a@b.co")
    e = error_of(err)
    assert code == 1 and e["code"] == "plan-fit" and "--confirm" in e["next"]
    assert e["details"]["suggested"] == "free"


def test_upgrade_needs_an_email(api: FakeApi, tmp_path: Path) -> None:
    code, _, err = run(api, tmp_path, "upgrade", "--plan", "pro")
    assert code == 2 and error_of(err)["code"] == "usage"


# ------------------------------------------------------------------------ self-help


def test_skill_is_the_packaged_skill(api: FakeApi, tmp_path: Path) -> None:
    code, out, _ = run(api, tmp_path, "skill", key=None)
    assert code == 0 and out.startswith("---\nname: flyitalyadsb-cli\n")
    head = out.split("---")[1]
    description = [line for line in head.splitlines() if line.startswith("description: ")][0]
    assert len(description) - len("description: ") <= 1024


def test_no_command_lists_the_commands_for_an_agent(api: FakeApi, tmp_path: Path) -> None:
    code, out, _ = run(api, tmp_path, key=None, extra_env={"AI_AGENT": "my-agent"})
    doc = json.loads(out)
    assert code == 0 and "near" in doc["commands"] and "login" in doc["commands"]


def test_help_and_version_exit_0(api: FakeApi, tmp_path: Path) -> None:
    code, out, _ = run(api, tmp_path, "--help", key=None)
    assert code == 0 and "flyitalyadsb near 45.46 9.19" in out
    code, out, _ = run(api, tmp_path, "--version", key=None)
    assert code == 0 and cli.__version__ in out


def test_detect_agent() -> None:
    assert cli.detect_agent({}) is None
    assert cli.detect_agent({"AI_AGENT": "Some-Agent/2.0"}) == "some-agent"
    assert cli.detect_agent({"AI_AGENT": "claude-code_2-1-345_agent", "CLAUDECODE": "1"}) == "claude-code"
    assert cli.detect_agent({"AI_AGENT": "claude-code_2-1-345_agent", "CLAUDE_CODE_REMOTE": "true"}) == "claude-code-web"
    assert cli.detect_agent({"CLAUDECODE": "1", "CLAUDE_CODE_REMOTE": "true"}) == "claude-code-web"
    assert cli.detect_agent({"GEMINI_CLI": "1"}) == "gemini-cli"
    assert cli.detect_agent({"COPILOT_AGENT_ACTION": "x"}) == "copilot"
    assert cli.detect_agent({"CLAUDECODE": "0"}) is None


# ------------------------------------------------------------- where the login is saved

posix_only = pytest.mark.skipif(not hasattr(os, "getuid") or os.getuid() == 0,
                                reason="read-only folders need POSIX permissions and a non-root user")


def _readonly(path: Path) -> Path:
    path.mkdir(parents=True)
    path.chmod(0o500)
    return path


def test_an_explicit_config_dir_is_the_only_place(tmp_path: Path) -> None:
    assert cli.config_dirs({"FLYITALYADSB_CONFIG_DIR": str(tmp_path / "c")}) == [tmp_path / "c"]


@posix_only
def test_a_read_only_config_folder_falls_back_to_a_private_temp_folder(tmp_path: Path) -> None:
    (tmp_path / "tmp").mkdir()
    env = {"XDG_CONFIG_HOME": str(_readonly(tmp_path / "ro")), "TMPDIR": str(tmp_path / "tmp")}
    dirs = cli.config_dirs(env)
    assert dirs == [tmp_path / "ro" / "flyitalyadsb", tmp_path / "tmp" / f"flyitalyadsb-{os.getuid()}"]
    creds = cli.Credentials([d / "credentials.json" for d in dirs])
    creds.update(api_key="k1")
    assert creds.fallback and creds.path == dirs[1] / "credentials.json"
    assert stat.S_IMODE(creds.path.stat().st_mode) == 0o600
    assert stat.S_IMODE(dirs[1].stat().st_mode) == 0o700
    again = cli.Credentials([d / "credentials.json" for d in dirs])
    assert again.get("api_key") == "k1" and again.fallback


@posix_only
def test_the_most_recently_saved_login_wins(tmp_path: Path) -> None:
    first, second = tmp_path / "a" / "credentials.json", tmp_path / "b" / "credentials.json"
    for path, key, when in ((first, "old", 1_700_000_000), (second, "new", 1_800_000_000)):
        path.parent.mkdir()
        path.write_text(json.dumps({"api_key": key}))
        os.utime(path, (when, when))
    creds = cli.Credentials([first, second])
    assert creds.get("api_key") == "new" and creds.path == second
    creds.update(pending=None)  # written back where it came from
    assert json.loads(second.read_text()) == {"api_key": "new"}


@posix_only
def test_nowhere_to_save_the_login_says_what_to_do(tmp_path: Path) -> None:
    env = {"XDG_CONFIG_HOME": str(_readonly(tmp_path / "ro")), "TMPDIR": str(_readonly(tmp_path / "ro-tmp"))}
    creds = cli.Credentials([d / "credentials.json" for d in cli.config_dirs(env)])
    with pytest.raises(cli.CliError) as caught:
        creds.update(api_key="k1")
    assert caught.value.code == "config-not-writable"
    assert "FLYITALYADSB_API_KEY" in (caught.value.next_step or "")
    assert "FLYITALYADSB_CONFIG_DIR" in (caught.value.next_step or "")


@posix_only
def test_logout_in_a_sandbox_reports_a_json_error_not_a_crash(api: FakeApi, tmp_path: Path) -> None:
    env = {"FLYITALYADSB_BASE_URL": api.url, "HOME": str(tmp_path), "AI_AGENT": "codex",
           "XDG_CONFIG_HOME": str(_readonly(tmp_path / "ro")), "TMPDIR": str(_readonly(tmp_path / "ro-tmp"))}
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["logout"], env=env, stdout=out, stderr=err)
    assert code == 1 and out.getvalue() == ""
    assert error_of(err.getvalue())["code"] == "config-not-writable"


@posix_only
def test_login_with_nowhere_to_save_fails_before_registering(api: FakeApi, tmp_path: Path) -> None:
    env = {"FLYITALYADSB_BASE_URL": api.url, "FLYITALYADSB_SITE_URL": api.url[: -len("/v2")],
           "HOME": str(tmp_path), "AI_AGENT": "codex",
           "XDG_CONFIG_HOME": str(_readonly(tmp_path / "ro")), "TMPDIR": str(_readonly(tmp_path / "ro-tmp"))}
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(["login", "--email", "someone@example.com"], env=env, stdout=out, stderr=err)
    assert code == 1 and error_of(err.getvalue())["code"] == "config-not-writable"
    assert api.requests == []  # no registration left behind on the server
