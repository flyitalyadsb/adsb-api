<?php

declare(strict_types=1);

namespace FlyItalyADSB;

final class Webhook
{
    /**
     * True when a webhook really comes from FlyItalyADSB and is recent.
     *
     * Retries keep the same webhook-id header: use it to ignore duplicates.
     *
     * @param array<string, string|list<string|null>|null> $headers any case, for example getallheaders() or $request->headers->all()
     * @param string $body the body as received: file_get_contents('php://input') or $request->getContent()
     * @param int|null $now Unix time, for tests
     */
    public static function verify(#[\SensitiveParameter] string $secret, array $headers, string $body, int $tolerance = 300, ?int $now = null): bool
    {
        $headers = array_change_key_case($headers);
        $read = static function (string $name) use ($headers): string {
            $value = $headers[$name] ?? '';

            return is_array($value) ? (string) ($value[0] ?? '') : $value;
        };
        $id = $read('webhook-id');
        $timestamp = $read('webhook-timestamp');
        $key = base64_decode(preg_replace('/^whsec_/', '', $secret) ?? '', true);
        if ($id === '' || !ctype_digit($timestamp) || $key === false || $key === '') {
            return false;
        }
        if (abs(($now ?? time()) - (int) $timestamp) > $tolerance) {
            return false;
        }
        $expected = base64_encode(hash_hmac('sha256', "$id.$timestamp.$body", $key, true));
        foreach (explode(' ', $read('webhook-signature')) as $entry) {
            if (str_starts_with($entry, 'v1,') && hash_equals($expected, substr($entry, 3))) {
                return true;
            }
        }

        return false;
    }
}
