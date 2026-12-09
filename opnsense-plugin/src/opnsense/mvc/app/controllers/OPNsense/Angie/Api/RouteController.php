<?php

namespace OPNsense\Angie\Api;

class RouteController extends GridControllerBase
{
    protected static $gridPath = 'routes.route';
    protected static $gridKey = 'route';
    protected static $gridFields = ['site', 'enabled', 'match', 'path', 'action', 'target', 'target_site', 'websocket'];
    protected static $gridSort = 'path';
}
