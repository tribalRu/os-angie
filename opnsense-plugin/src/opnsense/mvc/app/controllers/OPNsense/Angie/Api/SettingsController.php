<?php

namespace OPNsense\Angie\Api;

use OPNsense\Base\ApiMutableModelControllerBase;

class SettingsController extends ApiMutableModelControllerBase
{
    protected static $internalModelName = 'angie';
    protected static $internalModelClass = 'OPNsense\Angie\Angie';

    public function getAction()
    {
        return $this->getBase('general', 'general');
    }

    public function setAction()
    {
        // Saves settings to OPNsense config.xml ONLY; does not touch the running Angie process.
        return $this->setBase('general', 'general');
    }
}
