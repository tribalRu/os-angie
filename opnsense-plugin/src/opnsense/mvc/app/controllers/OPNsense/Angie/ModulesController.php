<?php

namespace OPNsense\Angie;

use OPNsense\Base\IndexController as BaseIndexController;

/** Dynamic modules loaded by Angie (global, independent of any site). */
class ModulesController extends BaseIndexController
{
    public function indexAction()
    {
        $this->view->dialogModule = $this->getForm('dialogModule');
        $this->view->pick('OPNsense/Angie/modules');
    }
}
