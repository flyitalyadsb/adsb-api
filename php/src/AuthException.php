<?php

declare(strict_types=1);

namespace FlyItalyADSB;

/** 401: the key is missing or wrong. A regenerated key replaces the old one. */
final class AuthException extends ApiException {}
