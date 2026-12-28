<?php

declare(strict_types=1);

namespace FlyItalyADSB;

/** 403 or 429: a limit of the key's plan. Such requests are not counted and never billed. */
final class PlanLimitException extends ApiException
{
    /** The cheapest plan that allows the request: "starter", "pro", "production", or null when none does. */
    public function upgradeTo(): ?string
    {
        return is_string($this->body['upgrade_to'] ?? null) ? $this->body['upgrade_to'] : null;
    }

    /** The plan's largest radius in km, when the radius was the problem. */
    public function maxRadiusKm(): ?float
    {
        $km = $this->body['max_radius_km'] ?? null;

        return is_int($km) || is_float($km) ? (float) $km : null;
    }
}
