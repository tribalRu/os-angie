<?php

namespace OPNsense\Angie\Migrations;

use OPNsense\Angie\LegacyConverter;
use OPNsense\Base\BaseModelMigration;
use OPNsense\Core\Config;

/**
 * 1.0.0 (one listen address, one host name, one backend in "general") -> 1.1.0 (sites).
 */
class M1_1_0 extends BaseModelMigration
{
    public function run($model)
    {
        $legacy = [];
        $config = Config::getInstance()->object();
        if (isset($config->OPNsense->Angie->general)) {
            foreach ($config->OPNsense->Angie->general->children() as $child) {
                $legacy[$child->getName()] = (string)$child;
            }
        }
        if (!isset($legacy['listen_address']) && !isset($legacy['server_name']) && !isset($legacy['backend_host'])) {
            return; // fresh installation: nothing to convert
        }
        $converted = LegacyConverter::convert($legacy);
        $model->general->enabled = $converted['enabled'] ? '1' : '0';
        foreach ($converted['http'] as $name => $value) {
            $model->http->$name = (string)$value;
        }
        $site = $model->sites->site->Add();
        $siteUuid = $site->getAttributes()['uuid'];
        $data = $converted['sites'][0];
        $site->enabled = '1';
        $site->name = $data['name'];
        $site->hostnames = implode(',', $data['hostnames']);
        $site->listen = implode(',', $data['listen']);

        $backend = $model->backends->backend->Add();
        $backend->site = $siteUuid;
        $backend->host = $converted['backends'][0]['host'];
        $backend->port = (string)$converted['backends'][0]['port'];

        $route = $model->routes->route->Add();
        $route->site = $siteUuid;
        $route->path = $converted['routes'][0]['path'];
        $route->action = $converted['routes'][0]['action'];
    }
}
