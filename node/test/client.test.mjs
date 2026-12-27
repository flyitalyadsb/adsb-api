import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { inspect } from "node:util";
import test from "node:test";
import { AuthError, FlyItalyADSB, PlanLimitError, TransportError, callsign, isMilitary, verifyWebhook } from "../dist/index.js";
import { fakeApi, skipPauses } from "./helpers.mjs";

const list = (now) => ({ status: 200, body: { now, count: 0, ac: [] } });
const make = (api, more) => new FlyItalyADSB({ apiKey: "test-key", baseUrl: api.baseUrl, ...more });

test("without a key it says where to get one", () => {
  const saved = process.env.FLYITALYADSB_API_KEY;
  delete process.env.FLYITALYADSB_API_KEY;
  try {
    assert.throws(() => new FlyItalyADSB(), /free key/i);
  } finally {
    if (saved !== undefined) process.env.FLYITALYADSB_API_KEY = saved;
  }
});

test("printing the client does not print the key", async (t) => {
  const api = await fakeApi(t, [list(1)]);
  const client = make(api);
  assert.doesNotMatch(inspect(client, { depth: 9, showHidden: true }) + JSON.stringify(client), /test-key/);
});

test("the app's name goes before the library's, and usage comes from the headers", async (t) => {
  const api = await fakeApi(t, [{ ...list(1), headers: { "X-FIA-Plan": "free", "X-FIA-Limit-Per-Min": "30", "X-FIA-Quota-Month": "300000", "X-FIA-Used-Month": "0" } }]);
  const client = make(api, { userAgent: "my-app/1.0" });
  assert.equal(client.usage, undefined);
  await client.military();
  assert.match(api.requests[0].headers["user-agent"], /^my-app\/1\.0 flyitalyadsb-node\/\d/);
  assert.deepEqual(client.usage, { plan: "free", limitPerMinute: 30, quotaMonth: 300000, usedMonth: 0 });
});

test("no answer in time is a TransportError that says so", async (t) => {
  const api = await fakeApi(t, [{ hang: true }]);
  await assert.rejects(make(api, { timeoutMs: 50 }).military(), (e) => e instanceof TransportError && /50 ms/.test(e.message));
});

test("cancelling stops a pause before a retry", async (t) => {
  const api = await fakeApi(t, [{ status: 503, headers: { "Retry-After": "20" }, body: { error: "busy" } }]);
  const stop = new AbortController();
  const started = Date.now();
  setTimeout(() => stop.abort(new Error("enough")), 80);
  await assert.rejects(make(api).military({ signal: stop.signal }), /enough/);
  assert.ok(Date.now() - started < 2_000);
  assert.equal(api.requests.length, 1);
});

test("follow: goes on after a dropped connection and a 500, then stops with break", async (t) => {
  skipPauses(t);
  const api = await fakeApi(t, [list(1), { drop: true }, { status: 500, body: { error: "oops" } }, list(2)]);
  const seen = [], errors = [];
  for await (const { now } of make(api).follow(45, 9, 50, { onError: (e) => errors.push(e.name) })) {
    seen.push(now);
    if (seen.length === 2) break;
  }
  assert.deepEqual(seen, [1, 2]);
  assert.deepEqual(errors, ["TransportError", "ApiError"]);
  assert.equal(api.requests.length, 4);
});

for (const [what, answer, type] of [
  ["a bad key", { status: 401, body: { error: "invalid key" } }, AuthError],
  ["the month's quota used up", { status: 429, headers: { "Retry-After": "90000" }, body: { error: "quota", quota_month: 300000, resets: "2027-01-01" } }, PlanLimitError],
]) {
  test(`follow: ${what} ends it with an error, instead of asking forever`, async (t) => {
    skipPauses(t);
    const api = await fakeApi(t, [answer]);
    await assert.rejects(make(api).follow(45, 9, 50).next(), type);
    assert.equal(api.requests.length, 1);
  });
}

test("follow: the signal ends it quietly", async (t) => {
  const api = await fakeApi(t, [list(1)]);
  const stop = new AbortController();
  let rounds = 0;
  for await (const _ of make(api).follow(45, 9, 50, { signal: stop.signal })) {
    rounds++;
    setTimeout(() => stop.abort(), 30);
  }
  assert.equal(rounds, 1);
});

test("callsign and military flag", () => {
  assert.equal(callsign({ hex: "1", flight: "RYR1  " }), "RYR1");
  assert.equal(callsign({ hex: "1", flight: "        " }), undefined);
  assert.equal(isMilitary({ hex: "1", dbFlags: 9 }), true);
  assert.equal(isMilitary({ hex: "1", dbFlags: 8 }), false);
});

const { webhook } = JSON.parse(readFileSync(new URL("../../clients/cases.json", import.meta.url)));
const SECRET = `whsec_${Buffer.from(webhook.signed_with).toString("base64")}`;
const HEADERS = webhook.headers;
const BODY = webhook.body;

test("webhook: a signed delivery is valid; a changed body, an old one and a missing header are not", () => {
  assert.equal(verifyWebhook(SECRET, HEADERS, BODY, Infinity), true);
  assert.equal(verifyWebhook(SECRET, new Headers(HEADERS), Buffer.from(BODY), Infinity), true);
  assert.equal(verifyWebhook(SECRET, HEADERS, BODY.replace("45.42", "45.43"), Infinity), false);
  assert.equal(verifyWebhook(SECRET, HEADERS, BODY), false);
  assert.equal(verifyWebhook(SECRET, {}, BODY, Infinity), false);
});
