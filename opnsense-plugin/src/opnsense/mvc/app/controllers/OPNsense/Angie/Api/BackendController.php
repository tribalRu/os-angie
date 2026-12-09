<?php

namespace OPNsense\Angie\Api;

class BackendController extends GridControllerBase
{
    protected static $gridPath = 'backends.backend';
    protected static $gridKey = 'backend';
    protected static $gridFields = ['site', 'host', 'port', 'weight', 'max_fails', 'fail_timeout', 'backup', 'down'];
    protected static $gridSort = 'host';
}
