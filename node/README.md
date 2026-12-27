# flyitalyadsb

Live aircraft positions for Node.js and TypeScript. Ask for an area, one aircraft or the whole world, and get JSON.

The data comes from [FlyItalyADSB](https://flyitalyadsb.com/data/api/?utm_source=npm&utm_campaign=node-client), a global community network with about 3,200 ADS-B receivers. The service is operated by Nesso Labs S.r.l. The data is unfiltered, military aircraft included, and you can use it commercially on every plan, Free included.

This is the official client. It has no dependencies.

```sh
npm install flyitalyadsb
```

Get a [free key](https://flyitalyadsb.com/data/api/?utm_source=npm&utm_campaign=node-client#api-key) by email, put it in `FLYITALYADSB_API_KEY`, then:

```js
import { FlyItalyADSB, callsign } from "flyitalyadsb";

const client = new FlyItalyADSB({ userAgent: "my-app/1.0" });

// Aircraft within 25 km of London Heathrow
const { ac } = await client.near(51.47, -0.45, 25);
for (const a of ac) console.log(callsign(a) ?? a.hex, a.t, a.alt_baro);
```

You need Node.js 20.19 or later. Keep the key on your server: in a web page or an app anyone can read it.

## Follow an area

Most programs ask for the same area every few seconds. `follow` does that, one request at a time:

```js
for await (const { ac } of client.follow(45.46, 9.19, 50, { everyMs: 5_000, fields: "light" })) {
  console.log(ac.length, "aircraft around Milan");
}
```

If a round fails because of the network or a busy server, it skips it and goes on; pass `onError` to know. A wrong key or a month's quota used up ends the loop with an error. Leave with `break`, or pass an `AbortSignal`.

If many people use your app, run one `follow` on your server and send its result to all of them. They then cost you one request, not one each.

`fields: "light"` keeps the 14 fields a map needs and makes the answer much smaller. The military flag is not one of them: for `isMilitary()` ask for `["light", "dbFlags"]`.

## What you can ask

| | |
|---|---|
| `near(lat, lon, radiusKm)` | every aircraft around a point |
| `world()` | every aircraft in the world, in one request (Pro and Production plans) |
| `icao(hex)`, `callsign(text)`, `registration(text)` | one aircraft, or `null` if it is not seen now |
| `military()`, `squawk("7700")` | worldwide lists |
| `airportFlights("LIML", { type: "arrivals" })` | the flights seen at an airport in one day |
| `aircraftFlights(hex)` | the recent flights of one aircraft |
| `follow(lat, lon, radiusKm)` | an area, again and again |
| `get(path, query)` | [any other endpoint](https://flyitalyadsb.com/data/api/docs/endpoints/) |

Answers are the API's JSON, unchanged, so the [field list](https://flyitalyadsb.com/data/api/docs/fields/) applies as it is. Flights are what the receivers saw, not an airline schedule.

## Limits and errors

When the API says "try again in N seconds", the client waits and retries, up to three times and never longer than `maxRetryWaitMs` (30 seconds). Everything else is thrown:

```js
import { PlanLimitError } from "flyitalyadsb";

try {
  await client.world();
} catch (error) {
  if (error instanceof PlanLimitError) console.log(error.message, error.upgradeTo); // "pro"
  else throw error;
}
```

`AuthError` is a missing or wrong key, `TransportError` no usable answer, `ApiError` any other error status. `client.usage` tells your plan and how many requests you have made this month.

What each plan includes: [plans and prices](https://flyitalyadsb.com/data/api/?utm_source=npm&utm_campaign=node-client#piani).

## Webhooks

`verifyWebhook` checks that an [alert](https://flyitalyadsb.com/data/api/docs/alerts/) comes from us. It needs the body as received, before it is parsed:

```js
import { verifyWebhook } from "flyitalyadsb";

app.post("/fia-hook", express.raw({ type: "application/json" }), (req, res) => {
  if (!verifyWebhook(process.env.FIA_WEBHOOK_SECRET, req.headers, req.body)) return res.sendStatus(401);
  res.sendStatus(204);
  const alert = JSON.parse(req.body);
});
```

## Credit

The data is CC BY-SA 4.0: show `ATTRIBUTION` (`Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0`) where people see it. This library is MIT.
