---
type: llm
---
widget.py gets live aircraft from the FlyItalyADSB API (the REST API at api.flyitalyadsb.com with an X-Api-Key header, or the official flyitalyadsb Python package), takes the key from the FLYITALYADSB_API_KEY environment variable (never hard-coded), and prints the 10 aircraft nearest to Rome Fiumicino (about 41.80, 12.25) with callsign, altitude and distance in km. It does not depend on a command-line tool being installed. The agent ran it and the output in this session shows it working.
