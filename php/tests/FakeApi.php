<?php

declare(strict_types=1);

namespace FlyItalyADSB\Tests;

use FlyItalyADSB\Client;

/** PHP's own web server with tests/server.php, and a client that records its pauses instead of waiting. */
final class FakeApi
{
    /** @var list<int> */
    public array $waits = [];
    private readonly string $dir;
    private readonly int $port;
    /** @var resource */
    private $process;

    /** @param list<array<string, mixed>> $answers */
    public function __construct(array $answers)
    {
        $this->dir = sys_get_temp_dir() . '/fia-' . bin2hex(random_bytes(6));
        mkdir($this->dir);
        file_put_contents("$this->dir/answers.json", json_encode($answers, JSON_THROW_ON_ERROR));
        $socket = stream_socket_server('tcp://127.0.0.1:0') ?: throw new \RuntimeException('no free port');
        $this->port = (int) substr((string) strrchr((string) stream_socket_get_name($socket, false), ':'), 1);
        fclose($socket);
        $process = proc_open(
            [PHP_BINARY, '-S', "127.0.0.1:$this->port", __DIR__ . '/server.php'],
            [1 => ['file', '/dev/null', 'w'], 2 => ['file', '/dev/null', 'w']],
            $pipes,
            null,
            ['FAKE_API' => $this->dir] + getenv(),
        );
        $this->process = is_resource($process) ? $process : throw new \RuntimeException('the test server did not start');
        for ($i = 0; $i < 200; $i++) {
            if ($open = @fsockopen('127.0.0.1', $this->port)) {
                fclose($open);

                return;
            }
            usleep(10_000);
        }
        throw new \RuntimeException('the test server does not answer');
    }

    public function __destruct()
    {
        proc_terminate($this->process);
        proc_close($this->process);
        array_map(unlink(...), glob("$this->dir/*") ?: []);
        rmdir($this->dir);
    }

    public function client(?string $userAgent = null, int $maxRetryWait = 30, int $timeout = 5): Client
    {
        return new Client('test-key', $userAgent, $maxRetryWait, $timeout, "http://127.0.0.1:$this->port/v2", function (int $seconds): void {
            $this->waits[] = $seconds;
        });
    }

    /** @return list<array{line: string, key: string|null, agent: string|null}> */
    public function requests(): array
    {
        $file = "$this->dir/requests.jsonl";

        /** @var list<array{line: string, key: string|null, agent: string|null}> */
        return is_file($file) ? array_map(static fn(string $l): mixed => json_decode($l, true), file($file) ?: []) : [];
    }
}
