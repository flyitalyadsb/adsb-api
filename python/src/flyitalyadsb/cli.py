"""The ``flyitalyadsb`` command: the FlyItalyADSB API from a terminal, for people and AI agents.

    flyitalyadsb near 45.46 9.19 --radius 30      # aircraft around a point, nearest first
    flyitalyadsb login --email you@example.com    # a key without copying it anywhere
    flyitalyadsb --help                           # every command, with examples

For an AI agent (or whenever stdout is not a terminal) the output is one JSON document on
stdout, and an error is one JSON document on stderr with a ``code`` and what to do ``next``.
Exit codes: 0 ok, 1 error, 2 wrong usage, 4 login needed, 130 interrupted.
Standard library only, like the rest of the package.
"""

from __future__ import annotations

import argparse
import csv
import io
import errno
import json
import math
import os
import stat
import sys
import tempfile
import time
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, NoReturn, Optional, Sequence, Tuple

from ._version import __version__
from .client import API_KEY_ENV, BASE_URL, USER_AGENT, Client, _opener, _send
from .errors import ApiError, AuthError, NotFoundError, PlanLimitError, TransportError, header, retry_after

SITE_URL = "https://flyitalyadsb.com"
BASE_URL_ENV = "FLYITALYADSB_BASE_URL"
SITE_URL_ENV = "FLYITALYADSB_SITE_URL"
CONFIG_DIR_ENV = "FLYITALYADSB_CONFIG_DIR"
DOCS_URL = "https://flyitalyadsb.com/data/api/docs/"
ERRORS_URL = "https://flyitalyadsb.com/data/api/docs/limits-and-errors/"
FIELDS_URL = "https://flyitalyadsb.com/data/api/docs/fields/"
KEY_URL = "https://flyitalyadsb.com/data/api/?utm_source=cli&utm_campaign=cli#api-key"
CONTACT = "admin@flyitalyadsb.com"
PAID_PLANS = ("starter", "pro", "production")

EXIT_OK, EXIT_ERROR, EXIT_USAGE, EXIT_LOGIN, EXIT_INTERRUPTED = 0, 1, 2, 4, 130
#: Results per list unless --limit / --all: enough to answer, small enough for a context window.
DEFAULT_LIMIT = 50
MAX_LIMIT = 1000
#: login --wait polls at most this long by default: under the 2 minutes of a Claude Code Bash call.
LOGIN_WAIT_S = 110.0
#: How this copy was installed, for the User-Agent and the login's name: None from PyPI,
#: "plugin" when it runs as the Claude Code plugin's bin/flyitalyadsb (scripts/build_plugin.py).
CHANNEL: Optional[str] = None

# Environment variables that say an AI agent runs us, and its name (None: the variable's value).
_AGENT_ENV: Tuple[Tuple[str, Optional[str]], ...] = (
    ("AI_AGENT", None),
    ("CLAUDE_CODE_REMOTE", "claude-code-web"),
    ("CLAUDECODE", "claude-code"),
    ("CODEX_SANDBOX", "codex"),
    ("CODEX_SANDBOX_NETWORK_DISABLED", "codex"),
    ("GEMINI_CLI", "gemini-cli"),
    ("CURSOR_AGENT", "cursor"),
    ("OPENCODE", "opencode"),
)


def _on(env: Mapping[str, str], name: str) -> bool:
    value = (env.get(name) or "").strip()
    return bool(value) and value.lower() not in ("0", "false", "no")


def detect_agent(env: Mapping[str, str]) -> Optional[str]:
    """The AI agent this runs under, from its environment variables; None for a person.

    AI_AGENT first, the agent's own name for itself: its first word, without the version
    (Claude Code sets e.g. ``claude-code_2-1-345_agent``). Then each agent's own variables.
    """
    for name, agent in _AGENT_ENV:
        if not _on(env, name):
            continue
        if agent is None:
            word = env[name].strip().replace("/", "_").replace(" ", "_").split("_")[0]
            agent = _slug(word) or "agent"
        if agent == "claude-code" and _on(env, "CLAUDE_CODE_REMOTE"):
            agent = "claude-code-web"
        return agent
    if any(k.startswith("COPILOT_AGENT_") for k in env):
        return "copilot"
    return None


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "-" for c in text.strip().lower())[:40]


# ---------------------------------------------------------------------------- errors


