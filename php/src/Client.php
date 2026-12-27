<?php

declare(strict_types=1);

namespace FlyItalyADSB;

/**
 * Asks the FlyItalyADSB API. Answers are the API's JSON as PHP arrays, with the API's own
 * field names: https://flyitalyadsb.com/data/api/docs/fields/
 *
 * @phpstan-type Aircraft array{hex: string, flight?: string, r?: string, t?: string, type?: string, dbFlags?: int, lat?: float|int, lon?: float|int, alt_baro?: float|int|'ground', alt_geom?: float|int, gs?: float|int, track?: float|int, baro_rate?: float|int, squawk?: string, seen_pos?: float|int}
 * @phpstan-type AircraftList array{now: float|int, count: int, ac: list<Aircraft>}
 */
final class Client
{
    public const VERSION = '0.1.0';

    /** The credit the data's licence asks for: show it where people see the data. */
    public const ATTRIBUTION = 'Flight data: FlyItalyADSB (flyitalyadsb.com), CC BY-SA 4.0';

    private const BASE_URL = 'https://api.flyitalyadsb.com/v2';
    private const FREE_KEY = 'https://flyitalyadsb.com/data/api/?utm_source=packagist&utm_campaign=php-client#api-key';
    private const MAX_RETRIES = 3;
    private const WORLD_KM = 20040;

    private readonly string $apiKey;
    /** @var non-empty-string */
    private readonly string $agent;
    private readonly string $baseUrl;
    private readonly \Closure $sleep;
    private ?\CurlHandle $curl = null;
    private ?Usage $usage = null;

    /**
     * @param string|null $apiKey your key; by default the FLYITALYADSB_API_KEY environment variable
     * @param string|null $userAgent your app's name and version, for example "my-app/1.0"
     * @param int $maxRetryWait the longest pause, in seconds, the client takes on its own when the
     *                          API answers "try again in N seconds". In a web request the visitor
     *                          waits too: keep it short there. 0 never waits.
     * @param int $timeout seconds to wait for each answer
     * @param (callable(int): void)|null $sleep replaces sleep(), for tests
     */
    public function __construct(
        #[\SensitiveParameter] ?string $apiKey = null,
        ?string $userAgent = null,
        private readonly int $maxRetryWait = 5,
        private readonly int $timeout = 30,
        ?string $baseUrl = null,
        ?callable $sleep = null,
    ) {
        $this->apiKey = trim($apiKey ?? (getenv('FLYITALYADSB_API_KEY') ?: ''));
        if ($this->apiKey === '') {
            throw new \InvalidArgumentException('No API key: pass it or set FLYITALYADSB_API_KEY. A free key takes a minute, commercial use allowed: ' . self::FREE_KEY);
        }
        if (preg_match('/[\r\n]/', $this->apiKey . $userAgent) === 1) {
            throw new \InvalidArgumentException('The key and the user agent must be on one line.');
        }
        $this->agent = ($userAgent === null ? '' : "$userAgent ") . 'flyitalyadsb-php/' . self::VERSION;
        $this->baseUrl = rtrim($baseUrl ?? self::BASE_URL, '/');
        $this->sleep = \Closure::fromCallable($sleep ?? static function (int $seconds): void {
            sleep($seconds);
        });
    }

    /** Keeps the key out of var_dump() and of error pages.
     * @return array<string, mixed> */
    public function __debugInfo(): array
    {
        return ['baseUrl' => $this->baseUrl, 'usage' => $this->usage];
    }

    /** @return array<string, mixed> */
    public function __serialize(): array
    {
        throw new \LogicException('The client holds your key: do not serialize it.');
    }

    /** The key's plan and this month's use, from the last answer; null before the first one. */
    public function usage(): ?Usage
    {
        return $this->usage;
    }

