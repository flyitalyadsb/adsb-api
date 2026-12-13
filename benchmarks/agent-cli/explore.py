#!/usr/bin/env python3
"""Exploratory numbers, NOT part of the pre-registered analysis (PROTOCOL.md).

Written after the main run, once the results showed that the agent used the CLI in most question
tasks and almost never in the programming tasks. It splits the same runs by task kind (answer vs
code) and uses the same cluster bootstrap as analyze.py. Read it as a description of where the
difference came from, not as a tested finding.

    explore.py results/*/runs.jsonl --out results/explore.md
"""
import argparse
import json
import random
from pathlib import Path

import analyze

MODELS_ALL = "all models"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = [json.loads(line) for p in a.runs for line in Path(p).read_text().splitlines() if line.strip()]
    models = sorted({r["model"] for r in rows})
    rng = random.Random(analyze.SEED)

    out = [
        "# Exploratory: question tasks vs programming tasks",
        "",
        "Not pre-registered. Same runs and same cluster bootstrap as `results.md`, split by task kind.",
        "Ratios are CLI ÷ docs of the means, with 95% intervals.",
        "",
        "| model | kind | CLI arm runs that called the CLI | cost | all tokens | tokens not from cache | seconds |",
        "|---|---|---|---|---|---|---|",
    ]
    for model in models + [MODELS_ALL]:
        for kind in ("answer", "code"):
            sub = [r for r in rows if r["kind"] == kind and (model == MODELS_ALL or r["model"] == model)]
            cli = [r for r in sub if r["arm"] == "cli"]
            used = sum(1 for r in cli if r["cli_commands"] > 0)
            cells = []
            for metric in ("cost_usd", "tokens", "uncached_tokens", "seconds"):
                c = analyze.ratio_ci(sub, metric, rng)
                cells.append(f"{c['ratio']:.3f} ({c['ci95'][0]:.3f}–{c['ci95'][1]:.3f})")
            out.append(f"| {model} | {kind} | {used}/{len(cli)} | " + " | ".join(cells) + " |")
    Path(a.out).write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
