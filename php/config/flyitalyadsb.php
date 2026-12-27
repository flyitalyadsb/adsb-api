<?php

return [
    // A free key takes a minute, commercial use allowed:
    // https://flyitalyadsb.com/data/api/?utm_source=packagist&utm_campaign=php-client#api-key
    'key' => env('FLYITALYADSB_API_KEY'),

    // The longest pause, in seconds, when the API answers "try again in N seconds".
    'max_retry_wait' => (int) env('FLYITALYADSB_MAX_RETRY_WAIT', 5),
];
