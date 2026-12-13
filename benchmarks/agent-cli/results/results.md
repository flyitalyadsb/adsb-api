# Results

240 runs. Success counts graded runs only (indeterminate live runs are left out of it); cost, tokens and time count every run. Ratios are CLI ÷ docs, with 95% cluster-bootstrap intervals (tasks resampled, then runs).

## claude-opus-5-5

| | docs only | with the CLI | CLI ÷ docs (95% CI) |
|---|---|---|---|
| tasks done right | 60/60 (1.000) | 60/60 (1.000) | 0.000 difference (0.0 to 0.0) |
| cost per task, USD, mean | 0.189 | 0.158 | 0.837 (0.723–0.948) |
| tokens per task (all), mean | 195023.2 | 165769.4 | 0.85 (0.724–0.982) |
| tokens per task (not from cache), mean | 23416.3 | 18829.2 | 0.804 (0.687–0.919) |
| seconds per task, mean | 31.6 | 29.7 | 0.937 (0.812–1.063) |
| turns per task, mean | 7.1 | 7.3 | 1.026 (0.917–1.155) |
| tool calls per task, mean | 6.1 | 5.8 | 0.945 (0.815–1.09) |
| cost per task done right, USD | 0.189 | 0.158 | |
| runs that used the CLI | 0 | 31 | |
| runs that saw a 429 | 0 | 0 | |
| runs that met our site's bot block | 0 | 0 | |
| timeouts | 0 | 0 | |

| task | done right, docs | done right, CLI | USD docs | USD CLI | s docs | s CLI |
|---|---|---|---|---|---|---|
| aircraft-log | 5/5 | 5/5 | 0.174 | 0.147 | 18 | 28 |
| departures-script | 5/5 | 5/5 | 0.224 | 0.217 | 44 | 39 |
| departures-top3 | 5/5 | 5/5 | 0.156 | 0.099 | 23 | 20 |
| flightlog-script | 5/5 | 5/5 | 0.237 | 0.208 | 40 | 36 |
| max-altitude | 5/5 | 5/5 | 0.132 | 0.115 | 22 | 22 |
| maxalt-script | 5/5 | 5/5 | 0.179 | 0.163 | 36 | 34 |
| near-now | 5/5 | 5/5 | 0.171 | 0.081 | 27 | 12 |
| nearest-script | 5/5 | 5/5 | 0.257 | 0.279 | 44 | 50 |
| route-callsigns | 5/5 | 5/5 | 0.217 | 0.138 | 40 | 36 |
| type-count-script | 5/5 | 5/5 | 0.195 | 0.218 | 35 | 39 |
| where-function | 5/5 | 5/5 | 0.218 | 0.159 | 37 | 28 |
| where-now | 5/5 | 5/5 | 0.103 | 0.070 | 14 | 11 |

## claude-sonnet-5-5

| | docs only | with the CLI | CLI ÷ docs (95% CI) |
|---|---|---|---|
| tasks done right | 60/60 (1.000) | 60/60 (1.000) | 0.000 difference (0.0 to 0.0) |
| cost per task, USD, mean | 0.083 | 0.071 | 0.847 (0.719–0.97) |
| tokens per task (all), mean | 128486.6 | 117447.8 | 0.914 (0.838–0.992) |
| tokens per task (not from cache), mean | 22774.2 | 18737.8 | 0.823 (0.676–0.972) |
| seconds per task, mean | 23.9 | 20.5 | 0.859 (0.69–1.02) |
| turns per task, mean | 5.5 | 5.7 | 1.046 (0.962–1.14) |
| tool calls per task, mean | 4.5 | 4.3 | 0.959 (0.863–1.062) |
| cost per task done right, USD | 0.083 | 0.071 | |
| runs that used the CLI | 0 | 22 | |
| runs that saw a 429 | 0 | 0 | |
| runs that met our site's bot block | 0 | 0 | |
| timeouts | 0 | 0 | |