    /**
     * Every aircraft within $radiusKm kilometres of a point. The largest radius depends on the plan.
     *
     * @param list<string> $fields only these fields, which makes the answer much smaller; "light" is a ready-made set for a map
     * @param bool $route adds the usual route of each callsign
     * @return AircraftList
     */
    public function near(float $lat, float $lon, float $radiusKm, array $fields = [], bool $route = false): array
    {
        self::within($lat, 'lat', -90, 90);
        self::within($lon, 'lon', -180, 180);
        self::within($radiusKm, 'radiusKm', 0, self::WORLD_KM);

        return $this->aircraft(sprintf('/lat/%s/lon/%s/dist/%s', self::decimal($lat), self::decimal($lon), self::decimal($radiusKm)), $fields, $route);
    }

    /**
     * Every aircraft in the world, in one request. Needs the Pro or Production plan, and some
     * tens of MB of memory: pass $fields.
     *
     * @param list<string> $fields
     * @return AircraftList
     */
    public function world(array $fields = [], bool $route = false): array
    {
        return $this->near(0, 0, self::WORLD_KM, $fields, $route);
    }

    /**
     * The military aircraft seen now, worldwide.
     *
     * @param list<string> $fields
     * @return AircraftList
     */
    public function military(array $fields = [], bool $route = false): array
    {
        return $this->aircraft('/mil', $fields, $route);
    }

    /**
     * The aircraft sending a squawk now, worldwide, for example "7700".
     *
     * @param list<string> $fields
     * @return AircraftList
     */
    public function squawk(string $code, array $fields = [], bool $route = false): array
    {
        if (preg_match('/^[0-7]{4}$/D', $code) !== 1) {
            throw new \InvalidArgumentException("A squawk is 4 digits from 0 to 7, not \"$code\".");
        }

        return $this->aircraft("/sqk/$code", $fields, $route);
    }

    /**
     * One aircraft by 24-bit ICAO address, or null when it is not seen now.
     *
     * @return Aircraft|null
     */
    public function icao(string $hex, bool $route = false): ?array
    {
        return $this->one('icao', $hex, $route);
    }

    /**
     * One aircraft by callsign, or null when it is not seen now. A flight number (FR5518) is tried too.
     *
     * @return Aircraft|null
     */
    public function callsign(string $callsign, bool $route = false): ?array
    {
        return $this->one('callsign', $callsign, $route);
    }

    /**
     * One aircraft by registration, or null when it is not seen now.
     *
     * @return Aircraft|null
     */
    public function registration(string $registration, bool $route = false): ?array
    {
        return $this->one('reg', $registration, $route);
    }

    /**
     * The flights seen leaving an airport (ICAO or IATA code) on one UTC day. Observed, not a schedule.
     *
     * @return array<string, mixed>
     */
    public function departures(string $airport, ?\DateTimeInterface $day = null): array
    {
        return $this->airport($airport, 'departures', $day);
    }

    /**
     * The flights seen reaching an airport on one UTC day.
     *
     * @return array<string, mixed>
     */
    public function arrivals(string $airport, ?\DateTimeInterface $day = null): array
    {
        return $this->airport($airport, 'arrivals', $day);
    }

    /**
     * The recent flights of one aircraft, by 24-bit ICAO address. How far back depends on the plan.
     *
     * @return array<string, mixed>
     */
    public function aircraftFlights(string $hex): array
    {
        return $this->get('/flights/icao/' . self::segment($hex));
    }

    /**
     * Any other endpoint, for example get('/events', ['lat' => 45.5, 'lon' => 9.2, 'dist' => 100]).
     *
     * @param array<string, string|int|float|null> $query
     * @return array<string, mixed>
     */
    public function get(string $path, array $query = []): array
    {
        $path = '/' . ltrim($path, '/');
        $url = $this->baseUrl . $path;
        $query = array_filter($query, static fn($value): bool => $value !== null);
        if ($query !== []) {
            $url .= '?' . http_build_query($query, '', '&', PHP_QUERY_RFC3986);
        }
        for ($attempt = 0; ; $attempt++) {
            [$status, $text, $retryAfter] = $this->send($url, $path);
            if ($status >= 200 && $status < 300) {
                $data = json_decode($text, true);
                if (!is_array($data)) {
                    throw new TransportException("GET $path: the answer is not JSON");
                }

                /** @var array<string, mixed> $data */
                return $data;
            }
            $again = ($status === 429 || $status === 503) && $attempt < self::MAX_RETRIES;
            if ($again && $retryAfter !== null && $retryAfter <= $this->maxRetryWait) {
                ($this->sleep)($retryAfter);
                continue;
            }
            throw ApiException::fromAnswer($status, $text, $retryAfter);
        }
    }

