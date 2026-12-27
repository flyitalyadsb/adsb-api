import { AuthError, ApiError, FlyItalyADSBError, TransportError, errorFrom } from "./errors.js";
import type { Aircraft, AircraftFlights, AircraftList, AirportFlights, Usage } from "./types.js";
import { VERSION } from "./version.js";

const BASE_URL = "https://api.flyitalyadsb.com/v2";
const FREE_KEY = "https://flyitalyadsb.com/data/api/?utm_source=npm&utm_campaign=node-client#api-key";
const MAX_RETRIES = 3;

export interface ClientOptions {
  /** Your key. Default: the `FLYITALYADSB_API_KEY` environment variable. */
  apiKey?: string;
  /** Your app's name and version, e.g. `"my-app/1.0"`. */
  userAgent?: string;
  /** Milliseconds to wait for each answer. Default 30,000. */
  timeoutMs?: number;
  /**
   * The longest pause, in milliseconds, the client takes on its own when the API answers
   * "try again in N seconds" (429 or 503). A longer one throws at once. Default 30,000; 0 never waits.
   */
  maxRetryWaitMs?: number;
  baseUrl?: string;
  /** Another `fetch`, for a proxy or for tests. */
  fetch?: typeof globalThis.fetch;
}

export interface CallOptions {
  /** Cancels the request, and any pause before a retry. */
  signal?: AbortSignal;
}

export interface ListOptions extends CallOptions {
  /** Only these fields, e.g. `"light"` or `["light", "rssi"]`: a much smaller answer. `hex` is always there. */
  fields?: string | readonly string[];
  /** `"route"` adds the usual route of each callsign. */
  with?: "route";
}

export interface FollowOptions extends ListOptions {
  /** Milliseconds between the start of one request and the next. Default 10,000, minimum 1,000. */
  everyMs?: number;
  /** Called when a round fails for a passing reason (network, 5xx, too many requests); following goes on. */
  onError?: (error: FlyItalyADSBError) => void;
}

export class FlyItalyADSB {
  readonly #key: string;
  readonly #base: string;
  readonly #agent: string;
  readonly #timeoutMs: number;
  readonly #maxRetryWaitMs: number;
  readonly #fetch: typeof globalThis.fetch;
  #usage: Usage | undefined;

  constructor(options: ClientOptions = {}) {
    const key = (options.apiKey ?? globalThis.process?.env?.["FLYITALYADSB_API_KEY"] ?? "").trim();
    if (!key) {
      throw new TypeError(`No API key: pass { apiKey } or set FLYITALYADSB_API_KEY. A free key takes a minute, commercial use allowed: ${FREE_KEY}`);
    }
    this.#key = key;
    this.#base = (options.baseUrl ?? BASE_URL).replace(/\/+$/, "");
    this.#agent = [options.userAgent, `flyitalyadsb-node/${VERSION}`].filter(Boolean).join(" ");
    this.#timeoutMs = options.timeoutMs ?? 30_000;
    this.#maxRetryWaitMs = options.maxRetryWaitMs ?? 30_000;
    this.#fetch = options.fetch ?? globalThis.fetch;
  }

  /** The key's plan and this month's use, from the last answer. Undefined before the first one. */
  get usage(): Usage | undefined {
    return this.#usage;
  }

  /** Every aircraft within `radiusKm` kilometres of a point. The largest radius depends on the plan. */
  near(lat: number, lon: number, radiusKm: number, options: ListOptions = {}): Promise<AircraftList> {
    return this.#list(areaPath(lat, lon, radiusKm), options);
  }

  /** Every aircraft in the world, in one request. Needs the Pro or Production plan. */
  world(options: ListOptions = {}): Promise<AircraftList> {
    return this.near(0, 0, 20_040, options);
  }

  /** The military aircraft seen now, worldwide, on every plan. */
  military(options: ListOptions = {}): Promise<AircraftList> {
    return this.#list("/mil", options);
  }

