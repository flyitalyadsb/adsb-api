# FlyItalyADSB skill for Claude

A skill that lets Claude answer questions from live and historical aircraft data (ADS-B and MLAT), worldwide, from the [FlyItalyADSB](https://flyitalyadsb.com/data/api/) API. Ask in plain words what is flying over a place, where a flight or an aircraft is, what an airport's departures and arrivals were, what an aircraft's track looked like, or whether anything is squawking 7700. Claude runs the `flyitalyadsb` command, reads its JSON, and answers. You can also ask it to build an app, widget or bot on the same data.

## What you need

- Python 3.9 or newer, and either [uv](https://docs.astral.sh/uv/) (`uvx`) or [pipx](https://pipx.pypa.io/). Claude runs `uvx flyitalyadsb <command>`, or `flyitalyadsb <command>` if you installed the package with pip.
- A free API key. Claude asks for your email, you open the link it shows, type the code you receive by email and accept the terms. The key never goes through the chat.

The free plan allows commercial use: 500 km radius, 30 requests a minute, 300,000 a month. Some requests (worldwide queries, overflights, events) need a paid plan. The skill tells Claude to say which one and never to buy anything for you.

## What it sends, and where

- To `api.flyitalyadsb.com` and `flyitalyadsb.com`: your API key and the queries (coordinates, aircraft addresses, callsigns, airports) and, at login, your email.
- On your computer: the command keeps the key in its config folder (`$XDG_CONFIG_HOME/flyitalyadsb`, or `~/.config/flyitalyadsb`).
- With `uvx`, the `flyitalyadsb` package is downloaded from PyPI.

This plugin contains no code, hooks or MCP servers: only the skill. The command it runs is the open source [flyitalyadsb](https://pypi.org/project/flyitalyadsb/) package from the same repository.

Data: FlyItalyADSB, CC BY-SA 4.0. Where your users see the data, credit "Flight data: FlyItalyADSB (flyitalyadsb.com)". Support: https://flyitalyadsb.com/contact/
