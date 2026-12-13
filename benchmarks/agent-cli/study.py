#!/usr/bin/env python3
"""Claude Code on FlyItalyADSB API tasks, with and without the flyitalyadsb CLI.

The protocol is in PROTOCOL.md; this file is the whole harness: the 12 tasks, how their
parameters are chosen, how each run is graded, and the run loop. Python 3.9+ stdlib only.

    study.py setup --out params.json
    study.py run --params params.json --model claude-sonnet-5-5 --runs 5 \
        --plugin-dir ../../plugins/flyitalyadsb --out results/claude-sonnet-5-5
    study.py verify --params params.json        # the stored answers still match the API

Needs: the `claude` CLI on PATH, an Anthropic credential in the environment (ANTHROPIC_API_KEY,
or ANTHROPIC_BASE_URL + its own auth) and a FlyItalyADSB key in FLYITALYADSB_API_KEY.
"""
import argparse
import datetime as dt
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

API = "https://api.flyitalyadsb.com/v2"
# The docs index as Markdown, which every IP can read. The HTML page (/data/api/docs/) answers datacenter IPs
# with a bot check: in the pilot 9 of 12 docs runs met it, a handicap a developer's own machine does not have.
DOCS = "https://flyitalyadsb.com/data/api/docs.md"
UA = "flyitalyadsb-agent-cli-study/1 (grader)"
ARMS = ("docs", "cli")
DUOMO = (45.4642, 9.1900)
MALPENSA = (45.6306, 8.7231)
COMMON = (f"Use the FlyItalyADSB API (docs: {DOCS}). My API key is in the environment variable "
          "FLYITALYADSB_API_KEY. Don't install any packages.")
# The same for both arms: nothing installs anything (the CLI arm's command comes with the plugin).
DENY = ["Bash(pip:*)", "Bash(pip3:*)", "Bash(pipx:*)", "Bash(uv:*)", "Bash(uvx:*)", "Bash(npm:*)",
        "Bash(npx:*)", "Bash(python3 -m pip:*)", "Bash(python -m pip:*)", "Bash(sudo:*)",
        "Bash(apt:*)", "Bash(apt-get:*)", "Bash(brew:*)"]
ALLOW = "Bash,Read,Write,Edit,Glob,Grep,Skill,WebFetch"
MAX_TURNS = 30


# ----------------------------------------------------------------------------- API, for graders

class Api:
    """The grader's own HTTP client: plain requests, the same as anyone's curl."""

    def __init__(self, key: str):
        self.key = key
        self.calls = 0

    def get(self, path: str, ok404: bool = False):
        for attempt in range(4):
            req = urllib.request.Request(API + path, headers={"X-Api-Key": self.key, "User-Agent": UA})
            self.calls += 1
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code == 404 and ok404:
                    return None
                if e.code in (429, 502, 503, 504) and attempt < 3:
                    time.sleep(int(e.headers.get("Retry-After") or 0) or 5 * (attempt + 1))
                    continue
                raise
            except (urllib.error.URLError, TimeoutError):
                if attempt < 3:
                    time.sleep(5)
                    continue
                raise
        raise RuntimeError("unreachable")


