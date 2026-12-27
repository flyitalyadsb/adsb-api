// The API's JSON, with the API's own names: https://flyitalyadsb.com/data/api/docs/fields/

/** One aircraft. Only `hex` is always there: a field the aircraft does not send is missing. */
export interface Aircraft {
  /** 24-bit ICAO address, lower case; a leading `~` marks a non-ICAO address. */
  hex: string;
  /** Where the position comes from, e.g. `adsb_icao` or `mlat`. */
  type?: string;
  /** Callsign as transmitted, padded with spaces: see `callsign()`. */
  flight?: string;
  /** Registration. */
  r?: string;
  /** ICAO type designator, e.g. `A320`. */
  t?: string;
  /** Bits: 1 military, 2 interesting, 4 PIA, 8 LADD. See `isMilitary()`. */
  dbFlags?: number;
  lat?: number;
  lon?: number;
  /** Barometric altitude in feet, or `"ground"`. */
  alt_baro?: number | "ground";
  /** Geometric altitude in feet. */
  alt_geom?: number;
  /** Ground speed in knots. */
  gs?: number;
  /** Track over the ground in degrees. */
  track?: number;
  /** Climb or descent in feet per minute. */
  baro_rate?: number;
  squawk?: string;
  /** Seconds since the last message. */
  seen?: number;
  /** Seconds since the last position. */
  seen_pos?: number;
  /** The usual route of the callsign, when asked with `with: "route"`. Observed, not a schedule. */
  route?: { from: string; from_iata?: string | null; to: string; to_iata?: string | null; count?: number; last_day?: string };
  [field: string]: unknown;
}

export interface AircraftList {
  /** When the picture was taken, Unix seconds. */
  now: number;
  count: number;
  ac: Aircraft[];
}

/** One end of an observed flight. */
export interface FlightEnd {
  airport?: string;
  iata?: string | null;
  name?: string | null;
  country?: string | null;
  /** Unix seconds. */
  time?: number;
  /** How the airport was recognised: seen on the ground, low nearby, or on approach. */
  seen?: "ground" | "low" | "approach";
}

/** A flight the network saw. Observed, not an airline schedule. */
export interface Flight {
  icao?: string;
  r?: string | null;
  t?: string | null;
  callsign?: string | null;
  from?: FlightEnd;
  to?: FlightEnd;
  first_seen?: number;
  last_seen?: number;
  duration_min?: number;
  day?: string;
}

export interface AirportFlights {
  airport?: { code?: string; iata?: string | null; name?: string | null; country?: string | null };
  type?: "departures" | "arrivals";
  date?: string;
  count?: number;
  truncated?: boolean;
  flights?: Flight[];
}

export interface AircraftFlights {
  icao?: string;
  r?: string | null;
  count?: number;
  flights?: Flight[];
  [field: string]: unknown;
}

/** What the last answer said about the key: the `X-FIA-*` headers. */
export interface Usage {
  plan: string;
  limitPerMinute: number | undefined;
  quotaMonth: number | undefined;
  usedMonth: number | undefined;
}
