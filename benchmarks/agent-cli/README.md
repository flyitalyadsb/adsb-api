# Coding agents with and without the flyitalyadsb CLI

A study of Claude Code doing 12 tasks with the FlyItalyADSB API, with the official command line
installed and from the API docs alone: how often each task is done right, what it costs, how many
tokens and how long it takes.

- [PROTOCOL.md](PROTOCOL.md): the question, the design, the tasks, the grading and the analysis,
  committed before the main run.
- [study.py](study.py): the harness, the tasks and the graders.
- [analyze.py](analyze.py): the numbers.
- `results/`: the parameters and expected answers, every run (`runs.jsonl`), the agents' traces and
  files, and the tables (`results.md`, `results.json`). Added after the runs.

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