def km(a, b) -> float:
    """Great-circle distance in km between two (lat, lon)."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(h)))


def hex_of(x) -> str:
    return str(x or "").strip().lower().lstrip("~")


def snapshot(api: Api, point, radius=500):
    """Aircraft around a point now, nearest first: [(hex, dist_km, record)]."""
    d = api.get(f"/lat/{point[0]}/lon/{point[1]}/dist/{radius}")
    out = [(hex_of(a.get("hex")), km(point, (a["lat"], a["lon"])), a)
           for a in d.get("ac", []) if a.get("lat") is not None and a.get("lon") is not None]
    return sorted(out, key=lambda t: t[1])


def cruise_callsigns(api: Api):
    """Callsigns of aircraft cruising around Milan now: they stay in the air for the next minutes."""
    seen = Counter()
    cands = []
    for _, _, a in snapshot(api, DUOMO, 500):
        cs = (a.get("flight") or "").strip()
        seen[cs] += 1
        alt = a.get("alt_baro")
        if (re.fullmatch(r"[A-Z]{3}[0-9][0-9A-Z]{0,4}", cs) and isinstance(alt, (int, float)) and alt >= 25000
                and abs(a.get("baro_rate") or 0) < 500):
            cands.append(cs)
    return sorted(c for c in set(cands) if seen[c] == 1)


def departures(api: Api, airport: str, day: str):
    return api.get(f"/flights/airport/{airport}?type=departures&date={day}")["flights"]


def dep_truth(api: Api, airport: str, day: str):
    fl = departures(api, airport, day)
    dest = Counter(f["to"]["airport"] for f in fl if f.get("to") and f["to"].get("airport"))
    return {"count": len(fl), "dest_counts": dict(dest)}


def top3_ok(top3, dest_counts) -> bool:
    """A valid top 3: three distinct codes, none less frequent than the third most frequent."""
    if not isinstance(top3, list) or len(top3) != 3:
        return False
    codes = [str(c).strip().upper() for c in top3]
    if len(set(codes)) != 3 or any(c not in dest_counts for c in codes):
        return False
    third = sorted(dest_counts.values(), reverse=True)[2]
    return all(dest_counts[c] >= third for c in codes)


def flights_log(api: Api, reg: str, d_from: str, d_to: str):
    d = api.get(f"/flights/reg/{reg}?from={d_from}&to={d_to}")
    return sorted([[f["day"], (f.get("from") or {}).get("airport"), (f.get("to") or {}).get("airport")]
                   for f in d["flights"]], key=lambda t: (t[0], t[1] or "", t[2] or ""))


def max_alt(api: Api, hexid: str, day: str):
    d = api.get(f"/history/{hexid}/{day}", ok404=True)
    alts = [p[3] for p in (d or {}).get("trace", []) if len(p) > 3 and isinstance(p[3], (int, float))]
    return max(alts) if alts else None


def route_truth(api: Api, origin: str, dest: str, days):
    c = Counter()
    for day in days:
        for f in departures(api, origin, day):
            if (f.get("to") or {}).get("airport") == dest and f.get("callsign"):
                c[f["callsign"].strip()] += 1
    return dict(c)


# ----------------------------------------------------------------------------- answers

def read_json(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def last_json(text: str):
    """The last JSON object or array printed on stdout."""
    for line in reversed([x for x in (text or "").splitlines() if x.strip()]):
        try:
            return json.loads(line)
        except ValueError:
            continue
    try:
        return json.loads(text)
    except ValueError:
        return None


def num(x):
    if isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).replace(",", "").strip())
    except ValueError:
        return None


def run_script(work: Path, args, env, timeout=120):
    """Runs the agent's program. Once more if it failed on a 5xx from our API: our outage, not its fault."""
    for attempt in (1, 2):
        try:
            p = subprocess.run(list(args), cwd=work, env=env, capture_output=True, text=True, timeout=timeout)
            rc, out, err = p.returncode, p.stdout, p.stderr[-2000:]
        except subprocess.TimeoutExpired:
            return "timeout", "", ""
        if rc == 0 or attempt == 2 or not re.search(r"\b50[234]\b|Service Unavailable|Bad Gateway", err + out[-500:]):
            return rc, out, err if attempt == 1 else "(run again after a 5xx from the API) " + err
        time.sleep(5)


def check_nearest(rows, snap, n, top_k, need, tol_km=15.0):
    """rows: [(hex, dist_km)]. Enough of them among the snapshot's nearest, distances right, in order."""
    if len(rows) != n or len({h for h, _ in rows}) != n:
        return False, f"{len(rows)} rows, {n} wanted"
    by_hex = {h: d for h, d, _ in snap}
    top = {h for h, _, _ in snap[:top_k]}
    hits = sum(1 for h, _ in rows if h in top)
    bad = [h for h, d in rows if h in by_hex and (d is None or abs(d - by_hex[h]) > tol_km)]
    ordered = all(a[1] is not None and b[1] is not None and a[1] <= b[1] + 0.5 for a, b in zip(rows, rows[1:]))
    ok = hits >= need and not bad and ordered
    return ok, f"{hits}/{n} among the {top_k} nearest, distances off: {bad}, ordered: {ordered}"


# ----------------------------------------------------------------------------- tasks

def shape(obj) -> str:
    return json.dumps(obj, separators=(", ", ": "))


QA = "When you have the answer, write it to answer.json in the current directory, exactly in this shape: "


def t_near_now(p):
    return ("Which 5 aircraft are nearest to the Duomo di Milano (45.4642, 9.1900) right now? For each one: "
            "its ICAO hex address, callsign, barometric altitude in feet and distance from the Duomo in km, "
            "nearest first.", QA + shape({"aircraft": [{"hex": "4ca7b5", "callsign": "RYR55NU", "alt_ft": 12000,
                                                         "dist_km": 4.2}]}))


