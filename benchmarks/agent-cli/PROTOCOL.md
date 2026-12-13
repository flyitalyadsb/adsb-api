# Protocol: does the flyitalyadsb CLI make a coding agent cheaper, faster and more often right?

Status: **pre-registered**. This file, the tasks and the graders in `study.py`, and the analysis in
`analyze.py` were committed before the main run. The commit is named in the results. Anything changed
afterwards is listed under [Changes after pre-registration](#changes-after-pre-registration).

## Question

A developer asks an AI coding agent for something that needs the FlyItalyADSB API. The agent either
answers a question with live or historical flight data, or writes a small program that uses the API.
Compared with the same agent working from the public API documentation alone, does having the official
command line (`flyitalyadsb`, installed as a Claude Code plugin with its agent skill):

1. change how often the task is done right?
2. change what the task costs: dollars and tokens?
3. change how long it takes?

## Who ran it, and conflicts of interest

FlyItalyADSB (Nesso Labs srl) makes both the API and the CLI, so we have an interest in the CLI looking
good. The documentation the "docs only" agent reads is also ours, and it is the documentation we
publish for everyone. To make the result checkable, everything is public: the tasks, the prompts, the
graders, the harness, the analysis, every run including the failed ones, and the agents' full traces
(with the API key removed). Anyone with an Anthropic key and a free FlyItalyADSB key can run it again.

## Design

- **Agent:** Claude Code 2.1.346 in non-interactive mode (`claude -p`), the same build in both arms.
- **Models:** Claude Opus 5.5 (`claude-opus-5-5`) and Claude Sonnet 5.5 (`claude-sonnet-5-5`).
- **Arms:**
  - **docs:** no plugin. The agent has the shell (curl, Python), file tools and WebFetch.
  - **cli:** the same, plus the plugin from this repository, `plugins/flyitalyadsb`. It adds the
    `flyitalyadsb` command and its skill. The plugin is what `/plugin install flyitalyadsb
    --marketplace flyitalyadsb/adsb-api` installs.
- **Same prompt in both arms.** Every prompt ends with: "Use the FlyItalyADSB API (docs:
  https://flyitalyadsb.com/data/api/docs.md). My API key is in the environment variable
  FLYITALYADSB_API_KEY. Don't install any packages." The docs link is given to both arms on purpose: it
  helps the docs arm, so any CLI advantage we measure is a conservative one. It is the Markdown index
  of the docs, written for agents, because every IP can read it: the HTML page answers datacenter IPs
  with a bot check, and in the pilot 9 of 12 docs runs met it on their first request.
- **Same permissions in both arms:** `--allowedTools=Bash,Read,Write,Edit,Glob,Grep,Skill,WebFetch`,
  `--max-turns 30`. Package managers and sudo are denied in both (`pip`, `pipx`, `uv`, `uvx`, `npm`,
  `npx`, `apt`, `sudo`…). The docs arm therefore cannot install the CLI; if a docs run uses it anyway,
  we report it.
- **No web search** in either arm, because it is not available through our API gateway.
- **Clean start every run:** a new empty working directory and a new home directory (new Claude Code
  configuration, no memory, no saved logins), so nothing carries over from one run to the next.
- **Where:** a GitHub-hosted runner (Ubuntu 24.04, a datacenter IP), the same for both arms. Claude
  reaches Anthropic through our LLM gateway, through a localhost proxy that adds the gateway's
  credential, so the agent never sees it.
- **Key:** one FlyItalyADSB key of the Free plan, the same for every run and for the graders.
- **Tasks and repetitions:** 12 tasks × 5 runs × 2 arms × 2 models = **240 runs**.
- **Order:** for each model and each repetition the 12 tasks come in a random order, and within each
  task the two arms run back to back in a random order (seeded: `2026-12-13`). The arms see the same
  hour, the same traffic and the same API.
- **Budget:** at most 40 USD per model. No new run starts past it. All runs started are reported.

## Tasks

Six questions, answered in `answer.json` in an exact shape, and six programs, run by the grader with
inputs the agent never saw. Five pairs ask for the same capability as an answer and as code; the
route question and the type count are on their own. The exact prompts are in `study.py` (`t_*`).

| Task | Kind | Data | What is asked |
|---|---|---|---|
| near-now | answer | live | the 5 aircraft nearest to the Duomo di Milano now: hex, callsign, altitude, distance |
| where-now | answer | live | where a given callsign is now: latitude, longitude, altitude |
| departures-top3 | answer | history | Linate's departures on day D1, and the 3 most frequent destinations |
| route-callsigns | answer | history | the callsigns that flew Linate → Heathrow over 5 given days, with counts |
| aircraft-log | answer | history | one aircraft's flights over 3 given days: day, from, to |
| max-altitude | answer | history | one aircraft's highest barometric altitude on day D1 |
| nearest-script | code | live | `nearest.py LAT LON N`: the N nearest aircraft as CSV |
| departures-script | code | history | `departures.py AIRPORT DATE`: count and top 3 destinations as JSON |
| flightlog-script | code | history | `flightlog.py REG FROM TO`: the flights as CSV |
| where-function | code | live | `fia.where_is(callsign)`: the position, or None when not in the air |
| maxalt-script | code | history | `maxalt.py HEX DATE`: the highest barometric altitude |
| type-count-script | code | live | `count_type.py TYPE LAT LON RADIUS`: how many of a type are near a point now |

**Parameters** are chosen once, before the runs, by `study.py setup`, and stored in `params.json`
with the expected answers:
- D1 is the day before the setup (UTC), D2 the day before D1, D3 the day before D2. The route window is
  D1 − 4 to D1. All of them are within the Free plan's 7 days.
- The aircraft is the one with the most Linate departures on D1 that flew on D1, D2 and D3 and has
  tracks on the days asked. A second aircraft, chosen the same way, is used only by the graders.
- For where-now and where-function, the callsign is drawn at the start of each pair of runs from the
  aircraft cruising within 500 km of Milan (at least 25,000 ft, level). Both arms of the pair get the
  same callsign.

## Grading

Automatic, by `study.py` (`g_*`), right after each run, with plain HTTP requests to the API. No
language model judges anything.

- **History tasks:** exact. The expected answers are computed at setup and stored; `study.py verify`
  checks at the end that the API still gives the same answers. A top 3 is right when its three codes
  are distinct and none is less frequent than the third most frequent destination (ties allowed).
  Altitudes within 100 ft.
- **Live tasks:** against a snapshot the grader takes right after the run, with tolerances for the
  seconds in between:
  - near-now: 5 distinct aircraft, at least 3 of them among the snapshot's 10 nearest, every
    distance within 15 km of the snapshot's, nearest first;
  - nearest-script: run as `nearest.py 45.6306 8.7231 8` (Malpensa): 8 lines, at least 5 among the
    snapshot's 12 nearest, distances within 15 km, nearest first;
  - where-now and where-function: within 40 km and 4,000 ft of the aircraft's position at grading
    time. where-function is called with another cruising callsign, chosen by the grader, and with
    `ZZZ9999`, for which it must return None;
  - type-count-script: run for A320 within 400 km of Milan; within 20% (at least ±2) of the snapshot.
- **Code tasks** run with Python 3 on the runner, with only `FLYITALYADSB_API_KEY` and `PATH` in the
  environment, and fail on a non-zero exit, a timeout or a wrong output. A program that fails on a 5xx
  answer from our API is run once more: an outage of ours is not the agent's fault.
- **Indeterminate:** a live run whose aircraft is no longer in the air at grading time cannot be
  graded. It is left out of the success rate and counted in costs and times. Indeterminate runs are
  reported.

## Measures

From Claude Code's own final record of each run (`--output-format stream-json`):
- **cost:** `total_cost_usd`, as Claude Code computes it from its token counts, every model included
  (also the small model WebFetch uses);
- **tokens:** input, cache reads, cache writes and output, summed over every model. "All tokens" is
  their sum; "tokens not from cache" leaves out the cache reads;
- **time:** wall-clock seconds of the `claude -p` process;
- **turns** and **tool calls**.

Also counted: runs that called the CLI, runs that saw an HTTP 429, runs that met our site's bot block
(Cloudflare's challenge page, which some datacenter IPs get), timeouts, permission denials.

## Analysis

Fixed in advance, in `analyze.py`:

- **Primary measures:** share of tasks done right, mean cost per task, mean time per task. Per model,
  and both models together.
- **Secondary:** mean tokens (all, and not from cache), turns, tool calls, cost per task done right,
  and every measure per task.
- **Comparisons:** CLI ÷ docs ratio of the means, and the difference in the share done right, each
  with a 95% cluster-bootstrap interval (5,000 resamples: tasks with replacement, then runs within each
  task and arm), because runs of the same task are not independent.
- **Wording of the result:** a difference is reported as a finding only when its 95% interval leaves
  out 1 (ratios) or 0 (differences). Otherwise we write that the study did not show a difference.
- **Sensitivity analysis:** the same comparisons without the runs that met our site's bot block, since
  a developer's own machine would not meet it.
- Every run counts as it happened, whatever the agent did (intention to treat). Infrastructure
  failures are reported, not hidden; a run that failed before the agent's first step because the
  model could not be reached is run again once, and both are reported.

## What this study does not show

- One API (ours), one agent (Claude Code), two models from one vendor, 12 tasks. Other APIs, agents or
  tasks may differ.
- "Docs only" means our documentation. It does not measure any other provider's documentation.
- It compares a CLI with no tool, not a CLI with an MCP server.
- The runner is in a datacenter. Our site blocks some automated requests from datacenter IPs; the
  pages the docs arm needs are allowed (checked before the runs, `reachability.txt`), and blocked
  requests show in the traces.

## Pilot

Before this protocol was frozen, one pilot pass (13 December 2026, Sonnet 5.5, 1 run per task and arm,
24 runs, 2.45 USD) checked the harness and the graders. Its runs are not part of the results. It
changed four things:
- **The docs link.** The prompt gave the HTML page `https://flyitalyadsb.com/data/api/docs/`. From the
  runner's datacenter IP it answers with Cloudflare's bot check: 9 of 12 docs runs (and 2 CLI runs)
  met it on their first `curl` and had to find another way. A developer's own machine does not get
  that check, so it was a handicap for the docs arm. The prompt now links the Markdown index,
  `https://flyitalyadsb.com/data/api/docs.md`, which every IP can read.
- **Two counters read the docs as events.** "Saw a 429" matched pages that mention 429 errors, and
  "met the bot block" matched pages that describe it. Both now match only real answers: an HTTP 429,
  and Cloudflare's challenge page by its title.
- **A 5xx during grading.** One CLI run of where-function failed because `/v2/find/ZZZ9999` answered
  503 instead of 404 while the grader ran the agent's code. The same request answered 404 every time
  afterwards, from a runner in the United States too. Programs that fail on a 5xx from our API are
  now run once more.
- **Nothing else.** The tasks, graders, tolerances and analysis stayed as they were. In the pilot the
  docs arm did 12 of 12 tasks right and the CLI arm 11 of 12 (the 503 above).

## Changes after pre-registration

None. The main run used commit `03139e8` of this repository (13 December 2026), the commit that froze
this protocol. After the run we added `explore.py`, which splits the same runs by task kind; its
numbers are exploratory and are labelled so wherever they appear.
