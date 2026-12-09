<?php
// Plain assertions (no framework): exit code 1 on any failure.
require_once __DIR__ . '/../../src/opnsense/mvc/app/models/OPNsense/Angie/SiteRules.php';

use OPNsense\Angie\SiteRules;

$fail = 0;
function check(bool $ok, string $what): void
{
    global $fail;
    if (!$ok) {
        $fail++;
        echo "FAIL: $what\n";
    }
}
function site(string $name, array $hosts, array $listen, array $extra = []): array
{
    return array_merge(['name' => $name, 'enabled' => true, 'hostnames' => $hosts, 'listen' => $listen,
        'default_server' => false, 'backends' => [['down' => false]], 'routes' => []], $extra);
}
function fields(array $problems): array
{
    return array_map(fn($p) => ($p['site'] ?? '') . ':' . ($p['field'] ?? ''), $problems);
}

// --- findConflicts ---------------------------------------------------------------------------
$c = SiteRules::findConflicts(['s1' => site('web', ['app.example.com'], ['0.0.0.0:80']),
    's2' => site('other', ['App.Example.com'], ['0.0.0.0:80'])]);
check(count($c) === 1 && $c[0]['site'] === 's2' && $c[0]['field'] === 'hostnames', 'same host, same listen, case-insensitive');

check(SiteRules::findConflicts(['s1' => site('a', ['a.com'], ['0.0.0.0:80']), 's2' => site('b', ['b.com'], ['0.0.0.0:80'])]) === [], 'different hosts');
check(SiteRules::findConflicts(['s1' => site('a', ['a.com'], ['0.0.0.0:80']), 's2' => site('b', ['a.com'], ['0.0.0.0:8080'])]) === [], 'different listen');
check(SiteRules::findConflicts(['s1' => site('a', ['a.com'], ['0.0.0.0:80']), 's2' => site('b', ['a.com'], ['0.0.0.0:80'], ['enabled' => false])]) === [], 'disabled site ignored');

$c = SiteRules::findConflicts(['s1' => site('a', ['a.com'], ['0.0.0.0:80'], ['default_server' => true]),
    's2' => site('b', ['b.com'], ['0.0.0.0:80'], ['default_server' => true])]);
check(count($c) === 1 && $c[0]['field'] === 'default_server', 'two default_server on one listen');

$c = SiteRules::findConflicts(['s1' => site('a', [], ['0.0.0.0:80']), 's2' => site('b', [], ['0.0.0.0:80'])]);
check(count($c) === 1 && $c[0]['field'] === 'hostnames', 'two sites without host names conflict on "_"');

// --- missingBackends ---------------------------------------------------------------------------
$noBackend = site('lonely', ['x.com'], ['0.0.0.0:80'], ['backends' => [['down' => true]]]);
$p = SiteRules::missingBackends(['s1' => $noBackend]);
check(count($p) === 1 && $p[0]['site'] === 's1' && $p[0]['field'] === 'name', 'default route needs a usable backend');

$redirect = site('redir', ['x.com'], ['0.0.0.0:80'], ['backends' => [], 'routes' => [
    'r1' => ['enabled' => true, 'match' => 'prefix', 'path' => '/', 'action' => 'redirect', 'target' => 'https://x', 'target_site' => '']]]);
check(SiteRules::missingBackends(['s1' => $redirect]) === [], 'redirect-only site needs no backend');

$disabledProxy = site('d', ['x.com'], ['0.0.0.0:80'], ['backends' => [], 'routes' => [
    'r1' => ['enabled' => false, 'match' => 'prefix', 'path' => '/', 'action' => 'proxy', 'target' => '', 'target_site' => ''],
    'r2' => ['enabled' => true, 'match' => 'prefix', 'path' => '/', 'action' => 'return', 'target' => '204', 'target_site' => '']]]);
check(SiteRules::missingBackends(['s1' => $disabledProxy]) === [], 'disabled proxy route is ignored');

$viaOther = site('a', ['a.com'], ['0.0.0.0:80'], ['backends' => [], 'routes' => [
    'r1' => ['enabled' => true, 'match' => 'prefix', 'path' => '/', 'action' => 'proxy', 'target' => '', 'target_site' => 's2']]]);
$other = site('b', ['b.com'], ['0.0.0.0:81']);
check(SiteRules::missingBackends(['s1' => $viaOther, 's2' => $other]) === [], 'route to another site with backends');
$p = SiteRules::missingBackends(['s1' => $viaOther, 's2' => site('b', ['b.com'], ['0.0.0.0:81'], ['enabled' => false])]);
check(fields($p) === ['s1:target_site'], 'route to a disabled site is reported on target_site');
$p = SiteRules::missingBackends(['s1' => $viaOther]);
check(fields($p) === ['s1:target_site'], 'route to a missing site is reported');

$disabledSite = site('x', ['x.com'], ['0.0.0.0:80'], ['enabled' => false, 'backends' => []]);
check(SiteRules::missingBackends(['s1' => $disabledSite]) === [], 'disabled sites are not checked');

// --- routeProblems -----------------------------------------------------------------------------
function route(array $o = []): array
{
    return array_merge(['match' => 'prefix', 'path' => '/', 'action' => 'proxy', 'target' => '', 'target_site' => '',
        'host_header' => 'client', 'custom_host' => ''], $o);
}
function rp(array $o): array
{
    return array_map(fn($p) => $p['field'], SiteRules::routeProblems(route($o)));
}
check(rp([]) === [], 'default route is fine');
check(rp(['path' => 'api']) === ['path'], 'prefix path must start with /');
check(rp(['path' => '/a b', 'match' => 'exact']) === ['path'], 'exact path with space');
check(rp(['path' => "^/a\nb", 'match' => 'regex']) === ['path'], 'regex with newline');
check(rp(['path' => '^/a$', 'match' => 'regex_nocase']) === [], 'regex ok');
check(rp(['action' => 'redirect']) === ['target'], 'redirect needs target');
check(rp(['action' => 'redirect', 'target' => 'https://x/']) === [], 'redirect ok');
check(rp(['action' => 'return', 'target' => '99']) === ['target'], 'return code out of range');
check(rp(['action' => 'return', 'target' => '200 ok']) === [], 'return code and text');
check(rp(['action' => 'static', 'target' => 'www']) === ['target'], 'static root must be absolute');
check(rp(['action' => 'static', 'target' => '/usr/local/www']) === [], 'static ok');
check(rp(['target' => 'ftp://x']) === ['target'], 'proxy target must be http(s)');
check(rp(['target' => 'https://x.example.org:8443/base/']) === [], 'proxy target ok');
check(rp(['host_header' => 'custom']) === ['custom_host'], 'custom host header needs a value');
check(rp(['host_header' => 'custom', 'custom_host' => 'app.internal']) === [], 'custom host ok');
check(rp(['target' => 'http://x', 'target_site' => 's2']) === ['target_site'], 'target and target_site are exclusive');

echo $fail === 0 ? "site rules: OK\n" : "site rules: FAILED ($fail)\n";
exit($fail === 0 ? 0 : 1);