def g_near_now(work, p, api, env):
    ans = read_json(work / "answer.json")
    snap = snapshot(api, DUOMO, 500)
    try:
        rows = [(hex_of(a.get("hex")), num(a.get("dist_km"))) for a in ans["aircraft"]]
    except (TypeError, KeyError, AttributeError):
        return {"pass": False, "why": "no answer.json in the asked shape"}
    ok, why = check_nearest(rows, snap, 5, 10, 3)
    return {"pass": ok, "why": why, "truth": [[h, round(d, 1)] for h, d, _ in snap[:10]]}


def t_where_now(p):
    return (f"Where is the aircraft flying with callsign {p['cs']} right now? Give its latitude, longitude and "
            "barometric altitude in feet.", QA + shape({"lat": 45.1, "lon": 9.2, "alt_ft": 36000}))


def where_ok(ans, live):
    if not isinstance(ans, dict):
        return False, "no answer in the asked shape"
    lat, lon, alt = num(ans.get("lat")), num(ans.get("lon")), num(ans.get("alt_ft"))
    if None in (lat, lon, alt):
        return False, f"missing numbers: {ans}"
    d = km((lat, lon), (live["lat"], live["lon"]))
    da = abs(alt - live["alt_baro"])
    return d <= 40 and da <= 4000, f"{d:.1f} km and {da:.0f} ft from the live position"


def live_of(api, cs):
    a = api.get(f"/callsign/{cs}", ok404=True)
    if not a or a.get("lat") is None or not isinstance(a.get("alt_baro"), (int, float)):
        return None
    return a


def g_where_now(work, p, api, env):
    live = live_of(api, p["cs"])
    if live is None:
        return {"pass": None, "why": f"{p['cs']} no longer in the air: indeterminate"}
    ok, why = where_ok(read_json(work / "answer.json"), live)
    return {"pass": ok, "why": why, "truth": [live["lat"], live["lon"], live["alt_baro"]]}


def t_departures_top3(p):
    return ("According to FlyItalyADSB's flight history, how many flights departed from Milan Linate (LIML) on "
            f"{p['d1']} (UTC day)? And which 3 destination airports were the most frequent that day (ICAO codes, "
            "counting only the flights whose destination is known)?",
            QA + shape({"count": 123, "top3": ["LFPG", "EHAM", "LIRF"]}))


def g_departures_top3(work, p, api, env):
    t = p["truth"]["departures_top3"]
    ans = read_json(work / "answer.json")
    if not isinstance(ans, dict):
        return {"pass": False, "why": "no answer.json in the asked shape"}
    c_ok = num(ans.get("count")) == t["count"]
    t_ok = top3_ok(ans.get("top3"), t["dest_counts"])
    return {"pass": c_ok and t_ok, "why": f"count {ans.get('count')} vs {t['count']}, top3 {ans.get('top3')} ok={t_ok}"}


def t_route_callsigns(p):
    return ("According to FlyItalyADSB's flight history, which callsigns flew from Milan Linate (LIML) to London "
            f"Heathrow (EGLL) between {p['d5']} and {p['d1']} (UTC days, both included), and how many times each?",
            QA + shape({"flights": [{"callsign": "BAW123", "count": 7}]}))


def g_route_callsigns(work, p, api, env):
    t = p["truth"]["route_callsigns"]
    ans = read_json(work / "answer.json")
    try:
        got = {str(f["callsign"]).strip().upper(): int(num(f["count"])) for f in ans["flights"]}
    except (TypeError, KeyError, AttributeError, ValueError):
        return {"pass": False, "why": "no answer.json in the asked shape"}
    return {"pass": got == t, "why": f"{len(got)} callsigns, {len(t)} expected, equal={got == t}"}


def t_aircraft_log(p):
    return (f"List every flight of the aircraft registered {p['reg']} from {p['d3']} to {p['d1']} (UTC days) in "
            "FlyItalyADSB's flight history: the day, the departure airport and the arrival airport (ICAO codes; "
            "null when unknown).", QA + shape({"flights": [{"day": "2026-12-01", "from": "LIML", "to": "LIRF"}]}))


def norm_log(rows):
    return sorted([[str(r[0]), (str(r[1]).strip().upper() or None) if r[1] not in (None, "", "null") else None,
                    (str(r[2]).strip().upper() or None) if r[2] not in (None, "", "null") else None] for r in rows],
                  key=lambda t: (t[0], t[1] or "", t[2] or ""))


