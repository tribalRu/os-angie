<?php

/*
 * Copyright (C) 2026 os-angie contributors
 * All rights reserved.
 */

function angie_enabled()
{
    global $config;
    return !empty($config['OPNsense']['Angie']['general']['enabled']);
}

function angie_services()
{
    $services = [];

    $services[] = [
        'description' => gettext('Angie HTTP Reverse Proxy (os-angie)'),
        'configd' => [
            'restart' => ['angie reconfigure'],
            'start' => ['angie start'],
            'stop' => ['angie stop'],
        ],
        'name' => 'os-angie',
        'pidfile' => '/var/run/os-angie.pid',
    ];

    return $services;
}