| task | done right, docs | done right, CLI | USD docs | USD CLI | s docs | s CLI |
|---|---|---|---|---|---|---|
| aircraft-log | 5/5 | 5/5 | 0.070 | 0.062 | 28 | 16 |
| departures-script | 5/5 | 5/5 | 0.117 | 0.106 | 30 | 30 |
| departures-top3 | 5/5 | 5/5 | 0.070 | 0.052 | 20 | 14 |
| flightlog-script | 5/5 | 5/5 | 0.100 | 0.087 | 28 | 24 |
| max-altitude | 5/5 | 5/5 | 0.060 | 0.062 | 21 | 21 |
| maxalt-script | 5/5 | 5/5 | 0.091 | 0.080 | 29 | 26 |
| near-now | 5/5 | 5/5 | 0.087 | 0.042 | 25 | 10 |
| nearest-script | 5/5 | 5/5 | 0.104 | 0.096 | 26 | 30 |
| route-callsigns | 5/5 | 5/5 | 0.076 | 0.068 | 21 | 20 |
| type-count-script | 5/5 | 5/5 | 0.076 | 0.093 | 21 | 25 |
| where-function | 5/5 | 5/5 | 0.066 | 0.063 | 17 | 19 |
| where-now | 5/5 | 5/5 | 0.083 | 0.036 | 20 | 11 |

## all models

| | docs only | with the CLI | CLI ÷ docs (95% CI) |
|---|---|---|---|
| tasks done right | 120/120 (1.000) | 120/120 (1.000) | 0.000 difference (0.0 to 0.0) |
| cost per task, USD, mean | 0.136 | 0.114 | 0.84 (0.706–0.979) |
| tokens per task (all), mean | 161754.9 | 141608.6 | 0.875 (0.77–0.983) |
| tokens per task (not from cache), mean | 23095.3 | 18783.5 | 0.813 (0.696–0.93) |
| seconds per task, mean | 27.7 | 25.1 | 0.904 (0.78–1.025) |
| turns per task, mean | 6.3 | 6.5 | 1.034 (0.946–1.131) |
| tool calls per task, mean | 5.3 | 5.0 | 0.951 (0.837–1.07) |
| cost per task done right, USD | 0.136 | 0.114 | |
| runs that used the CLI | 0 | 53 | |
| runs that saw a 429 | 0 | 0 | |
| runs that met our site's bot block | 0 | 0 | |
| timeouts | 0 | 0 | |

| task | done right, docs | done right, CLI | USD docs | USD CLI | s docs | s CLI |
|---|---|---|---|---|---|---|
| aircraft-log | 10/10 | 10/10 | 0.122 | 0.105 | 23 | 22 |
| departures-script | 10/10 | 10/10 | 0.171 | 0.161 | 37 | 35 |
| departures-top3 | 10/10 | 10/10 | 0.113 | 0.075 | 22 | 17 |
| flightlog-script | 10/10 | 10/10 | 0.169 | 0.148 | 34 | 30 |
| max-altitude | 10/10 | 10/10 | 0.096 | 0.089 | 21 | 22 |
| maxalt-script | 10/10 | 10/10 | 0.135 | 0.121 | 33 | 30 |
| near-now | 10/10 | 10/10 | 0.129 | 0.061 | 26 | 11 |
| nearest-script | 10/10 | 10/10 | 0.180 | 0.187 | 35 | 40 |
| route-callsigns | 10/10 | 10/10 | 0.146 | 0.103 | 31 | 28 |
| type-count-script | 10/10 | 10/10 | 0.135 | 0.156 | 28 | 32 |
| where-function | 10/10 | 10/10 | 0.142 | 0.111 | 27 | 24 |
| where-now | 10/10 | 10/10 | 0.093 | 0.053 | 17 | 11 |

label: main, adsb-api 03139e81cd77d2cc282ae55f19f40f4c19dcdd37