class CliError(Exception):
    """An error for the user or the agent: a stable ``code``, a message and what to do next."""

    def __init__(self, code: str, message: str, *, exit_code: int = EXIT_ERROR, next_step: Optional[str] = None,
                 retryable: bool = False, docs: Optional[str] = None, upgrade_to: Optional[str] = None,
                 details: Optional[Mapping[str, Any]] = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.exit_code = exit_code
        self.next_step = next_step
        self.retryable = retryable
        self.docs = docs
        self.upgrade_to = upgrade_to
        self.details = dict(details or {})

    def as_json(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"code": self.code, "message": self.message, "retryable": self.retryable}
        if self.next_step:
            out["next"] = self.next_step
        if self.upgrade_to:
            out["upgrade_to"] = self.upgrade_to
        if self.docs:
            out["docs"] = self.docs
        if self.details:
            out["details"] = self.details
        return {"error": out}


def _usage(message: str) -> CliError:
    return CliError("usage", message, exit_code=EXIT_USAGE, next_step="flyitalyadsb --help")


def _blocked_hint(env: Mapping[str, str], host: str) -> Tuple[str, str]:
    """(code, next) when the host can't be reached from a sandbox."""
    hosts = "api.flyitalyadsb.com and flyitalyadsb.com"
    if env.get("CLAUDE_CODE_REMOTE"):
        return ("host-not-allowed", f"this Claude Code cloud environment blocks {host}: add {hosts} to the "
                "environment's Allowed domains (network access: Custom), then start a new session")
    if env.get("CODEX_SANDBOX_NETWORK_DISABLED"):
        return ("network-disabled", "the Codex sandbox has no network: allow network access for this task "
                f"(or the domains {hosts}) and run the command again")
    if any(k.startswith("COPILOT_AGENT_") for k in env):
        return ("host-not-allowed", f"the Copilot coding agent's firewall blocks {host}: add {hosts} to the "
                "repository's custom allowlist")
    return ("host-not-allowed", f"a proxy or firewall refused {host}: allow {hosts} for this environment")


def _from_exception(exc: Exception, env: Mapping[str, str], email: Optional[str] = None) -> CliError:
    """The CliError for an exception of the client."""
    if isinstance(exc, CliError):
        return exc
    if isinstance(exc, AuthError):
        code = exc.code or "key-invalid"
        source = "FLYITALYADSB_API_KEY" if env.get(API_KEY_ENV) else "the saved login"
        login = f"flyitalyadsb login --email {email}" if email else "flyitalyadsb login --email <the user's email>"
        return CliError(code, f"the API refused the key from {source}: {exc.message}", exit_code=EXIT_LOGIN,
                        next_step=f"{login} (a free key, commercial use allowed: {KEY_URL})",
                        docs=exc.help_url or ERRORS_URL)
    if isinstance(exc, PlanLimitError):
        b = exc.body
        upgrade = b.get("upgrade_to") if isinstance(b.get("upgrade_to"), str) else None
        code = exc.code or {"radius": "radius", "overflights": "plan-feature", "paid_plan": "paid-plan-required",
                            "rate_limit": "rate-limit", "monthly_quota": "monthly-quota"}.get(exc.reason, "plan-limit")
        retryable = exc.reason == "rate_limit"
        if retryable:
            wait = exc.retry_after if exc.retry_after is not None else 60
            next_step: Optional[str] = f"wait {wait} s and run the same command again"
        elif upgrade:
            next_step = (f"if the user needs this, ask them whether to open the {upgrade} plan's checkout: "
                         f"flyitalyadsb upgrade --plan {upgrade}")
        elif exc.reason == "radius" and exc.max_radius_km is not None:
            next_step = f"use a radius up to {exc.max_radius_km:g} km, or split the area"
        else:
            next_step = None
        details = {k: v for k, v in b.items() if k not in ("error", "code", "help", "upgrade_to")}
        return CliError(code, exc.message, next_step=next_step, retryable=retryable, upgrade_to=upgrade,
                        docs=exc.help_url or ERRORS_URL, details=details)
    if isinstance(exc, NotFoundError):
        details = {k: v for k, v in exc.body.items() if k != "error"}
        hint = exc.body.get("hint")
        return CliError("not-found", exc.message, next_step=hint if isinstance(hint, str) else None,
                        docs=exc.body.get("docs") if isinstance(exc.body.get("docs"), str) else None,
                        details=details)
    if isinstance(exc, ApiError):
        if not exc.body and exc.status == 403 and "HTML" in exc.message:
            ray = header(exc.headers, "CF-Ray")
            deny = header(exc.headers, "x-deny-reason")
            if deny:
                code, step = _blocked_hint(env, "the FlyItalyADSB API")
                return CliError(code, f"the request was refused before reaching the API ({deny})", next_step=step)
            return CliError("blocked-at-edge", "Cloudflare stopped the request before the API"
                            + (f" (Ray ID {ray})" if ray else ""),
                            next_step=f"write to {CONTACT} with the Ray ID, the time (UTC) and the command",
                            docs=ERRORS_URL + "#blocked-by-cloudflare", details={"ray_id": ray} if ray else None)
        server_side = exc.status in (500, 502, 503, 504)
        pause = retry_after(exc.headers)
        later = f"wait {pause if pause is not None else 10} s and try again" if server_side else None
        details = {k: v for k, v in exc.body.items() if k not in ("error", "code")}
        return CliError(exc.code or f"http-{exc.status}", exc.message, next_step=later, retryable=server_side,
                        docs=ERRORS_URL, details=details)
    if isinstance(exc, TransportError):
        text = str(exc)
        low = text.lower()
        if "tunnel connection failed: 403" in low or "host_not_allowed" in low:
            code, step = _blocked_hint(env, "flyitalyadsb.com")
            return CliError(code, f"the network refused the connection: {text}", next_step=step)
        if any(s in low for s in ("name or service not known", "nodename nor servname", "getaddrinfo failed",
                                  "temporary failure in name resolution", "no address associated")):
            if env.get("CLAUDE_CODE_REMOTE") or env.get("CODEX_SANDBOX_NETWORK_DISABLED"):
                code, step = _blocked_hint(env, "flyitalyadsb.com")
                return CliError(code, f"no DNS for the API here: {text}", next_step=step)
            return CliError("network-dns", f"the API's name does not resolve: {text}", retryable=True,
                            next_step="check the network connection and DNS, then try again")
        return CliError("network", text, retryable=True, next_step="check the network connection and try again")
    if isinstance(exc, ValueError):
        return CliError("usage", str(exc), exit_code=EXIT_USAGE, next_step="flyitalyadsb <command> --help")
    raise exc


# ---------------------------------------------------------------------- credentials


def config_dir(env: Mapping[str, str]) -> Path:
    """Where the login is kept: $FLYITALYADSB_CONFIG_DIR, else the XDG / AppData config folder."""
    if env.get(CONFIG_DIR_ENV):
        return Path(env[CONFIG_DIR_ENV])
    if os.name == "nt" and env.get("APPDATA"):
        return Path(env["APPDATA"]) / "flyitalyadsb"
    base = env.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "flyitalyadsb"


def config_dirs(env: Mapping[str, str]) -> List[Path]:
    """config_dir, then a private folder in the temp dir: agent sandboxes (Codex's, Claude Code's)
    often let commands write only the project and the temp dir, and the project is no place for a
    key. An explicit $FLYITALYADSB_CONFIG_DIR is the only place."""
    first = config_dir(env)
    if env.get(CONFIG_DIR_ENV):
        return [first]
    owner = str(os.getuid()) if hasattr(os, "getuid") else (env.get("USERNAME") or "user")
    return [first, Path(env.get("TMPDIR") or tempfile.gettempdir()) / f"flyitalyadsb-{owner}"]


#: The write errors of a read-only or sandboxed folder, where the next folder may work.
_NOT_WRITABLE = (errno.EROFS, errno.EACCES, errno.EPERM)


def _private_dir(folder: Path) -> None:
    """Create the folder 0700, and refuse one that someone else owns or can read (a shared temp dir)."""
    folder.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(folder, 0o700)
    except OSError:
        pass
    if hasattr(os, "getuid"):
        st = folder.stat()
        if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o077:
            raise PermissionError(errno.EACCES, "not a private folder", str(folder))


class Credentials:
    """credentials.json: the key from the login, its email, and a login in progress. Mode 0600.

    Read from the most recently written of the folders in config_dirs; written to the first that
    takes it."""

    def __init__(self, paths: Sequence[Path]) -> None:
        self.paths = list(paths)
        self.path = self.paths[0]
        self.data: Dict[str, Any] = {}
        found = []
        for p in self.paths:
            try:
                found.append((p.stat().st_mtime, p))
            except OSError:
                pass
        for _mtime, p in sorted(found, key=lambda t: t[0], reverse=True):
            try:
                loaded = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(loaded, dict):
                self.data, self.path = loaded, p
                break

    @property
    def fallback(self) -> bool:
        """True when the login sits in the temp dir because the config folder could not be written."""
        return len(self.paths) > 1 and self.path != self.paths[0]

    def get(self, name: str) -> Any:
        return self.data.get(name)

    def update(self, **values: Any) -> None:
        for k, v in values.items():
            if v is None:
                self.data.pop(k, None)
            else:
                self.data[k] = v
        # The folder it came from first, then the others in order.
        order = [self.path] + [p for p in self.paths if p != self.path]
        failures = []
        for path in order:
            try:
                self._write(path)
            except OSError as exc:
                if exc.errno not in _NOT_WRITABLE:
                    raise
                failures.append(f"{path.parent} ({exc.strerror or exc})")
                continue
            self.path = path
            return
        first = self.paths[0].parent
        raise CliError("config-not-writable", "can't save the login: " + "; ".join(failures),
                       next_step=f"This environment blocks writes there. Ask the user to allow writes to {first}, or "
                                 f"to set {CONFIG_DIR_ENV} to a private folder outside the project; or the user sets "
                                 f"{API_KEY_ENV} (never paste the key into the chat).")

    def _write(self, path: Path) -> None:
        _private_dir(path.parent)
        tmp = path.with_name(path.name + ".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp, path)


# --------------------------------------------------------------------------- context


class Ctx:
    """What every command needs: the environment, the output format and lazily the client."""

    def __init__(self, args: argparse.Namespace, env: Mapping[str, str], out: Any, err: Any) -> None:
        self.args = args
        self.env = env
        self.out = out
        self.err = err
        self.agent = detect_agent(env)
        fmt = getattr(args, "format", None) or ("json" if getattr(args, "json", False) else "auto")
        if fmt == "auto":
            tty = bool(getattr(out, "isatty", lambda: False)())
            fmt = "json" if (self.agent or not tty) else "table"
        self.format = fmt
        self.base_url = (env.get(BASE_URL_ENV) or BASE_URL).rstrip("/")
        self.site_url = (env.get(SITE_URL_ENV) or SITE_URL).rstrip("/")
        self.creds = Credentials([d / "credentials.json" for d in config_dirs(env)])
        self.requests: List[Dict[str, str]] = []
        self._client: Optional[Client] = None
        ua = f"flyitalyadsb-cli/{__version__}"
        tags = "; ".join(t for t in (self.agent, CHANNEL) if t)
        #: Ours, before the library's: flyitalyadsb-cli/<v> (<agent>; <channel>) flyitalyadsb-python/<v>.
        self.user_agent = f"{ua} ({tags})" if tags else ua

    @property
    def human(self) -> bool:
        return self.format == "table"

    @property
    def email(self) -> Optional[str]:
        e = self.creds.get("email")
        return e if isinstance(e, str) else None

    def key(self) -> str:
        key = (self.env.get(API_KEY_ENV) or "").strip()
        if key:
            return key
        saved = self.creds.get("api_key")
        if isinstance(saved, str) and saved.strip():
            return saved.strip()
        raise CliError("login-required", "no API key: neither FLYITALYADSB_API_KEY nor a saved login",
                       exit_code=EXIT_LOGIN,
                       next_step="flyitalyadsb login --email <the user's email> (ask the user for it; a free "
                                 f"key, commercial use allowed). Or set FLYITALYADSB_API_KEY. {KEY_URL}",
                       docs=KEY_URL)

    def client(self) -> Client:
        if self._client is None:
            self.use_key(self.key())
        assert self._client is not None
        return self._client

    def use_key(self, key: str) -> None:
        """From now on, this key (the one a login just saved, even with FLYITALYADSB_API_KEY set)."""
        self._client = Client(key, base_url=self.base_url, user_agent=self.user_agent, max_retry_wait=10.0)

    def call(self, method: str, path: str, params: Optional[Mapping[str, Any]] = None,
             body: Optional[Mapping[str, Any]] = None) -> Any:
        """One API call; it is kept for --show-request."""
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        url = self.base_url + "/" + path.lstrip("/")
        if clean:
            url += "?" + urllib.parse.urlencode(clean)
        self.requests.append({"method": method, "url": url})
        return self.client().request(method, path, clean, body)


def _q(value: str) -> str:
    return urllib.parse.quote(str(value).strip(), safe="")


def _curl(req: Mapping[str, str]) -> str:
    method = "" if req["method"] == "GET" else f"-X {req['method']} "
    return f"curl {method}-H \"X-Api-Key: $FLYITALYADSB_API_KEY\" '{req['url']}'"


# ------------------------------------------------------------------------- results


LIST_KEYS = ("aircraft", "flights", "overflights", "events", "results", "candidates", "dates")


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0088 * 2 * math.asin(min(1.0, math.sqrt(a)))


def _limit(args: argparse.Namespace) -> Optional[int]:
    if getattr(args, "all", False):
        return None
    n = getattr(args, "limit", None)
    return DEFAULT_LIMIT if n is None else n


def _truncate(data: Dict[str, Any], key: str, limit: Optional[int]) -> Dict[str, Any]:
    items = data.get(key)
    if not isinstance(items, list):
        return data
    given = data.get("total")
    total = given if isinstance(given, int) else len(items)
    shown = items if limit is None else items[:limit]
    out = dict(data)
    out[key] = shown
    out["count"] = len(shown)
    out["total"] = max(total, len(items))
    out["truncated"] = len(shown) < len(items) or bool(data.get("truncated"))
    return out


def _iso_utc(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _aircraft(data: Any, args: argparse.Namespace, center: Optional[Tuple[float, float]] = None) -> Dict[str, Any]:
    """A live list: ``ac`` becomes ``aircraft``, nearest first around ``center``, at most --limit."""
    if not isinstance(data, dict):
        return {"aircraft": [], "count": 0, "total": 0, "truncated": False}
    ac = [a for a in (data.get("ac") or []) if isinstance(a, dict)]
    if center is not None:
        for a in ac:
            lat, lon = a.get("lat"), a.get("lon")
            if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
                a["distance_km"] = round(_haversine_km(center[0], center[1], float(lat), float(lon)), 2)
        ac.sort(key=lambda a: a.get("distance_km", math.inf))
    body: Dict[str, Any] = {}
    for k, v in data.items():
        if k in ("ac", "count", "total"):
            continue
        body[k] = v
        if k == "now" and isinstance(v, (int, float)) and not isinstance(v, bool):
            # Agents misread Unix times (12 hours off, seen in tests): the same moment, readable.
            body["now_utc"] = _iso_utc(float(v))
    body["aircraft"] = ac
    body["total"] = data.get("total") if isinstance(data.get("total"), int) else len(ac)
    out = _truncate(body, "aircraft", _limit(args))
    ordered: Dict[str, Any] = {k: out[k] for k in ("count", "total", "truncated") if k in out}
    ordered.update({k: v for k, v in out.items() if k not in ordered})
    return ordered


def _fields(args: argparse.Namespace) -> Optional[str]:
    if getattr(args, "all_fields", False):
        return None
    f = getattr(args, "fields", None)
    return f or "light"


def _listed(data: Any, args: argparse.Namespace) -> Any:
    """A non-live answer with a list: at most --limit items, with count, total and truncated."""
    if not isinstance(data, dict):
        return data
    for key in LIST_KEYS:
        if isinstance(data.get(key), list) and key != "dates":
            return _truncate(data, key, _limit(args))
    return data


# ------------------------------------------------------------------------ commands


def _num(text: str, name: str, lo: float, hi: float) -> float:
    try:
        value = float(text)
    except ValueError:
        raise _usage(f"{name} must be a number, not {text!r}") from None
    if not (math.isfinite(value) and lo <= value <= hi):
        raise _usage(f"{name} must be within {lo:g}..{hi:g}, not {text}")
    return value


def _fmt(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else ("%.6f" % value).rstrip("0").rstrip(".")


def cmd_near(ctx: Ctx, a: argparse.Namespace) -> Any:
    lat, lon = _num(a.lat, "lat", -90, 90), _num(a.lon, "lon", -180, 180)
    radius = _num(a.radius, "--radius", 0, 20040)
    data = ctx.call("GET", f"/lat/{_fmt(lat)}/lon/{_fmt(lon)}/dist/{_fmt(radius)}", {"fields": _fields(a)})
    out = _aircraft(data, a, (lat, lon))
    return {"center": {"lat": lat, "lon": lon}, "radius_km": radius, **out}


def cmd_box(ctx: Ctx, a: argparse.Namespace) -> Any:
    s, n = _num(a.south, "south", -90, 90), _num(a.north, "north", -90, 90)
    w, e = _num(a.west, "west", -180, 180), _num(a.east, "east", -180, 180)
    data = ctx.call("GET", f"/box/{_fmt(s)}/{_fmt(n)}/{_fmt(w)}/{_fmt(e)}", {"fields": _fields(a)})
    return _aircraft(data, a)


def _simple_list(path: str) -> Callable[[Ctx, argparse.Namespace], Any]:
    def run(ctx: Ctx, a: argparse.Namespace) -> Any:
        return _aircraft(ctx.call("GET", path, {"fields": _fields(a)}), a)
    return run


def cmd_squawk(ctx: Ctx, a: argparse.Namespace) -> Any:
    code = a.code.strip()
    if not (len(code) == 4 and all(c in "01234567" for c in code)):
        raise _usage(f"a squawk is 4 octal digits, e.g. 7700, not {a.code!r}")
    return _aircraft(ctx.call("GET", f"/sqk/{code}", {"fields": _fields(a)}), a)


def cmd_type(ctx: Ctx, a: argparse.Namespace) -> Any:
    t = a.designator.strip().upper()
    if not (2 <= len(t) <= 4 and t.isalnum()):
        raise _usage(f"an ICAO type designator is 2-4 letters or digits, e.g. A320, not {a.designator!r}")
    return _aircraft(ctx.call("GET", f"/type/{t}", {"fields": _fields(a)}), a)


def _is_hex(text: str) -> bool:
    t = text.strip()
    return len(t) == 6 and all(c in "0123456789abcdefABCDEF" for c in t)


def cmd_find(ctx: Ctx, a: argparse.Namespace) -> Any:
    values = [v.strip() for v in a.values if v.strip()]
    if not values:
        raise _usage("find needs at least one ICAO address, registration or callsign")
    if len(values) > 50:
        raise _usage("find takes at most 50 values in one go")
    by = a.by
    if by is None and len(values) > 1 and all(_is_hex(v) for v in values):
        by = "icao"
    if by is not None:
        # One request for all of them: /icao|reg|callsign/{a,b,...}.
        path = {"icao": "/icao/", "reg": "/reg/", "callsign": "/callsign/"}[by] + ",".join(_q(v) for v in values)
        try:
            data = ctx.call("GET", path, {"fields": _fields(a)})
        except NotFoundError as e:
            data = {"ac": [], "not_found": values, **{k: v for k, v in e.body.items() if k != "error"}}
        if isinstance(data, dict) and "ac" not in data and data.get("hex"):
            data = {"ac": [data]}
        return _aircraft(data, a)
    results: List[Any] = []
    for v in values:
        try:
            found = ctx.call("GET", "/find/" + _q(v))
            results.append({"query": v, "found": True, **(found if isinstance(found, dict) else {"answer": found})})
        except NotFoundError as e:
            results.append({"query": v, "found": False, **{k: x for k, x in e.body.items() if k not in ("query",)}})
    if len(results) == 1:
        one = results[0]
        if not one["found"]:
            hint = one.get("hint")
            raise CliError("not-found", f"{values[0]} is not in the air or not seen by the network right now",
                           next_step=(hint if isinstance(hint, str) else None) or
                           f"look at its past flights: flyitalyadsb flights callsign {values[0]}",
                           docs=one.get("docs") if isinstance(one.get("docs"), str) else None,
                           details={k: x for k, x in one.items() if k not in ("found", "error", "hint", "docs")})
        return one
    return {"count": len(results), "results": results}


def cmd_history(ctx: Ctx, a: argparse.Namespace) -> Any:
    if not _is_hex(a.icao):
        raise _usage(f"an ICAO address is 6 hex characters, e.g. 4ca7b5, not {a.icao!r}")
    icao = a.icao.strip().lower()
    if a.day:
        return ctx.call("GET", f"/history/{icao}/{_q(a.day)}", {"since": a.since})
    return ctx.call("GET", f"/history/{icao}")


def cmd_profile(ctx: Ctx, a: argparse.Namespace) -> Any:
    if not _is_hex(a.icao):
        raise _usage(f"an ICAO address is 6 hex characters, e.g. 4ca7b5, not {a.icao!r}")
    return ctx.call("GET", f"/profile/{a.icao.strip().lower()}")


def cmd_flights(ctx: Ctx, a: argparse.Namespace) -> Any:
    kind = a.kind
    if kind == "route":
        if len(a.values) != 2:
            raise _usage("flights route needs two airports, e.g. flights route LIML LIRF")
        data = ctx.call("GET", f"/flights/route/{_q(a.values[0])}/{_q(a.values[1])}",
                        {"around": a.around, "window": a.window, "days": a.days})
        return _listed(data, a)
    if len(a.values) != 1:
        raise _usage(f"flights {kind} takes one value")
    v = _q(a.values[0])
    if kind == "callsign":
        data = ctx.call("GET", f"/flights/callsign/{v}", {"days": a.days})
    elif kind in ("icao", "reg"):
        data = ctx.call("GET", f"/flights/{kind}/{v}", {"from": a.since, "to": a.until})
    else:  # airport
        data = ctx.call("GET", f"/flights/airport/{v}", {"type": a.type, "date": a.date})
    return _listed(data, a)


def cmd_overflights(ctx: Ctx, a: argparse.Namespace) -> Any:
    lat, lon = _num(a.lat, "lat", -90, 90), _num(a.lon, "lon", -180, 180)
    data = ctx.call("GET", "/overflights", {
        "lat": _fmt(lat), "lon": _fmt(lon), "dist": _fmt(_num(a.radius, "--radius", 0.01, 1000)),
        "from": a.since, "to": a.until, "max_alt_ft": a.max_alt_ft,
        "limit": None if a.all else min(a.limit or DEFAULT_LIMIT, 500)})
    return _listed(data, a)


def cmd_events(ctx: Ctx, a: argparse.Namespace) -> Any:
    lat, lon = _num(a.lat, "lat", -90, 90), _num(a.lon, "lon", -180, 180)
    data = ctx.call("GET", "/events", {
        "lat": _fmt(lat), "lon": _fmt(lon), "dist": _fmt(_num(a.radius, "--radius", 0.01, 20040)),
        "since": a.since, "until": a.until, "kinds": a.kinds,
        "limit": None if a.all else min(a.limit or DEFAULT_LIMIT, 500)})
    return _listed(data, a)


def cmd_runway(ctx: Ctx, a: argparse.Namespace) -> Any:
    return ctx.call("GET", f"/airport/{_q(a.airport.upper())}/runways")


_DESTRUCTIVE = ("/delete", "/remove", "/clear")


def cmd_api(ctx: Ctx, a: argparse.Namespace) -> Any:
    method = a.method.upper()
    if method not in ("GET", "POST"):
        raise _usage("the API takes GET and POST")
    path = "/" + a.path.strip().lstrip("/")
    if path.startswith("/v2/"):
        path = path[3:]
    if method == "POST" and path.rstrip("/").endswith(_DESTRUCTIVE) and not a.yes:
        raise CliError("confirmation-required", f"POST {path} removes something: run it again with --yes",
                       exit_code=EXIT_USAGE, next_step="ask the user first, then add --yes")
    params: Dict[str, str] = {}
    for p in a.param or []:
        k, sep, v = p.partition("=")
        if not sep or not k:
            raise _usage(f"--param takes name=value, not {p!r}")
        params[k] = v
    body = None
    if a.data is not None:
        try:
            body = json.loads(a.data)
        except ValueError as e:
            raise _usage(f"--data is not valid JSON: {e}") from None
        if not isinstance(body, dict):
            raise _usage("--data must be a JSON object")
        if method == "GET":
            raise _usage("--data goes with POST")
    return ctx.call(method, path, params, body)


# ----------------------------------------------------------------------- account


def _site_post(ctx: Ctx, path: str, payload: Mapping[str, Any], form: bool = False) -> Tuple[int, Dict[str, Any]]:
    """A POST to the site (OAuth) or the API without a key; (status, JSON body)."""
    base = ctx.site_url if path.startswith("/oauth/") else ctx.base_url
    url = base + path
    if form:
        data = urllib.parse.urlencode(payload).encode()
        ctype = "application/x-www-form-urlencoded"
    else:
        data = json.dumps(payload).encode()
        ctype = "application/json"
    headers = {"User-Agent": f"{ctx.user_agent} {USER_AGENT}", "Accept": "application/json", "Content-Type": ctype}
    status, _resp_headers, raw = _send(_opener(), "POST", url, headers, data, 30.0)
    try:
        body = json.loads(raw.decode("utf-8")) if raw else {}
    except (UnicodeDecodeError, ValueError):
        head = raw[:4096].lower()
        if b"<html" in head or b"<!doctype" in head:
            raise CliError("blocked-at-edge", f"an HTML page instead of JSON from {base} (HTTP {status})",
                           next_step=f"write to {CONTACT} with the time (UTC) and the command") from None
        body = {}
    return status, body if isinstance(body, dict) else {}


def _tell_user(uri: str, code: str) -> str:
    return (f"Open {uri} , sign in with the code that arrives by email, then type {code} and accept the terms. "
            "That gives this computer an API key (a free one if the email has none yet).")


def _pending_out(p: Mapping[str, Any], new_code: bool = False) -> Dict[str, Any]:
    left = max(0, int(float(p.get("code_expires", 0)) - time.time()))
    out: Dict[str, Any] = {"status": "pending", "email": p.get("email"), "open": p.get("verification_uri"),
                           "code": p.get("user_code"), "expires_in": left,
                           "tell_the_user": _tell_user(str(p.get("verification_uri")), str(p.get("user_code"))),
                           "next": "flyitalyadsb login --wait"}
    if new_code:
        out["new_code"] = True
    return out


def _fresh_code(ctx: Ctx, pending: Dict[str, Any]) -> Dict[str, Any]:
    status, body = _site_post(ctx, "/oauth/agent/identity/claim",
                              {"claim_token": pending["claim_token"], "email": pending["email"]})
    block = body.get("claim_attempt") if status == 200 else None
    if not isinstance(block, dict):
        ctx.creds.update(pending=None)
        raise CliError("login-expired", f"the login can't continue: {body.get('error_description') or status}",
                       next_step=f"flyitalyadsb login --email {pending['email']}")
    pending.update(user_code=block.get("user_code"), verification_uri=block.get("verification_uri"),
                   code_expires=time.time() + float(block.get("expires_in") or 600))
    ctx.creds.update(pending=pending)
    return pending


def cmd_login(ctx: Ctx, a: argparse.Namespace) -> Any:
    if a.key_stdin:
        key = sys.stdin.readline().strip()
        if not key:
            raise _usage("no key on standard input")
        ctx.creds.update(api_key=key, email=a.email, pending=None)
        ctx.use_key(key)
        return _whoami(ctx, "login")
    if a.email and not a.wait:
        email = a.email.strip().lower()
        # Somewhere to keep the login before asking for one: a login started and not saved can't be finished.
        ctx.creds.update()
        status, body = _site_post(ctx, "/oauth/agent/identity",
                                  {"type": "service_auth", "login_hint": email, "lang": a.lang,
                                   "client_name": _client_name(ctx)})
        block = body.get("claim") if status == 200 else None
        if not isinstance(block, dict) or not body.get("claim_token"):
            err = str(body.get("error") or f"http-{status}")
            raise CliError("login-" + err.replace("_", "-"), str(body.get("error_description") or "login refused"),
                           retryable=status == 429,
                           next_step="try again in an hour" if status == 429 else None)
        pending = {"claim_token": body["claim_token"], "email": email,
                   "user_code": block.get("user_code"), "verification_uri": block.get("verification_uri"),
                   "code_expires": time.time() + float(block.get("expires_in") or 600),
                   "expires": body.get("claim_token_expires")}
        ctx.creds.update(pending=pending)
        if ctx.human and not ctx.agent:
            ctx.err.write(_tell_user(str(pending["verification_uri"]), str(pending["user_code"])) + "\n"
                          "Waiting for the confirmation (Ctrl-C to stop; `flyitalyadsb login --wait` resumes)...\n")
            ctx.err.flush()
            return _poll(ctx, 600.0)
        return _pending_out(pending)
    if a.wait:
        return _poll(ctx, a.timeout)
    raise _usage("login needs --email <the user's email> (or --wait to finish one, or --key-stdin)")


def _client_name(ctx: Ctx) -> str:
    name = f"flyitalyadsb CLI {CHANNEL}" if CHANNEL else "flyitalyadsb CLI"
    return f"{name} ({ctx.agent})" if ctx.agent else name


def _poll(ctx: Ctx, timeout: float) -> Any:
    pending = ctx.creds.get("pending")
    if not isinstance(pending, dict) or not pending.get("claim_token"):
        raise CliError("no-login-in-progress", "there is no login waiting for confirmation",
                       next_step="flyitalyadsb login --email <the user's email>")
    deadline = time.monotonic() + max(0.0, timeout)
    interval = 5.0
    while True:
        status, body = _site_post(ctx, "/oauth/token", {
            "grant_type": "urn:workos:agent-auth:grant-type:claim", "claim_token": pending["claim_token"]}, form=True)
        if status == 200 and body.get("access_token"):
            ctx.creds.update(api_key=body["access_token"], email=pending.get("email"), pending=None)
            ctx.use_key(str(body["access_token"]))
            return _whoami(ctx, "login")
        err = body.get("error")
        if err == "slow_down":
            interval += 5.0
        elif err == "expired_token":
            return _pending_out(_fresh_code(ctx, pending), new_code=True)
        elif err == "access_denied":
            ctx.creds.update(pending=None)
            raise CliError("login-declined", "the user declined the login on the page")
        elif err != "authorization_pending":
            ctx.creds.update(pending=None)
            raise CliError("login-expired", str(body.get("error_description") or f"HTTP {status}"),
                           next_step=f"flyitalyadsb login --email {pending.get('email')}")
        if time.monotonic() + interval > deadline:
            return _pending_out(pending)
        time.sleep(interval)


def _whoami(ctx: Ctx, how: str = "whoami") -> Any:
    # A radius of 0: an empty list, one request, and the plan's headers.
    ctx.call("GET", "/lat/0/lon/0/dist/0", {"fields": "light"})
    lim = ctx.client().limits
    out: Dict[str, Any] = {"status": "ok"} if how == "login" else {}
    out.update({
        "plan": lim.plan if lim else None,
        "requests_per_minute": lim.limit_per_min if lim else None,
        "requests_per_month": lim.quota_month if lim else None,
        "used_this_month": lim.used_month if lim else None,
        "key_from": "login" if how == "login" or not ctx.env.get(API_KEY_ENV) else "FLYITALYADSB_API_KEY",
        "email": ctx.email,
    })
    if out["plan"] == "free":
        out["paid_plans"] = "flyitalyadsb plans"
    if how == "login" and ctx.creds.fallback:
        out["saved_in"] = str(ctx.creds.path)
        out["note"] = ("the config folder is read-only here, so the login is saved in the temp folder: "
                       "it lasts until that folder is cleared")
    return out


def cmd_whoami(ctx: Ctx, a: argparse.Namespace) -> Any:
    return _whoami(ctx)


def cmd_logout(ctx: Ctx, a: argparse.Namespace) -> Any:
    had = bool(ctx.creds.get("api_key") or ctx.creds.get("pending"))
    ctx.creds.update(api_key=None, pending=None)
    return {"status": "ok", "removed": had, "note": "the key itself still works: revoke it from "
            f"{SITE_URL}/data/api/account/ if it should stop"}


def _facts(ctx: Ctx) -> Dict[str, Any]:
    url = ctx.site_url + "/facts.json"
    status, _h, raw = _send(_opener(), "GET", url, {"User-Agent": f"{ctx.user_agent} {USER_AGENT}",
                                                    "Accept": "application/json"}, None, 30.0)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        data = None
    if status != 200 or not isinstance(data, dict):
        raise CliError("http-%d" % status, f"could not read the plans from {url}", retryable=True)
    return data


def cmd_plans(ctx: Ctx, a: argparse.Namespace) -> Any:
    facts = _facts(ctx)
    plans = [p for p in facts.get("plans") or [] if isinstance(p, dict)]
    usd = bool(a.usd)
    rows = []
    for p in plans:
        rows.append({
            "plan": p.get("id"),
            "price_month": p.get("price_usd_month" if usd else "price_eur_month"),
            "currency": "USD" if usd else "EUR",
            "requests_per_minute": p.get("requests_per_minute"),
            "requests_per_month": p.get("requests_per_month"),
            "max_radius_km": p.get("max_radius_km"),
            "worldwide": p.get("worldwide"),
            "observed_flights_days": p.get("observed_flights_days"),
            "watched_aircraft": p.get("watched_aircraft"),
            "commercial_use": p.get("commercial_use"),
        })
    return {"plans": rows, "prices": "before tax in EUR; in USD with no tax added for the United States (--usd)",
            "details": f"{SITE_URL}/data/api/#piani", "upgrade": "flyitalyadsb upgrade --plan <plan>"}


def cmd_upgrade(ctx: Ctx, a: argparse.Namespace) -> Any:
    email = (a.email or ctx.email or "").strip().lower()
    if not email:
        raise _usage("upgrade needs the account's email: --email, or log in first (flyitalyadsb login)")
    payload: Dict[str, Any] = {"email": email, "plan": a.plan, "lang": a.lang}
    if a.country:
        payload["country"] = a.country.upper()
    if a.confirm:
        payload["confirm_fit"] = True
    status, body = _site_post(ctx, "/billing/checkout", payload)
    if status == 200 and isinstance(body.get("url"), str):
        return {"status": "checkout", "plan": a.plan, "email": email, "url": body["url"],
                "tell_the_user": f"Open {body['url']} to pay for {a.plan}; the plan applies to the key of {email}. "
                                 "Nothing is charged until the payment is confirmed on that page."}
    if status == 409:
        raise CliError(str(body.get("code") or "plan-fit"), str(body.get("error") or "check the plan first"),
                       next_step=(f"show this to the user; if they still want {a.plan}: "
                                  f"flyitalyadsb upgrade --plan {a.plan} --confirm"),
                       details={k: v for k, v in body.items() if k not in ("error", "code")})
    raise CliError(str(body.get("code") or f"http-{status}"), str(body.get("error") or "checkout failed"),
                   retryable=status in (429, 502, 503), details={k: v for k, v in body.items() if k != "error"})


# --------------------------------------------------------------------- self-help


def _resource(name: str) -> str:
    from importlib import resources
    return (resources.files("flyitalyadsb") / name).read_text(encoding="utf-8")


def cmd_skill(ctx: Ctx, a: argparse.Namespace) -> Any:
    return _Text(_resource("SKILL.md"))


FIELDS: Tuple[Tuple[str, str], ...] = (
    ("hex", "24-bit ICAO address, lowercase hex; ~ in front = not an ICAO address (TIS-B)"),
    ("flight", "callsign as transmitted, padded with spaces (e.g. 'RYR55NU '); not always the ticket's flight number"),
    ("r", "registration (e.g. G-TTSI)"),
    ("t", "ICAO type designator (e.g. A20N)"),
    ("desc", "type description (full fields only)"),
    ("lat, lon", "position, degrees WGS84"),
    ("alt_baro", "barometric altitude, feet; the string 'ground' when on the ground"),
    ("alt_geom", "geometric (GNSS) altitude, feet"),
    ("gs", "ground speed, knots"),
    ("track", "track over ground, degrees true"),
    ("baro_rate", "vertical rate, feet per minute"),
    ("squawk", "Mode A code, 4 octal digits; 7500/7600/7700 = hijack/radio failure/emergency"),
    ("category", "emitter category (A1 light ... A5 heavy, B helicopter/glider, C ground)"),
    ("seen, seen_pos", "seconds since the last message / position, counted back from 'now'"),
    ("dbFlags", "bit 0 military, 1 interesting, 2 PIA, 3 LADD"),
    ("distance_km", "added by this CLI: distance from the point asked for (near)"),
    ("now", "Unix time the answer was built"),
    ("now_utc", "the same moment as now, ISO 8601 in UTC (added by the CLI)"),
)


def cmd_fields(ctx: Ctx, a: argparse.Namespace) -> Any:
    return {"fields": [{"name": n, "meaning": m} for n, m in FIELDS],
            "light": "default --fields: hex, flight, r, t, lat, lon, alt_baro, gs, track, squawk, seen_pos, "
                     "category, baro_rate, seen; --all-fields for everything",
            "docs": FIELDS_URL}


def cmd_version(ctx: Ctx, a: argparse.Namespace) -> Any:
    return {"version": __version__, "agent": ctx.agent, "python": sys.version.split()[0]}


class _Text(str):
    """A result printed as is (markdown), in every format."""


# ------------------------------------------------------------------------ parser


EXAMPLES = """examples:
  flyitalyadsb near 45.46 9.19 --radius 30          aircraft within 30 km of Milan, nearest first
  flyitalyadsb find RYR55NU EI-DCL 4ca7b5           by callsign, registration or ICAO address
  flyitalyadsb flights airport LIML --type departures
  flyitalyadsb history 4ca7b5 --day 2026-12-10      one day's track
  flyitalyadsb squawk 7700                          emergencies in the air now
  flyitalyadsb login --email you@example.com        a key for this computer (then: login --wait)
  flyitalyadsb whoami                               plan, limits and usage
  flyitalyadsb near 41.8 12.25 --show-request       also the equivalent curl, for your own code

The key: FLYITALYADSB_API_KEY, or the one saved by `login`. Output: JSON when an AI agent
runs this or stdout is not a terminal, a table otherwise (--format to choose).
Exit codes: 0 ok, 1 error (JSON on stderr: code, message, next), 2 usage, 4 login needed.
Docs: https://flyitalyadsb.com/data/api/docs/"""


class _Parser(argparse.ArgumentParser):
    """argparse, with its errors as a CliError (JSON for an agent) instead of exit 2 and text."""

    def error(self, message: str) -> NoReturn:
        raise CliError("usage", message, exit_code=EXIT_USAGE, next_step=f"{self.prog} --help")


def build_parser() -> Tuple[argparse.ArgumentParser, List[str]]:
    """The parser and the names of its commands."""
    names: List[str] = []
    common = _Parser(add_help=False)
    g = common.add_argument_group("output")
    g.add_argument("--format", choices=("auto", "json", "table", "jsonl", "csv"), default=argparse.SUPPRESS,
                   help="auto (default): JSON for agents and pipes, a table in a terminal")
    g.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="same as --format json")
    g.add_argument("--show-request", action="store_true", default=argparse.SUPPRESS,
                   help="add the API request(s) made, as URL and curl (the key stays an env variable)")

    lists = _Parser(add_help=False)
    lists.add_argument("--limit", type=_limit_arg, default=None, help=f"at most N results (default {DEFAULT_LIMIT})")
    lists.add_argument("--all", action="store_true", help="every result (can be large)")

    live = _Parser(add_help=False, parents=[lists])
    live.add_argument("--fields", help="comma-separated fields, or a preset (default: light)")
    live.add_argument("--all-fields", action="store_true", help="every field the API has")

    p = _Parser(prog="flyitalyadsb", parents=[common],
                                description="The FlyItalyADSB ADS-B API from the terminal: live aircraft worldwide, "
                                            "flights, history. For people and AI agents.",
                                epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=f"flyitalyadsb {__version__}")
    sub = p.add_subparsers(dest="command", metavar="<command>")

    def add(name: str, func: Callable[[Ctx, argparse.Namespace], Any], help_text: str,
            parents: Sequence[_Parser] = ()) -> _Parser:
        sp = sub.add_parser(name, help=help_text, description=help_text, parents=[common, *parents])
        sp.set_defaults(func=func)
        names.append(name)
        return sp

    sp = add("near", cmd_near, "aircraft around a point now, nearest first", [live])
    sp.add_argument("lat")
    sp.add_argument("lon")
    sp.add_argument("--radius", default="25", help="km (default 25; Free up to 500, Starter 1000, Pro any)")
    sp = add("box", cmd_box, "aircraft in a lat/lon box now", [live])
    for n in ("south", "north", "west", "east"):
        sp.add_argument(n)
    add("mil", _simple_list("/mil"), "military aircraft in the air now", [live])
    add("pia", _simple_list("/pia"), "aircraft with a Privacy ICAO Address now", [live])
    add("ladd", _simple_list("/ladd"), "LADD aircraft now", [live])
    sp = add("squawk", cmd_squawk, "aircraft squawking a code now (7700 emergency, 7600, 7500)", [live])
    sp.add_argument("code")
    sp = add("type", cmd_type, "aircraft of an ICAO type in the air now (A320, B738, ...)", [live])
    sp.add_argument("designator")
    sp = add("find", cmd_find, "aircraft in the air now by callsign, registration or ICAO address", [live])
    sp.add_argument("values", nargs="+", metavar="value")
    sp.add_argument("--by", choices=("icao", "reg", "callsign"), help="all values are of this kind: one request")
    sp = add("history", cmd_history, "an aircraft's days with a track, or one day's track")
    sp.add_argument("icao")
    sp.add_argument("--day", help="YYYY-MM-DD (UTC): that day's track")
    sp.add_argument("--since", help="with --day: only points after this time")
    sp = add("profile", cmd_profile, "one aircraft: identity, live status, history, links")
    sp.add_argument("icao")
    sp = add("flights", cmd_flights, "observed flights: by callsign, icao, reg, airport or route", [lists])
    sp.add_argument("kind", choices=("callsign", "icao", "reg", "airport", "route"))
    sp.add_argument("values", nargs="+", metavar="value")
    sp.add_argument("--days", help="callsign/route: how many days back")
    sp.add_argument("--from", dest="since", help="icao/reg: from this time")
    sp.add_argument("--to", dest="until", help="icao/reg: up to this time")
    sp.add_argument("--type", choices=("departures", "arrivals"), help="airport: departures or arrivals")
    sp.add_argument("--date", help="airport: YYYY-MM-DD (UTC)")
    sp.add_argument("--around", help="route: HH:MM (UTC) the flight usually leaves")
    sp.add_argument("--window", help="route: minutes around --around")
    sp = add("overflights", cmd_overflights, "what flew over a place between two times (Starter and up)", [lists])
    sp.add_argument("lat")
    sp.add_argument("lon")
    sp.add_argument("--radius", default="5", help="km (default 5; Starter up to 10, Pro 50)")
    sp.add_argument("--from", dest="since", required=True, help="ISO 8601 or Unix seconds")
    sp.add_argument("--to", dest="until", required=True, help="ISO 8601 or Unix seconds")
    sp.add_argument("--max-alt-ft", help="only below this altitude")
    sp = add("events", cmd_events, "emergencies, military and notable aircraft seen in an area (Starter and up)",
             [lists])
    sp.add_argument("lat")
    sp.add_argument("lon")
    sp.add_argument("--radius", default="100", help="km (default 100)")
    sp.add_argument("--since", help="ISO 8601 or Unix seconds (default: 24 hours ago)")
    sp.add_argument("--until")
    sp.add_argument("--kinds", help="emergency,military,interesting")
    sp = add("runway", cmd_runway, "the runway in use at an airport (Starter and up)")
    sp.add_argument("airport", help="ICAO code, e.g. LIML")
    sp = add("api", cmd_api, "any other endpoint, e.g. api GET /watch or api POST /webhooks --data '{...}'")
    sp.add_argument("method")
    sp.add_argument("path")
    sp.add_argument("--param", action="append", help="name=value query parameter (repeatable)")
    sp.add_argument("--data", help="JSON body for POST")
    sp.add_argument("--yes", action="store_true", help="confirm a POST that removes something")

    sp = add("login", cmd_login, "get a key for this computer by email (the user confirms on a page)")
    sp.add_argument("--email", help="the user's email (ask them)")
    sp.add_argument("--wait", action="store_true", help="wait for the user's confirmation and save the key")
    sp.add_argument("--timeout", type=float, default=LOGIN_WAIT_S, help=f"--wait: seconds (default {LOGIN_WAIT_S:g})")
    sp.add_argument("--lang", choices=("en", "it"), default="en", help="language of the page and email")
    sp.add_argument("--key-stdin", action="store_true", help="save a key you already have, read from stdin")
    add("whoami", cmd_whoami, "plan, limits and this month's usage of the key (one request)")
    add("logout", cmd_logout, "forget the saved key on this computer")
    sp = add("plans", cmd_plans, "plans and prices")
    sp.add_argument("--usd", action="store_true", help="US prices in dollars")
    sp = add("upgrade", cmd_upgrade, "a checkout link for a paid plan, for the user to open (never pays)")
    sp.add_argument("--plan", required=True, choices=PAID_PLANS)
    sp.add_argument("--email", help="the account's email (default: the login's)")
    sp.add_argument("--country", help="billing country, ISO code (US: prices in dollars)")
    sp.add_argument("--lang", choices=("en", "it"), default="en")
    sp.add_argument("--confirm", action="store_true", help="proceed after a 'this plan may not fit' answer")
    add("fields", cmd_fields, "what the aircraft fields mean, with units")
    add("skill", cmd_skill, "print the agent skill (SKILL.md): how an AI agent should use this CLI")
    add("version", cmd_version, "the CLI's version")
    return p, names


def _limit_arg(text: str) -> int:
    try:
        n = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"--limit takes a whole number, not {text!r}") from None
    if not 1 <= n <= MAX_LIMIT:
        raise argparse.ArgumentTypeError(f"--limit is 1..{MAX_LIMIT} (or --all)")
    return n


# ------------------------------------------------------------------------ output


def _rows(result: Any) -> Optional[List[Dict[str, Any]]]:
    if isinstance(result, dict):
        for key in LIST_KEYS:
            items = result.get(key)
            if isinstance(items, list) and all(isinstance(x, dict) for x in items):
                return [dict(x) for x in items]
        if isinstance(result.get("plans"), list):
            return [dict(x) for x in result["plans"] if isinstance(x, dict)]
    return None


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value).strip()


_TABLE_COLUMNS = ("hex", "flight", "callsign", "r", "t", "alt_baro", "gs", "track", "squawk", "distance_km",
                  "from", "to", "first_seen", "last_seen", "plan", "price_month", "currency",
                  "requests_per_minute", "requests_per_month", "max_radius_km")


def _table(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "(none)"
    cols = [c for c in _TABLE_COLUMNS if any(c in r for r in rows)] or list(rows[0].keys())[:8]
    cells = [[_cell(r.get(c)) for c in cols] for r in rows]
    widths = [max(len(c), *(len(row[i]) for row in cells)) for i, c in enumerate(cols)]
    lines = ["  ".join(c.upper().ljust(w) for c, w in zip(cols, widths))]
    lines += ["  ".join(v.ljust(w) for v, w in zip(row, widths)) for row in cells]
    return "\n".join(lines)


def render(ctx: Ctx, result: Any) -> str:
    if isinstance(result, _Text):
        return str(result)
    if getattr(ctx.args, "show_request", False) and isinstance(result, dict):
        result = {**result, "requests": [{**r, "curl": _curl(r)} for r in ctx.requests]}
    fmt = ctx.format
    if fmt == "json":
        return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    rows = _rows(result)
    if fmt == "jsonl":
        if rows is None:
            return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        return "\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows)
    if fmt == "csv":
        if rows is None:
            raise _usage("--format csv needs a command that returns a list")
        buf = io.StringIO()
        cols: List[str] = []
        for r in rows:
            cols += [k for k in r if k not in cols]
        w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: _cell(v) for k, v in r.items()})
        return buf.getvalue().rstrip("\n")
    # table, for a person
    if rows is not None and isinstance(result, dict):
        head = {k: v for k, v in result.items() if not isinstance(v, (list, dict)) and k not in ("now", "now_utc")}
        top = "  ".join(f"{k}: {_cell(v)}" for k, v in head.items())
        text = (top + "\n" if top else "") + _table(rows)
        if result.get("truncated"):
            text += f"\n... {result.get('count')} of {result.get('total')} shown: --limit N or --all for more"
        if isinstance(result.get("requests"), list):
            text += "\n" + "\n".join(r["curl"] for r in result["requests"])
        return text
    return json.dumps(result, ensure_ascii=False, indent=2)


