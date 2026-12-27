<?php

declare(strict_types=1);

namespace FlyItalyADSB\Tests;

use FlyItalyADSB\Client;
use FlyItalyADSB\TransportException;
use FlyItalyADSB\Usage;
use PHPUnit\Framework\TestCase;

final class ClientTest extends TestCase
{
    private const EMPTY = ['status' => 200, 'body' => ['now' => 1, 'count' => 0, 'ac' => []]];

    public function testWithoutAKeyItSaysWhereToGetOne(): void
    {
        $this->expectException(\InvalidArgumentException::class);
        $this->expectExceptionMessageMatches('/free key/');
        new Client('');
    }

    public function testTheKeyDoesNotShow(): void
    {
        $client = new Client('test-key');
        ob_start();
        var_dump($client);
        self::assertStringNotContainsString('test-key', (string) ob_get_clean() . print_r($client, true));
        $this->expectException(\LogicException::class);
        serialize($client);
    }

    public function testAHeaderCannotBeAdded(): void
    {
        $this->expectException(\InvalidArgumentException::class);
        new Client("test-key\r\nX-Other: 1");
    }

    public function testUsageAndUserAgent(): void
    {
        $api = new FakeApi([['headers' => ['X-FIA-Plan' => 'free', 'X-FIA-Limit-Per-Min' => '30', 'X-FIA-Quota-Month' => '300000', 'X-FIA-Used-Month' => '0']] + self::EMPTY]);
        $client = $api->client('my-app/1.0');
        self::assertNull($client->usage());
        $client->military();
        self::assertEquals(new Usage('free', 30, 300000, 0), $client->usage());
        self::assertStringStartsWith('my-app/1.0 flyitalyadsb-php/', (string) $api->requests()[0]['agent']);
    }

    public function testADecimalCommaLocaleDoesNotChangeTheRequest(): void
    {
        $before = setlocale(LC_ALL, '0');
        $comma = setlocale(LC_ALL, 'it_IT.UTF-8', 'de_DE.UTF-8', 'de_DE.utf8');
        try {
            $api = new FakeApi([self::EMPTY]);
            $api->client()->near(45.5, 9.2, 10.5);
            self::assertSame('GET /v2/lat/45.5/lon/9.2/dist/10.5', $api->requests()[0]['line']);
        } finally {
            setlocale(LC_ALL, (string) $before);
        }
        if ($comma === false) {
            self::markTestIncomplete('no locale with a decimal comma here');
        }
    }

    public function testNoAnswerInTime(): void
    {
        $api = new FakeApi([['delay_us' => 2_500_000] + self::EMPTY]);
        $this->expectException(TransportException::class);
        $api->client(timeout: 1)->military();
    }

    public function testAnAnswerThatIsNotJson(): void
    {
        $api = new FakeApi([['status' => 200, 'text' => 'hello']]);
        $this->expectException(TransportException::class);
        $api->client()->military();
    }

    public function testTheDayOfAnAirportIsUtc(): void
    {
        $api = new FakeApi([['status' => 200, 'body' => ['count' => 0, 'flights' => []]]]);
        $api->client()->arrivals('LIML', new \DateTimeImmutable('2026-12-27 00:30', new \DateTimeZone('Europe/Rome')));
        self::assertSame('GET /v2/flights/airport/LIML?type=arrivals&date=2026-12-26', $api->requests()[0]['line']);
    }
}
