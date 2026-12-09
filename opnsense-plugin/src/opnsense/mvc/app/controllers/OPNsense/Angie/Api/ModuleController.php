<?php

namespace OPNsense\Angie\Api;

class ModuleController extends GridControllerBase
{
    protected static $gridPath = 'modules.module';
    protected static $gridKey = 'module';
    protected static $gridFields = ['file', 'enabled', 'order'];
    protected static $gridSort = 'order';

    public function discoverAction()
    {
        $backend = new \OPNsense\Core\Backend();
        $decoded = json_decode(trim($backend->configdRun('angie modules')), true);
        return is_array($decoded) ? $decoded : ['status' => 'error', 'modules' => []];
    }
}
