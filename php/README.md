# flyitalyadsb for PHP

Live aircraft positions for PHP and Laravel. Ask for an area, one aircraft or the whole world, and get arrays.

The data comes from [FlyItalyADSB](https://flyitalyadsb.com/data/api/?utm_source=packagist&utm_campaign=php-client), a global community network with about 3,200 ADS-B receivers. The service is operated by Nesso Labs S.r.l. The data is unfiltered, military aircraft included, and you can use it commercially on every plan, Free included.

This is the official client. It needs PHP 8.2 or later with curl, and no other package.

```sh
composer require flyitalyadsb/flyitalyadsb
```

Get a [free key](https://flyitalyadsb.com/data/api/?utm_source=packagist&utm_campaign=php-client#api-key) by email, put it in `FLYITALYADSB_API_KEY`, then:

```php
use FlyItalyADSB\Client;

$client = new Client(userAgent: 'my-app/1.0');

// Aircraft within 25 km of London Heathrow
foreach ($client->near(51.47, -0.45, 25)['ac'] as $a) {
    echo trim($a['flight'] ?? $a['hex']), ' ', $a['t'] ?? '', PHP_EOL;
}
```

## Laravel

Put the key in `.env`. Laravel finds the package by itself and gives you a ready client:

```php
Route::get('/overhead', function (FlyItalyADSB\Client $client) {
    return Cache::remember('overhead', 10, fn () => $client->near(45.46, 9.19, 50, fields: ['light']));
});
```

The cache matters: with it, a thousand visitors cost you one request every 10 seconds, not a thousand.

## Good to know

- **Answers are the API's JSON as arrays**, so the [field list](https://flyitalyadsb.com/data/api/docs/fields/) applies as it is. A field the aircraft does not send is missing: use `??`.
- **`fields: ['light']`** is a ready-made set for a map, without the military flag: add `'dbFlags'` if you need it. An aircraft is military when `($a['dbFlags'] ?? 0) & 1`.
- **An aircraft not seen now** is `null`: `$client->registration('G-TTSI')`.
- **When the API says "try again in N seconds"**, the client waits and retries, up to three times, if N is at most `maxRetryWait` (5 seconds, because in a web request your visitor waits too). In a queue or a script you can raise it.
- **`PlanLimitException`** is a limit of your plan, and `upgradeTo()` the cheapest plan that lifts it. `AuthException` is a missing or wrong key, `ApiException` any other error, `TransportException` no usable answer.
- **Every other endpoint:** `$client->get('/events', ['lat' => 45.5, 'lon' => 9.2, 'dist' => 100])`. [The list](https://flyitalyadsb.com/data/api/docs/endpoints/).
- **`Webhook::verify($secret, $request->headers->all(), $request->getContent())`** checks that an [alert](https://flyitalyadsb.com/data/api/docs/alerts/) comes from us.

What each plan includes: [plans and prices](https://flyitalyadsb.com/data/api/?utm_source=packagist&utm_campaign=php-client#piani).

The data is CC BY-SA 4.0: show `Client::ATTRIBUTION` where people see it. This library is MIT.
