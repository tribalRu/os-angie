<?php

namespace OPNsense\Angie;

use OPNsense\Base\IndexController as BaseIndexController;

class IndexController extends BaseIndexController
{
    public function indexAction()
    {
        $this->view->settingsForm = $this->getForm('settings');
        $this->view->dialogSite = $this->getForm('dialogSite');
        $this->view->dialogBackend = $this->getForm('dialogBackend');
        $this->view->dialogRoute = $this->getForm('dialogRoute');
        $this->view->dialogHeader = $this->getForm('dialogHeader');
        $this->view->dialogModule = $this->getForm('dialogModule');
        $this->view->pick('OPNsense/Angie/index');
    }
}
