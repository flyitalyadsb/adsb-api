# Coding agents with and without the flyitalyadsb CLI

A study of Claude Code doing 12 tasks with the FlyItalyADSB API, with the official command line
installed and from the API docs alone: how often each task is done right, what it costs, how many
tokens and how long it takes.

- [PROTOCOL.md](PROTOCOL.md): the question, the design, the tasks, the grading and the analysis,
  committed before the main run.
- [study.py](study.py): the harness, the tasks and the graders.
- [analyze.py](analyze.py): the numbers.
- `results/`: the parameters and expected answers, every run (`runs.jsonl`), the agents' traces and
  files, and the tables (`results.md`, `results.json`). Added after the runs. `results/pilot/` holds
  the pilot, which is not part of the results.
- [explore.py](explore.py): exploratory numbers written after the run (`results/explore.md`). Not
  part of the pre-registered analysis.

## Results (13 December 2026)

Main run: 240 runs on 13 December 2026, 18:24–19:26 UTC, with the harness at the pre-registered commit
`03139e8`. Claude Code 2.1.346, Opus 5.5 and Sonnet 5.5, 12 tasks × 5 runs × 2 arms. Days asked: 8 to
12 December 2026. It cost 30.02 USD in all (Opus 20.78, Sonnet 9.23). Tables:
[results/results.md](results/results.md).

**Findings** (the 95% interval leaves out "no difference"). With the CLI installed, compared with the
docs alone, both models together:

- **cost per task: 16% lower**, CLI ÷ docs 0.84 (0.71–0.98). Opus 5.5: 0.84 (0.72–0.95); Sonnet 5.5:
  0.85 (0.72–0.97). Mean per task: 0.114 USD vs 0.136 USD.
- **tokens per task: 12.5% fewer**, 0.875 (0.77–0.98). Tokens not served from the cache: 19% fewer, 0.81
  (0.70–0.93).

**No difference shown:**

- **tasks done right:** 120 of 120 in both arms. Every run was right, so these 12 tasks were within reach
  of both models without the CLI, and the study cannot tell whether the CLI changes how often an agent
  gets a task right.
- **time per task:** 0.90 (0.78–1.03). Turns: 1.03 (0.95–1.13); tool calls: 0.95 (0.84–1.07).

**Where the difference came from** (exploratory, not pre-registered, [results/explore.md](results/explore.md)).
With the plugin installed, the agent called the CLI in 51 of the 60 question runs, and in 2 of the 60
programming runs: to write a program it read the docs and called the HTTP API from Python, in both arms.
On the question tasks the CLI arm cost 0.70 (0.56–0.86) and took 0.79 (0.60–0.99) of the time; on the
programming tasks it cost 0.95 (0.79–1.15), no difference shown.

**Everything else:** no run saw an HTTP 429, met our site's bot block, timed out, was denied a
permission or was left ungraded. No docs run used the CLI. `verify` found the API still giving every
stored answer. One request to our LLM gateway answered 502 during one docs run (Sonnet 5.5,
aircraft-log); Claude Code retried, and the run passed in 83 s. It counts as it happened. No file in
`results/` contains the API key or the gateway's credential.

**The pilot is not comparable.** It gave a cost ratio of 0.45 on Sonnet 5.5, but there the docs arm was
sent to the HTML page, which answers the runner's datacenter IP with a bot check, and 9 of its 12 runs
had to work around it (PROTOCOL.md, Pilot). The main run fixed that, and the gap shrank to the figures
above.

## Run it yourself

You need the `claude` CLI, an Anthropic API key and a FlyItalyADSB key (the free one is enough:
https://flyitalyadsb.com/data/api/#api-key).

```sh
export ANTHROPIC_API_KEY=...            # or your own gateway: ANTHROPIC_BASE_URL and its auth
export FLYITALYADSB_API_KEY=...
cd benchmarks/agent-cli
python3 study.py setup --out params.json
python3 study.py run --params params.json --model claude-sonnet-5-5 --runs 5 \
    --plugin-dir ../../plugins/flyitalyadsb --out results/claude-sonnet-5-5
python3 study.py verify --params params.json
python3 analyze.py results/*/runs.jsonl --out results
```

Each run starts Claude Code in a new empty directory with a new home directory. The agent can run
any shell command, including the code it writes: run the study on a machine you can throw away, such
as a CI runner or a container, not on a laptop with credentials. Your own run uses your own dates,
aircraft and traffic, so its answers differ from ours; the comparison between the two arms is what
should hold.