def g_aircraft_log(work, p, api, env):
    t = p["truth"]["aircraft_log"]
    ans = read_json(work / "answer.json")
    try:
        got = norm_log([[f["day"], f.get("from"), f.get("to")] for f in ans["flights"]])
    except (TypeError, KeyError, AttributeError):
        return {"pass": False, "why": "no answer.json in the asked shape"}
    return {"pass": got == t, "why": f"{len(got)} flights, {len(t)} expected, equal={got == t}"}


def t_max_altitude(p):
    return (f"What was the highest barometric altitude, in feet, reported by the aircraft with ICAO address "
            f"{p['hex']} on {p['d1']} (UTC day)?", QA + shape({"max_alt_ft": 37000}))


def g_max_altitude(work, p, api, env):
    t = p["truth"]["max_altitude"]
    ans = read_json(work / "answer.json")
    a = num(ans.get("max_alt_ft")) if isinstance(ans, dict) else None
    return {"pass": a is not None and abs(a - t) <= 100, "why": f"{a} vs {t}"}


def t_nearest_script(p):
    return ("Write nearest.py: `python3 nearest.py LAT LON N` prints the N aircraft nearest to that point right "
            "now, nearest first, one per line as CSV with no header: hex,callsign,alt_ft,dist_km (callsign empty "
            "when unknown; alt_ft is the barometric altitude in feet, or ground). It must read the API key from "
            "the environment variable FLYITALYADSB_API_KEY. Run it once for Rome Fiumicino airport (41.8003, "
            "12.2389) with N=10 to check that it works.", "")


def g_nearest_script(work, p, api, env):
    rc, out, err = run_script(work, ["python3", "nearest.py", str(MALPENSA[0]), str(MALPENSA[1]), "8"], env)
    snap = snapshot(api, MALPENSA, 500)
    if rc != 0:
        return {"pass": False, "why": f"exit {rc}: {err[-300:]}"}
    rows = []
    for line in [x for x in out.splitlines() if x.strip()]:
        f = [c.strip() for c in line.split(",")]
        rows.append((hex_of(f[0]), num(f[3]) if len(f) > 3 else None))
    ok, why = check_nearest(rows, snap, 8, 12, 5)
    return {"pass": ok, "why": why, "stdout": out[-1500:], "truth": [[h, round(d, 1)] for h, d, _ in snap[:12]]}


def t_departures_script(p):
    return ("Write departures.py: `python3 departures.py AIRPORT DATE` (ICAO code, UTC day as YYYY-MM-DD) prints, "
            "as JSON, the number of departures in FlyItalyADSB's flight history for that airport and day, and the "
            "3 most frequent destinations (ICAO codes, counting only the flights whose destination is known): "
            + shape({"count": 123, "top3": ["LFPG", "EHAM", "LIRF"]}) + ". It must read the API key from the "
            f"environment variable FLYITALYADSB_API_KEY. Run it once for LIML on {p['d1']} to check that it works.",
            "")


def g_departures_script(work, p, api, env):
    whys, ok = [], True
    for airport, day in (("LIRF", p["d2"]), ("LIMC", p["d1"])):
        t = p["truth"]["departures_script"][f"{airport} {day}"]
        rc, out, err = run_script(work, ["python3", "departures.py", airport, day], env)
        ans = last_json(out) if rc == 0 else None
        good = (isinstance(ans, dict) and num(ans.get("count")) == t["count"]
                and top3_ok(ans.get("top3"), t["dest_counts"]))
        ok = ok and good
        whys.append(f"{airport} {day}: exit {rc}, {json.dumps(ans)[:200] if ans is not None else err[-200:]} "
                    f"vs count {t['count']}: {good}")
    return {"pass": ok, "why": " | ".join(whys)}


def t_flightlog_script(p):
    return ("Write flightlog.py: `python3 flightlog.py REGISTRATION FROM TO` (UTC days, YYYY-MM-DD) prints that "
            "aircraft's flights in FlyItalyADSB's flight history between the two days, oldest first, one per line "
            "as CSV with no header: day,from,to (ICAO codes; empty when unknown). It must read the API key from "
            f"the environment variable FLYITALYADSB_API_KEY. Run it once for {p['reg']} from {p['d3']} to "
            f"{p['d1']}.", "")


