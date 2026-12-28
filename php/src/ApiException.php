<?php

declare(strict_types=1);

namespace FlyItalyADSB;

/** The API answered with an error. */
class ApiException extends FlyItalyADSBException
{
    private const DOCS = 'https://flyitalyadsb.com/data/api/docs/limits-and-errors/';

    /**
     * @param int $status HTTP status
     * @param array<array-key, mixed> $body the JSON body, empty when the answer was not JSON
     * @param int|null $retryAfter seconds the API asked to wait
     */
    final public function __construct(
        string $message,
        public readonly int $status,
        public readonly array $body = [],
        public readonly ?int $retryAfter = null,
    ) {
        parent::__construct($message, $status);
    }

    /** The API's code when it sends one, for example "busy" or "plan-feature". */
    public function apiCode(): ?string
    {
        return is_string($this->body['code'] ?? null) ? $this->body['code'] : null;
    }

    /** @internal */
    public static function fromAnswer(int $status, string $text, ?int $retryAfter): self
    {
        $body = json_decode($text, true);
        if (!is_array($body)) {
            $why = match (true) {
                $status >= 300 && $status < 400 => 'an unexpected redirect, not followed so that the key stays with the API',
                preg_match('/<html|<!doctype/i', substr($text, 0, 4096)) === 1 => "a web page instead of JSON, so the request was stopped before the API. Set userAgent to your app's name. " . self::DOCS,
                default => trim(substr($text, 0, 200)) ?: 'empty answer',
            };

            return new self("HTTP $status: $why", $status, [], $retryAfter);
        }
        $message = "HTTP $status: " . (is_string($body['error'] ?? null) ? $body['error'] : 'error');
        if (is_string($body['upgrade_to'] ?? null)) {
            $message .= " (the {$body['upgrade_to']} plan allows it)";
        }
        if (is_string($body['help'] ?? null)) {
            $message .= ' ' . $body['help'];
        }
        $class = match ($status) {
            401 => AuthException::class,
            403, 429 => PlanLimitException::class,
            default => self::class,
        };

        return new $class($message, $status, $body, $retryAfter);
    }
}
