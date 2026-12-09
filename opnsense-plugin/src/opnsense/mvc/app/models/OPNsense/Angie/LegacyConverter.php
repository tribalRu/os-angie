<?php

namespace OPNsense\Angie;

/**
 * Converts the settings of model 1.0.0 (one listen address, one host name, one backend) into the
 * site-centric structure of 1.1.0. Pure function so it can be tested standalone.
 */
class LegacyConverter
{
    public static function convert(array $general): array
    {
        $address = trim($general['listen_address'] ?? '') ?: '127.0.0.1';
        $port = trim($general['listen_port'] ?? '') ?: '8080';
        $listen = strpos($address, ':') !== false ? "[$address]:$port" : "$address:$port";
        $name = strtolower(trim($general['server_name'] ?? '') ?: 'app.opnsense.local');
        return [
            'enabled' => in_array(($general['enabled'] ?? '0'), ['1', 'true', 'yes'], true),
            'http' => [
                'worker_processes' => 'auto',
                'worker_connections' => 1024,
                'keepalive_timeout' => '65',
                'client_max_body_size' => '1m',
                'server_tokens' => '0',
                'gzip' => '0',
            ],
            'sites' => [['name' => 'default', 'enabled' => true, 'hostnames' => [$name], 'listen' => [$listen]]],
            'backends' => [[
                'host' => trim($general['backend_host'] ?? '') ?: '127.0.0.1',
                'port' => (int)(trim($general['backend_port'] ?? '') ?: 3000),
            ]],
            'routes' => [['path' => '/', 'action' => 'proxy']],
        ];
    }
}
