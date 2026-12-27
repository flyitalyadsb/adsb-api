/** Base class of every error this library throws on purpose, except invalid arguments (`TypeError`, `RangeError`). */
export class FlyItalyADSBError extends Error {
  override name = "FlyItalyADSBError";
}

/** No usable answer: network failure, timeout, or a body that is not JSON. */
export class TransportError extends FlyItalyADSBError {
  override name = "TransportError";
}

/** The API answered with an error status. */
export class ApiError extends FlyItalyADSBError {
  override name = "ApiError";
  /** HTTP status. */
  readonly status: number;
  /** The API's machine-readable code, when it sends one, e.g. `"busy"` or `"plan-feature"`. */
  readonly code: string | undefined;
  /** The JSON body as sent; empty when the answer was not JSON. */
  readonly body: Readonly<Record<string, unknown>>;
  /** Seconds the API asked to wait (`Retry-After`). */
  readonly retryAfter: number | undefined;

  constructor(message: string, status: number, body: Record<string, unknown> = {}, retryAfter?: number) {
    super(message);
    this.status = status;
    this.body = body;
    this.code = typeof body["code"] === "string" ? body["code"] : undefined;
    this.retryAfter = retryAfter;
  }
}

/** 401: the key is missing or not valid. A regenerated key replaces the old one. */
export class AuthError extends ApiError {
  override name = "AuthError";
}

/** 403 or 429: a limit of the key's plan. Refused requests are not counted and never billed. */
export class PlanLimitError extends ApiError {
  override name = "PlanLimitError";
  /** The cheapest plan that would allow the request; undefined when none would. */
  get upgradeTo(): "starter" | "pro" | "production" | undefined {
    const plan = this.body["upgrade_to"];
    return plan === "starter" || plan === "pro" || plan === "production" ? plan : undefined;
  }
  /** The largest radius of the plan, in km, when the radius was the problem. */
  get maxRadiusKm(): number | undefined {
    const km = this.body["max_radius_km"];
    return typeof km === "number" ? km : undefined;
  }
}

const ERRORS_DOCS = "https://flyitalyadsb.com/data/api/docs/limits-and-errors/";

export function errorFrom(status: number, text: string, retryAfter: number | undefined): ApiError {
  let body: unknown;
  try {
    body = JSON.parse(text);
  } catch {
    body = undefined;
  }
  if (typeof body !== "object" || body === null || Array.isArray(body)) {
    const message =
      status >= 300 && status < 400
        ? `HTTP ${status}: an unexpected redirect, not followed so that the key stays with the API`
        : /<html|<!doctype/i.test(text.slice(0, 4096))
          ? `HTTP ${status}: a web page instead of JSON, so the request was stopped before the API. Set userAgent to your app's name. ${ERRORS_DOCS}`
          : `HTTP ${status}: ${text.slice(0, 200).trim() || "empty answer"}`;
    return new ApiError(message, status, {}, retryAfter);
  }
  const fields = body as Record<string, unknown>;
  let message = `HTTP ${status}: ${typeof fields["error"] === "string" ? fields["error"] : "error"}`;
  if (typeof fields["upgrade_to"] === "string") message += ` (the ${fields["upgrade_to"]} plan allows it)`;
  if (typeof fields["help"] === "string") message += ` ${fields["help"]}`;
  if (status === 401) return new AuthError(message, status, fields, retryAfter);
  if (status === 403 || status === 429) return new PlanLimitError(message, status, fields, retryAfter);
  return new ApiError(message, status, fields, retryAfter);
}
