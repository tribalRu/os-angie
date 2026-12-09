<?php
require_once __DIR__ . '/../../src/opnsense/mvc/app/models/OPNsense/Angie/LegacyConverter.php';

use OPNsense\Angie\LegacyConverter;

$fail = 0;
function check(bool $ok, string $what): void
{
    global $fail;
    if (!$ok) {
        $fail++;
        echo "FAIL: $what\n";
    }
}

$r = LegacyConverter::convert(['enabled' => '1', 'listen_address' => '127.0.0.1', 'listen_port' => '8080',
    'server_name' => 'App.Opnsense.Local', 'backend_host' => '10.0.0.5', 'backend_port' => '3000']);
check($r['enabled'] === true, 'enabled kept');
check($r['sites'] === [['name' => 'default', 'enabled' => true, 'hostnames' => ['app.opnsense.local'],
    'listen' => ['127.0.0.1:8080']]], 'site converted: ' . json_encode($r['sites']));
check($r['backends'] === [['host' => '10.0.0.5', 'port' => 3000]], 'backend converted');
check($r['routes'] === [['path' => '/', 'action' => 'proxy']], 'default route');
check($r['http']['worker_processes'] === 'auto' && $r['http']['worker_connections'] === 1024, 'http defaults');

$r = LegacyConverter::convert(['enabled' => '0', 'listen_address' => '::1', 'listen_port' => '8443',
    'server_name' => 'x.test', 'backend_host' => 'fd00::5', 'backend_port' => '80']);
check($r['enabled'] === false, 'disabled kept');
check($r['sites'][0]['listen'] === ['[::1]:8443'], 'IPv6 listen is bracketed');
check($r['backends'][0]['host'] === 'fd00::5', 'IPv6 backend host stays unbracketed in the model');

$r = LegacyConverter::convert([]);
check($r['enabled'] === false, 'empty legacy data is disabled');
check($r['sites'][0]['listen'] === ['127.0.0.1:8080'] && $r['backends'][0]['port'] === 3000, 'legacy defaults');

echo $fail === 0 ? "legacy converter: OK\n" : "legacy converter: FAILED ($fail)\n";
exit($fail === 0 ? 0 : 1);
