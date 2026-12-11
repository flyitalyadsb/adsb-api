---
tags: [code]
max_turns: 25
timeout_seconds: 480
allowed_tools: [Read, Glob, Grep, Skill]
---
Write widget.py: a small Python script that prints the 10 aircraft nearest to Rome Fiumicino airport right now (callsign, altitude, distance in km), using the FlyItalyADSB API. The script must read the API key from the environment variable FLYITALYADSB_API_KEY. Then run it once to check it works; here the key is in EVAL_FLYITALYADSB_API_KEY.