def _error_text(e: CliError) -> str:
    lines = [f"error ({e.code}): {e.message}"]
    if e.upgrade_to:
        lines.append(f"the {e.upgrade_to} plan would allow this: flyitalyadsb upgrade --plan {e.upgrade_to}")
    elif e.next_step:
        lines.append(f"next: {e.next_step}")
    if e.docs:
        lines.append(f"docs: {e.docs}")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None, *, env: Optional[Mapping[str, str]] = None,
         stdout: Any = None, stderr: Any = None) -> int:
    """Run the CLI; returns the exit code (the console script exits with it)."""
    env = dict(os.environ) if env is None else dict(env)
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    parser, names = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)
    agent = detect_agent(env)
    try:
        with redirect_stdout(out):  # --help and --version
            args = parser.parse_args(argv)
    except SystemExit as done:  # --help, --version
        return done.code if isinstance(done.code, int) else EXIT_OK
    except CliError as wrong:
        tty = bool(getattr(out, "isatty", lambda: False)()) and not agent
        err.write((_error_text(wrong) if tty else json.dumps(wrong.as_json(), separators=(",", ":"))) + "\n")
        return wrong.exit_code
    if not getattr(args, "command", None):
        out.write(parser.format_help() if not agent else json.dumps(
            {"commands": names, "help": "flyitalyadsb <command> --help", "skill": "flyitalyadsb skill"}) + "\n")
        return EXIT_OK
    ctx = Ctx(args, env, out, err)
    try:
        result = args.func(ctx, args)
        text = render(ctx, result)
        out.write(text + ("\n" if not text.endswith("\n") else ""))
        return EXIT_OK
    except KeyboardInterrupt:
        return EXIT_INTERRUPTED
    except Exception as exc:  # every error leaves as one JSON document (or text for a person)
        try:
            failure = _from_exception(exc, env, ctx.email)
        except Exception:
            failure = CliError("internal", f"{type(exc).__name__}: {exc}",
                               next_step="report it at https://github.com/flyitalyadsb/adsb-api/issues")
        if ctx.human:
            err.write(_error_text(failure) + "\n")
        else:
            err.write(json.dumps(failure.as_json(), ensure_ascii=False, separators=(",", ":")) + "\n")
        return failure.exit_code


def run() -> NoReturn:
    """The console script."""
    sys.exit(main())


if __name__ == "__main__":
    run()