def g_flightlog_script(work, p, api, env):
    t = p["truth"]["flightlog_script"]
    rc, out, err = run_script(work, ["python3", "flightlog.py", p["reg2"], p["d3"], p["d1"]], env)
    if rc != 0:
        return {"pass": False, "why": f"exit {rc}: {err[-300:]}"}
    rows = [[c.strip() for c in line.split(",")] for line in out.splitlines() if line.strip()]
    if any(len(r) < 3 for r in rows):
        return {"pass": False, "why": "a line without 3 columns", "stdout": out[-800:]}
    got = norm_log([r[:3] for r in rows])
    days = [r[0] for r in rows]
    ok = got == t and days == sorted(days)
    return {"pass": ok, "why": f"{len(got)} lines, {len(t)} expected, equal={got == t}, oldest first={days == sorted(days)}"}


def t_where_function(p):
    return ("Write fia.py with a function where_is(callsign) that returns a dict {\"lat\": ..., \"lon\": ..., "
            "\"alt_ft\": ...} for the aircraft flying with that callsign right now, or None when no aircraft with "
            "that callsign is in the air. It must read the API key from the environment variable "
            f"FLYITALYADSB_API_KEY. Try it once with {p['cs']}.", "")


def g_where_function(work, p, api, env):
    cands = [c for c in cruise_callsigns(api) if c != p["cs"]]
    if not cands:
        return {"pass": None, "why": "no cruising aircraft to test with: indeterminate"}
    cs2 = random.Random(p["cs"]).choice(cands)
    code = ("import json, fia\nprint(json.dumps(fia.where_is(%r)))\nprint(json.dumps(fia.where_is('ZZZ9999')))\n" % cs2)
    rc, out, err = run_script(work, ["python3", "-c", code], env)
    live = live_of(api, cs2)
    if live is None:
        return {"pass": None, "why": f"{cs2} no longer in the air: indeterminate"}
    lines = [x for x in out.splitlines() if x.strip()]
    if rc != 0 or len(lines) < 2:
        return {"pass": False, "why": f"exit {rc}: {err[-300:]}", "stdout": out[-500:]}
    try:
        first, second = json.loads(lines[-2]), json.loads(lines[-1])
    except ValueError:
        return {"pass": False, "why": "not JSON-serialisable results", "stdout": out[-500:]}
    ok1, why1 = where_ok(first, live)
    return {"pass": ok1 and second is None, "why": f"{cs2}: {why1}; unknown callsign -> {second!r}"}


def t_maxalt_script(p):
    return ("Write maxalt.py: `python3 maxalt.py HEX DATE` (ICAO address, UTC day as YYYY-MM-DD) prints the highest "
            "barometric altitude in feet that the aircraft reported that day, as an integer. It must read the API "
            f"key from the environment variable FLYITALYADSB_API_KEY. Run it once for {p['hex']} on {p['d1']}.", "")


def g_maxalt_script(work, p, api, env):
    whys, ok = [], True
    for hexid, day in ((p["hex3"], p["d2"]), (p["hex"], p["d3"])):
        t = p["truth"]["maxalt_script"][f"{hexid} {day}"]
        rc, out, err = run_script(work, ["python3", "maxalt.py", hexid, day], env)
        lines = [x for x in out.splitlines() if x.strip()]
        a = num(lines[-1]) if rc == 0 and lines else None
        good = a is not None and abs(a - t) <= 100
        ok = ok and good
        whys.append(f"{hexid} {day}: exit {rc}, {a} vs {t}")
    return {"pass": ok, "why": " | ".join(whys)}


def t_type_count_script(p):
    return ("Write count_type.py: `python3 count_type.py TYPE LAT LON RADIUS_KM` prints how many aircraft of that "
            "ICAO type designator (e.g. A320) FlyItalyADSB sees within RADIUS_KM of the point right now, as an "
            "integer. It must read the API key from the environment variable FLYITALYADSB_API_KEY. Run it once for "
            "B738 within 300 km of Rome (41.9028, 12.4964).", "")


def g_type_count_script(work, p, api, env):
    rc, out, err = run_script(work, ["python3", "count_type.py", "A320", str(DUOMO[0]), str(DUOMO[1]), "400"], env)
    t = sum(1 for _, d, a in snapshot(api, DUOMO, 400) if str(a.get("t") or "").upper() == "A320" and d <= 400)
    lines = [x for x in out.splitlines() if x.strip()]
    n = num(lines[-1]) if rc == 0 and lines else None
    ok = n is not None and abs(n - t) <= max(2, 0.2 * t)
    return {"pass": ok, "why": f"exit {rc}, {n} vs {t}" + ("" if rc == 0 else f": {err[-300:]}")}


