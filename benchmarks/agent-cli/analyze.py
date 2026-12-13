#!/usr/bin/env python3
"""The study's numbers, from the runs.jsonl files written by study.py (PROTOCOL.md, section Analysis).

    analyze.py results/*/runs.jsonl --out results

Writes results.md (tables) and results.json. Python 3.9+ stdlib only.
"""
import argparse
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path

ARMS = ("docs", "cli")
B = 5000  # bootstrap resamples
SEED = 20261213


def wilson(k, n, z=1.96):
    if n == 0:
        return (None, None)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(c - h, 3), round(c + h, 3))


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


METRICS = {
    "cost_usd": lambda r: r["cost_usd"],
    "tokens": lambda r: r["tokens"]["total"],
    "uncached_tokens": lambda r: r["tokens"]["input"] + r["tokens"]["cache_write"] + r["tokens"]["output"],
    "seconds": lambda r: r["seconds"],
    "turns": lambda r: r["turns"],
    "tool_calls": lambda r: r["tool_calls_total"],
}


def arm_stats(rows):
    graded = [r for r in rows if r["pass"] is not None]
    k = sum(1 for r in graded if r["pass"])
    out = {"runs": len(rows), "graded": len(graded), "passed": k,
           "success": round(k / len(graded), 3) if graded else None, "success_ci95": wilson(k, len(graded))}
    for m, f in METRICS.items():
        vals = [f(r) for r in rows]
        out[f"{m}_mean"] = mean(vals)
        out[f"{m}_median"] = median(vals)
    cost = sum(r["cost_usd"] or 0 for r in rows)
    out["cost_total"] = cost
    out["cost_per_success"] = cost / k if k else None
    out["cli_used_runs"] = sum(1 for r in rows if r["cli_commands"] > 0)
    out["runs_with_429"] = sum(1 for r in rows if r["http_429_seen"])
    out["runs_with_waf_block"] = sum(1 for r in rows if r.get("waf_block_seen"))
    out["timeouts"] = sum(1 for r in rows if r["rc"] == "timeout")
    return out


def ratio_ci(rows, metric, rng):
    """CLI mean / docs mean, with a cluster bootstrap: tasks resampled, then runs within each task and arm."""
    f = METRICS[metric]
    by = defaultdict(lambda: {a: [] for a in ARMS})
    for r in rows:
        v = f(r)
        if v is not None:
            by[r["task"]][r["arm"]].append(v)
    tasks = [t for t in by if all(by[t][a] for a in ARMS)]

    def ratio(sample_tasks, resample):
        tot = {a: [] for a in ARMS}
        for t in sample_tasks:
            for a in ARMS:
                xs = by[t][a]
                tot[a] += [rng.choice(xs) for _ in xs] if resample else xs
        md, mc = mean(tot["docs"]), mean(tot["cli"])
        return mc / md if md else None

    point = ratio(tasks, False)
    boots = sorted(x for x in (ratio([rng.choice(tasks) for _ in tasks], True) for _ in range(B)) if x is not None)
    lo, hi = boots[int(0.025 * len(boots))], boots[int(0.975 * len(boots)) - 1]
    return {"ratio": round(point, 3), "ci95": [round(lo, 3), round(hi, 3)]}


def success_diff_ci(rows, rng):
    by = defaultdict(lambda: {a: [] for a in ARMS})
    for r in rows:
        if r["pass"] is not None:
            by[r["task"]][r["arm"]].append(1 if r["pass"] else 0)
    tasks = [t for t in by if all(by[t][a] for a in ARMS)]

    def diff(sample_tasks, resample):
        tot = {a: [] for a in ARMS}
        for t in sample_tasks:
            for a in ARMS:
                xs = by[t][a]
                tot[a] += [rng.choice(xs) for _ in xs] if resample else xs
        return mean(tot["cli"]) - mean(tot["docs"])

    point = diff(tasks, False)
    boots = sorted(diff([rng.choice(tasks) for _ in tasks], True) for _ in range(B))
    return {"diff": round(point, 3), "ci95": [round(boots[int(0.025 * B)], 3), round(boots[int(0.975 * B) - 1], 3)]}