  /** The aircraft sending a squawk now, worldwide, e.g. `"7700"`. */
  squawk(code: string, options: ListOptions = {}): Promise<AircraftList> {
    if (!/^[0-7]{4}$/.test(code)) throw new RangeError(`a squawk is 4 digits from 0 to 7, not ${JSON.stringify(code)}`);
    return this.#list(`/sqk/${code}`, options);
  }

  /** One aircraft by 24-bit ICAO address, or `null` if it is not seen now. */
  icao(hex: string, options: ListOptions = {}): Promise<Aircraft | null> {
    return this.#one("icao", hex, options);
  }

  /** One aircraft by callsign, or `null` if it is not seen now. A flight number (`FR5518`) is tried too. */
  callsign(callsign: string, options: ListOptions = {}): Promise<Aircraft | null> {
    return this.#one("callsign", callsign, options);
  }

  /** One aircraft by registration, or `null` if it is not seen now. */
  registration(registration: string, options: ListOptions = {}): Promise<Aircraft | null> {
    return this.#one("reg", registration, options);
  }

  /** The flights seen leaving or reaching an airport (ICAO or IATA code) on one UTC day, `YYYY-MM-DD`. */
  airportFlights(code: string, options: CallOptions & { type?: "departures" | "arrivals"; date?: string } = {}): Promise<AirportFlights> {
    return this.get(`/flights/airport/${segment(code, "airport")}`, { type: options.type, date: options.date }, options);
  }

  /** The flights of one aircraft, by ICAO address. How far back depends on the plan. */
  aircraftFlights(hex: string, options: CallOptions & { from?: string; to?: string } = {}): Promise<AircraftFlights> {
    return this.get(`/flights/icao/${segment(hex, "icao")}`, { from: options.from, to: options.to }, options);
  }

  /**
   * The same area again and again: `for await (const { ac } of client.follow(45.46, 9.19, 50)) { ... }`.
   *
   * One request at a time, however slow your code is. A round that fails for a passing reason is skipped
   * (see `onError`); a bad key or a plan limit that waiting will not lift is thrown. Stop with `break` or `signal`.
   */
  async *follow(lat: number, lon: number, radiusKm: number, options: FollowOptions = {}): AsyncGenerator<AircraftList, void, undefined> {
    const everyMs = options.everyMs ?? 10_000;
    if (!(everyMs >= 1_000)) throw new RangeError(`everyMs must be at least 1000, not ${everyMs}`);
    const path = areaPath(lat, lon, radiusKm);
    while (!options.signal?.aborted) {
      const next = Date.now() + everyMs;
      let list: AircraftList | undefined;
      let pauseMs = 0;
      try {
        list = await this.#list<AircraftList>(path, options);
      } catch (error) {
        if (options.signal?.aborted) return;
        if (!isPassing(error)) throw error;
        options.onError?.(error);
        if (error instanceof ApiError) pauseMs = (error.retryAfter ?? 0) * 1_000;
      }
      if (list) yield list;
      try {
        await sleep(Math.max(next - Date.now(), pauseMs), options.signal);
      } catch {
        return;
      }
    }
  }

  /** Any other GET, e.g. `get("/overflights", { lat, lon, dist, from, to })`. Resolves to the JSON as sent. */
  async get<T = unknown>(path: string, query: Record<string, string | number | undefined> = {}, options: CallOptions = {}): Promise<T> {
    const url = new URL(this.#base + (path.startsWith("/") ? path : `/${path}`));
    for (const [name, value] of Object.entries(query)) {
      if (value !== undefined) url.searchParams.set(name, String(value));
    }
    for (let attempt = 0; ; attempt++) {
      const { status, text, retryAfter } = await this.#send(url, options.signal);
      if (status >= 200 && status < 300) {
        try {
          return JSON.parse(text) as T;
        } catch (cause) {
          throw new TransportError(`GET ${url.pathname}: the answer is not JSON`, { cause });
        }
      }
      const waitMs = (retryAfter ?? Infinity) * 1_000;
      if ((status === 429 || status === 503) && attempt < MAX_RETRIES && waitMs <= this.#maxRetryWaitMs) {
        await sleep(waitMs, options.signal);
        continue;
      }
      throw errorFrom(status, text, retryAfter);
    }
  }

  #list<T extends AircraftList>(path: string, { fields, with: extra, signal }: ListOptions): Promise<T> {
    return this.get<T>(path, listQuery(fields, extra), signal ? { signal } : {});
  }

