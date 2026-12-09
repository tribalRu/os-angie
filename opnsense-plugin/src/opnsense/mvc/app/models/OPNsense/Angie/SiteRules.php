<?php

namespace OPNsense\Angie;

/**
 * Cross-field rules for sites and routes. Pure functions on plain arrays (no OPNsense
 * dependencies) so they can be tested standalone; Angie::performValidation maps the results
 * onto model fields.
 */
class SiteRules
{
    private const PATH_RE = '#^/[A-Za-z0-9._~%/@:+,=-]*$#';
    private const TARGET_RE = '#^https?://([^/:\s\[\]]+|\[[0-9A-Fa-f:.]+\])(:[0-9]{1,5})?(/[A-Za-z0-9._~%/@:+,=-]*)?$#';

    private static function normalizeListen(string $listen): string
    {
        $l = strtolower(trim($listen));
        return preg_match('/^[0-9]+$/', $l) ? "0.0.0.0:$l" : $l;
    }

    private static function usable(array $site): bool
    {
        foreach ($site['backends'] as $backend) {
            if (empty($backend['down'])) {
                return true;
            }
        }
        return false;
    }

    /**
     * Two enabled sites with the same host name on the same listen address, or two default
     * servers on one listen address.
     *
     * @param array $sites uuid => ['name','enabled','hostnames'=>[],'listen'=>[],'default_server']
     * @return array list of ['site' => uuid, 'field' => 'hostnames'|'default_server', 'message' => string]
     */
    public static function findConflicts(array $sites): array
    {
        $problems = [];
        $hosts = [];
        $defaults = [];
        foreach ($sites as $key => $site) {
            if (empty($site['enabled'])) {
                continue;
            }
            $names = array_values(array_filter(
                array_map(fn($h) => strtolower(trim($h)), $site['hostnames']),
                fn($h) => $h !== ''
            ));
            if (!$names) {
                $names = ['_'];
            }
            foreach ($site['listen'] as $listen) {
                $l = self::normalizeListen($listen);
                if ($l === '') {
                    continue;
                }
                foreach ($names as $name) {
                    $id = "$l|$name";
                    if (isset($hosts[$id]) && $hosts[$id] !== $key) {
                        $problems["h|$key|$id"] = ['site' => $key, 'field' => 'hostnames', 'message' => sprintf(
                            "Host name '%s' on %s is already used by site '%s'",
                            $name,
                            $l,
                            $sites[$hosts[$id]]['name']
                        )];
                    } else {
                        $hosts[$id] = $key;
                    }
                }
                if (!empty($site['default_server'])) {
                    if (isset($defaults[$l]) && $defaults[$l] !== $key) {
                        $problems["d|$key|$l"] = ['site' => $key, 'field' => 'default_server', 'message' => sprintf(
                            "Site '%s' is already the default server on %s",
                            $sites[$defaults[$l]]['name'],
                            $l
                        )];
                    } else {
                        $defaults[$l] = $key;
                    }
                }
            }
        }
        return array_values($problems);
    }

    /**
     * Enabled sites whose proxying needs a backend that does not exist.
     *
     * @param array $sites uuid => ['name','enabled','backends'=>[['down']],'routes'=>uuid=>['enabled','match','path','action','target','target_site']]
     * @return array list of ['site','route','field','message']
     */
    public static function missingBackends(array $sites): array
    {
        $problems = [];
        foreach ($sites as $key => $site) {
            if (empty($site['enabled'])) {
                continue;
            }
            $needsOwn = false;
            $hasRoot = false;
            foreach ($site['routes'] as $routeKey => $route) {
                if (empty($route['enabled'])) {
                    continue;
                }
                if ($route['match'] === 'prefix' && $route['path'] === '/') {
                    $hasRoot = true;
                }
                if ($route['action'] !== 'proxy' || $route['target'] !== '') {
                    continue;
                }
                if ($route['target_site'] !== '') {
                    $other = $sites[$route['target_site']] ?? null;
                    if ($other === null || empty($other['enabled']) || !self::usable($other)) {
                        $problems[] = ['site' => $key, 'route' => $routeKey, 'field' => 'target_site', 'message' =>
                            'Target site is missing, disabled or has no backend that is not marked down'];
                    }
                    continue;
                }
                $needsOwn = true;
            }
            if (!$hasRoot) {
                $needsOwn = true; // the implicit default route proxies to the site's own backends
            }
            if ($needsOwn && !self::usable($site)) {
                $problems[] = ['site' => $key, 'route' => null, 'field' => 'name', 'message' => sprintf(
                    "Site '%s' needs at least one backend that is not marked down",
                    $site['name']
                )];
            }
        }
        return $problems;
    }

    /**
     * @param array $route ['match','path','action','target','target_site','host_header','custom_host']
     * @return array list of ['field' => string, 'message' => string]
     */
    public static function routeProblems(array $route): array
    {
        $problems = [];
        $add = function (string $field, string $message) use (&$problems) {
            $problems[] = ['field' => $field, 'message' => $message];
        };
        $path = $route['path'];
        if (in_array($route['match'], ['prefix', 'exact'], true)) {
            if (!preg_match(self::PATH_RE, $path)) {
                $add('path', 'Path must start with / and contain only letters, digits and ._~%/@:+,=-');
            }
        } elseif ($path === '' || preg_match('/[\x00-\x1F\x7F]/', $path)) {
            $add('path', 'Invalid regular expression');
        }
        $target = $route['target'];
        switch ($route['action']) {
            case 'redirect':
                if ($target === '') {
                    $add('target', 'A redirect needs a target URL');
                }
                break;
            case 'return':
                $code = explode(' ', $target, 2)[0];
                if (!preg_match('/^[0-9]{3}$/', $code) || (int)$code < 100 || (int)$code > 599) {
                    $add('target', 'Use a status code from 100 to 599, optionally followed by text');
                }
                break;
            case 'static':
                if ($target === '' || $target[0] !== '/') {
                    $add('target', 'The document root must be an absolute path');
                }
                break;
            case 'proxy':
                if ($target !== '' && !preg_match(self::TARGET_RE, $target)) {
                    $add('target', 'The target must look like http(s)://host[:port][/path]');
                }
                if ($target !== '' && $route['target_site'] !== '') {
                    $add('target_site', 'Use either a target URL or a target site, not both');
                }
                break;
        }
        if ($route['host_header'] === 'custom' && trim($route['custom_host']) === '') {
            $add('custom_host', 'A custom Host header needs a value');
        }
        return $problems;
    }
}