    /**
     * @param non-empty-string $url
     * @return array{int, string, int|null} status, body, seconds to wait
     */
    private function send(string $url, string $path): array
    {
        $headers = [];
        // One handle for all requests, so that the connection stays open between them.
        $this->curl ??= curl_init();
        curl_setopt_array($this->curl, [
            CURLOPT_URL => $url,
            CURLOPT_HTTPHEADER => ['X-Api-Key: ' . $this->apiKey, 'Accept: application/json'],
            CURLOPT_USERAGENT => $this->agent,
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_FOLLOWLOCATION => false, // a redirect would take the key somewhere else
            CURLOPT_ENCODING => '', // every compression curl knows
            CURLOPT_CONNECTTIMEOUT => min(10, $this->timeout),
            CURLOPT_TIMEOUT => $this->timeout,
            CURLOPT_HEADERFUNCTION => static function (\CurlHandle $curl, string $line) use (&$headers): int {
                if (str_contains($line, ':')) {
                    [$name, $value] = explode(':', $line, 2);
                    $headers[strtolower(trim($name))] = trim($value);
                }

                return strlen($line);
            },
        ]);
        $text = curl_exec($this->curl);
        if (!is_string($text)) {
            throw new TransportException("GET $path: " . curl_error($this->curl));
        }
        $number = static fn(string $name): ?int => ctype_digit($headers[$name] ?? '') ? (int) $headers[$name] : null;
        if (($headers['x-fia-plan'] ?? '') !== '') {
            $this->usage = new Usage($headers['x-fia-plan'], $number('x-fia-limit-per-min'), $number('x-fia-quota-month'), $number('x-fia-used-month'));
        }

        return [curl_getinfo($this->curl, CURLINFO_RESPONSE_CODE), $text, $number('retry-after')];
    }

    /**
     * @param list<string> $fields
     * @return AircraftList
     */
    private function aircraft(string $path, array $fields, bool $route): array
    {
        /** @var AircraftList */
        return $this->get($path, ['fields' => $fields === [] ? null : implode(',', $fields), 'with' => $route ? 'route' : null]);
    }

    /** @return Aircraft|null */
    private function one(string $kind, string $value, bool $route): ?array
    {
        try {
            /** @var Aircraft */
            return $this->get("/$kind/" . self::segment($value), ['with' => $route ? 'route' : null]);
        } catch (ApiException $e) {
            if ($e->status === 404) {
                return null;
            }
            throw $e;
        }
    }

    /** @return array<string, mixed> */
    private function airport(string $code, string $type, ?\DateTimeInterface $day): array
    {
        $date = $day === null ? null : \DateTimeImmutable::createFromInterface($day)->setTimezone(new \DateTimeZone('UTC'))->format('Y-m-d');

        return $this->get('/flights/airport/' . self::segment($code), ['type' => $type, 'date' => $date]);
    }

    private static function within(float $value, string $name, float $min, float $max): void
    {
        if (!($value >= $min && $value <= $max)) { // also true for NAN
            throw new \InvalidArgumentException("$name must be from $min to $max, not " . (is_nan($value) ? 'NaN' : $value) . '.');
        }
    }

    /** At most 6 decimals, about 10 cm, and never an exponent. number_format() ignores the locale. */
    private static function decimal(float $value): string
    {
        $text = rtrim(rtrim(number_format($value, 6, '.', ''), '0'), '.');

        return $text === '-0' ? '0' : $text;
    }

    private static function segment(string $value): string
    {
        $value = trim($value);
        if ($value === '' || $value === '.' || $value === '..') {
            throw new \InvalidArgumentException('The text to look for is empty.');
        }

        return rawurlencode($value);
    }
}
