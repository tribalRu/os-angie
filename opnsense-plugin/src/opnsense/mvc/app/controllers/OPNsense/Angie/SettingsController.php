<?php

namespace OPNsense\Angie;

use OPNsense\Base\IndexController as BaseIndexController;

/** Global http settings. */
class SettingsController extends BaseIndexController
{
    public function indexAction()
    {
        $this->view->settingsForm = $this->getForm('settings');
        $this->view->pick('OPNsense/Angie/settings');
    }
}
