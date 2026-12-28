<?php

declare(strict_types=1);

namespace FlyItalyADSB;

/** The key's plan and its use this month, from the last answer. */
final readonly class Usage
{
    public function __construct(
        public string $plan,
        public ?int $limitPerMinute,
        public ?int $quotaMonth,
        public ?int $usedMonth,
    ) {}
}