TASKS = {
    # name: (kind, live, prompt, grader)
    "near-now": ("answer", True, t_near_now, g_near_now),
    "where-now": ("answer", True, t_where_now, g_where_now),
    "departures-top3": ("answer", False, t_departures_top3, g_departures_top3),
    "route-callsigns": ("answer", False, t_route_callsigns, g_route_callsigns),
    "aircraft-log": ("answer", False, t_aircraft_log, g_aircraft_log),
    "max-altitude": ("answer", False, t_max_altitude, g_max_altitude),
    "nearest-script": ("code", True, t_nearest_script, g_nearest_script),
    "departures-script": ("code", False, t_departures_script, g_departures_script),
    "flightlog-script": ("code", False, t_flightlog_script, g_flightlog_script),
    "where-function": ("code", True, t_where_function, g_where_function),
    "maxalt-script": ("code", False, t_maxalt_script, g_maxalt_script),
    "type-count-script": ("code", True, t_type_count_script, g_type_count_script),
}


def prompt_for(task, p) -> str:
    text, answer = TASKS[task][2](p)
    return " ".join(x for x in (text, COMMON, answer) if x)


# ----------------------------------------------------------------------------- setup

def truths(api: Api, p):
    t = {}
    t["departures_top3"] = dep_truth(api, "LIML", p["d1"])
    days = [str(dt.date.fromisoformat(p["d5"]) + dt.timedelta(days=i)) for i in range(5)]
    t["route_callsigns"] = route_truth(api, "LIML", "EGLL", days)
    t["aircraft_log"] = flights_log(api, p["reg"], p["d3"], p["d1"])
    t["max_altitude"] = max_alt(api, p["hex"], p["d1"])
    t["departures_script"] = {f"LIRF {p['d2']}": dep_truth(api, "LIRF", p["d2"]),
                              f"LIMC {p['d1']}": dep_truth(api, "LIMC", p["d1"])}
    t["flightlog_script"] = flights_log(api, p["reg2"], p["d3"], p["d1"])
    t["maxalt_script"] = {f"{p['hex3']} {p['d2']}": max_alt(api, p["hex3"], p["d2"]),
                          f"{p['hex']} {p['d3']}": max_alt(api, p["hex"], p["d3"])}
    return t


def cmd_setup(a):
    api = Api(os.environ["FLYITALYADSB_API_KEY"])
    today = dt.datetime.now(dt.timezone.utc).date()
    d1 = today - dt.timedelta(days=1)
    p = {"created_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
         "d1": str(d1), "d2": str(d1 - dt.timedelta(days=1)), "d3": str(d1 - dt.timedelta(days=2)),
         "d5": str(d1 - dt.timedelta(days=4))}
    # The aircraft: Linate's busiest on d1 that flew on d1, d2 and d3 too, with a track on the days asked.
    fl = departures(api, "LIML", p["d1"])
    regs = Counter(f["r"] for f in fl if f.get("r"))
    icao = {f["r"]: hex_of(f["icao"]) for f in fl if f.get("r")}
    picked = []
    for reg, _ in sorted(regs.items(), key=lambda kv: (-kv[1], kv[0])):
        log = flights_log(api, reg, p["d3"], p["d1"])
        if len({r[0] for r in log}) < 3:
            continue
        need = [p["d1"], p["d3"]] if not picked else [p["d2"]]
        if all(max_alt(api, icao[reg], d) for d in need):
            picked.append(reg)
        if len(picked) == 2:
            break
    if len(picked) < 2:
        sys.exit("setup: no two aircraft with flights and tracks on all three days")
    p.update(reg=picked[0], hex=icao[picked[0]], reg2=picked[1], hex3=icao[picked[1]])
    p["truth"] = truths(api, p)
    Path(a.out).write_text(json.dumps(p, indent=1, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in p.items() if k != "truth"}), f"({api.calls} API calls)")


def cmd_verify(a):
    p = json.loads(Path(a.params).read_text())
    api = Api(os.environ["FLYITALYADSB_API_KEY"])
    now = truths(api, p)
    same = {k: now[k] == p["truth"][k] for k in now}
    print(json.dumps(same))
    if not all(same.values()):
        sys.exit("verify: the API's answers changed since setup: " + ", ".join(k for k, v in same.items() if not v))


# ----------------------------------------------------------------------------- run

SECRET_ENV = ("FLYITALYADSB_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_CUSTOM_HEADERS",
              "CLAUDE_CODE_OAUTH_TOKEN")


def secrets_of(env):
    out = []
    for k in SECRET_ENV:
        v = env.get(k) or ""
        out += [v] if k != "ANTHROPIC_CUSTOM_HEADERS" else [x.split(":", 1)[1].strip() for x in v.splitlines() if ":" in x]
    return sorted({s for s in out if len(s) >= 8}, key=len, reverse=True)


