export { FlyItalyADSB } from "./client.js";
export type { CallOptions, ClientOptions, FollowOptions, ListOptions } from "./client.js";
export { ApiError, AuthError, FlyItalyADSBError, PlanLimitError, TransportError } from "./errors.js";
export type { Aircraft, AircraftFlights, AircraftList, AirportFlights, Flight, FlightEnd, Usage } from "./types.js";
export { verifyWebhook } from "./webhook.js";

import type { Aircraft } from "./types.js";

/** The credit the data's licence asks for: show it where people see the data. */
export const ATTRIBUTION = "Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0";

/** The callsign without its padding, or undefined when the aircraft sends none. */
export function callsign(aircraft: Aircraft): string | undefined {
  return aircraft.flight?.trim() || undefined;
}

/** Whether the aircraft is flagged as military. It needs `dbFlags`, which `fields: "light"` leaves out: ask for `["light", "dbFlags"]`. */
export function isMilitary(aircraft: Aircraft): boolean {
  return ((aircraft.dbFlags ?? 0) & 1) !== 0;
}
