<?php
// Runs the shared guard vectors against the PHP Guard. Exit code 1 on any mismatch.
require_once __DIR__ . '/../../src/opnsense/mvc/app/models/OPNsense/Angie/Guard.php';

$rules = __DIR__ . '/../../src/opnsense/scripts/OPNsense/Angie/angie_lib/guard_rules.json';
$vectors = json_decode(file_get_contents(__DIR__ . '/../vectors/guard.json'), true);
$guard = new OPNsense\Angie\Guard($rules);
$bad = 0;
foreach ($vectors as $v) {
    $errors = $guard->check($v['text'], $v['context']);
    if ((count($errors) === 0) !== $v['ok']) {
        $bad++;
        echo "MISMATCH [{$v['context']}] " . json_encode($v['text']) . " -> " . json_encode($errors) . "\n";
    }
}
if (count($guard->check(str_repeat('a 1;', 5000), 'site')) === 0) { $bad++; echo "MISMATCH too long\n"; }
if (count($guard->check('a 1;', 'nope')) === 0) { $bad++; echo "MISMATCH unknown context\n"; }
if (count($guard->check('', 'site')) !== 0) { $bad++; echo "MISMATCH empty text\n"; }
echo $bad === 0 ? "guard vectors: OK (" . count($vectors) . ")\n" : "guard vectors: FAILED ($bad)\n";
exit($bad === 0 ? 0 : 1);