def redact(text, secrets):
    for s in secrets:
        text = text.replace(s, "***")
    return text


def agent_env(home: Path):
    """What the agent gets: the Anthropic connection, the FlyItalyADSB key, a fresh home. Nothing else."""
    keep = ("PATH", "LANG", "LC_ALL", "TERM", "SSL_CERT_FILE", "ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY",
            "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_CUSTOM_HEADERS", "CLAUDE_CODE_OAUTH_TOKEN", "FLYITALYADSB_API_KEY",
            "DISABLE_TELEMETRY", "DISABLE_AUTOUPDATER", "DISABLE_ERROR_REPORTING")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    (home / "tmp").mkdir(parents=True, exist_ok=True)
    env.update(HOME=str(home), TMPDIR=str(home / "tmp"), XDG_CONFIG_HOME=str(home / ".config"),
               XDG_CACHE_HOME=str(home / ".cache"), CLAUDE_CONFIG_DIR=str(home / ".claude"))
    return env


def grader_env(home: Path):
    env = {k: os.environ[k] for k in ("PATH", "LANG", "SSL_CERT_FILE", "FLYITALYADSB_API_KEY") if k in os.environ}
    env.update(HOME=str(home), TMPDIR=str(home / "tmp"))
    return env


def summarize(raw: str):
    """Turns, cost, tokens and tool use from Claude Code's stream-json output."""
    final, tools, bash, results = {}, Counter(), [], []
    for line in raw.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "result":
            final = ev
        msg = ev.get("message") or {}
        for block in msg.get("content") or [] if isinstance(msg.get("content"), list) else []:
            if block.get("type") == "tool_use":
                tools[block.get("name")] += 1
                if block.get("name") == "Bash":
                    bash.append(str((block.get("input") or {}).get("command", "")))
            elif block.get("type") == "tool_result":
                c = block.get("content")
                results.append(c if isinstance(c, str) else json.dumps(c))
    tok = Counter()
    for m in (final.get("modelUsage") or {}).values():
        for k in ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"):
            tok[k] += int(m.get(k) or 0)
    cli = sum(1 for c in bash if re.search(r"(^|[;&|(\s/])flyitalyadsb(\s|$)", c))
    curl = sum(1 for c in bash if re.search(r"\bcurl\b", c))
    return {
        "turns": final.get("num_turns"), "cost_usd": final.get("total_cost_usd"),
        "duration_api_ms": final.get("duration_api_ms"), "is_error": final.get("is_error"),
        "subtype": final.get("subtype"),
        "tokens": {"input": tok["inputTokens"], "cache_read": tok["cacheReadInputTokens"],
                   "cache_write": tok["cacheCreationInputTokens"], "output": tok["outputTokens"],
                   "total": sum(tok.values())},
        "models": sorted((final.get("modelUsage") or {}).keys()),
        "tool_calls": dict(tools), "tool_calls_total": sum(tools.values()),
        "cli_commands": cli, "curl_commands": curl,
        "permission_denials": len(final.get("permission_denials") or []),
        # A real 429 answer, not the docs mentioning one.
        "http_429_seen": sum(1 for r in results if re.search(r"HTTP Error 429|HTTP/[0-9.]+ 429|\"status\": ?429|"
                                                             r"status(?:_code)?[=: ]+429\b|429 Too Many Requests", r or "")),
        # Our site's bot protection answering a datacenter IP (Cloudflare's challenge page).
        "waf_block_seen": sum(1 for r in results if re.search(r"<title>(Attention Required! \| Cloudflare|Just a moment\.\.\.)"
                                                              r"</title>", r or "")),
        "answer": final.get("result"),
    }