def fmt(x, nd=3):
    if x is None:
        return "–"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = [json.loads(line) for f in a.runs for line in Path(f).read_text().splitlines() if line.strip()]
    rng = random.Random(SEED)
    groups = sorted({r["model"] for r in rows}) + ["all models"]
    res = {"runs": len(rows), "by_model": {}}
    md = ["# Results", "", f"{len(rows)} runs. Success counts graded runs only (indeterminate live runs are left out "
          "of it); cost, tokens and time count every run. Ratios are CLI ÷ docs, with 95% cluster-bootstrap "
          "intervals (tasks resampled, then runs).", ""]
    for g in groups:
        sub = [r for r in rows if g == "all models" or r["model"] == g]
        st = {arm: arm_stats([r for r in sub if r["arm"] == arm]) for arm in ARMS}
        cmp = {m: ratio_ci(sub, m, rng) for m in ("cost_usd", "tokens", "uncached_tokens", "seconds", "turns",
                                                  "tool_calls")}
        cmp["success_diff"] = success_diff_ci(sub, rng)
        per_task = {}
        for t in sorted({r["task"] for r in sub}):
            per_task[t] = {arm: arm_stats([r for r in sub if r["task"] == t and r["arm"] == arm]) for arm in ARMS}
        res["by_model"][g] = {"arms": st, "cli_vs_docs": cmp, "tasks": per_task}
        md += [f"## {g}", "", "| | docs only | with the CLI | CLI ÷ docs (95% CI) |", "|---|---|---|---|"]
        d, c = st["docs"], st["cli"]
        md.append(f"| tasks done right | {d['passed']}/{d['graded']} ({fmt(d['success'])}) | {c['passed']}/{c['graded']} "
                  f"({fmt(c['success'])}) | {fmt(cmp['success_diff']['diff'])} difference "
                  f"({cmp['success_diff']['ci95'][0]} to {cmp['success_diff']['ci95'][1]}) |")
        for m, label in (("cost_usd", "cost per task, USD"), ("tokens", "tokens per task (all)"),
                         ("uncached_tokens", "tokens per task (not from cache)"), ("seconds", "seconds per task"),
                         ("turns", "turns per task"), ("tool_calls", "tool calls per task")):
            md.append(f"| {label}, mean | {fmt(d[m + '_mean'], 3 if m == 'cost_usd' else 1)} | "
                      f"{fmt(c[m + '_mean'], 3 if m == 'cost_usd' else 1)} | {cmp[m]['ratio']} "
                      f"({cmp[m]['ci95'][0]}–{cmp[m]['ci95'][1]}) |")
        md.append(f"| cost per task done right, USD | {fmt(d['cost_per_success'])} | {fmt(c['cost_per_success'])} | |")
        md.append(f"| runs that used the CLI | {d['cli_used_runs']} | {c['cli_used_runs']} | |")
        md.append(f"| runs that saw a 429 | {d['runs_with_429']} | {c['runs_with_429']} | |")
        md.append(f"| runs that met our site's bot block | {d['runs_with_waf_block']} | {c['runs_with_waf_block']} | |")
        md.append(f"| timeouts | {d['timeouts']} | {c['timeouts']} | |")
        md += ["", "| task | done right, docs | done right, CLI | USD docs | USD CLI | s docs | s CLI |",
               "|---|---|---|---|---|---|---|"]
        for t, s in per_task.items():
            md.append(f"| {t} | {s['docs']['passed']}/{s['docs']['graded']} | {s['cli']['passed']}/{s['cli']['graded']}"
                      f" | {fmt(s['docs']['cost_usd_mean'])} | {fmt(s['cli']['cost_usd_mean'])} | "
                      f"{fmt(s['docs']['seconds_mean'], 0)} | {fmt(s['cli']['seconds_mean'], 0)} |")
        md.append("")
    # Sensitivity, fixed in advance: without the runs that met our site's bot block (a datacenter-IP effect).
    clean = [r for r in rows if not r.get("waf_block_seen")]
    if len(clean) < len(rows):
        sens = {m: ratio_ci(clean, m, rng) for m in ("cost_usd", "tokens", "seconds")}
        sens["success_diff"] = success_diff_ci(clean, rng)
        res["sensitivity_without_bot_block"] = {"runs": len(clean), **sens}
        md += ["## Sensitivity: without the runs that met our site's bot block", "",
               f"{len(clean)} of {len(rows)} runs, both models. Share done right, CLI − docs: "
               f"{sens['success_diff']['diff']} ({sens['success_diff']['ci95'][0]} to {sens['success_diff']['ci95'][1]}); "
               f"cost {sens['cost_usd']['ratio']} ({sens['cost_usd']['ci95'][0]}–{sens['cost_usd']['ci95'][1]}); "
               f"tokens {sens['tokens']['ratio']} ({sens['tokens']['ci95'][0]}–{sens['tokens']['ci95'][1]}); "
               f"time {sens['seconds']['ratio']} ({sens['seconds']['ci95'][0]}–{sens['seconds']['ci95'][1]}).", ""]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=1) + "\n")
    (out / "results.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
