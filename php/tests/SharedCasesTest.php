<?php

declare(strict_types=1);

namespace FlyItalyADSB\Tests;

use FlyItalyADSB\ApiException;
use FlyItalyADSB\AuthException;
use FlyItalyADSB\PlanLimitException;
use FlyItalyADSB\Webhook;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;

/** The behaviour shared by every FlyItalyADSB client library: clients/cases.json. */
final class SharedCasesTest extends TestCase
{
    /** @return array<string, mixed> */
    private static function shared(): array
    {
        $file = getenv('FIA_CASES') ?: __DIR__ . '/../../clients/cases.json';

        return json_decode((string) file_get_contents($file), true, flags: JSON_THROW_ON_ERROR);
    }

    /** @return iterable<string, array{array<string, mixed>}> */
    public static function cases(): iterable
    {
        foreach (self::shared()['cases'] as $case) {
            yield $case['name'] => [$case];
        }
    }

    /** @param array<string, mixed> $case */
    #[DataProvider('cases')]
    public function testCase(array $case): void
    {
        $api = new FakeApi($case['answers'] ?: [['status' => 500, 'body' => []]]);
        [$method, $args] = [$case['call'][0], array_slice($case['call'], 1)];
        foreach ($args as $i => $arg) {
            if ($arg === 'NaN') {
                $args[$i] = NAN;
            } elseif (is_array($arg)) {
                unset($args[$i]);
                $args += ['fields' => $arg['fields'], 'route' => $arg['with'] === 'route'];
            }
        }
        $result = $error = null;
        try {
            $result = $api->client()->$method(...$args);
        } catch (\Throwable $e) {
            $error = $e;
        }

        self::assertSame($case['requests'], array_column($api->requests(), 'line'));
        foreach ($api->requests() as $request) {
            self::assertSame('test-key', $request['key']);
        }
        self::assertSame($case['waits_s'] ?? [], $api->waits);
        if (!isset($case['error'])) {
            self::assertNull($error, (string) $error);
            self::assertEquals($case['result'], $result);

            return;
        }
        $want = $case['error'];
        self::assertSame($want['kind'], match (true) {
            $error instanceof AuthException => 'auth',
            $error instanceof PlanLimitException => 'limit',
            $error instanceof ApiException => 'api',
            $error instanceof \InvalidArgumentException => 'input',
            default => 'none',
        }, (string) $error);
        self::assertStringNotContainsString('test-key', (string) $error);
        if ($error instanceof ApiException) {
            self::assertSame($want['status'], $error->status);
            self::assertSame($want['retry_after_s'] ?? null, $error->retryAfter);
            if (isset($want['code'])) {
                self::assertSame($want['code'], $error->apiCode());
            }
        }
        if ($error instanceof PlanLimitException) {
            self::assertSame($want['upgrade_to'] ?? null, $error->upgradeTo());
        }
    }

    public function testWebhook(): void
    {
        ['signed_with' => $word, 'headers' => $headers, 'body' => $body] = self::shared()['webhook'];
        $secret = 'whsec_' . base64_encode($word);
        $sent = (int) $headers['webhook-timestamp'];
        $listed = array_map(static fn(string $v): array => [$v], $headers);

        self::assertTrue(Webhook::verify($secret, $headers, $body, now: $sent + 60));
        self::assertTrue(Webhook::verify($secret, $listed, $body, now: $sent), 'the headers of a Laravel request');
        self::assertTrue(Webhook::verify($secret, array_change_key_case($headers, CASE_UPPER), $body, now: $sent));
        self::assertFalse(Webhook::verify($secret, $headers, "$body ", now: $sent), 'a changed body');
        self::assertFalse(Webhook::verify($secret, $headers, $body, now: $sent + 600), 'ten minutes later');
        self::assertFalse(Webhook::verify($secret, [], $body, now: $sent), 'no headers');
        self::assertFalse(Webhook::verify('', $headers, $body, now: $sent), 'an empty secret');
    }
}
