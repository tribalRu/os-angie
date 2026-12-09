<?php

namespace OPNsense\Angie\Api;

class SiteController extends GridControllerBase
{
    protected static $gridPath = 'sites.site';
    protected static $gridKey = 'site';
    protected static $gridFields = ['enabled', 'name', 'description', 'hostnames', 'listen', 'default_server'];
    protected static $gridSort = 'name';
}