  async #one(kind: string, value: string, { fields, with: extra, signal }: ListOptions): Promise<Aircraft | null> {
    try {
      return await this.get<Aircraft>(`/${kind}/${segment(value, kind)}`, listQuery(fields, extra), signal ? { signal } : {});
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) return null;
      throw error;
    }
  }

  async #send(url: URL, signal: AbortSignal | undefined): Promise<{ status: number; text: string; retryAfter: number | undefined }> {
    const timeout = AbortSignal.timeout(this.#timeoutMs);
    try {
      const response = await this.#fetch(url, {
        headers: { "X-Api-Key": this.#key, "User-Agent": this.#agent, Accept: "application/json" },
        redirect: "manual",
        signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
      });
      const text = await response.text();
      this.#remember(response.headers);
      const seconds = Number(response.headers.get("retry-after") ?? NaN);
      return { status: response.status, text, retryAfter: seconds >= 0 ? seconds : undefined };
    } catch (cause) {
      if (signal?.aborted) throw signal.reason;
      const why = timeout.aborted ? `no answer within ${this.#timeoutMs} ms` : "the request failed";
      throw new TransportError(`GET ${url.pathname}: ${why}`, { cause });
    }
  }

  #remember(headers: Headers): void {
    const plan = headers.get("x-fia-plan");
    if (!plan) return;
    const number = (name: string) => {
      const value = headers.get(name);
      return value === null || value === "" || Number.isNaN(Number(value)) ? undefined : Number(value);
    };
    this.#usage = {
      plan,
      limitPerMinute: number("x-fia-limit-per-min"),
      quotaMonth: number("x-fia-quota-month"),
      usedMonth: number("x-fia-used-month"),
    };
  }
}

function areaPath(lat: number, lon: number, radiusKm: number): string {
  within(lat, "lat", -90, 90);
  within(lon, "lon", -180, 180);
  within(radiusKm, "radiusKm", 0, 20_040);
  return `/lat/${decimal(lat)}/lon/${decimal(lon)}/dist/${decimal(radiusKm)}`;
}

function within(value: number, name: string, min: number, max: number): void {
  if (typeof value !== "number" || !(value >= min && value <= max)) {
    throw new RangeError(`${name} must be a number from ${min} to ${max}, not ${String(value)}`);
  }
}

/** At most 6 decimals (about 10 cm) and never an exponent, which the API would not read. */
function decimal(value: number): string {
  const text = value.toFixed(6).replace(/\.?0+$/, "");
  return text === "-0" ? "0" : text;
}

function segment(value: string, name: string): string {
  const text = String(value).trim();
  if (!text || text === "." || text === "..") throw new RangeError(`${name} is empty or not valid`);
  return encodeURIComponent(text);
}

function listQuery(fields: ListOptions["fields"], extra: ListOptions["with"]): Record<string, string | undefined> {
  return { fields: typeof fields === "string" ? fields : fields?.join(","), with: extra };
}

function isPassing(error: unknown): error is FlyItalyADSBError {
  if (error instanceof TransportError) return true;
  if (!(error instanceof ApiError) || error instanceof AuthError) return false;
  // A month's quota is a 429 too, but waiting a few seconds does not bring it back.
  return error.status >= 500 || (error.status === 429 && !("quota_month" in error.body || "resets" in error.body));
}

function sleep(ms: number, signal: AbortSignal | undefined): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(signal.reason);
    const stop = () => {
      clearTimeout(timer);
      reject(signal?.reason);
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", stop);
      resolve();
    }, ms);
    signal?.addEventListener("abort", stop, { once: true });
  });
}
