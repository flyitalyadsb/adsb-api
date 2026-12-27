<?php

declare(strict_types=1);

namespace FlyItalyADSB\Laravel;

use FlyItalyADSB\Client;
use Illuminate\Contracts\Config\Repository;
use Illuminate\Contracts\Foundation\Application;
use Illuminate\Contracts\Support\DeferrableProvider;
use Illuminate\Support\ServiceProvider;

/** Lets Laravel give a ready Client to any class that asks for one. */
final class FlyItalyADSBServiceProvider extends ServiceProvider implements DeferrableProvider
{
    public function register(): void
    {
        $this->mergeConfigFrom(__DIR__ . '/../../config/flyitalyadsb.php', 'flyitalyadsb');
        $this->app->singleton(Client::class, static function (Application $app): Client {
            /** @var array{key: string|null, max_retry_wait: int} $config */
            $config = $app->make(Repository::class)->get('flyitalyadsb');

            return new Client($config['key'], userAgent: 'laravel', maxRetryWait: $config['max_retry_wait']);
        });
    }

    public function boot(): void
    {
        $this->publishes([__DIR__ . '/../../config/flyitalyadsb.php' => $this->app->configPath('flyitalyadsb.php')], 'flyitalyadsb-config');
    }

    /** @return list<string> */
    public function provides(): array
    {
        return [Client::class];
    }
}