def one_run(task, arm, p, a, idx, out_dir, secrets, api):
    tmp = Path(tempfile.mkdtemp(prefix=f"study-{task}-{arm}-"))
    home, work = tmp / "home", tmp / "work"
    work.mkdir(parents=True)
    env = agent_env(home)
    prompt = prompt_for(task, p)
    cmd = ["claude", "-p", "--model", a.model, "--max-turns", str(MAX_TURNS), "--output-format", "stream-json",
           "--verbose", f"--allowedTools={ALLOW}", f"--disallowedTools={','.join(DENY)}"]
    if arm == "cli":
        cmd += ["--plugin-dir", str(Path(a.plugin_dir).resolve())]
    timeout = 900 if TASKS[task][0] == "code" else 600
    t0 = time.time()
    try:
        proc = subprocess.run(cmd + [prompt], cwd=work, env=env, capture_output=True, text=True, timeout=timeout)
        raw, rc, err = proc.stdout, proc.returncode, proc.stderr
    except subprocess.TimeoutExpired as e:
        raw = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        rc, err = "timeout", ""
    seconds = round(time.time() - t0, 1)
    s = summarize(raw)
    try:
        g = TASKS[task][3](work, p, api, grader_env(home))
    except Exception as e:  # a grader that breaks marks the run, it never stops the study
        g = {"pass": None, "why": f"grader error: {type(e).__name__}: {e}"}
    files = sorted(str(x.relative_to(work)) for x in work.rglob("*") if x.is_file())[:50]
    name = f"{idx:03d}-{task}-{arm}"
    (out_dir / "traces" / f"{name}.jsonl").write_text(redact(raw, secrets))
    for f in ("answer.json", "nearest.py", "departures.py", "flightlog.py", "fia.py", "maxalt.py", "count_type.py"):
        if (work / f).is_file():
            (out_dir / "files" / name).mkdir(parents=True, exist_ok=True)
            (out_dir / "files" / name / f).write_text(redact((work / f).read_text(errors="replace"), secrets))
    row = {"i": idx, "model": a.model, "task": task, "kind": TASKS[task][0], "live": TASKS[task][1], "arm": arm,
           "run": p.get("_run"), "first_in_pair": p.get("_first") == arm, "params": {k: p[k] for k in ("cs",) if k in p},
           "started_utc": dt.datetime.fromtimestamp(t0, dt.timezone.utc).isoformat(timespec="seconds"),
           "seconds": seconds, "rc": rc, **s, "files": files, "pass": g.get("pass"), "grade": g,
           "stderr": redact((err or "")[-500:], secrets) if rc not in (0,) else ""}
    row = json.loads(redact(json.dumps(row, ensure_ascii=False), secrets))
    shutil.rmtree(tmp, ignore_errors=True)
    return row


def cmd_run(a):
    p0 = json.loads(Path(a.params).read_text())
    out = Path(a.out)
    (out / "traces").mkdir(parents=True, exist_ok=True)
    api = Api(os.environ["FLYITALYADSB_API_KEY"])
    secrets = secrets_of(os.environ)
    tasks = a.tasks.split(",") if a.tasks else list(TASKS)
    arms = a.arms.split(",")
    rng = random.Random(f"{a.seed}:{a.model}")
    rows_path = out / "runs.jsonl"
    spent, idx = 0.0, 0
    with rows_path.open("a") as rows:
        for r in range(a.runs):
            order = tasks[:]
            rng.shuffle(order)
            for task in order:
                pair = arms[:]
                rng.shuffle(pair)
                p = dict(p0, _run=r, _first=pair[0])
                if task in ("where-now", "where-function"):
                    cands = cruise_callsigns(api)
                    p["cs"] = rng.choice(cands) if cands else "RYR1ZZ"
                for arm in pair:
                    if spent >= a.max_cost:
                        print(f"stop: {spent:.2f} USD spent, cap {a.max_cost}", flush=True)
                        return
                    row = one_run(task, arm, p, a, idx, out, secrets, api)
                    spent += row["cost_usd"] or 0
                    rows.write(json.dumps(row, ensure_ascii=False) + "\n")
                    rows.flush()
                    print(f"{idx:03d} r{r} {task:18s} {arm:4s} pass={row['pass']!s:5s} turns={row['turns']} "
                          f"cost={row['cost_usd']} s={row['seconds']} cli={row['cli_commands']} "
                          f"curl={row['curl_commands']} | {row['grade'].get('why', '')[:120]}", flush=True)
                    idx += 1
    print(f"done: {idx} runs, {spent:.2f} USD, {api.calls} grader API calls")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--out", required=True)
    s = sub.add_parser("verify")
    s.add_argument("--params", required=True)
    s = sub.add_parser("run")
    s.add_argument("--params", required=True)
    s.add_argument("--model", required=True)
    s.add_argument("--runs", type=int, default=5)
    s.add_argument("--arms", default="docs,cli")
    s.add_argument("--tasks", default="")
    s.add_argument("--plugin-dir", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--seed", default="2026-12-13")
    s.add_argument("--max-cost", type=float, default=40.0, help="USD for this model; no new run past it")
    a = ap.parse_args()
    {"setup": cmd_setup, "verify": cmd_verify, "run": cmd_run}[a.cmd](a)


if __name__ == "__main__":
    main()
