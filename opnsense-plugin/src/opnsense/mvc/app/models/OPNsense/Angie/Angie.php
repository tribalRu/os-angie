<?php

namespace OPNsense\Angie;

use OPNsense\Base\BaseModel;
use OPNsense\Base\Messages\Message;

/**
 * Field level rules are declared in Angie.xml. This class adds the cross-field rules
 * (SiteRules) and the guard for free-form "extra" directives (Guard). Everything is checked
 * on every save: the model is small and the rules involve several tables.
 */
class Angie extends BaseModel
{
    private function addMessage($messages, string $text, $field): void
    {
        $messages->appendMessage(new Message(gettext($text), $field->__reference));
    }

    private function checkExtra($messages, Guard $guard, $field, string $context): void
    {
        foreach ($guard->check((string)$field, $context) as $error) {
            $this->addMessage($messages, "Not allowed in free-form directives: $error", $field);
        }
    }

    private static function csv(string $value): array
    {
        return array_values(array_filter(array_map('trim', explode(',', $value)), fn($v) => $v !== ''));
    }

    public function performValidation($validateFullModel = false)
    {
        $messages = parent::performValidation($validateFullModel);
        $guard = new Guard();

        $this->checkExtra($messages, $guard, $this->http->extra, 'http');

        $sites = [];
        $siteNodes = [];
        foreach ($this->sites->site->iterateItems() as $uuid => $site) {
            $siteNodes[$uuid] = $site;
            $sites[$uuid] = [
                'name' => (string)$site->name,
                'enabled' => (string)$site->enabled === '1',
                'hostnames' => self::csv((string)$site->hostnames),
                'listen' => self::csv((string)$site->listen),
                'default_server' => (string)$site->default_server === '1',
                'backends' => [],
                'routes' => [],
            ];
            $this->checkExtra($messages, $guard, $site->extra, 'site');
        }
        foreach ($this->backends->backend->iterateItems() as $backend) {
            $siteKey = (string)$backend->site;
            if (isset($sites[$siteKey])) {
                $sites[$siteKey]['backends'][] = ['down' => (string)$backend->down === '1'];
            }
        }
        $routeNodes = [];
        foreach ($this->routes->route->iterateItems() as $uuid => $route) {
            $routeNodes[$uuid] = $route;
            $data = [
                'enabled' => (string)$route->enabled === '1',
                'match' => (string)$route->match,
                'path' => (string)$route->path,
                'action' => (string)$route->action,
                'target' => trim((string)$route->target),
                'target_site' => (string)$route->target_site,
                'host_header' => (string)$route->host_header,
                'custom_host' => (string)$route->custom_host,
            ];
            $siteKey = (string)$route->site;
            if (isset($sites[$siteKey])) {
                $sites[$siteKey]['routes'][$uuid] = $data;
            }
            foreach (SiteRules::routeProblems($data) as $problem) {
                $this->addMessage($messages, $problem['message'], $route->{$problem['field']});
            }
            $this->checkExtra($messages, $guard, $route->extra, 'route');
        }

        foreach (SiteRules::findConflicts($sites) as $problem) {
            $this->addMessage($messages, $problem['message'], $siteNodes[$problem['site']]->{$problem['field']});
        }
        foreach (SiteRules::missingBackends($sites) as $problem) {
            $node = $problem['route'] === null
                ? $siteNodes[$problem['site']]->{$problem['field']}
                : $routeNodes[$problem['route']]->{$problem['field']};
            $this->addMessage($messages, $problem['message'], $node);
        }
        return $messages;
    }
}
