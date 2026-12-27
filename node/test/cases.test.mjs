// The behaviour shared by every FlyItalyADSB client library: ../../clients/cases.json.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { ApiError, AuthError, FlyItalyADSB, PlanLimitError } from "../dist/index.js";
import { fakeApi, skipPauses } from "./helpers.mjs";

const { cases } = JSON.parse(readFileSync(new URL("../../clients/cases.json", import.meta.url)));
const kindOf = (e) =>
  e instanceof AuthError ? "auth" : e instanceof PlanLimitError ? "limit" : e instanceof ApiError ? "api" : e instanceof RangeError ? "input" : e?.name;

for (const c of cases) {
  test(c.name, async (t) => {
    const api = await fakeApi(t, c.answers);
    const pauses = skipPauses(t);
    const client = new FlyItalyADSB({ apiKey: "test-key", baseUrl: api.baseUrl });
    const [method, ...args] = c.call.map((a) => (a === "NaN" ? NaN : a));
    let result, error;
    try {
      result = await client[method](...args);
    } catch (e) {
      error = e;
    }
    assert.deepEqual(api.requests.map((r) => r.line), c.requests);
    for (const r of api.requests) assert.equal(r.headers["x-api-key"], "test-key");
    assert.deepEqual(pauses.map((ms) => ms / 1000), c.waits_s ?? []);
    if (!c.error) {
      assert.ifError(error);
      assert.deepEqual(result, c.result);
      return;
    }
    assert.equal(kindOf(error), c.error.kind, String(error));
    if (c.error.status) assert.equal(error.status, c.error.status);
    if (c.error.code) assert.equal(error.code, c.error.code);
    if (c.error.upgrade_to) assert.equal(error.upgradeTo, c.error.upgrade_to);
    if (c.error.retry_after_s) assert.equal(error.retryAfter, c.error.retry_after_s);
    assert.doesNotMatch(`${error}${JSON.stringify(error)}${error.stack}`, /test-key/, "the key must never be in an error");
  });
}
