<?php

namespace OPNsense\Angie;

use OPNsense\Base\IndexController as BaseIndexController;

/** Overview: service state, port conflicts, preview / diff / validate / apply. */
class IndexController extends BaseIndexController
{
    public function indexAction()
    {
        $this->view->pick('OPNsense/Angie/index');
    }
}
