<?php

namespace OPNsense\Angie\Api;

class HeaderController extends GridControllerBase
{
    protected static $gridPath = 'headers.header';
    protected static $gridKey = 'header';
    protected static $gridFields = ['site', 'route', 'direction', 'name', 'value'];
    protected static $gridSort = 'name';
}
