# Results

24 runs. Success counts graded runs only (indeterminate live runs are left out of it); cost, tokens and time count every run. Ratios are CLI ÷ docs, with 95% cluster-bootstrap intervals (tasks resampled, then runs).

## claude-sonnet-5-5

| | docs only | with the CLI | CLI ÷ docs (95% CI) |
|---|---|---|---|
| tasks done right | 12/12 (1.000) | 11/12 (0.917) | -0.083 difference (-0.25 to 0.0) |
| cost per task, USD, mean | 0.141 | 0.063 | 0.448 (0.377–0.522) |
| tokens per task (all), mean | 176264.2 | 133933.8 | 0.76 (0.59–0.961) |
| tokens per task (not from cache), mean | 43794.2 | 16054.7 | 0.367 (0.294–0.451) |
| seconds per task, mean | 33.2 | 19.0 | 0.572 (0.465–0.677) |
| turns per task, mean | 7.4 | 6.9 | 0.933 (0.772–1.115) |
| tool calls per task, mean | 6.4 | 4.9 | 0.766 (0.598–0.97) |
| cost per task done right, USD | 0.141 | 0.069 | |
| runs that used the CLI | 0 | 12 | |
| runs that saw a 429 | 7 | 0 | |
| runs that met our site's bot block | 9 | 2 | |
| timeouts | 0 | 0 | |

| task | done right, docs | done right, CLI | USD docs | USD CLI | s docs | s CLI |
|---|---|---|---|---|---|---|
| aircraft-log | 1/1 | 1/1 | 0.135 | 0.063 | 28 | 14 |
| departures-script | 1/1 | 1/1 | 0.189 | 0.113 | 37 | 28 |
| departures-top3 | 1/1 | 1/1 | 0.136 | 0.045 | 34 | 14 |
| flightlog-script | 1/1 | 1/1 | 0.169 | 0.084 | 42 | 28 |
| max-altitude | 1/1 | 1/1 | 0.076 | 0.041 | 23 | 12 |
| maxalt-script | 1/1 | 1/1 | 0.120 | 0.085 | 34 | 32 |
| near-now | 1/1 | 1/1 | 0.160 | 0.047 | 42 | 12 |
| nearest-script | 1/1 | 1/1 | 0.164 | 0.063 | 37 | 18 |
| route-callsigns | 1/1 | 1/1 | 0.112 | 0.053 | 35 | 26 |
| type-count-script | 1/1 | 1/1 | 0.160 | 0.082 | 34 | 21 |
| where-function | 1/1 | 0/1 | 0.132 | 0.047 | 29 | 16 |
| where-now | 1/1 | 1/1 | 0.135 | 0.033 | 25 | 9 |

## all models

| | docs only | with the CLI | CLI ÷ docs (95% CI) |
|---|---|---|---|
| tasks done right | 12/12 (1.000) | 11/12 (0.917) | -0.083 difference (-0.25 to 0.0) |
| cost per task, USD, mean | 0.141 | 0.063 | 0.448 (0.373–0.522) |
| tokens per task (all), mean | 176264.2 | 133933.8 | 0.76 (0.59–0.969) |
| tokens per task (not from cache), mean | 43794.2 | 16054.7 | 0.367 (0.295–0.447) |
| seconds per task, mean | 33.2 | 19.0 | 0.572 (0.464–0.68) |
| turns per task, mean | 7.4 | 6.9 | 0.933 (0.774–1.11) |
| tool calls per task, mean | 6.4 | 4.9 | 0.766 (0.593–0.971) |
| cost per task done right, USD | 0.141 | 0.069 | |
| runs that used the CLI | 0 | 12 | |
| runs that saw a 429 | 7 | 0 | |
| runs that met our site's bot block | 9 | 2 | |
| timeouts | 0 | 0 | |

| task | done right, docs | done right, CLI | USD docs | USD CLI | s docs | s CLI |
|---|---|---|---|---|---|---|
| aircraft-log | 1/1 | 1/1 | 0.135 | 0.063 | 28 | 14 |
| departures-script | 1/1 | 1/1 | 0.189 | 0.113 | 37 | 28 |
| departures-top3 | 1/1 | 1/1 | 0.136 | 0.045 | 34 | 14 |
| flightlog-script | 1/1 | 1/1 | 0.169 | 0.084 | 42 | 28 |
| max-altitude | 1/1 | 1/1 | 0.076 | 0.041 | 23 | 12 |
| maxalt-script | 1/1 | 1/1 | 0.120 | 0.085 | 34 | 32 |
| near-now | 1/1 | 1/1 | 0.160 | 0.047 | 42 | 12 |
| nearest-script | 1/1 | 1/1 | 0.164 | 0.063 | 37 | 18 |
| route-callsigns | 1/1 | 1/1 | 0.112 | 0.053 | 35 | 26 |
| type-count-script | 1/1 | 1/1 | 0.160 | 0.082 | 34 | 21 |
| where-function | 1/1 | 0/1 | 0.132 | 0.047 | 29 | 16 |
| where-now | 1/1 | 1/1 | 0.135 | 0.033 | 25 | 9 |

label: pilot, adsb-api 69950402b9a1cc33be2ec50d257c99c4dcb7e4a5
