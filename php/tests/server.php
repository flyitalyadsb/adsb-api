<?php

// The local API of the tests: gives the answers in $FAKE_API/answers.json in order, the
// last one again and again, and records what it receives.

declare(strict_types=1);

$dir = (string) getenv('FAKE_API');
$answers = json_decode((string) file_get_contents("$dir/answers.json"), true);
$log = "$dir/requests.jsonl";
$n = is_file($log) ? count((array) file($log)) : 0;
file_put_contents($log, json_encode([
    'line' => $_SERVER['REQUEST_METHOD'] . ' ' . $_SERVER['REQUEST_URI'],
    'key' => $_SERVER['HTTP_X_API_KEY'] ?? null,
    'agent' => $_SERVER['HTTP_USER_AGENT'] ?? null,
]) . "\n", FILE_APPEND);
$answer = $answers[min($n, count($answers) - 1)];
usleep((int) ($answer['delay_us'] ?? 0));
header('Content-Type: application/json');
foreach ($answer['headers'] ?? [] as $name => $value) {
    header("$name: $value");
}
http_response_code($answer['status']);
echo $answer['text'] ?? json_encode($answer['body']);
