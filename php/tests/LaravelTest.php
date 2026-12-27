<?php

declare(strict_types=1);

namespace FlyItalyADSB\Tests;

use FlyItalyADSB\Client;
use FlyItalyADSB\Laravel\FlyItalyADSBServiceProvider;
use Orchestra\Testbench\TestCase;

final class LaravelTest extends TestCase
{
    protected function getPackageProviders($app): array
    {
        return [FlyItalyADSBServiceProvider::class];
    }

    public function testLaravelGivesOneReadyClient(): void
    {
        config(['flyitalyadsb.key' => 'test-key']);
        self::assertInstanceOf(Client::class, app(Client::class));
        self::assertSame(app(Client::class), app(Client::class));
    }

    public function testAMissingKeyIsExplained(): void
    {
        config(['flyitalyadsb.key' => null]);
        putenv('FLYITALYADSB_API_KEY');
        $this->expectExceptionMessageMatches('/free key/');
        app(Client::class);
    }
}
