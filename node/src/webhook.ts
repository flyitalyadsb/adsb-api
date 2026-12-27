import { createHmac, timingSafeEqual } from "node:crypto";

type HeaderSource = Headers | Record<string, string | string[] | undefined>;

/**
 * True when a webhook really comes from FlyItalyADSB and is recent.
 *
 * `rawBody` is the body as received, before `JSON.parse`: parsing and writing it again changes the bytes.
 * Ignore duplicates with the `webhook-id` header, which stays the same on every retry.
 */
export function verifyWebhook(secret: string, headers: HeaderSource, rawBody: string | Uint8Array, toleranceSeconds = 300): boolean {
  const read = (name: string): string => {
    const value = headers instanceof Headers ? headers.get(name) : headers[name];
    return typeof value === "string" ? value : "";
  };
  const id = read("webhook-id");
  const timestamp = read("webhook-timestamp");
  if (!id || !/^\d+$/.test(timestamp)) return false;
  if (Math.abs(Date.now() / 1000 - Number(timestamp)) > toleranceSeconds) return false;
  const key = Buffer.from(secret.replace(/^whsec_/, ""), "base64");
  if (key.length === 0) throw new TypeError("the webhook secret is empty or not valid");
  const expected = createHmac("sha256", key).update(`${id}.${timestamp}.`).update(rawBody).digest();
  return read("webhook-signature")
    .split(" ")
    .filter((entry) => entry.startsWith("v1,"))
    .some((entry) => {
      const given = Buffer.from(entry.slice(3), "base64");
      return given.length === expected.length && timingSafeEqual(given, expected);
    });
}
